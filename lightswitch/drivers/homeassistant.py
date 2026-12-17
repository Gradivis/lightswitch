"""Home Assistant lights (Govee bulbs, Tapo string lights, anything Home Assistant has as a `light.` entity), over
its REST API. A live driver: the light keeps its own state, so there is no mode process and nothing in state.json.

Config, `ha.json` in the LightSwitch support folder (example: docs/ha.example.json):
    url        Home Assistant's base URL
    keychain   {"service": ..., "account": ...}: where the long-lived access token is kept in the macOS Keychain
    lights     {"light.<entity>": "Display name", ...}: shown first, in this order
    discover   true (default) also lists every other `light.` entity Home Assistant has, by its friendly name
The token is read from the Keychain on each call and never written, logged or printed. Without ha.json there are no
Home Assistant devices and nothing is sent anywhere.

Device ids are `ha:<entity id>`. Modes, offered by what the light supports:
    solid     one colour from PALETTE (the shared `colour` setting; `colour next|prev` steps it)
    warm      warm white, 2700 K
    daylight  cool white, 6000 K
    night     dim red, 1 percent
    on        plain on, for lights with neither colour nor white temperature
"""
import http.client
import json
import os
import subprocess
import urllib.parse

from .razer import PALETTE

NAME = "ha"
LIVE = True
MODES = ("solid", "warm", "daylight", "night", "on")
CONFIG = os.path.join(os.environ.get("LIGHTSWITCH_HOME",
                                     os.path.expanduser("~/Library/Application Support/LightSwitch")), "ha.json")
KEYCHAIN_SERVICE = "lightswitch-homeassistant"
CONNECT_TIMEOUT = 2.0   # an unplugged Home Assistant fails this fast, so the panel never waits long
READ_TIMEOUT = 2.0
SERVICE_TIMEOUT = 8.0   # a service call can wait on a cloud round trip (Govee)
NOT_REACHABLE = "Home Assistant not reachable"

COLOUR_MODES = {"hs", "rgb", "rgbw", "rgbww", "xy"}
KELVIN = {"warm": 2700, "daylight": 6000}
NIGHT_RGB, NIGHT_PCT = (255, 0, 0), 1
NIGHT_MAX_BRIGHTNESS = 6   # of 255: the 1 percent night level, with room for rounding


class HAError(RuntimeError):
    pass


def config():
    try:
        with open(CONFIG) as f:
            cfg = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise HAError(f"ha.json could not be read: {e.__class__.__name__}")
    if not isinstance(cfg, dict) or not cfg.get("url"):
        raise HAError("ha.json needs a \"url\"")
    return cfg


def token(cfg):
    keychain = cfg.get("keychain") or {}
    command = ["/usr/bin/security", "find-generic-password", "-s", keychain.get("service", KEYCHAIN_SERVICE), "-w"]
    if keychain.get("account"):
        command[2:2] = ["-a", keychain["account"]]
    found = subprocess.run(command, capture_output=True, text=True)
    if found.returncode != 0 or not found.stdout.strip():
        raise HAError("No Home Assistant token in the Keychain")
    return found.stdout.strip()


