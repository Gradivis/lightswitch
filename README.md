# LightSwitch

Free and MIT licensed. If it is useful, you can tip for developing it: https://ko-fi.com/dinidh

A small macOS menu-bar app for keyboard lighting. Pick a lighting mode for a **Razer BlackWidow Elite** from an
iPod-style click wheel in the menu bar. Optionally, keys glow when you press them, which is handy for catching typos as
you make them. Lights in **Home Assistant** (colour bulbs, string lights) get a page each, on the same wheel. The
driver layer is pluggable, so other LED devices can be added.

<img src="docs/demo.gif" alt="LightSwitch demo" width="100%">

[Full-quality video](docs/demo.mp4)

<img src="docs/screenshots/control-panel.png" alt="LightSwitch control panel" width="50%">

## Features

- **Four modes** on the Razer BlackWidow Elite:

  | Mode | What it does |
  |---|---|
  | Touch type (`solid`) | A still base you choose, with each key press glowing and fading back: one solid colour (red, orange, yellow, green, cyan, blue, purple, magenta or white), the 45-degree rainbow in 3-key bands, or dark (every key off). The glow is white, or red on the white board |
  | Random (`random`) | Static rainbow; random keys glow, and so does each key pressed |
  | Wave (`wave`) | Moving diagonal rainbow with the key-press glow |
  | Organic (`organic`) | Shifting organic-shape rainbow with the key-press glow |

  Every key with an LED glows on press, including modifiers, the function row (sent as media and
  brightness keys) and Menu. The left Alt key always rests teal in every mode.

  Touch type and Solid colour used to be two modes. The old names still work: `touchtype` (from the command
  line, `lightswitch://mode/touchtype` or an old `state.json`) is Touch type on the rainbow base, and `solid` and
  `cycle` are Touch type keeping the colour you had.

- **Click wheel**: drag round the ring or scroll to move the highlight, click the centre (or a mode's name) to apply.
  The ring glows in the active mode's colours.
- **Colours**: in Touch type the wheel's centre is a lightbulb lit in the current base (white for the rainbow, grey
  for dark); each click steps to the next, through the nine colours, then the rainbow, then dark.
- **Sliders** under the wheel, applied live with no restart or flicker:
  - FADE: how long a pressed key takes to fade back, 1 to 5 seconds (not in Random, whose glow has a fixed fade).
    With Glitch on it also sets how fast the flicker steps: short is rapid, long is slower.
  - COLOUR: saturation of every mode's colours, 0 to 100% (default 100%). 0% turns the colours white;
    the teal Alt key stays teal.
- **Glitch**: an on/off switch (the GLITCH pill on the keyboard page, or `lightswitch-ctl glitch on|off|toggle`)
  that works in every mode. With it on, a pressed key flickers through neon colours (hot magenta, electric cyan,
  acid green, with one quick violet flash), then fades back to its resting colour over the FADE time. Off, the
  normal white (or red) glow is back.
- **One page per device**: the keyboard is page one. With Home Assistant set up (below), each light is a further
  page: arrows either side of the wheel, or the left and right keys, turn the page, and the header names the device.
  A light's page has the same wheel: its modes as the chips, a lightbulb in the centre lit in the light's colour
  (Solid colour steps the colour; another mode turns it off), a brightness slider and Turn off.
- **Command line**: `lightswitch-ctl` does everything the menu does, so you can script it.
- **PgUp and PgDn** can step through the modes, through an optional Karabiner-Elements rule.
- Restores the last mode at launch and after the Mac wakes.

## Screenshots

| Touch type | Solid colour | Solid colour, white |
|---|---|---|
| ![Touch type](docs/screenshots/touchtype.png) | ![Solid colour](docs/screenshots/solid-blue.png) | ![Solid white](docs/screenshots/solid-white.png) |

| Random | Wave | Organic |
|---|---|---|
| ![Random](docs/screenshots/random.png) | ![Wave](docs/screenshots/wave.png) | ![Organic](docs/screenshots/organic.png) |

## Status

Version 1.0.1. Only the **Razer BlackWidow Elite** (USB 1532:0228) is hand-checked. The other models in the
table below are listed as experimental. The key map is for the BlackWidow Elite **ANSI** layout. Apple silicon only for now (the build targets arm64). Home Assistant lights are
driven through Home Assistant's REST API, so any `light.` entity works; written for Govee bulbs and Tapo string lights.

### Supported models

All are 6x22 extended-matrix boards and reuse the Elite key map. Experimental entries print
"experimental, untested on this model" on stderr when selected (and in `lightswitch-ctl probe`); their
transaction id and HID interface are assumed from the Elite.

