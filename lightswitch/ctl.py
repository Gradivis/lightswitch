"""lightswitch-ctl: start, stop and remember LED modes.

    lightswitch-ctl mode <mode> [--device NAME]   stop that device's running mode, start the new one
    lightswitch-ctl off                           stop every device's mode and turn every device's lights off
    lightswitch-ctl status [--json]               last mode per device and whether it is running
    lightswitch-ctl restore                       start each device's last mode again (login, wake)
    lightswitch-ctl next|prev [--device NAME]     step to the next or previous mode (dial order, wraps)
    lightswitch-ctl delay <seconds>               how long a pressed key takes to fade back (1 to 5 s)
    lightswitch-ctl colour next|prev|<index>      the solid mode's base (palette, then rainbow, then dark; wraps)
    lightswitch-ctl saturation <percent>          colour strength of every mode's base, 0 (white) to 100
    lightswitch-ctl glitch on|off|toggle          key presses flicker neon colours before fading
    lightswitch-ctl probe                         Razer: detected PID and table entry; sends only a brightness command
    lightswitch-ctl run <device> <mode>           internal: the mode loop itself (what `mode` launches)

    lightswitch-ctl lights [--json]               Home Assistant lights and their live state (ha.json)
    lightswitch-ctl mode|off|colour ... --device ha:<entity>   drive one Home Assistant light
    lightswitch-ctl brightness <percent> --device ha:<entity>  its brightness, 1 to 100

Only LightSwitch.app starts modes (it sets LIGHTSWITCH_DIRECT=1): opening the keyboard needs the app's Input
Monitoring grant. From anywhere else, mode/next/prev/off/restore save the state and ask the app to apply it.
Home Assistant lights are changed directly from any caller, and only when named: `off` and `restore` alone
leave them alone.
"""
import argparse
import json
import os
import signal
import subprocess
import sys
import time

from .drivers import DRIVERS

SUPPORT = os.environ.get("LIGHTSWITCH_HOME",
                         os.path.expanduser("~/Library/Application Support/LightSwitch"))
STATE = os.path.join(SUPPORT, "state.json")
RUN = os.path.join(SUPPORT, "run")
LOGS = os.path.join(SUPPORT, "logs")
CHANGED = "lightswitch.state-changed"   # Darwin notification the menu-bar app listens for
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DELAY_MIN, DELAY_MAX, DELAY_DEFAULT = 1.0, 5.0, 1.5
# Devices whose mode LightSwitch runs and remembers; live drivers (Home Assistant) keep their own state.
STATEFUL = {name: d for name, d in DRIVERS.items() if not getattr(d, "LIVE", False)}


def live(name):
    """(driver, device id) for a live device such as `ha:light.desk`, else None."""
    prefix, _, device = (name or "").partition(":")
    driver = DRIVERS.get(prefix)
    return (driver, device) if device and getattr(driver, "LIVE", False) else None


def load_state():
    try:
        with open(STATE) as f:
            state = json.load(f)
    except (OSError, ValueError):
        return {}
    return migrated(state) if isinstance(state, dict) else {}


def migrated(state):
    """Old mode names that also chose a look (razer `touchtype`, now solid on the rainbow base) as the
    mode and colour they mean now."""
    for device, driver in STATEFUL.items():
        colour = getattr(driver, "PRESET_COLOURS", {}).get(state.get(device))
        if colour is not None:
            state[device] = canonical(device, state[device])
            state["colour"] = colour
    return state


def save_state(state):
    os.makedirs(SUPPORT, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, STATE)
    subprocess.run(["notifyutil", "-p", CHANGED], check=False)


def pid_file(device):
    return os.path.join(RUN, device + ".pid")


def running_pid(device):
    """The pid of this device's mode loop, or None (a stale or reused pid counts as None)."""
    try:
        with open(pid_file(device)) as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return None
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
    return pid if f"lightswitch.ctl run {device} " in cmd + " " else None


