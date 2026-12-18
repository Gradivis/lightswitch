import os
import random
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

    def test_elite_aliases_match_the_table(self):
        d = razer.DEVICES[0x0228]
        self.assertEqual((d.rows, d.cols, d.txn, d.iface, d.status, d.proto), (6, 22, 0x3F, 2, "tested", "ext"))
        self.assertIs(razer.MAP, d.layout)
        self.assertEqual((razer.ROWS, razer.COLS, razer.TXN, razer.PID), (6, 22, 0x3F, 0x0228))

    def test_packet_uses_the_devices_transaction_id(self):
        other = razer.Device("Other", 0x9999, 6, 22, 0x1F, {}, 0, "experimental")
        self.assertEqual(razer.packet(0x0F, 0x04, [1], other)[1], 0x1F)

    def test_frames_follow_the_device_size(self):
        small = razer.Device("Small", 0x9999, 2, 5, 0x3F, {}, 0, "experimental")
        self.assertEqual((len(razer.base_solid(0, small)), len(razer.base_wave(0, small)[0])), (2, 5))
        self.assertEqual(len(razer.base_static(device=small)[1]), 5)
        sent = []
        handle = mock.Mock(send_feature_report=sent.append)
        razer.send_frame(handle, razer.base_solid(0, small), True, small)
        self.assertEqual(len(sent), 3)
        self.assertEqual(sent[0][1 + 8 + 4], 4)

    def info(self, pid, iface, path=b"p"):
        return {"product_id": pid, "interface_number": iface, "path": path}

    def test_choose_matches_pid_and_interface(self):
        found = [self.info(0x0228, 0, b"a"), self.info(0x0228, 2, b"b")]
        device, info, note = razer.choose(found)
        self.assertEqual((device.pid, info["path"], note), (0x0228, b"b", ""))

    def test_choose_unknown_pid_names_it(self):
        with self.assertRaises(RuntimeError) as e:
            razer.choose([self.info(0x0abc, 0)])
        self.assertIn("0x0abc", str(e.exception))
        self.assertIn("unsupported", str(e.exception))

    def test_every_entry_fits_its_matrix(self):
        for d in razer.DEVICES.values():
            self.assertEqual((d.rows, d.cols, d.proto), (6, 22, "ext"), d.name)
            self.assertIn(d.status, ("tested", "experimental"))
            self.assertTrue(all(0 <= r < d.rows and 0 <= c < d.cols for r, c in d.layout.values()), d.name)
            self.assertEqual(len(razer.base_solid(0, d)), d.rows)

    def test_siblings_are_experimental_and_elite_unchanged(self):
        self.assertEqual(len(razer.DEVICES), 17)
        self.assertEqual([d.pid for d in razer.DEVICES.values() if d.status == "tested"], [0x0228])
        self.assertNotIn(0x028A, razer.DEVICES)
        for d in razer.DEVICES.values():
            if d.pid != 0x0228:
                self.assertEqual((d.status, d.txn, d.iface), ("experimental", 0x3F, 2), d.name)
                self.assertTrue(d.verified, d.name)
        elite = razer.DEVICES[0x0228]
        self.assertEqual((elite.name, elite.txn, elite.iface, elite.status), ("BlackWidow Elite", 0x3F, 2, "tested"))

    def test_experimental_warning(self):
        import io
        out = io.StringIO()
        razer.warn_if_experimental(razer.DEVICES[0x024E], out)
        self.assertIn("experimental, untested on this model", out.getvalue())
        out = io.StringIO()
        razer.warn_if_experimental(razer.DEVICES[0x0228], out)
        self.assertEqual(out.getvalue(), "")

    def test_choose_prefers_tested_over_experimental(self):
        found = [self.info(0x024E, 2), self.info(0x0228, 2)]
        self.assertEqual(razer.choose(found)[0].pid, 0x0228)
        self.assertEqual(razer.choose(found, "0x24e")[0].pid, 0x024E)

    def test_choose_none_found(self):
        with self.assertRaises(RuntimeError):
            razer.choose([])

    def test_choose_override_and_several_devices(self):
        experimental = razer.Device("Exp", 0x0300, 6, 22, 0x3F, {}, 1, "experimental")
        with mock.patch.dict(razer.DEVICES, {0x0300: experimental}):
            found = [self.info(0x0300, 1), self.info(0x0228, 2)]
            device, _, note = razer.choose(found)
            self.assertEqual(device.pid, 0x0228)
            self.assertIn("Several", note)
            self.assertEqual(razer.choose(found, "0x300")[0].pid, 0x0300)
        with self.assertRaises(RuntimeError):
            razer.choose([self.info(0x0228, 2)], "0x300")
        with self.assertRaises(RuntimeError):
            razer.choose(found, "nonsense")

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
        self.assertEqual(razer.base_solid(razer.COLOURS), razer.base_solid(0))

    def test_touch_type_bases_are_palette_then_rainbow_then_dark(self):
        self.assertEqual((razer.RAINBOW, razer.DARK, razer.COLOURS), (9, 10, 11))
        self.assertEqual(razer.base_solid(razer.RAINBOW), razer.base_static())
        dark = razer.anchored(razer.base_solid(razer.DARK))
        r, c = razer.TEAL_KEY
        self.assertEqual(dark[r][c], razer.TEAL)
        self.assertEqual(dark[0][0], (0, 0, 0))
        self.assertEqual(razer.glow(dark, {(2, 5): 0.0}, razer.ATTACK)[2][5], razer.WHITE)
        self.assertEqual(razer.MODES, ("solid", "random", "wave", "organic"))
        self.assertEqual(razer.ALIASES["touchtype"], "solid")
        self.assertEqual(razer.PRESET_COLOURS, {"touchtype": razer.RAINBOW})

    def test_saturation_scales_base_colours(self):
        wave = razer.base_wave(0.7)
        self.assertIs(razer.saturated(wave, 100), wave)
        washed = razer.saturated(wave, 0)
        self.assertEqual({px for row in washed for px in row}, {razer.WHITE})
        half = razer.saturated(razer.base_solid(0), 50)[0][0]
        self.assertEqual(half, (255, 128, 128))
        self.assertEqual(razer.saturated(razer.base_solid(8), 0)[0][0], razer.WHITE)
        self.assertEqual(razer.saturated(razer.base_solid(razer.DARK), 0)[0][0], (0, 0, 0))
        frame = razer.anchored(washed)
        self.assertEqual(frame[razer.TEAL_KEY[0]][razer.TEAL_KEY[1]], razer.TEAL)
        self.assertEqual(frame[razer.WIN_KEY[0]][razer.WIN_KEY[1]], razer.WIN_WHITE)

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

    def test_every_mode_glows_on_key_press(self):
        self.assertTrue(all(overlay in ("flash", "random") for _, overlay in razer.PRESETS.values()))

    def test_function_row_media_and_menu_keys_are_mapped(self):
        f_cols = range(3, 15)
        sysdefined = {k: v for k, v in razer.MAP.items() if k >= razer.SYSDEFINED}
        self.assertEqual({c for r, c in sysdefined.values()} | {razer.MAP[160][1], razer.MAP[131][1]}, set(f_cols))
        self.assertEqual(razer.MAP[razer.SYSDEFINED + 16], (0, 10))   # play -> F8
        self.assertEqual(razer.MAP[110], (5, 13))
        self.assertEqual(razer.MAP[10], razer.MAP[50])

    def test_left_alt_rests_teal_in_every_base(self):
        r, c = razer.TEAL_KEY
        self.assertEqual(razer.TEAL_KEY, razer.MAP[58])
        bases = [razer.base_static(), razer.base_wave(1.3), razer.base_organic(2.7)]
        bases += [razer.base_solid(i) for i in range(razer.COLOURS)]
        for base in bases:
            frame = razer.anchored(base)
            self.assertEqual(frame[r][c], razer.TEAL)
            self.assertEqual(frame[0][0], base[0][0])
        self.assertNotEqual(razer.base_solid(0)[r][c], razer.TEAL)

    def test_win_key_is_light_yellow_only_on_white(self):
        r, c = razer.WIN_KEY
        self.assertEqual(razer.anchored(razer.base_solid(8))[r][c], razer.WIN_WHITE)
        self.assertEqual(razer.anchored(razer.base_solid(5))[r][c], razer.base_solid(5)[r][c])

    def test_teal_key_glows_white_and_fades_back_to_teal(self):
        for i in (0, 8):   # red board and white board
            base = razer.anchored(razer.base_solid(i))
            pressed = {razer.TEAL_KEY: 0.0}
            r, c = razer.TEAL_KEY
            self.assertEqual(razer.glow(base, pressed, razer.ATTACK)[r][c], (255, 255, 255))
            self.assertEqual(razer.glow(base, pressed, razer.ATTACK + razer.FADE)[r][c], razer.TEAL)

    def test_glitch_colours_are_neon_not_primaries(self):
        self.assertEqual(set(razer.GLITCH), {(255, 20, 147), (0, 240, 255), (57, 255, 20), razer.VIOLET})
        for primary in ((255, 0, 0), (0, 255, 0), (0, 0, 255)):
            self.assertNotIn(primary, razer.GLITCH)

    def test_glitch_sequence_is_seeded_neon_with_one_violet_flash(self):
        for seed in range(50):
            a = razer.glitch_sequence(random.Random(seed))
            self.assertEqual(a, razer.glitch_sequence(random.Random(seed)))
            self.assertEqual(len(a), razer.GLITCH_STEPS)
            self.assertTrue(set(a) <= set(razer.GLITCH))
            self.assertEqual(a.count(razer.VIOLET), 1)
            self.assertNotEqual(a[-1], razer.VIOLET)
            self.assertTrue(all(x != y for x, y in zip(a, a[1:])))

    def test_glitch_glow_flickers_neon_then_fades_to_base(self):
        base = razer.anchored(razer.base_wave(0.3))
        pos = (2, 5)
        sequence = razer.glitch_sequence(random.Random(3))
        pressed, flickers = {pos: 0.0}, {pos: sequence}
        step = razer.glitch_step(2.0)
        lead = razer.GLITCH_STEPS * step
        for i, colour in enumerate(sequence):
            self.assertEqual(razer.glow(base, pressed, (i + 0.5) * step, 2.0, flickers=flickers)[2][5], colour)
        settled = razer.glow(base, pressed, lead + 0.001, 2.0, flickers=flickers)[2][5]
        self.assertNotIn(settled, (base[2][5], razer.WHITE))
        middle = razer.glow(base, pressed, lead + 1.0, 2.0, flickers=flickers)[2][5]
        self.assertNotIn(middle, (base[2][5], sequence[-1]))
        self.assertEqual(razer.glow(base, pressed, lead + 2.0, 2.0, flickers=flickers)[2][5], base[2][5])
        self.assertEqual((pressed, flickers), ({}, {}))

    def test_glitch_flicker_speed_follows_the_delay(self):
        self.assertAlmostEqual(razer.glitch_step(1.5), 2 / razer.FPS)
        self.assertLess(razer.glitch_step(1.0), razer.glitch_step(5.0))
        self.assertAlmostEqual(razer.glitch_step(5.0) / razer.glitch_step(1.0), 5.0)
        base = razer.base_solid(4)
        sequence = razer.glitch_sequence(random.Random(11))
        t = 1.5 * razer.glitch_step(1.0)   # second colour on a short delay, still the first on a long one
        quick = razer.glow(base, {(1, 1): 0.0}, t, 1.0, flickers={(1, 1): sequence})[1][1]
        slow = razer.glow(base, {(1, 1): 0.0}, t, 5.0, flickers={(1, 1): sequence})[1][1]
        self.assertEqual((quick, slow), (sequence[1], sequence[0]))

    def test_glow_without_glitch_is_still_white(self):
        base = razer.base_wave(0.3)
        self.assertEqual(razer.glow(base, {(2, 5): 0.0}, razer.ATTACK, flickers={})[2][5], razer.WHITE)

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
        self.assertEqual(ctl.stepped("razer", 1), "solid")
        self.assertEqual(ctl.stepped("razer", -1), "wave")
        ctl.save_state({"razer": "solid"})
        self.assertEqual(ctl.stepped("razer", 1), "random")
        self.assertEqual(ctl.stepped("razer", -1), "organic")
        for legacy in ("touchtype", "cycle"):
            ctl.save_state({"razer": legacy})
            self.assertEqual((ctl.stepped("razer", 1), ctl.stepped("razer", -1)), ("random", "organic"))
        ctl.save_state({"razer": "off"})
        self.assertEqual((ctl.stepped("razer", 1), ctl.stepped("razer", -1)), ("solid", "organic"))

    def test_full_cycle_visits_every_mode_once(self):
        ctl.save_state({"razer": "touchtype"})
        seen = []
        for _ in razer.MODES:
            mode = ctl.stepped("razer", 1)
            seen.append(mode)
            ctl.save_state({"razer": mode})
        self.assertEqual(sorted(seen), sorted(razer.MODES))

    def test_old_touchtype_and_solid_state_load_into_the_merged_mode(self):
        ctl.save_state({"razer": "touchtype", "colour": 3})
        self.assertEqual(ctl.load_state()["razer"], "solid")
        self.assertEqual(ctl.settings()["colour"], razer.RAINBOW)
        self.assertEqual(ctl.status()["razer"]["mode"], "solid")
        ctl.save_state({"razer": "solid", "colour": 5})
        self.assertEqual((ctl.load_state()["razer"], ctl.settings()["colour"]), ("solid", 5))
        ctl.save_state({"razer": "cycle", "colour": 8})
        self.assertEqual(ctl.settings()["colour"], 8)
        with mock.patch.dict(os.environ, {"LIGHTSWITCH_DIRECT": ""}), mock.patch.object(ctl, "route"):
            ctl.save_state({"razer": "wave", "colour": 2})
            ctl.cmd_mode("touchtype", None)
            self.assertEqual((ctl.load_state()["razer"], ctl.settings()["colour"]), ("solid", razer.RAINBOW))
            ctl.cmd_colour("0", "razer")
            ctl.cmd_mode("solid", None)
            self.assertEqual(ctl.settings()["colour"], 0)
        self.assertEqual(ctl.device_for("touchtype", None), ("razer", "solid"))

    def test_saturation_setting_is_sanitised(self):
        for stored, kept in (({}, 100.0), ({"saturation": 40}, 40.0), ({"saturation": -5}, 0.0),
                             ({"saturation": 250}, 100.0), ({"saturation": "lots"}, 100.0),
                             ({"saturation": None}, 100.0), ({"saturation": True}, 100.0),
                             ({"saturation": float("nan")}, 100.0)):
            ctl.save_state(stored)
            self.assertEqual(ctl.settings()["saturation"], kept)
        ctl.save_state({})
        ctl.cmd_saturation("35")
        self.assertEqual(ctl.settings()["saturation"], 35.0)
        ctl.cmd_saturation("140")
        self.assertEqual(ctl.settings()["saturation"], 100.0)
        with self.assertRaises(SystemExit):
            ctl.cmd_saturation("vivid")
        self.assertEqual(ctl.status()["razer"]["saturation"], 100.0)

    def test_glitch_setting_is_sanitised_and_switchable(self):
        for stored, kept in (({}, False), ({"glitch": "yes"}, False), ({"glitch": 1}, False),
                             ({"glitch": True}, True)):
            ctl.save_state(stored)
            self.assertIs(ctl.settings()["glitch"], kept)
        ctl.save_state({})
        ctl.cmd_glitch("on")
        self.assertTrue(ctl.settings()["glitch"])
        ctl.cmd_glitch("toggle")
        self.assertFalse(ctl.settings()["glitch"])
        ctl.cmd_glitch("toggle")
        ctl.cmd_glitch("off")
        self.assertFalse(ctl.load_state()["glitch"])
        self.assertIn("glitch", ctl.status()["razer"])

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
        last = razer.COLOURS - 1
        ctl.save_state({})
        ctl.cmd_colour("prev", "razer")
        self.assertEqual(ctl.settings()["colour"], last)
        ctl.cmd_colour("next", "razer")
        self.assertEqual(ctl.settings()["colour"], 0)
        self.assertEqual(last, razer.DARK)
        ctl.save_state({"colour": 8})
        ctl.cmd_colour("next", "razer")
        self.assertEqual(ctl.settings()["colour"], razer.RAINBOW)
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
        self.assertEqual([c.args[1] for c in started.call_args_list], ["organic", "solid"])
        self.assertIn("kept solid", str(failure.exception))
        self.assertEqual(ctl.load_state()["razer"], "solid")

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
        self.assertEqual(s["colours"], razer.COLOURS)
        self.assertFalse(s["running"])
        self.assertEqual(s["modes"], list(DRIVERS["razer"].MODES))


if __name__ == "__main__":
    unittest.main()
