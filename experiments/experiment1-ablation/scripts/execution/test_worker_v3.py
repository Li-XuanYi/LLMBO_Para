from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from common import read
from worker_v3 import gateway_attempts, post_with_retries


class TestGatewayRetries(unittest.TestCase):
    def exercise(self, sequence, expected, *, expires=False):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            events, charges = [], []
            store = SimpleNamespace(path=root, append_event=events.append)
            transport = SimpleNamespace(store=store)
            name = "region_preference_electrothermal_request_a"
            payload = {"artifact_task": name, "body": {"request_id": "unchanged"}}
            replies = iter(sequence)

            def native(client, body, *, deadline):
                code = next(replies)
                self.assertIs(body, payload)
                client.store.write_json(f"http/{name}.request.json", {"body": body})
                evidence = {"http_status": code, "http_request_started": True,
                            "reason": "http_error" if code != 200 else None}
                client.last_request_diagnostic = evidence
                client.store.write_json(f"http/{name}.supervision.json", evidence)
                if code != 200:
                    raise ValueError(str(code))
                return {"region": {"kind": "none"}}

            with patch("worker_v3.time.sleep") as sleep:
                if expected[-1] == 200:
                    self.assertEqual(post_with_retries(native, transport, payload, None,
                                                       charges.append), {"region": {"kind": "none"}})
                else:
                    with self.assertRaisesRegex(ValueError, str(expected[-1])):
                        post_with_retries(native, transport, payload, 0 if expires else None, charges.append)
                self.assertEqual([call.args[0] for call in sleep.call_args_list], [3, 8][:len(expected) - 1])
            self.assertIs(transport.store, store)
            self.assertEqual(charges, list(range(2, len(expected) + 1)))
            self.assertEqual([a["http_status"] for a in gateway_attempts(root, payload)], expected)
            self.assertEqual(read(root / "http" / f"{name}.supervision.json")["http_status"], expected[-1])

    def test_gateway_recovery_is_one_logical_response(self):
        self.exercise([502, 504, 200], [502, 504, 200])

    def test_exhaustion_is_one_logical_failure(self):
        self.exercise([502, 503, 504, 200], [502, 503, 504])

    def test_auth_failure_is_not_retried(self):
        self.exercise([401, 200], [401])

    def test_non_gateway_after_gateway_is_not_retried(self):
        self.exercise([504, 400, 200], [504, 400])

    def test_no_retry_after_deadline(self):
        self.exercise([504, 200], [504], expires=True)