def stop(device):
    pid = running_pid(device)
    if pid:
        os.kill(pid, signal.SIGTERM)
        deadline = time.monotonic() + 3
        while running_pid(device) and time.monotonic() < deadline:
            time.sleep(0.05)
        if running_pid(device):
            os.kill(pid, signal.SIGKILL)
            time.sleep(0.2)
    try:
        os.remove(pid_file(device))
    except FileNotFoundError:
        pass


def start(device, mode):
    """Launch the mode loop detached; fail with its log if it dies at once (device absent, no permission)."""
    os.makedirs(RUN, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    log_path = os.path.join(LOGS, device + ".log")
    with open(log_path, "w") as log:
        proc = subprocess.Popen([sys.executable, "-B", "-m", "lightswitch.ctl", "run", device, mode],
                                stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                start_new_session=True, cwd=ROOT, env={**os.environ, "PYTHONPATH": ROOT})
    with open(pid_file(device), "w") as f:
        f.write(str(proc.pid))
    time.sleep(0.6)
    if proc.poll() is not None:
        with open(log_path) as f:
            tail = f.read().strip().splitlines()[-3:]
        raise RuntimeError(f"{device} {mode} stopped at once: " + " / ".join(tail))


def canonical(device, mode):
    return getattr(DRIVERS[device], "ALIASES", {}).get(mode, mode)


def device_for(mode, name):
    """(device, canonical mode) for a mode name, on the named device or the first that has it."""
    if name:
        if name not in STATEFUL:
            raise SystemExit(f"Unknown device {name!r}; known: {', '.join(STATEFUL)}, or ha:<light entity>")
        if canonical(name, mode) not in DRIVERS[name].MODES:
            raise SystemExit(f"{name} has no mode {mode!r}; its modes: {', '.join(DRIVERS[name].MODES)}")
        return name, canonical(name, mode)
    for n, d in STATEFUL.items():
        if canonical(n, mode) in d.MODES:
            return n, canonical(n, mode)
    raise SystemExit(f"No device has mode {mode!r}")


def clamp_delay(seconds):
    return min(DELAY_MAX, max(DELAY_MIN, float(seconds)))


def clamp_saturation(percent):
    value = float(percent)
    if value != value:   # NaN
        raise ValueError(percent)
    return min(100.0, max(0.0, value))


def settings():
    """The shared glow settings from state.json, sanitised."""
    state = load_state()
    try:
        delay = clamp_delay(state.get("delay", DELAY_DEFAULT))
    except (TypeError, ValueError):
        delay = DELAY_DEFAULT
    saturation = state.get("saturation", 100)
    try:
        saturation = 100.0 if isinstance(saturation, bool) else clamp_saturation(saturation)
    except (TypeError, ValueError):
        saturation = 100.0
    colour = state.get("colour", 0)
    return {"delay": delay, "colour": colour if isinstance(colour, int) and not isinstance(colour, bool) else 0,
            "swap_command_option": state.get("swap_command_option") is True,
            "glitch": state.get("glitch") is True, "saturation": saturation}


def poke():
    """Tell running mode loops the settings changed (they re-read them, no restart)."""
    for device in STATEFUL:
        pid = running_pid(device)
        if pid:
            os.kill(pid, signal.SIGUSR1)


def cmd_delay(seconds):
    state = load_state()
    state["delay"] = clamp_delay(seconds)
    save_state(state)
    poke()
    print(f"delay: {state['delay']:.1f} s")


def cmd_saturation(percent):
    state = load_state()
    try:
        state["saturation"] = clamp_saturation(percent)
    except ValueError:
        raise SystemExit("saturation takes a percentage, 0 to 100")
    save_state(state)
    poke()
    print(f"saturation: {state['saturation']:.0f}%")


def cmd_glitch(choice):
    state = load_state()
    state["glitch"] = {"on": True, "off": False, "toggle": state.get("glitch") is not True}[choice]
    save_state(state)
    poke()
    print(f"glitch: {'on' if state['glitch'] else 'off'}")


def cmd_colour(choice, device):
    if live(device):
        driver, light = live(device)
        return print(f"{device}: colour {driver.colour(light, choice)}")
    if device not in STATEFUL:
        raise SystemExit(f"Unknown device {device!r}")
    driver = DRIVERS[device]
    count = getattr(driver, "COLOURS", len(getattr(driver, "PALETTE", ())))
    if not count:
        raise SystemExit(f"{device} has no colour palette")
    current = settings()["colour"] % count
    steps = {"next": current + 1, "prev": current - 1}
    try:
        index = steps[choice] if choice in steps else int(choice)
    except ValueError:
        raise SystemExit(f"colour takes next, prev or an index 0..{count - 1}")
    state = load_state()
    state["colour"] = index % count
    save_state(state)
    poke()
    print(f"colour: {state['colour']}")


def direct():
    """True when LightSwitch.app runs us: it holds the Input Monitoring grant that opening the keyboard needs."""
    return os.environ.get("LIGHTSWITCH_DIRECT") == "1"


def app_path():
    bundle = os.path.dirname(os.path.dirname(ROOT))   # ROOT is Contents/Resources inside the app
    if bundle.endswith(".app"):
        return bundle
    return "/Applications/LightSwitch.app" if os.path.isdir("/Applications/LightSwitch.app") else None


def route(message):
    """Ask LightSwitch.app to apply the saved state (launching it if needed). A mode started from here would run
    under this caller's Input Monitoring grant (Karabiner's, a terminal's), which usually it does not have."""
    app = app_path()
    if app and subprocess.run(["open", "-g", "-a", app, "lightswitch://restore"]).returncode == 0:
        print(f"{message} (applied by LightSwitch)")
        return
    print("LightSwitch.app not found; applying directly (needs Input Monitoring for this process)", file=sys.stderr)
    cmd_restore()


def switch(device, mode, previous=None):
    """Stop the running mode and start `mode`. If it dies at once and a mode was running, start that one again,
    so a failed change never leaves the keyboard dead with the menu saying otherwise."""
    was_running = running_pid(device) is not None
    stop(device)
    try:
        start(device, mode)
    except RuntimeError as failure:
        if not (was_running and previous in DRIVERS[device].MODES and previous != mode):
            raise
        start(device, previous)
        state = load_state()
        state[device] = previous
        save_state(state)
        raise RuntimeError(f"{failure} (kept {previous})")


def cmd_mode(mode, name):
    if live(name):
        driver, light = live(name)
        driver.apply(light, mode, settings)
        return print(f"{name}: {mode}")
    named = mode
    device, mode = device_for(mode, name)
    state = load_state()
    previous = canonical(device, state.get(device))
    state[device] = mode
    preset = getattr(DRIVERS[device], "PRESET_COLOURS", {}).get(named)
    if preset is not None:
        state["colour"] = preset
    save_state(state)
    if not direct():
        return route(f"{device}: {mode}")
    switch(device, mode, previous)
    print(f"{device}: {mode}")


def stepped(device, step):
    """The mode `step` places along from the device's last one; from off, next is the first and prev the last."""
    modes = DRIVERS[device].MODES
    current = canonical(device, load_state().get(device))
    if current not in modes:
        return modes[0] if step > 0 else modes[-1]
    return modes[(modes.index(current) + step) % len(modes)]


def cmd_off(name=None):
    """Every remembered device off, or just the named one (the only way to turn a live device off)."""
    if live(name):
        driver, light = live(name)
        driver.off(light)
        return print(f"{name}: off")
    if name and name not in STATEFUL:
        raise SystemExit(f"Unknown device {name!r}")
    state = load_state()
    for device in [name] if name else STATEFUL:
        state[device] = "off"
    save_state(state)
    if not direct():
        return route("off")
    cmd_restore()
    print("off")


def cmd_restore():
    """Apply the saved state: start each device's mode, or turn it off. Run by the app at launch, after wake and
    for every change routed to it."""
    if not direct():
        return route("restore")
    state = load_state()
    failed = []
    for device, driver in STATEFUL.items():
        mode = canonical(device, state.get(device))
        if mode in driver.MODES:
            switch(device, mode)
            print(f"{device}: {mode}")
        elif mode == "off":
            stop(device)
            try:
                driver.off()
            except Exception as e:
                failed.append(f"{device}: {e}")
    if failed:
        raise SystemExit("Off, but could not reach " + "; ".join(failed))


def last_error(device):
    try:
        with open(os.path.join(LOGS, device + ".log")) as f:
            lines = f.read().strip().splitlines()
    except OSError:
        return None
    return lines[-1] if lines else None


def status():
    state, shared = load_state(), settings()
    report = {}
    for device, driver in STATEFUL.items():
        mode = canonical(device, state.get(device, "off"))
        running = running_pid(device) is not None
        report[device] = {"mode": mode, "running": running, "modes": list(driver.MODES), **shared,
                          "palette": ["#%02x%02x%02x" % rgb for rgb in getattr(driver, "PALETTE", ())],
                          "colours": getattr(driver, "COLOURS", len(getattr(driver, "PALETTE", ()))),
                          "error": last_error(device) if mode in driver.MODES and not running else None}
    return report


def cmd_lights(as_json):
    report = DRIVERS["ha"].lights()
    if as_json:
        return print(json.dumps(report))
    if not report["configured"]:
        return print("Home Assistant is not set up (see docs/ha.example.json)")
    if report["error"]:
        print(report["error"])
    for light in report["lights"]:
        print(f"{light['name']} ({light['id']}): {light['mode'] if light['available'] else light['error']}")


def cmd_brightness(percent, name):
    if not live(name):
        raise SystemExit("brightness is for Home Assistant lights: --device ha:<light entity>")
    driver, light = live(name)
    print(f"{name}: {driver.brightness(light, percent)}%")


def cmd_run(device, mode):
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    DRIVERS[device].run(canonical(device, mode), settings)


def cmd_probe():
    DRIVERS["razer"].probe()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="lightswitch-ctl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("mode")
    m.add_argument("mode")
    m.add_argument("--device")
    sub.add_parser("off").add_argument("--device")
    s = sub.add_parser("status")
    s.add_argument("--json", action="store_true")
    sub.add_parser("lights").add_argument("--json", action="store_true")
    sub.add_parser("restore")
    for name in ("next", "prev"):
        sub.add_parser(name).add_argument("--device", default=next(iter(STATEFUL)), choices=list(STATEFUL))
    sub.add_parser("delay").add_argument("seconds", type=float)
    sub.add_parser("glitch").add_argument("choice", choices=["on", "off", "toggle"])
    sub.add_parser("saturation").add_argument("percent")
    c = sub.add_parser("colour")
    c.add_argument("choice")
    c.add_argument("--device", default=next(iter(STATEFUL)))
    b = sub.add_parser("brightness")
    b.add_argument("percent", type=float)
    b.add_argument("--device", required=True)
    sub.add_parser("probe")
    r = sub.add_parser("run")
    r.add_argument("device", choices=list(STATEFUL))
    r.add_argument("mode")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "mode":
            cmd_mode(a.mode, a.device)
        elif a.cmd == "off":
            cmd_off(a.device)
        elif a.cmd == "lights":
            cmd_lights(a.json)
        elif a.cmd == "brightness":
            cmd_brightness(a.percent, a.device)
        elif a.cmd in ("next", "prev"):
            cmd_mode(stepped(a.device, 1 if a.cmd == "next" else -1), a.device)
        elif a.cmd == "delay":
            cmd_delay(a.seconds)
        elif a.cmd == "glitch":
            cmd_glitch(a.choice)
        elif a.cmd == "saturation":
            cmd_saturation(a.percent)
        elif a.cmd == "colour":
            cmd_colour(a.choice, a.device)
        elif a.cmd == "restore":
            cmd_restore()
        elif a.cmd == "probe":
            cmd_probe()
        elif a.cmd == "run":
            cmd_run(a.device, a.mode)
        elif a.json:
            print(json.dumps(status()))
        else:
            for device, s in status().items():
                note = " (running)" if s["running"] else f" (not running: {s['error']})" if s["error"] else ""
                print(f"{device}: {s['mode']}{note}")
    except RuntimeError as e:
        raise SystemExit(str(e))


if __name__ == "__main__":
    main()
