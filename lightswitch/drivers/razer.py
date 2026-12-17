"""Razer BlackWidow Elite (VID 0x1532, PID 0x0228), extended-matrix protocol (class 0x0F).

90-byte reports go out as feature reports (leading 0x00) on HID interface 2; transaction id 0x3F;
CRC is the XOR of bytes 2..87. The matrix is 6 rows x 22 columns.

Modes (base layer + overlay):
    touchtype  static 45-degree rainbow in 3-key bands; each key press glows white and fades over `delay` s
    solid      the whole board one colour from PALETTE (settings["colour"]), key-press glow on top
               (white glow, or red on the white base so it still shows)
    random     static rainbow; random keys glow (fixed 1.5 s fade)
    wave       moving diagonal rainbow
    organic    shifting organic-shape rainbow
The key-press glow reads keycodes from the keytap helper (macOS virtual keycodes, i.e. AFTER Karabiner).
Settings ({"delay": seconds, "colour": index, "swap_command_option": bool}) come from the `settings`
callable; SIGUSR1 means they changed.
"""
import colorsys
import math
import os
import random
import select
import signal
import subprocess
import sys
import time

NAME = "razer"
MODES = ("touchtype", "solid", "random", "wave", "organic")
ALIASES = {"cycle": "solid"}

VID, PID = 0x1532, 0x0228
ROWS, COLS = 6, 22
TXN = 0x3F
WIDTH = 3
FADE = 1.5
ATTACK = 0.12
FPS = 30

WHITE, RED = (255, 255, 255), (255, 0, 0)
# Solid colours: eight hues at full saturation and brightness, then white (appended last so older indices hold).
PALETTE = tuple(tuple(int(x * 255) for x in colorsys.hsv_to_rgb(h / 360, 1.0, 1.0))
                for h in (0, 30, 60, 120, 180, 240, 270, 300)) + (WHITE,)

PRESETS = {"touchtype": ("static", "flash"), "solid": ("solid", "flash"), "random": ("static", "random"),
           "wave": ("wave", "none"), "organic": ("organic", "none")}

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
KEYTAP = os.environ.get("LIGHTSWITCH_KEYTAP", os.path.join(ROOT, "bin", "keytap"))

# macOS keycode -> (row, col) on the Elite matrix. Tune here if a key lights the wrong spot.
MAP = {}


def put(row, col, *codes):
    for c in codes:
        MAP[c] = (row, col)


put(0, 1, 53)
for i, c in enumerate([122, 120, 99, 118, 96, 97, 98, 100, 101, 109, 103, 111]):
    put(0, 3 + i, c)
put(0, 15, 105); put(0, 16, 107); put(0, 17, 113)
for col, c in zip(range(1, 14), [50, 18, 19, 20, 21, 23, 22, 26, 28, 25, 29, 27, 24]):
    put(1, col, c)
put(1, 14, 51); put(1, 15, 114); put(1, 16, 115); put(1, 17, 116)   # Backspace, Ins(Help), Home, PgUp
put(1, 18, 71); put(1, 19, 75); put(1, 20, 67); put(1, 21, 78)
put(2, 1, 48)
for col, c in zip(range(2, 12), [12, 13, 14, 15, 17, 16, 32, 34, 31, 35]):
    put(2, col, c)
put(2, 12, 33); put(2, 13, 30); put(2, 14, 42); put(2, 15, 117); put(2, 16, 119); put(2, 17, 121)
put(2, 18, 89); put(2, 19, 91); put(2, 20, 92); put(2, 21, 69)
put(3, 1, 57)
for col, c in zip(range(2, 12), [0, 1, 2, 3, 5, 4, 38, 40, 37, 41]):
    put(3, col, c)
put(3, 12, 39); put(3, 14, 36)
put(3, 18, 86); put(3, 19, 87); put(3, 20, 88)
put(4, 1, 56)
for col, c in zip(range(3, 13), [6, 7, 8, 9, 11, 45, 46, 43, 47, 44]):
    put(4, col, c)
put(4, 14, 60); put(4, 16, 126)
put(4, 18, 83); put(4, 19, 84); put(4, 20, 85); put(4, 21, 76)
# The Win key sends Command (55) and Alt sends Option (58). If a remapper such as Karabiner swaps them,
# set "swap_command_option": true in state.json so the glow still lands on the key pressed.
put(5, 1, 59); put(5, 2, 55); put(5, 3, 58); put(5, 7, 49)
put(5, 11, 54, 61); put(5, 12, 63); put(5, 14, 62)
put(5, 15, 123); put(5, 16, 125); put(5, 17, 124)
put(5, 19, 82); put(5, 20, 65)


def packet(cls, cmd, args):
    b = bytearray(90)
    b[1] = TXN
    b[5] = len(args)
    b[6] = cls
    b[7] = cmd
    b[8:8 + len(args)] = bytes(args)
    crc = 0
    for x in b[2:88]:
        crc ^= x
    b[88] = crc
    return bytes(b)


def hsv(h, s=1.0, v=1.0):
    return tuple(int(x * 255) for x in colorsys.hsv_to_rgb(h % 1.0, s, v))


