import os
import tempfile
import unittest
from unittest import mock

os.environ["LIGHTSWITCH_HOME"] = tempfile.mkdtemp()

from lightswitch import ctl  # noqa: E402
from lightswitch.drivers import DRIVERS, razer  # noqa: E402


class RazerTests(unittest.TestCase):
    def test_packet_layout_and_crc(self):
        p = razer.packet(0x0F, 0x04, [1, 5, 255])
        self.assertEqual(len(p), 90)
        self.assertEqual((p[1], p[5], p[6], p[7]), (0x3F, 3, 0x0F, 0x04))
        crc = 0
        for x in p[2:88]:
            crc ^= x
        self.assertEqual(p[88], crc)

    def test_every_mode_has_a_preset(self):
        self.assertEqual(set(razer.MODES), set(razer.PRESETS))

    def test_solid_is_one_palette_colour_eight_hues_then_white(self):
        frame = razer.base_solid(3)
        self.assertEqual({px for row in frame for px in row}, {razer.PALETTE[3]})
        self.assertEqual(len(razer.PALETTE), 9)
        for rgb in razer.PALETTE[:8]:
            self.assertIn(255, rgb)
            self.assertIn(0, rgb)
        self.assertEqual(razer.PALETTE[8], (255, 255, 255))
        self.assertEqual(razer.base_solid(len(razer.PALETTE)), razer.base_solid(0))

    def test_white_base_glows_red_others_white(self):
        self.assertEqual(razer.flash_colour(razer.PALETTE[8]), (255, 0, 0))
        for rgb in razer.PALETTE[:8]:
            self.assertEqual(razer.flash_colour(rgb), (255, 255, 255))
        white = razer.base_solid(8)
        pressed = {(2, 5): 0.0}
        flash = razer.flash_colour(white[0][0])
        self.assertEqual(razer.glow(white, pressed, razer.ATTACK, 1.5, flash)[2][5], (255, 0, 0))
        self.assertEqual(razer.glow(white, pressed, razer.ATTACK + 1.5, 1.5, flash)[2][5], (255, 255, 255))

    def test_command_option_swap_is_a_setting(self):
        self.assertEqual((razer.MAP[55], razer.MAP[58]), ((5, 2), (5, 3)))
        self.assertEqual(razer.SWAPPED, {55: 58, 58: 55})

    def test_press_glows_white_then_fades_back(self):
        base = razer.base_solid(4)
        pressed = {(2, 5): 0.0}
        self.assertEqual(razer.glow(base, pressed, razer.ATTACK)[2][5], (255, 255, 255))
        self.assertEqual(razer.glow(base, pressed, razer.FADE + razer.ATTACK)[2][5], base[2][5])
        self.assertEqual(pressed, {})

    def test_glow_fade_follows_the_delay(self):
        base = razer.base_solid(0)
        half_way = razer.ATTACK + 2.0
        lit = razer.glow(base, {(1, 1): 0.0}, half_way, fade=4.0)[1][1]
        self.assertNotEqual(lit, base[1][1])
        self.assertNotEqual(lit, (255, 255, 255))
        self.assertEqual(razer.glow(base, {(1, 1): 0.0}, half_way, fade=1.0)[1][1], base[1][1])

    def test_map_stays_on_the_matrix(self):
        for r, c in razer.MAP.values():
            self.assertTrue(0 <= r < razer.ROWS and 0 <= c < razer.COLS)


