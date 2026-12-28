#!/usr/bin/env python3
"""Focused geometric and timing regressions for the independent P7 audit."""

import unittest

import numpy as np

from audit import (
    CG, ROOF_CHANNELS, box, check_roof, curb_polyhedron, event_summary,
    occupied, pose, rotation, signed_sat,
)


class OccupancyTests(unittest.TestCase):
    def test_euler_signs_and_cg_pivot(self):
        np.testing.assert_allclose(rotation(np.pi / 2, 0., 0.) @ [1., 0., 0.],
                                   [0., 1., 0.], atol=1e-12)
        np.testing.assert_allclose(rotation(0., np.pi / 2, 0.) @ [1., 0., 0.],
                                   [0., 0., 1.], atol=1e-12)
        np.testing.assert_allclose(rotation(0., 0., -np.pi / 2) @ [0., 1., 0.],
                                   [0., 0., -1.], atol=1e-12)
        track = np.array([(10., 20., .2, 0., 0., np.pi)],
                         dtype=[(name, float) for name in ("x", "y", "z", "yaw", "pitch", "roll")])
        basis, center = pose(track)
        np.testing.assert_allclose(center, [[10., 20., .2 + CG]])
        np.testing.assert_allclose(basis[0] @ [0., 0., .1], [0., 0., -.1], atol=1e-12)

    def test_identical_plan_view_can_be_separated_in_height(self):
        body = box(-1., 1., .5, .2, .7)
        basis = np.broadcast_to(np.eye(3), (2, 3, 3))
        origin = (0., 0., 0.)
        left = occupied(body, basis, np.zeros((2, 3)), origin)
        right = occupied(body, basis, np.array([[0., 0., .6], [0., 0., .4]]), origin)
        np.testing.assert_allclose(signed_sat(left, right), [.1, -.1])

    def test_edge_cross_product_separates_boxes_with_overlapping_face_axes(self):
        body = box(-1., 1., .3, -.2, .2)
        origin = (0., 0., 0.)
        left = occupied(body, np.eye(3)[None], np.zeros((1, 3)), origin)
        rotated = rotation(2.650791848814248, -.46118168655679453, .18722305282415697)
        center = np.array([[.4983889736076264, .3842255555566149, .6456050294537138]])
        right = occupied(body, rotated[None], center, origin)
        vertices_a, normals_a, _ = left
        vertices_b, normals_b, _ = right
        axes = np.concatenate((normals_a, normals_b), axis=1).swapaxes(-1, -2)
        a, b = vertices_a @ axes, vertices_b @ axes
        self.assertTrue(np.all(a.max(axis=1) > b.min(axis=1)))
        self.assertTrue(np.all(b.max(axis=1) > a.min(axis=1)))
        np.testing.assert_allclose(signed_sat(left, right), [.04723418674778368])
        np.testing.assert_allclose(signed_sat(right, left), signed_sat(left, right))

    def test_finite_bevel_disjoint_from_box_over_empty_footprint(self):
        curb = curb_polyhedron(dict(x=0, y=0, side=-1, angle=0., along=1.,
                                    height=.5, depth=.6, bevel=1.))
        upper_box = box(-.1, .1, .15, .4, .45)
        basis = np.eye(3)[None]
        origin = (0., 0., 0.)
        fixed = occupied(curb, basis, np.zeros((1, 3)), origin)
        vehicle = occupied(upper_box, basis, np.array([[0., -.1, 0.]]), origin)
        self.assertGreater(signed_sat(fixed, vehicle)[0], .1)


class TriggerTests(unittest.TestCase):
    def test_simulation_and_video_first_positive_samples_are_separate(self):
        time = np.arange(21) / 1200
        load = np.zeros(len(time))
        load[8:12] = 3.
        result = event_summary(load, time)
        self.assertEqual(result["positive_csv_s"], [[8 / 1200, 11 / 1200]])
        self.assertEqual(result["positive_120fps_s"], [[1 / 120, 1 / 120]])
        self.assertAlmostEqual(result["impulse_ns"], .01)

    def test_left_right_export_mixup_changes_which_loaded_anchor_is_below_ground(self):
        track = np.array([(0., 0., .02, 0., 0., np.pi / 2)],
                         dtype=[(name, float) for name in ("x", "y", "z", "yaw", "pitch", "roll")])
        names = ("load", "roof", *(f"load_{side}" for side in ROOF_CHANNELS),
                 *(f"roof_{side}" for side in ROOF_CHANNELS))
        structure = np.zeros(1, dtype=[(name, float) for name in names])
        structure["load"] = structure["load_rl"] = 1000.
        result = check_roof(track, structure, np.array([0.]))
        self.assertEqual(result["header"]["loaded_samples_above_road"], 1)
        self.assertEqual(result["swapped_left_right"]["loaded_samples_above_road"], 0)


if __name__ == "__main__":
    unittest.main()