def transport(method, url, headers, body, read_timeout):
    """One HTTP request: (status, body bytes). Connecting gives up after CONNECT_TIMEOUT."""
    parts = urllib.parse.urlsplit(url)
    kind = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    conn = kind(parts.hostname, parts.port, timeout=CONNECT_TIMEOUT)
    try:
        try:
            conn.connect()
        except OSError:
            raise HAError(NOT_REACHABLE)
        conn.sock.settimeout(read_timeout)
        conn.request(method, parts.path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read()
    finally:
        conn.close()


def call(cfg, method, path, body=None):
    headers = {"Authorization": "Bearer " + token(cfg), "Content-Type": "application/json"}
    timeout = SERVICE_TIMEOUT if method == "POST" else READ_TIMEOUT
    try:
        status, data = transport(method, cfg["url"].rstrip("/") + path, headers,
                                 None if body is None else json.dumps(body).encode(), timeout)
    except TimeoutError:
        raise HAError("Home Assistant did not answer in time")
    except OSError:
        raise HAError(NOT_REACHABLE)
    if status == 401:
        raise HAError("Home Assistant refused the token")
    if status == 404:
        raise HAError("Home Assistant does not know this light")
    if status >= 400:
        raise HAError(f"Home Assistant answered {status}")
    try:
        return json.loads(data or b"null")
    except ValueError:
        raise HAError("Home Assistant sent something that is not JSON")


def modes_for(attributes):
    supported = set(attributes.get("supported_color_modes") or ())
    colour = bool(supported & COLOUR_MODES)
    white = "color_temp" in supported
    modes = (("solid",) if colour else ()) + (("warm", "daylight") if white else ()) + (("night",) if colour else ())
    return modes or ("on",)


def mode_of(state):
    if not state or state.get("state") != "on":
        return "off"
    a = state.get("attributes") or {}
    if a.get("color_mode") == "color_temp":
        return "warm" if (a.get("color_temp_kelvin") or KELVIN["warm"]) < 4000 else "daylight"
    if a.get("color_mode") in COLOUR_MODES:
        r, g, b = a.get("rgb_color") or (0, 0, 0)
        dim = (a.get("brightness") or 0) <= NIGHT_MAX_BRIGHTNESS
        return "night" if dim and r > 200 and g < 40 and b < 40 else "solid"
    return "on"


def nearest(rgb):
    """The palette index closest to an RGB colour."""
    return min(range(len(PALETTE)), key=lambda i: sum((x - y) ** 2 for x, y in zip(PALETTE[i], rgb)))


def describe(entity, name, state):
    a = (state or {}).get("attributes") or {}
    rgb = a.get("rgb_color")
    available = bool(state) and state.get("state") not in ("unavailable", "unknown")
    return {"id": f"{NAME}:{entity}", "name": name or a.get("friendly_name") or entity,
            "modes": list(modes_for(a) if a.get("supported_color_modes") else MODES[:4]),
            "mode": mode_of(state), "colour": nearest(rgb) if rgb else 0,
            "palette": ["#%02x%02x%02x" % c for c in PALETTE],
            "hex": "#%02x%02x%02x" % tuple(rgb) if rgb else None,
            "brightness": round(a["brightness"] / 2.55) if a.get("brightness") else None,
            "available": available,
            "error": None if available else "not found in Home Assistant" if not state else "unavailable"}


def lights():
    """Every light to show, with its live state; the one HTTP request is GET /api/states."""
    report = {"configured": False, "reachable": False, "error": None, "lights": []}
    try:
        cfg = config()
    except HAError as e:
        return {**report, "configured": True, "error": str(e)}
    if cfg is None:
        return report
    named = {k: v for k, v in (cfg.get("lights") or {}).items() if k.startswith("light.")}
    report["configured"] = True
    try:
        states = call(cfg, "GET", "/api/states")
    except HAError as e:
        return {**report, "error": str(e), "lights": [describe(e_id, name, None) for e_id, name in named.items()]}
    by_id = {s["entity_id"]: s for s in states or () if str(s.get("entity_id", "")).startswith("light.")}
    found = sorted(e for e in by_id if e not in named) if cfg.get("discover", True) else []
    return {**report, "reachable": True, "lights": [describe(e, named.get(e), by_id.get(e)) for e in [*named, *found]]}


def entity(device):
    if not device.startswith("light.") or "/" in device:
        raise HAError(f"{device!r} is not a Home Assistant light")
    return device


def turn_on(cfg, device, **fields):
    call(cfg, "POST", "/api/services/light/turn_on", {"entity_id": entity(device), **fields})


def apply(device, mode, settings):
    """Set the light to `mode`. Leaving night mode brings the brightness back up."""
    if mode not in MODES:
        raise HAError(f"Home Assistant lights have no mode {mode!r}; modes: {', '.join(MODES)}")
    cfg = need_config()
    fields = {}
    if mode == "night":
        fields = {"rgb_color": list(NIGHT_RGB), "brightness_pct": NIGHT_PCT}
    elif mode != "on" and mode_of(call(cfg, "GET", f"/api/states/{entity(device)}")) == "night":
        fields["brightness_pct"] = 100
    if mode == "solid":
        fields["rgb_color"] = list(PALETTE[settings()["colour"] % len(PALETTE)])
    elif mode in KELVIN:
        fields["color_temp_kelvin"] = KELVIN[mode]
    turn_on(cfg, device, **fields)


def colour(device, choice):
    """Step the light's colour (next/prev from the palette colour nearest to it now) or set an index. Returns it."""
    cfg = need_config()
    if choice in ("next", "prev"):
        state = call(cfg, "GET", f"/api/states/{entity(device)}")
        rgb = ((state or {}).get("attributes") or {}).get("rgb_color")
        current = nearest(rgb) if rgb and mode_of(state) == "solid" else -1 if choice == "next" else 0
        index = current + (1 if choice == "next" else -1)
    else:
        try:
            index = int(choice)
        except ValueError:
            raise HAError(f"colour takes next, prev or an index 0..{len(PALETTE) - 1}")
    index %= len(PALETTE)
    turn_on(cfg, device, rgb_color=list(PALETTE[index]))
    return index


def brightness(device, percent):
    level = min(100, max(1, int(round(percent))))
    turn_on(need_config(), device, brightness_pct=level)
    return level


def off(device):
    call(need_config(), "POST", "/api/services/light/turn_off", {"entity_id": entity(device)})


def need_config():
    cfg = config()
    if cfg is None:
        raise HAError(f"Home Assistant is not set up: no {CONFIG}")
    return cfg
