"""Recovery costs remain separate from retained scientific observations."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from common import append, digest
from recovery_accounting import accounting, ledger_charges


class RecoveryAccountingTests(unittest.TestCase):
    def test_no_recovery_has_zero_extra_cost(self):
        with TemporaryDirectory() as directory:
            self.assertEqual(accounting(Path(directory), []),
                             {"DFN": 0, "API": 0, "rows": [], "requests": []})

    def test_ledger_charges_verify_hashes_and_keep_failures(self):
        with TemporaryDirectory() as directory:
            path, previous = Path(directory) / "budget.jsonl", None
            for event in (
                {"type": "start"},
                {"type": "begin", "phase": "A01"},
                {"type": "charge", "kind": "API", "event_id": "503-request"},
                {"type": "charge", "kind": "DFN", "event_id": "fallback-solve"},
                {"type": "finish", "success": False},
            ):
                event["previous"] = previous
                event["hash"] = previous = digest(event)
                append(path, event)
            self.assertEqual(ledger_charges(path), {"A01": {"DFN": 1, "API": 1}})
            bad = {"type": "finish", "success": True, "previous": previous, "hash": "tampered"}
            append(path, bad)
            with self.assertRaisesRegex(ValueError, "hash chain"):
                ledger_charges(path)


if __name__ == "__main__":
    unittest.main()
