"""LED device drivers. Each driver is a module exposing:

    NAME: str                   short id used in state.json and on the command line
    MODES: tuple[str, ...]      the modes it can run, in menu order
    run(mode, settings) -> None blocks while the mode plays; SIGTERM ends it through SystemExit.
                                `settings()` returns {"delay": seconds, "colour": index};
                                SIGUSR1 means they changed, so call it again
    off() -> None               turns the device's lights off (raise if the device is absent)

Optional: ALIASES (old mode name -> current one), PALETTE (RGB tuples the `colour` setting indexes),
COLOURS (how many `colour` choices there are, when more than PALETTE), PRESET_COLOURS (old mode name ->
the colour index it also picks; state.json is read through it).

A live driver (LIVE = True, such as homeassistant) drives devices that keep their own state, so it has no mode
process and nothing in state.json; restore and a plain `off` leave it alone. Its devices are `<NAME>:<id>`, and it
exposes apply(id, mode, settings), off(id), colour(id, choice), brightness(id, percent) and lights() instead.

Register a new driver by adding its module to DRIVERS below (the first is the command line's default device).
"""
from . import homeassistant, razer

DRIVERS = {d.NAME: d for d in (razer, homeassistant)}
