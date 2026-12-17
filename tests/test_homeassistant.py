import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

os.environ.setdefault("LIGHTSWITCH_HOME", tempfile.mkdtemp())

from lightswitch import ctl  # noqa: E402
from lightswitch.drivers import homeassistant as ha  # noqa: E402
from lightswitch.drivers import razer  # noqa: E402

TOKEN = "secret-token-never-shown"
RGB_CT = {"supported_color_modes": ["color_temp", "hs"]}


def light(entity, state="on", **attributes):
    return {"entity_id": entity, "state": state, "attributes": {**RGB_CT, **attributes}}


class FakeHA:
    """Stands in for the HTTP layer: answers from `states`, records service calls, never touches the network."""

    def __init__(self, states=(), fail=None, status=200):
        self.states, self.fail, self.status, self.calls = list(states), fail, status, []

    def __call__(self, method, url, headers, body, read_timeout):
        self.calls.append((method, url, headers, json.loads(body) if body else None, read_timeout))
        if self.fail:
            raise self.fail
        path = url.split(":8123", 1)[1]
        if method == "GET" and path == "/api/states":
            return self.status, json.dumps(self.states).encode()
        if method == "GET":
            match = [s for s in self.states if path == "/api/states/" + s["entity_id"]]
            return (200, json.dumps(match[0]).encode()) if match else (404, b"{}")
        return self.status, b"[]"

    def services(self):
        return [(c[1].rsplit("/", 1)[1], c[3]) for c in self.calls if c[0] == "POST"]


class HomeAssistantTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.config_path = os.path.join(folder, "ha.json")
        patches = [mock.patch.object(ha, "CONFIG", self.config_path),
                   mock.patch.object(ha, "token", return_value=TOKEN)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def configure(self, **cfg):
        with open(self.config_path, "w") as f:
            json.dump({"url": "http://example.invalid:8123/", **cfg}, f)

    def fake(self, *args, **kwargs):
        fake = FakeHA(*args, **kwargs)
        p = mock.patch.object(ha, "transport", fake)
        p.start()
        self.addCleanup(p.stop)
        return fake

    def test_without_config_there_are_no_lights_and_no_network(self):
        fake = self.fake()
        self.assertEqual(ha.lights(), {"configured": False, "reachable": False, "error": None, "lights": []})
        self.assertEqual(fake.calls, [])

    def test_unreachable_lists_configured_lights_with_the_notice(self):
        self.configure(lights={"light.desk": "Desk bulb"})
        self.fake(fail=OSError(64, "Host is down"))
        report = ha.lights()
        self.assertEqual((report["configured"], report["reachable"]), (True, False))
        self.assertEqual(report["error"], "Home Assistant not reachable")
        self.assertEqual([(x["id"], x["name"], x["available"]) for x in report["lights"]],
                         [("ha:light.desk", "Desk bulb", False)])

    def test_slow_answer_and_refused_token_are_said_plainly_without_the_token(self):
        self.configure()
        self.fake(fail=TimeoutError())
        self.assertEqual(ha.lights()["error"], "Home Assistant did not answer in time")
        self.fake(status=401)
        error = ha.lights()["error"]
        self.assertEqual(error, "Home Assistant refused the token")
        self.assertNotIn(TOKEN, error)

    def test_real_transport_turns_a_failed_connect_into_not_reachable(self):
        for failure in (OSError(64, "Host is down"), TimeoutError()):
            with mock.patch("http.client.HTTPConnection.connect", side_effect=failure), \
                    self.assertRaises(ha.HAError) as caught:
                ha.transport("GET", "http://example.invalid:8123/api/states", {}, None, 2.0)
            self.assertEqual(str(caught.exception), "Home Assistant not reachable")

    def test_requests_carry_the_token_and_short_timeouts(self):
        self.configure()
        fake = self.fake([light("light.a")])
        ha.lights()
        method, url, headers, _, timeout = fake.calls[0]
        self.assertEqual((method, url, timeout), ("GET", "http://example.invalid:8123/api/states", 2.0))
        self.assertEqual(headers["Authorization"], "Bearer " + TOKEN)
        self.assertEqual(ha.CONNECT_TIMEOUT, 2.0)

    def test_configured_lights_come_first_then_discovered_ones(self):
        self.configure(lights={"light.string": "String lights"})
        self.fake([light("light.zeta", friendly_name="Zeta"), light("light.string"),
                   light("light.alpha", friendly_name="Alpha"), {"entity_id": "switch.fan", "state": "on"}])
        names = [x["name"] for x in ha.lights()["lights"]]
        self.assertEqual(names, ["String lights", "Alpha", "Zeta"])
        self.configure(lights={"light.string": "String lights"}, discover=False)
        self.assertEqual([x["name"] for x in ha.lights()["lights"]], ["String lights"])

    def test_a_configured_light_home_assistant_lacks_shows_as_unavailable(self):
        self.configure(lights={"light.gone": "Gone"})
        self.fake([light("light.lamp", state="unavailable")])
        gone, lamp = ha.lights()["lights"]
        self.assertEqual((gone["available"], gone["error"]), (False, "not found in Home Assistant"))
        self.assertEqual((lamp["available"], lamp["error"]), (False, "unavailable"))

    def test_modes_follow_what_the_light_supports(self):
        self.assertEqual(ha.modes_for(RGB_CT), ("solid", "warm", "daylight", "night"))
        self.assertEqual(ha.modes_for({"supported_color_modes": ["color_temp"]}), ("warm", "daylight"))
        self.assertEqual(ha.modes_for({"supported_color_modes": ["rgb"]}), ("solid", "night"))
        self.assertEqual(ha.modes_for({"supported_color_modes": ["brightness"]}), ("on",))

    def test_live_mode_is_read_back_from_the_state(self):
        self.assertEqual(ha.mode_of(light("light.a", state="off")), "off")
        self.assertEqual(ha.mode_of(light("light.a", color_mode="color_temp", color_temp_kelvin=2700)), "warm")
        self.assertEqual(ha.mode_of(light("light.a", color_mode="color_temp", color_temp_kelvin=6000)), "daylight")
        self.assertEqual(ha.mode_of(light("light.a", color_mode="hs", rgb_color=[255, 0, 0], brightness=3)), "night")
        self.assertEqual(ha.mode_of(light("light.a", color_mode="hs", rgb_color=[255, 0, 0], brightness=200)), "solid")
        self.assertEqual(ha.mode_of(light("light.a", color_mode="brightness")), "on")

    def test_described_light_has_colour_hex_and_brightness(self):
        x = ha.describe("light.a", None, light("light.a", friendly_name="A", color_mode="hs",
                                                rgb_color=[0, 0, 255], brightness=128))
        self.assertEqual((x["name"], x["mode"], x["colour"], x["hex"], x["brightness"]), ("A", "solid", 5, "#0000ff", 50))
        self.assertEqual(x["palette"][0], "#ff0000")

    def test_modes_send_the_right_service_calls(self):
        self.configure()
        fake = self.fake([light("light.a", color_mode="hs", rgb_color=[255, 0, 0], brightness=3)])
        shared = lambda: {"colour": 4}  # noqa: E731
        ha.apply("light.a", "warm", shared)
        ha.apply("light.a", "night", shared)
        ha.off("light.a")
        self.assertEqual(fake.services(), [
            ("turn_on", {"entity_id": "light.a", "brightness_pct": 100, "color_temp_kelvin": 2700}),
            ("turn_on", {"entity_id": "light.a", "rgb_color": [255, 0, 0], "brightness_pct": 1}),
            ("turn_off", {"entity_id": "light.a"})])
        fake.states = [light("light.a", color_mode="color_temp", color_temp_kelvin=2700, brightness=200)]
        fake.calls.clear()
        ha.apply("light.a", "solid", shared)
        self.assertEqual(fake.services(), [("turn_on", {"entity_id": "light.a", "rgb_color": list(razer.PALETTE[4])})])
        self.assertEqual(fake.calls[-1][4], ha.SERVICE_TIMEOUT)

    def test_colour_steps_from_the_live_colour_and_wraps(self):
        self.configure()
        fake = self.fake([light("light.a", color_mode="hs", rgb_color=list(razer.PALETTE[8]), brightness=200)])
        self.assertEqual(ha.colour("light.a", "next"), 0)
        fake.states = [light("light.a", color_mode="hs", rgb_color=[0, 0, 250], brightness=200)]
        self.assertEqual(ha.colour("light.a", "prev"), 4)
        fake.states = [light("light.a", color_mode="color_temp", color_temp_kelvin=2700, brightness=200)]
        self.assertEqual(ha.colour("light.a", "next"), 0)
        self.assertEqual(ha.colour("light.a", "11"), 2)
        with self.assertRaises(ha.HAError):
            ha.colour("light.a", "teal")

    def test_brightness_is_clamped(self):
        self.configure()
        fake = self.fake([light("light.a")])
        self.assertEqual((ha.brightness("light.a", 0), ha.brightness("light.a", 140)), (1, 100))
        self.assertEqual([c[1]["brightness_pct"] for c in fake.services()], [1, 100])

    def test_only_light_entities_can_be_driven(self):
        self.configure()
        fake = self.fake()
        for bad in ("switch.heater", "light.a/../../x"):
            with self.assertRaises(ha.HAError):
                ha.off(bad)
        with self.assertRaises(ha.HAError):
            ha.apply("light.a", "disco", lambda: {"colour": 0})
        self.assertEqual(fake.services(), [])

    def test_without_config_actions_fail_plainly(self):
        with self.assertRaises(ha.HAError):
            ha.off("light.a")


class KeychainTests(unittest.TestCase):
    def test_token_comes_from_the_keychain_item_named_in_the_config(self):
        found = mock.Mock(returncode=0, stdout=TOKEN + "\n")
        with mock.patch("subprocess.run", return_value=found) as run:
            self.assertEqual(ha.token({"keychain": {"service": "svc", "account": "acct"}}), TOKEN)
            self.assertEqual(run.call_args.args[0],
                             ["/usr/bin/security", "find-generic-password", "-a", "acct", "-s", "svc", "-w"])
            ha.token({})
            self.assertEqual(run.call_args.args[0][2:], ["-s", ha.KEYCHAIN_SERVICE, "-w"])
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=44, stdout="")), \
                self.assertRaises(ha.HAError):
            ha.token({})