def base_static(width=WIDTH):
    bands = (ROWS - 1 + COLS - 1) // width + 1
    return [[hsv(((r + c) // width) / bands * 0.95) for c in range(COLS)] for r in range(ROWS)]


def base_solid(index):
    return [[PALETTE[index % len(PALETTE)]] * COLS for _ in range(ROWS)]


def base_wave(t):
    span = ROWS - 1 + COLS - 1
    return [[hsv((r + c) / span - t * 0.12) for c in range(COLS)] for r in range(ROWS)]


def base_organic(t):
    return [[hsv(0.16 * math.sin(c * 0.33 + t * 0.55) + 0.16 * math.sin(r * 0.95 - t * 0.42)
                 + 0.10 * math.sin((c + r) * 0.22 + t * 0.30) + 0.5 * math.sin(c * 0.11 - r * 0.2 + t * 0.15) + t * 0.04)
             for c in range(COLS)] for r in range(ROWS)]


BASES = {"wave": base_wave, "organic": base_organic}


SWAPPED = {55: 58, 58: 55}


def flash_colour(base_colour):
    """White, except on a white base, where a white glow would not show."""
    return RED if base_colour == WHITE else WHITE


def glow(base, pressed, now, fade=FADE, flash=WHITE):
    """Base frame with each pressed key blended towards `flash`; drops keys whose glow has finished."""
    frame = [row[:] for row in base]
    for pos, t0 in list(pressed.items()):
        age = now - t0
        if age >= fade + ATTACK:
            del pressed[pos]
            continue
        w = age / ATTACK if age < ATTACK else 1.0 - (age - ATTACK) / fade
        r, c = pos
        frame[r][c] = tuple(int(b + (f - b) * w) for b, f in zip(base[r][c], flash))
    return frame


def open_control():
    import hid
    for d in hid.enumerate(VID, PID):
        if d.get("interface_number") == 2:
            dev = hid.device()
            dev.open_path(d["path"])
            return dev
    raise RuntimeError("Razer BlackWidow Elite control interface not found.")


def set_brightness(dev, level=255):
    dev.send_feature_report(b"\x00" + packet(0x0F, 0x04, [0x01, 0x05, level]))


def send_frame(dev, rows, activate=False):
    for r, px in enumerate(rows):
        args = [0x00, 0x00, r, 0, COLS - 1]
        for p in px:
            args += list(p)
        dev.send_feature_report(b"\x00" + packet(0x0F, 0x03, args))
    if activate:
        dev.send_feature_report(b"\x00" + packet(0x0F, 0x02, [0x00, 0x00, 0x08]))


def off():
    dev = open_control()
    try:
        send_frame(dev, [[(0, 0, 0)] * COLS for _ in range(ROWS)], activate=True)
        set_brightness(dev, 0)
    finally:
        dev.close()


def run(mode, settings=lambda: {"delay": FADE, "colour": 0}):
    base_kind, overlay = PRESETS[ALIASES.get(mode, mode)]
    # SIGUSR1 (settings changed) wakes the select below through this pipe, so a change shows at once.
    wake, wake_w = os.pipe()
    os.set_blocking(wake_w, False)
    signal.signal(signal.SIGUSR1, lambda *_: None)
    signal.set_wakeup_fd(wake_w)
    current = settings()

    dev = open_control()
    set_brightness(dev, 255)
    static = base_static()

    def still():
        return base_solid(current["colour"]) if base_kind == "solid" else static

    send_frame(dev, still(), activate=True)

    tap = None
    if overlay == "flash":
        tap = subprocess.Popen([KEYTAP], stdout=subprocess.PIPE, text=True, bufsize=1)
    pressed = {}   # (row, col) -> start time
    animated = base_kind in BASES
    next_random = 0.0
    t_start = time.monotonic()
    last_sent_static = True
    try:
        while True:
            now = time.monotonic()
            timeout = 1.0 / FPS if (animated or pressed or overlay == "random") else 1.0
            ready, _, _ = select.select([wake] + ([tap.stdout] if tap else []), [], [], timeout)
            now = time.monotonic()
            if wake in ready:
                os.read(wake, 64)
                current = settings()
                last_sent_static = False
            if tap and tap.stdout in ready:
                line = tap.stdout.readline()
                if not line:
                    sys.exit("keytap exited (Input Monitoring permission?)")
                code = int(line)
                pos = MAP.get(SWAPPED.get(code, code) if current.get("swap_command_option") else code)
                if pos:
                    pressed[pos] = now
            if overlay == "random" and now >= next_random:
                pressed[(random.randrange(ROWS), random.randrange(COLS))] = now
                next_random = now + random.uniform(0.05, 0.35)
            if not animated and not pressed and last_sent_static:
                continue
            base = BASES[base_kind](now - t_start) if animated else still()
            if overlay == "flash":
                send_frame(dev, glow(base, pressed, now, current["delay"], flash_colour(base[0][0])))
            else:
                send_frame(dev, glow(base, pressed, now))
            last_sent_static = not pressed and not animated
    finally:
        if tap:
            tap.terminate()
        send_frame(dev, still())
        dev.close()
