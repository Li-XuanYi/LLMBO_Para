"""Failed runs must be preserved without becoming completed comparison data."""
from pathlib import Path
import tarfile
import tempfile
import unittest

from common import SEEDS, read, write
from pack_results import pack


class FailedEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.parent = Path(self.temp.name)
        self.root = self.parent / "formal-fixture"
        self.root.mkdir()
        for name in ("execution-code", "preflight"):
            (self.root / name).mkdir()
        write(self.root / "protocol.json", {"fixture": True})
        write(self.root / "base-config.json", {"fixture": True})
        write(self.root / "status.json", {"status": "failed_preserved", "PID": None})
        write(self.root / "STOP.json", {"reason": "six invalid replies"})
        write(self.root / f"s{SEEDS[0]}/result.json",
              {"status": "failed_preserved", "arms": {"A00": {}}})
        write(self.parent / "private/api.json", {"fixture": "outside archive scope"})

    def test_failed_evidence_includes_incomplete_seed_and_stop_reason(self):
        target = self.parent / "failed.tar.gz"
        pack(self.root, target, failed_evidence=True)
        manifest = read(target.with_suffix(".gz.manifest.json"))
        self.assertTrue(manifest["failed_evidence"])
        self.assertEqual(manifest["campaign_status"], "failed_preserved")
        with tarfile.open(target) as archive:
            names = archive.getnames()
        self.assertIn(f"formal-fixture/s{SEEDS[0]}/result.json", names)
        self.assertIn("formal-fixture/STOP.json", names)
        self.assertTrue(all("private" not in name for name in names))

    def test_failed_campaign_cannot_be_packaged_as_final_results(self):
        with self.assertRaises(ValueError):
            pack(self.root, self.parent / "final.tar.gz")

    def test_active_seed_cannot_be_packaged_as_terminal_failure(self):
        write(self.root / f"s{SEEDS[0]}/result.json",
              {"status": "running", "arms": {}})
        with self.assertRaises(ValueError):
            pack(self.root, self.parent / "active.tar.gz", failed_evidence=True)


if __name__ == "__main__":
    unittest.main()
