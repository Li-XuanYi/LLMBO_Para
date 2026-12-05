"""No-network checks for cumulative invalid-reply stopping."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from worker import protect_controller


class Controller:
    def __init__(self):
        self.requests = 0
        self.last_request_outcome = None

    def request(self, *, store, invalid=False, http=200):
        ordinal = self.requests
        self.requests += 1
        self.last_request_outcome = {
            "ordinal": ordinal, "status": "failed" if invalid else "received",
            "reason": "protocol_error" if invalid else "response_received", "http_status": http,
        }
        return None if invalid else {"region": {"kind": "none"}}


class GuardTests(unittest.TestCase):
    def test_invalid_count_is_cumulative_and_valid_abstention_is_allowed(self):
        with TemporaryDirectory() as directory:
            store = SimpleNamespace(path=Path(directory))
            controller = protect_controller(Controller())
            for _ in range(5):
                controller.request(store=store, invalid=True)
                controller.request(store=store)
            with self.assertRaisesRegex(RuntimeError, "Six cumulative"):
                controller.request(store=store, invalid=True)
            saved = json.loads((store.path / "provider-validity.json").read_text())
            self.assertEqual(saved["cumulative_invalid"], 6)
            self.assertEqual(saved["request_count"], 11)
            self.assertEqual(len((store.path / "telemetry/llm.jsonl").read_text().splitlines()), 11)

    def test_authentication_and_billing_stop_on_the_first_failure(self):
        for http in (401, 402, 403):
            with self.subTest(http=http), TemporaryDirectory() as directory:
                store = SimpleNamespace(path=Path(directory))
                controller = protect_controller(Controller())
                with self.assertRaisesRegex(RuntimeError, "authentication or billing"):
                    controller.request(store=store, invalid=True, http=http)
                self.assertEqual(controller.requests, 1)


if __name__ == "__main__":
    unittest.main()
