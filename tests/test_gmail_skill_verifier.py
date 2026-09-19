"""Offline verifier regressions; temporary journals only, no live services."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("candidate_verifier_under_test", REPO / "artifacts/engineering-runs/gmail-skill-iteration-20260918/verify_candidate.py")
verifier = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(verifier)


class CandidateVerifierTests(unittest.TestCase):
    def assert_failure_replaces_pass(self, failure=None):
        with tempfile.TemporaryDirectory(prefix="gmail-verifier-test-") as folder:
            run = Path(folder)
            (run / "state.json").write_text('{"status":"LOCAL_CHECKS_PASS"}', encoding="utf-8")
            (run / "mission.json").write_text("invalid json", encoding="utf-8")
            output = io.StringIO()
            with patch.object(verifier, "RUN_DIR", run), contextlib.redirect_stdout(output):
                if failure:
                    with patch.object(verifier, "build_receipt", side_effect=failure):
                        code = verifier.main()
                else:
                    code = verifier.main()
            self.assertNotEqual(0, code)
            state = json.loads((run / "state.json").read_text(encoding="utf-8"))
            self.assertEqual("VERIFY_FAILED", state["status"])
            receipt_path = run / state["latest_receipt"]["receipt"]
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            self.assertEqual("VERIFY_FAILED", receipt["status"])
            self.assertEqual(verifier.sha256(receipt_path), state["latest_receipt"]["sha256"])
            self.assertEqual(1, len((run / "events.jsonl").read_text(encoding="utf-8").splitlines()))
            self.assertNotIn("synthetic-private-payload", receipt_path.read_text(encoding="utf-8") + output.getvalue())

    def test_invalid_mission_does_not_leave_stale_pass(self):
        self.assert_failure_replaces_pass()

    def test_decoding_failure_does_not_leave_stale_pass_or_echo_input(self):
        self.assert_failure_replaces_pass(UnicodeError("synthetic-private-payload"))

    def test_hashing_failure_does_not_leave_stale_pass_or_echo_input(self):
        self.assert_failure_replaces_pass(OSError("synthetic-private-payload"))

    def test_preserved_hashes_and_baseline_authority_are_bound(self):
        with tempfile.TemporaryDirectory(prefix="gmail-verifier-test-") as folder:
            root = Path(folder)
            (root / "runtime.py").write_text("# invented runtime", encoding="utf-8")
            config = root / ".codex/automations/invented/automation.toml"
            config.parent.mkdir(parents=True)
            config.write_text("# invented config", encoding="utf-8")
            mission = {"baseline": {"preserved_sha256": {"runtime.py": verifier.sha256(root / "runtime.py")},
                                    "automation_id": "invented", "automation_sha256": verifier.sha256(config)}}
            (root / "mission.json").write_text(json.dumps(mission), encoding="utf-8")
            def fake_command(argv):
                return {"argv": argv, "exit_code": 0, "output": "Ran 1 test\nOK"}
            with patch.object(verifier, "RUN_DIR", root), patch.object(verifier, "REPO", root), \
                 patch.object(verifier.Path, "home", return_value=root), \
                 patch.object(verifier, "package_hashes", return_value={"invented": "hash"}), \
                 patch.object(verifier, "package_checks", return_value={"exit_code": 0}), \
                 patch.object(verifier, "command", side_effect=fake_command):
                receipt = verifier.build_receipt()
            self.assertEqual("LOCAL_CHECKS_PASS", receipt["status"])
            self.assertEqual(verifier.sha256(root / "mission.json"), receipt["baseline_authority_sha256"])
            for record in receipt["preserved_hashes"].values():
                self.assertEqual(record["expected"], record["actual"])
            self.assertEqual({"runtime.py", "automation_configuration"}, set(receipt["preserved_hashes"]))


if __name__ == "__main__":
    unittest.main()
