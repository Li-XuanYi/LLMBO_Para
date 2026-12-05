"""Offline recovery guard tests; no provider requests or simulator imports."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from common import read, write

try:
    import fcntl
except ImportError:
    fcntl = None


@unittest.skipIf(fcntl is None, "Recovery executes on the original Linux server")
class RecoveryTests(unittest.TestCase):
    def test_shared_guard_enforces_cap_before_charging_worker(self):
        from recover import _guard_budget
        with TemporaryDirectory() as temp:
            root = Path(temp)
            write(root / "protocol.json", {"costs": {"DFN_hard_cap": 3, "API_hard_cap": 2}})
            file = root / "recovery-v1/actual-calls.json"
            write(file, {"baseline": {"DFN": 2, "API": 1}, "new_calls": {"DFN": 0, "API": 0}})
            calls = []
            fake = SimpleNamespace(charge=lambda *args: calls.append(args))
            first, second = _guard_budget(fake, root), _guard_budget(fake, root)
            first.charge("API", "a")
            with self.assertRaisesRegex(RuntimeError, "cap reached"):
                second.charge("API", "b")
            second.charge("DFN", "c")
            with self.assertRaisesRegex(RuntimeError, "cap reached"):
                first.charge("DFN", "d")
            self.assertEqual(calls, [("API", "a"), ("DFN", "c")])
            self.assertEqual(read(file)["new_calls"], {"DFN": 1, "API": 1})

    def test_guard_uses_native_supervisor_without_recursive_patch(self):
        import recover
        sentinel = object()
        with patch.object(recover, "native_supervise", return_value=sentinel) as native:
            with patch.object(recover, "_guard_budget", return_value="guarded"):
                self.assertIs(recover.guarded_supervise("spec", "budget", "progress", "root"), sentinel)
                native.assert_called_once_with("spec", "guarded", "progress", "root")


if __name__ == "__main__":
    unittest.main()
