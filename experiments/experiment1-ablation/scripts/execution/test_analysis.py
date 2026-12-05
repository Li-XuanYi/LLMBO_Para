"""Check scientific reporting boundaries without any API or solver access."""
import unittest

from analyze import attributed_tokens, error_values, prefix_records, target_rows, trajectory


class AnalysisBoundaryTests(unittest.TestCase):
    @staticmethod
    def record(ident, objectives, calls=3):
        return {"evaluation_id": ident, "parameters": [0.5] * 6,
                "objectives": objectives, "complete_pair_valid": objectives is not None,
                "costs": {"solver_calls": calls}}

    def test_future_result_cannot_change_a_budget_prefix(self):
        initial = self.record("screened", [.01, .1], calls=48)
        later = self.record("late", [.0001, .0001], calls=151)
        bundle = {"seed": 1, "arm": "A00", "initial": [initial],
                  "ordered": [later], "normalize": tuple}
        self.assertEqual(prefix_records(bundle), [initial])
        trace = trajectory(bundle)
        self.assertEqual(trace["xs"], [0, 48, 199])
        self.assertAlmostEqual(trace["HV"][1], .81)
        targets = target_rows(bundle, trace, {
            "HV": [.99], "voltage_RMSE_mV": [1.], "joint_RMSE_mV_K": [[1., .01]]})
        self.assertTrue(all(not row["hit"] and row["capped_calls"] == 198 for row in targets))

    def test_joint_target_requires_the_same_candidate(self):
        bundle = {"seed": 1, "arm": "A11", "initial": [
            self.record("voltage", [.002, .05]),
            self.record("temperature", [.005, .02])],
            "ordered": [], "normalize": tuple}
        trace = trajectory(bundle)
        targets = target_rows(bundle, trace, {
            "HV": [], "voltage_RMSE_mV": [3.], "joint_RMSE_mV_K": [[3., .03]]})
        voltage, joint = targets
        self.assertEqual(voltage["calls_among_hits"], 3)
        self.assertFalse(joint["hit"])
        self.assertIsNone(joint["calls_among_hits"])

    def test_failed_evaluation_still_consumes_budget(self):
        bundle = {"seed": 1, "arm": "A01", "initial": [
            self.record("failed", None), self.record("valid", [.002, .02])],
            "ordered": [], "normalize": tuple}
        trace = trajectory(bundle)
        self.assertEqual(trace["xs"], [0, 3, 6])
        self.assertEqual(trace["HV"][:2], [0., 0.])
        self.assertEqual((trace["total"], trace["valid"]), (2, 1))
        target = target_rows(bundle, trace, {
            "HV": [.9], "voltage_RMSE_mV": [], "joint_RMSE_mV_K": []})[0]
        self.assertEqual(target["calls_among_hits"], 6)

    def test_mae_and_rmse_are_equal_rate_means(self):
        def channel(residuals):
            return {"observed": [0.] * len(residuals), "predicted": residuals}
        record = {"rates": [
            {"voltage": channel([.003, .004]),
             "cell_temperature": channel([.03, .04])},
            {"voltage": channel([.001, .001, .001]),
             "cell_temperature": channel([.01, .01, .01])},
            {"voltage": channel([.002, .002]),
             "cell_temperature": channel([.02, .02])},
        ]}
        result = error_values(record)
        self.assertAlmostEqual(result["representative_voltage_MAE_mV"], (3.5 + 1. + 2.) / 3)
        self.assertAlmostEqual(result["representative_voltage_RMSE_mV"],
                               ((12.5 ** .5) + 1. + 2.) / 3)
        self.assertAlmostEqual(result["representative_temperature_MAE_K"],
                               (.035 + .01 + .02) / 3)

    def test_missing_usage_cannot_be_treated_as_zero(self):
        no_api = {"API_requests": 0}
        partial = {"API_requests": 2}
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            no_api[key], no_api[key + "_coverage"] = None, 0
            partial[key], partial[key + "_coverage"] = 123, 1
        result = attributed_tokens(no_api, partial)
        self.assertIsNone(result["total_tokens_attributed"])
        self.assertEqual(result["total_tokens_coverage"], 1)
        self.assertEqual(attributed_tokens(no_api, no_api)["total_tokens_attributed"], 0)
        partial["API_requests"] = 1
        self.assertEqual(attributed_tokens(no_api, partial)["total_tokens_attributed"], 123)


if __name__ == "__main__":
    unittest.main()