| Model | USB id | Status |
|---|---|---|
| BlackWidow Elite | 1532:0228 | tested |
| BlackWidow V3 | 1532:024E | experimental |
| BlackWidow V3 Pro (wired) | 1532:025A | experimental |
| BlackWidow V3 Pro (wireless) | 1532:025C | experimental |
| BlackWidow V4X | 1532:0293 | experimental |
| BlackWidow Chroma V2 | 1532:0221 | experimental |
| BlackWidow 2019 | 1532:0241 | experimental |
| BlackWidow Essential | 1532:0237 | experimental |
| Huntsman | 1532:0227 | experimental |
| Huntsman V2 | 1532:026C | experimental |
| Huntsman V3 Pro | 1532:02A6 | experimental |
| Ornata Chroma | 1532:021F | experimental |
| Ornata Chroma (alt) | 1532:021E | experimental |
| Ornata V2 | 1532:025D | experimental |
| Cynosa Chroma | 1532:022A | experimental |
| Cynosa Chroma Pro | 1532:022C | experimental |
| Cynosa V2 | 1532:025E | experimental |

Verified support for more models unlocks as people lend hardware; see the project's support board.

## Requirements

- macOS 14 or later, on Apple silicon
- A Razer BlackWidow Elite (or an experimental model above), connected by USB
- Xcode command-line tools (`xcode-select --install`), for `swiftc` and `codesign`
- Python 3 from Homebrew (`brew install python`), plus `hidapi`, which `scripts/setup-venv.sh` installs into its own venv
- Razer Synapse is not needed. Quit any other app that drives the keyboard's lighting.

## Install

```
git clone https://github.com/<owner>/lightswitch.git
cd lightswitch
scripts/setup-venv.sh                 # Python venv in ~/Library/Application Support/LightSwitch/venv
scripts/test.sh                       # unit tests, no hardware needed
SIGN_IDENTITY="<your identity>" scripts/build-app.sh   # see "Signing" below; omit for an ad-hoc build
scripts/install-app.sh                # copies to /Applications/LightSwitch.app and opens it
```

Then grant **Input Monitoring** (next section). The bulb icon appears in the menu bar; LightSwitch has no Dock icon.

### Input Monitoring

LightSwitch needs Input Monitoring (System Settings, Privacy & Security, Input Monitoring) for every mode, not
just the key glow. macOS won't let an app open the keyboard's lighting interface without it, and the key-press
glow reads keystrokes. Keystrokes only ever become a key position for the glow: nothing is stored or sent anywhere.

1. Open LightSwitch's menu and click **Allow Input Monitoring**, or click "+" in the Input Monitoring list and
   add `/Applications/LightSwitch.app`.
2. Make sure its switch is on, then quit LightSwitch from its menu and open it again.

If the grant doesn't take:
- **Quit System Settings completely (Cmd-Q) and reopen it before adding the app.** A System Settings window
  left open across a reinstall can remember the earlier build and file the grant under its old bundle id.
- Remove any LightSwitch entry with "−" and add the app again.
- Run `codesign --verify --deep --strict /Applications/LightSwitch.app`. A grant only matches an intact signature.
- An **ad-hoc build** (no `SIGN_IDENTITY`) gets a new identity on every rebuild, so macOS forgets the grant each
  time: remove and re-add it after each rebuild, or sign with a certificate.

### Signing

`scripts/build-app.sh` reads two settings from the environment, or from `~/.config/lightswitch/build.env`
(for example `SIGN_IDENTITY="My Code Signing Cert"`), which stays on your machine and out of the repo:

- `SIGN_IDENTITY`: the codesign identity. Default `-` (ad hoc). With a real certificate the Input Monitoring grant
  survives rebuilds. `security find-identity -v -p codesigning` lists the ones you have. An "Apple Development"
  certificate from a free Apple developer account works. So does a self-signed one: in Keychain Access, choose
  Certificate Assistant, Create a Certificate, with Certificate Type "Code Signing", then pass its name.
- `BUNDLE_ID`: the bundle identifier, default `com.hyperhumans.lightswitch`. macOS files the grant under it, so
  keep it the same from one build to the next.

### Start at login

`launchd/lightswitch.plist` is a LaunchAgent template that starts the app at login:

```
sed 's|APP_PATH|/Applications|' launchd/lightswitch.plist > ~/Library/LaunchAgents/lightswitch.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/lightswitch.plist
```

## Home Assistant lights (optional)

