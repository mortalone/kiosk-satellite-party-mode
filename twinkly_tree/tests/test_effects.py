import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from effects import EFFECTS, encode_rgbw, render_frame, warm_rgbw
from tree import pack_frame, validate_control


class TestTwinklyTreeEffects(unittest.TestCase):
    def test_warm_rgbw_balances_amber_and_w_with_no_blue(self):
        r, g, b, w = warm_rgbw(2200, 1.0)
        self.assertGreater(r, g)
        self.assertGreaterEqual(r / g, 2.5)
        self.assertLessEqual(r / g, 4.5)
        self.assertGreater(w, 0.2)
        self.assertEqual(b, 0.0)
        r_cool, g_cool, b_cool, w_cool = warm_rgbw(3500, 1.0)
        self.assertEqual((r_cool, g_cool, b_cool, w_cool), (0.0, 0.0, 0.0, 1.0))

    def test_encode_rgbw_gamma_bounds(self):
        px = encode_rgbw(0.0, 0.5, 1.0, 0.2)
        self.assertEqual(px[0], 0)
        self.assertEqual(px[2], 255)
        self.assertTrue(all(0 <= c <= 255 for c in px))

    def test_all_effects_render_valid_400_led_frames(self):
        for effect in EFFECTS:
            frame = render_frame(effect, 400, 12.34, warmth_k=2300, speed=1.2)
            self.assertEqual(len(frame), 400)
            for r, g, b, w in frame:
                self.assertTrue(0 <= r <= 255)
                self.assertTrue(0 <= g <= 255)
                self.assertTrue(0 <= b <= 255)
                self.assertTrue(0 <= w <= 255)

    def test_pack_frame_rgbw_order(self):
        packed = pack_frame([(10, 20, 30, 40)], bytes_per_led=4)
        self.assertEqual(packed, bytes([40, 10, 20, 30]))

    def test_pack_frame_rgb_folds_white(self):
        packed = pack_frame([(10, 20, 30, 100)], bytes_per_led=3)
        self.assertEqual(packed, bytes([110, 112, 108]))

    def test_validate_control(self):
        res = validate_control({"mode": "effect", "effect": "warm_twinkle", "warmth": 2200, "brightness": 50, "speed": 1.5})
        self.assertEqual(res["warmth"], 2200)
        with self.assertRaises(ValueError):
            validate_control({"effect": "nonexistent"})

    def test_multi_tree_controller_routes_targets(self):
        import tempfile
        from pathlib import Path
        from tree import MultiTreeController

        with tempfile.TemporaryDirectory() as tmp:
            ctrl = MultiTreeController({"device_ip": "1.2.3.4", "beads_ip": "1.2.3.5"}, state_dir=Path(tmp))
            st = ctrl.update({"target": "beads", "effect": "candlelight", "warmth": 2100})
            self.assertEqual(st["targets"]["beads"]["effect"], "candlelight")
            self.assertEqual(st["targets"]["beads"]["warmth"], 2100)
            self.assertEqual(st["targets"]["tree"]["effect"], "warm_twinkle")
            st2 = ctrl.update({"target": "beads", "copy_to": "tree"})
            self.assertEqual(st2["targets"]["tree"]["effect"], "candlelight")


if __name__ == "__main__":
    unittest.main()
