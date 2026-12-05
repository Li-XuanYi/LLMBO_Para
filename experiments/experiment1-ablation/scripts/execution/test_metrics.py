"""Numerical boundary tests for the frozen offline analysis."""
import unittest

import numpy as np

from metrics import distance, front, holm, hv, hv_independent, paired_statistics, step_auc, step_value


class MetricTests(unittest.TestCase):
    def test_hv_is_union_not_sum_of_rectangles(self):
        points = [(.02, .4), (.04, .2), (.05, .5), (.02, .4)]
        self.assertAlmostEqual(hv(points), .6)
        self.assertAlmostEqual(hv(points), hv_independent(points))
        self.assertEqual(front(points), [(.02, .4), (.04, .2)])

    def test_bounds_and_empty_set(self):
        self.assertEqual(hv([]), 0)
        self.assertEqual(hv([(.1, .1), (.01, 1)]), 0)
        self.assertEqual(hv([(0, 0)]), 1)
        with self.assertRaises(ValueError):
            hv([(-.1, .1)])

    def test_hv_independent_randomized(self):
        rng = np.random.default_rng(8)
        for _ in range(20):
            points = rng.random((60, 2)) * [.3, 3]
            self.assertAlmostEqual(hv(points), hv_independent(points), places=12)

    def test_igd_plus_orientation_for_minimization(self):
        reference = [(.02, .2)]
        self.assertAlmostEqual(distance([(.01, .1)], reference), np.sqrt(.02))
        self.assertEqual(distance([(.01, .1)], reference, plus=True), 0)
        self.assertAlmostEqual(distance([(.03, .3)], reference, plus=True), np.sqrt(.02))
        self.assertEqual(distance(reference, reference), 0)

    def test_auc_uses_completed_information_only(self):
        xs, ys = [0, 3, 6], [0., .4, .8]
        self.assertAlmostEqual(step_auc(xs, ys, 0, 9), .4)
        self.assertAlmostEqual(step_auc(xs, ys, 3, 9), .6)
        self.assertEqual(step_value(xs, ys, 5), .4)
        self.assertEqual(step_value(xs, ys, 6), .8)
        self.assertEqual(step_value(xs, ys, 100), .8)

    def test_duplicate_zero_cost_observations(self):
        self.assertAlmostEqual(step_auc([0, 3, 3, 6], [0., .4, .5, .8], 0, 9), 1.3 / 3)

    def test_holm_preserves_input_order(self):
        self.assertEqual(holm([.04, .001, .03]), [.06, .003, .06])

    def test_pairing_and_ties(self):
        identical = paired_statistics([1., 2., 3.], [1., 2., 3.],
                                      resamples=200, permutations=500)
        self.assertEqual(identical["ties"], 3)
        self.assertEqual(identical["paired_CI95"], [0., 0.])
        self.assertEqual(identical["permutation_p_two_sided"], 1.)
        favorable = paired_statistics([2., 3., 4.], [1., 2., 3.],
                                      resamples=200, permutations=500)
        self.assertEqual(favorable["wins"], 3)
        self.assertEqual(favorable["paired_CI95"], [1., 1.])


if __name__ == "__main__":
    unittest.main()
