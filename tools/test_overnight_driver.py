from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from run_workshop_build import CapacityGuard, drive, is_clean_capacity_rejection, wait_for_capacity


class CapacityBoundaryTests(unittest.TestCase):
    @patch("run_workshop_build.datetime")
    @patch("run_workshop_build.time.monotonic", return_value=0)
    @patch("run_workshop_build.time.sleep")
    def test_resume_after_wall_clock_deadline_never_rechecks_capacity(self, sleep, clock, dates):
        start = datetime(2026, 10, 21, tzinfo=timezone.utc)
        dates.now.side_effect = [start, start + timedelta(hours=8)]
        guard = Mock()
        with self.assertRaises(TimeoutError):
            wait_for_capacity(guard, 6 * 3600, start + timedelta(hours=6))
        sleep.assert_called_once_with(60)
        guard.ensure_active.assert_not_called()

    @patch("run_workshop_build.CapacityGuard")
    def test_cli_timeout_persists_blocked_journal_without_starting_a_probe(self, guard_type):
        guard_type.return_value.ensure_active.side_effect = subprocess.TimeoutExpired(
            ["az", "account", "get-access-token"], 120
        )
        with tempfile.TemporaryDirectory() as temporary:
            args = SimpleNamespace(
                output=Path(temporary) / "run", tenant="tenant", capacity="capacity",
                workspace="workspace", retry_hours=6, vocabulary=Path(temporary),
                parser_profile=Path(temporary) / "profile.json", sample=Path(temporary),
                rehearse_bootstrap=False,
            )
            self.assertEqual(drive(args), 1)
            state = json.loads((args.output / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["status"], "BLOCKED")
        self.assertEqual(state["events"][-1]["error_class"], "TimeoutExpired")
        self.assertFalse(any(event["event"] == "stage_started" for event in state["events"]))
        self.assertIn("retry_deadline_utc", state)

    def test_only_clean_prejob_capacity_rejections_are_retried(self):
        evidence = {"checks": [
            {"check": "api_error", "http_status": 429, "error_code": "CapacityLimitExceeded"},
            {"check": "cleanup_verified", "remaining_probe_item_count": 0},
        ]}
        self.assertTrue(is_clean_capacity_rejection(evidence))
        evidence["checks"].append({"check": "notebook_job_started"})
        self.assertFalse(is_clean_capacity_rejection(evidence))
        self.assertFalse(is_clean_capacity_rejection({"checks": []}))

    @patch("run_workshop_build.requests.post")
    @patch("run_workshop_build.requests.get")
    def test_active_f8_is_never_cycled_or_scaled(self, get, post):
        guard = object.__new__(CapacityGuard)
        guard.capacity = "00000000-0000-0000-0000-000000000001"
        guard.token = Mock(return_value="technical-test")
        response = Mock()
        response.json.return_value = {"value": [
            {"id": guard.capacity, "sku": "F8", "state": "Active"},
        ]}
        get.return_value = response
        self.assertEqual(guard.ensure_active()["action"], "NONE")
        post.assert_not_called()

    @patch("run_workshop_build.time.sleep")
    @patch("run_workshop_build.requests.post")
    @patch("run_workshop_build.requests.get")
    def test_only_resolved_approved_inactive_capacity_is_resumed(self, get, post, sleep):
        guard = object.__new__(CapacityGuard)
        guard.capacity = "00000000-0000-0000-0000-000000000001"
        guard.token = Mock(return_value="technical-test")
        resource_id = ("/subscriptions/test/resourceGroups/test/providers/"
                       "Microsoft.Fabric/capacities/approved")
        guard.cli = Mock(return_value=[{"id": resource_id, "name": "approved"}])
        inactive = Mock()
        inactive.json.return_value = {"value": [
            {"id": guard.capacity, "sku": "F8", "state": "Inactive", "displayName": "approved"},
        ]}
        active = Mock()
        active.json.return_value = {"value": [
            {"id": guard.capacity, "sku": "F8", "state": "Active", "displayName": "approved"},
        ]}
        get.side_effect = [inactive, active]
        post.return_value = Mock(status_code=202)
        self.assertEqual(guard.ensure_active()["action"], "RESUMED")
        self.assertIn(resource_id + "/resume?", post.call_args.args[0])
        self.assertEqual(post.call_count, 1)

    @patch("run_workshop_build.requests.post")
    @patch("run_workshop_build.requests.get")
    def test_unapproved_sku_never_triggers_a_mutation(self, get, post):
        guard = object.__new__(CapacityGuard)
        guard.capacity = "00000000-0000-0000-0000-000000000001"
        guard.token = Mock(return_value="technical-test")
        response = Mock()
        response.json.return_value = {"value": [
            {"id": guard.capacity, "sku": "F16", "state": "Inactive"},
        ]}
        get.return_value = response
        with self.assertRaises(RuntimeError):
            guard.ensure_active()
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