1. In Home Assistant, make a long-lived access token (your profile, Security).
2. Put it in the Keychain, never in a file: `security add-generic-password -a "$USER" -s lightswitch-homeassistant -w`
   (it asks for the token).
3. Copy `docs/ha.example.json` to `~/Library/Application Support/LightSwitch/ha.json` and set:
   - `url`: Home Assistant's address, for example `http://homeassistant.local:8123`
   - `keychain`: the `service` and `account` from step 2 (`account` may be left out)
   - `lights`: entity ids and the names to show, in page order (may be empty)
   - `discover`: `true` (the default) also lists every other `light.` entity, by its Home Assistant name;
     `false` shows only `lights`

Each light offers the modes it supports: Solid colour (the same nine colours as the keyboard), Warm white (2700 K),
Daylight (6000 K) and Night (dim red), or just On for a light with neither colour nor white temperature. The page
shows the light's live state from Home Assistant, so changes made elsewhere show up when you turn to it.

If Home Assistant can't be reached, its page says so ("Home Assistant not reachable") after at most 2 seconds and the
keyboard page carries on as normal; Home Assistant calls run on their own queue, so they never hold the keyboard up.
Without `ha.json` there are no extra pages and nothing is sent anywhere. LightSwitch never restores Home Assistant
lights at launch or wake, and `lightswitch-ctl off` alone leaves them alone: they are shared lights, changed only
when you name one.

## Command line

The app ships `lightswitch-ctl` at `/Applications/LightSwitch.app/Contents/Resources/bin/lightswitch-ctl`
(symlink it onto your PATH if you like); `bin/lightswitch-ctl` in the repo works too.

```
lightswitch-ctl mode solid|random|wave|organic             stop the running mode, start this one
                                                           (touchtype: solid on the rainbow base; cycle = solid)
lightswitch-ctl off                                        stop every mode, turn the lights off
lightswitch-ctl status [--json]                            last mode, delay, colour, and whether it is running
lightswitch-ctl restore                                    start the last mode again (the app does this at launch and wake)
lightswitch-ctl next | prev                                step through the modes in wheel order (wraps round)
lightswitch-ctl delay <seconds>                            glow fade time, clamped to 1..5
lightswitch-ctl colour next | prev | <index>               Touch type base 0..10 in the order above (wraps round; 8 white, 9 rainbow, 10 dark)
lightswitch-ctl saturation <0..100>                        colour strength of every mode, in percent
lightswitch-ctl glitch on | off | toggle                   neon flicker on key press, in every mode

lightswitch-ctl lights [--json]                            Home Assistant lights, their ids and live modes
lightswitch-ctl mode solid|warm|daylight|night|on --device ha:<entity>   set one light
lightswitch-ctl off --device ha:<entity>                   turn one light off
lightswitch-ctl colour next|prev|<index> --device ha:<entity>            step its colour from the one it shows now
lightswitch-ctl brightness <1..100> --device ha:<entity>   its brightness in percent
```

Only LightSwitch.app ever starts a mode, because opening the keyboard needs the app's Input Monitoring grant. Run from
anywhere else (a terminal, Karabiner, a script), `mode`, `next`, `prev`, `off` and `restore` save the new state and
ask the app to apply it (`open -g -a LightSwitch.app lightswitch://restore`), launching the app if it is not
running. `delay`, `colour`, `saturation` and `glitch` reach the running mode directly. If a new mode fails to start, the previous one is
started again, and `status` and the menu say what failed instead of showing a mode that isn't running.

The app also answers `lightswitch://next`, `prev`, `restore`, `off` and `mode/<name>` (for example
`open -g -a /Applications/LightSwitch.app lightswitch://mode/wave`).

State lives in `~/Library/Application Support/LightSwitch/`: `state.json` (last mode per device, `delay`, `colour`, `saturation`, `glitch`),
`run/`, `logs/`, the `venv/` and the optional `ha.json` (Home Assistant lights keep their own state, so they are
never in `state.json`). Every change posts the Darwin notification `lightswitch.state-changed`, so the
menu follows changes made from a terminal.

If a remapper (such as Karabiner-Elements) swaps Command and Option on the board, add
`"swap_command_option": true` to `state.json` so the glow lands on the key you pressed.

## PgUp and PgDn change mode (optional, Karabiner-Elements)

`docs/karabiner-pgup-pgdn.json` is a Karabiner-Elements complex-modification rule. On the BlackWidow Elite only
(vendor 5426, product 552), PgUp runs `open -g -a /Applications/LightSwitch.app lightswitch://prev` and PgDn runs
`... lightswitch://next`, and the keys' normal action is swallowed. To use it, copy the file to
`~/.config/karabiner/assets/complex_modifications/`, then in Karabiner-Elements choose Complex Modifications,
Add predefined rule, and enable it. The app makes the change, so Karabiner needs no Input Monitoring grant of its own.
(Rules from 1.0.0 that call `lightswitch-ctl next|prev` also work from 1.0.1 on, just a little slower.)