class CtlLiveDeviceTests(unittest.TestCase):
    def test_status_and_restore_leave_home_assistant_alone(self):
        self.assertEqual(list(ctl.STATEFUL), ["razer"])
        ctl.save_state({"razer": "off"})
        self.assertEqual(list(ctl.status()), ["razer"])
        with mock.patch.object(ha, "lights") as lights, mock.patch.object(ha, "off") as off, \
                mock.patch.object(razer, "off"), mock.patch.object(ctl, "stop"), \
                mock.patch.dict(os.environ, {"LIGHTSWITCH_DIRECT": "1"}), redirect_stdout(io.StringIO()):
            ctl.cmd_restore()
            ctl.cmd_off()
        lights.assert_not_called()
        off.assert_not_called()

    def test_named_light_is_driven_directly_and_never_saved(self):
        ctl.save_state({"razer": "wave"})
        with mock.patch.object(ha, "apply") as apply, mock.patch.object(ha, "off") as off, \
                mock.patch.object(ha, "colour", return_value=3), mock.patch.object(ha, "brightness", return_value=40), \
                mock.patch.object(ctl, "route") as route, redirect_stdout(io.StringIO()):
            ctl.main(["mode", "warm", "--device", "ha:light.desk"])
            ctl.main(["off", "--device", "ha:light.desk"])
            ctl.main(["colour", "next", "--device", "ha:light.desk"])
            ctl.main(["brightness", "40", "--device", "ha:light.desk"])
        self.assertEqual(apply.call_args.args[:2], ("light.desk", "warm"))
        off.assert_called_once_with("light.desk")
        route.assert_not_called()
        self.assertEqual(ctl.load_state(), {"razer": "wave"})

    def test_home_assistant_errors_become_a_clean_exit(self):
        with mock.patch.object(ha, "off", side_effect=ha.HAError("Home Assistant not reachable")):
            with self.assertRaises(SystemExit) as failure:
                ctl.main(["off", "--device", "ha:light.desk"])
        self.assertEqual(str(failure.exception), "Home Assistant not reachable")

    def test_unknown_devices_are_refused(self):
        for argv in (["mode", "warm", "--device", "ha"], ["off", "--device", "nope"],
                     ["brightness", "50", "--device", "razer"], ["colour", "next", "--device", "nope"]):
            with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
                ctl.main(argv)


if __name__ == "__main__":
    unittest.main()
