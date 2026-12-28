import unittest

import cv2
import numpy as np

from continuity import audit_motion, audit_temporal, pair_deltas


def solid(value):
    return np.full((32, 48, 3), value, dtype=np.uint8)


def translated_square():
    square = np.random.default_rng(2026).integers(48, 250, size=(18, 18), dtype=np.uint8)
    images = []
    start, end = 60, 94
    for x in range(start, end + 1, 2):
        frame = np.zeros((72, 112), dtype=np.uint8)
        frame[26:44, x:x + 18] = square
        images.append(frame)
    masks = []
    for x in (start, end):
        mask = np.zeros((72, 112), dtype=np.uint8)
        mask[26:44, x:x + 18] = 4
        masks.append(mask)
    return images, *masks


class ContinuityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cv2.setNumThreads(3)

    def test_unknown_cut_and_frozen_ranges(self):
        result = audit_temporal(map(solid, (20, 20, 120, 120, 124)))
        self.assertEqual(result["unexpected_cut_candidates"], [2])
        self.assertEqual(result["near_static_runs_inclusive"], [[0, 1], [2, 3]])
        self.assertEqual(result["single_frame_flash_candidates"], [])

    def test_transient_flash_and_expected_cut(self):
        images = list(map(solid, (20, 120, 20, 20)))
        self.assertEqual(audit_temporal(images)["single_frame_flash_candidates"], [1])
        result = audit_temporal(images, cuts=[1])
        self.assertEqual(result["unexpected_cut_candidates"], [2])
        self.assertEqual(result["single_frame_flash_candidates"], [])

    def test_motion_direction_and_border_are_observed_from_pixels(self):
        images, first, last = translated_square()
        track = audit_motion(images, first, last)["tracks"]["4"]
        self.assertEqual(track["horizontal_direction"], "right")
        self.assertGreater(track["supported_step_fraction"], .8)
        self.assertAlmostEqual(track["supported_displacement_xy"][0], 34, delta=1.)
        self.assertIn(17, track["border_risk_frames"]["right"])
        reversed_track = audit_motion(images[::-1], last, first)["tracks"]["4"]
        self.assertEqual(reversed_track["horizontal_direction"], "left")

    def test_low_motion_support_abstains(self):
        images, first, last = translated_square()
        images[1:-1] = [np.zeros_like(images[0]) for _ in images[1:-1]]
        track = audit_motion(images, first, last)["tracks"]["4"]
        self.assertEqual(track["horizontal_direction"], "undetermined")
        self.assertTrue(track["uncertain_frames"])

    def test_labels_must_match(self):
        images, first, last = translated_square()
        with self.assertRaises(ValueError):
            audit_motion(images, first, last * 2)

    def test_pair_delta_and_crop(self):
        base = [solid(0), solid(0), solid(0)]
        candidate = [solid(0), solid(0), solid(0)]
        candidate[0][0, 0] = 255
        candidate[2][1, 0] = 45
        result = pair_deltas(base, candidate, crop_rows=1)
        self.assertEqual(result["first_different_frame"], 2)
        self.assertEqual(result["measurements"][2]["pixels_over_threshold"], 1)
        self.assertEqual(result["identical_frames"], 2)

    def test_pair_rejects_truncation_without_explicit_limit(self):
        with self.assertRaises(ValueError):
            pair_deltas([solid(0), solid(0)], [solid(0)])
        self.assertEqual(pair_deltas([solid(0), solid(0)], [solid(0)], max_frames=1)["frames"], 1)
        with self.assertRaises(ValueError):
            pair_deltas([solid(0)], [solid(0)], max_frames=2)