Karabiner doesn't get in LightSwitch's way. It takes over the keyboard's typing interfaces, while LightSwitch
uses the lighting interface (USB interface 2), which Karabiner leaves alone.

## How it works

```
App/                    the menu-bar app (SwiftUI, LSUIElement)
  LightSwitchApp.swift  MenuBarExtra; restores the last mode at launch and after wake; --snapshot for screenshots
  MenuContent.swift     the popover: a page per device with arrows, click wheel, slider, Off, Quit
  Pager.swift           which device page is showing (wraps, follows the device list)
  ClickWheel.swift      the mode wheel
  DelayTrack.swift      the glow-delay (and brightness) slider
  Mode.swift            the wheel's modes and ring colours, keyboard and lights
  BulbIcon.swift        the menu-bar glyph and app icon (drawn in code)
  Ctl.swift             runs the bundled lightswitch-ctl
bin/lightswitch-ctl     command-line entry point (bash wrapper around lightswitch/ctl.py)
lightswitch/ctl.py      starts, stops and remembers modes; one detached process per device runs the mode
lightswitch/drivers/    one module per device kind (razer.py, homeassistant.py); DRIVERS in __init__.py registers them
helpers/keytap.swift    prints key-down keycodes (a listen-only event tap) for the key-press glow
docs/                   Karabiner rule, ha.example.json, screenshots
launchd/                LaunchAgent template
scripts/                setup-venv.sh, build-app.sh, install-app.sh, test.sh
tests/                  unit tests (no hardware or network needed; pager/ tests the page navigation)
```

`lightswitch-ctl` runs Python with `-B` so it never writes `.pyc` files into the signed app bundle. Files written
there would break the code seal, and with it the Input Monitoring grant. `install-app.sh` checks the seal after
the first launch.

## Adding a device

1. Add `lightswitch/drivers/<name>.py` exposing `NAME`, `MODES`, `run(mode, settings)` and `off()`:
   - `run` blocks while the mode plays. SIGTERM ends it through `SystemExit`, so clean up in `finally`.
   - `settings()` returns the shared settings. SIGUSR1 means they changed, so call it again.
   - `off()` turns the lights off and raises if the device is absent.
   - Optional: `ALIASES` (renamed modes), `PALETTE` (RGB tuples for `colour`).
2. Register it in `DRIVERS` in `lightswitch/drivers/__init__.py`.
3. `lightswitch-ctl mode <mode> --device <name>` drives it, and `off`, `status` and `restore` cover it
   automatically.
4. A device that keeps its own state (a networked light) is a **live** driver instead: `LIVE = True`, devices named
   `<NAME>:<id>`, and `apply`, `off`, `colour`, `brightness` and `lights()` in place of `run` (see
   `lightswitch/drivers/__init__.py` and `homeassistant.py`). The menu gives each light from `lights()` a page.
   A new stateful device needs its own page in `MenuContent.swift`, as the keyboard has.

### Adding a Razer model

Razer keyboards are table-driven: add a `Device(...)` entry to `DEVICES` in `lightswitch/drivers/razer.py` (name,
PID, rows, columns, transaction id, key layout, HID interface, `proto="ext"`) with `status="experimental"` and a
`verified` note saying what is assumed.
Take the protocol facts from OpenRazer's documentation, never its code. Run `lightswitch-ctl probe` with the
keyboard attached: it prints the detected PIDs and the matching entry, and sends only a brightness command. Set
`LIGHTSWITCH_RAZER_PID` to force one model when several are plugged in. Move the entry to `"tested"` only after
the colours and key positions have been checked by hand on the real keyboard.

## Credits

The Razer protocol details come from the [OpenRazer](https://github.com/openrazer/openrazer) project's documentation
of the device protocol (GPL-2.0): the 90-byte report layout, transaction id, the XOR checksum over bytes 2 to 87,
and the extended-matrix commands for brightness, custom frame and custom effect. LightSwitch's driver is written
from that documented packet layout in Python. No OpenRazer source code is copied; OpenRazer is a C Linux kernel
driver, and what the two share are protocol facts (byte offsets, command numbers, argument order).

## Licence

MIT, see [LICENSE](LICENSE). Contributions: see [CONTRIBUTING.md](CONTRIBUTING.md).