class CtlTests(unittest.TestCase):
    def test_mode_resolves_to_its_device(self):
        self.assertEqual(ctl.device_for("solid", None), ("razer", "solid"))
        self.assertEqual(ctl.device_for("cycle", None), ("razer", "solid"))
        with self.assertRaises(SystemExit):
            ctl.device_for("disco", None)

    def test_next_and_prev_step_in_dial_order_and_wrap(self):
        ctl.save_state({"razer": "organic"})
        self.assertEqual(ctl.stepped("razer", 1), "touchtype")
        self.assertEqual(ctl.stepped("razer", -1), "wave")
        ctl.save_state({"razer": "touchtype"})
        self.assertEqual(ctl.stepped("razer", 1), "solid")
        self.assertEqual(ctl.stepped("razer", -1), "organic")
        ctl.save_state({"razer": "cycle"})
        self.assertEqual(ctl.stepped("razer", 1), "random")
        ctl.save_state({"razer": "off"})
        self.assertEqual((ctl.stepped("razer", 1), ctl.stepped("razer", -1)), ("touchtype", "organic"))

    def test_delay_is_clamped_and_defaults(self):
        ctl.save_state({})
        self.assertEqual(ctl.settings()["delay"], 1.5)
        for given, kept in ((0.2, 1.0), (3.5, 3.5), (9, 5.0)):
            ctl.cmd_delay(given)
            self.assertEqual(ctl.settings()["delay"], kept)
        ctl.save_state({"delay": "soon"})
        self.assertEqual(ctl.settings()["delay"], 1.5)
        self.assertFalse(ctl.settings()["swap_command_option"])
        ctl.save_state({"swap_command_option": True})
        self.assertTrue(ctl.settings()["swap_command_option"])

    def test_colour_steps_and_wraps(self):
        last = len(razer.PALETTE) - 1
        ctl.save_state({})
        ctl.cmd_colour("prev", "razer")
        self.assertEqual(ctl.settings()["colour"], last)
        ctl.cmd_colour("next", "razer")
        self.assertEqual(ctl.settings()["colour"], 0)
        self.assertEqual(last, 8)
        ctl.cmd_colour(str(last + 3), "razer")
        self.assertEqual(ctl.settings()["colour"], 2)
        ctl.save_state({"colour": last})
        ctl.cmd_colour("next", "razer")
        self.assertEqual(ctl.settings()["colour"], 0)
        with self.assertRaises(SystemExit):
            ctl.cmd_colour("teal", "razer")

    def test_mode_from_outside_the_app_saves_and_routes_to_it(self):
        ctl.save_state({"razer": "touchtype"})
        with mock.patch.dict(os.environ, {"LIGHTSWITCH_DIRECT": ""}), \
                mock.patch.object(ctl, "route") as route, mock.patch.object(ctl, "start") as start:
            ctl.cmd_mode("wave", None)
            ctl.cmd_off()
        self.assertEqual(route.call_count, 2)
        start.assert_not_called()
        self.assertEqual(ctl.load_state()["razer"], "off")

    def test_failed_start_falls_back_to_the_running_mode(self):
        ctl.save_state({"razer": "touchtype"})

        def start(device, mode):
            if mode == "organic":
                raise RuntimeError("razer organic stopped at once: OSError: open failed")

        with mock.patch.dict(os.environ, {"LIGHTSWITCH_DIRECT": "1"}), \
                mock.patch.object(ctl, "running_pid", return_value=123), mock.patch.object(ctl, "stop"), \
                mock.patch.object(ctl, "start", side_effect=start) as started:
            with self.assertRaises(RuntimeError) as failure:
                ctl.cmd_mode("organic", None)
        self.assertEqual([c.args[1] for c in started.call_args_list], ["organic", "touchtype"])
        self.assertIn("kept touchtype", str(failure.exception))
        self.assertEqual(ctl.load_state()["razer"], "touchtype")

    def test_status_is_honest_when_the_mode_is_not_running(self):
        ctl.save_state({"razer": "organic"})
        os.makedirs(ctl.LOGS, exist_ok=True)
        with open(os.path.join(ctl.LOGS, "razer.log"), "w") as f:
            f.write("Traceback\nOSError: open failed\n")
        s = ctl.status()["razer"]
        self.assertFalse(s["running"])
        self.assertEqual(s["error"], "OSError: open failed")

    def test_status_reports_last_mode(self):
        ctl.save_state({"razer": "cycle", "delay": 2.5, "colour": 5})
        s = ctl.status()["razer"]
        self.assertEqual((s["mode"], s["delay"], s["colour"]), ("solid", 2.5, 5))
        self.assertEqual(s["palette"][0], "#ff0000")
        self.assertFalse(s["running"])
        self.assertEqual(s["modes"], list(DRIVERS["razer"].MODES))


if __name__ == "__main__":
    unittest.main()
