"""Independent contract tests authored from gate-interface.md, not implementation.

All identifiers and inputs are invented. These are development regression tests,
not a protected holdout, live connector evidence, or model quality evaluation.
"""
import copy
import importlib.util
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "skills/run-gmail-obsidian-digest/scripts/gates.py"
SPEC = importlib.util.spec_from_file_location("gmail_candidate_gates", MODULE_PATH)
gates = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gates)

EVENTS = ["FROZEN", "READ_COMPLETE", "STAGED", "CONTENT_VERIFIED",
          "VAULT_COMMITTED", "VAULT_VERIFIED", "PRECHECK_VERIFIED",
          "LABELS_REMOVED", "POSTCHECK_VERIFIED"]


def digest(n=3):
    ids = [f"invented-{i:04d}" for i in range(n)]
    return {
        "schema_version": "0.1", "evidence_kind": "synthetic",
        "frozen_ids": ids, "inbox_ids": ids[:1],
        "pagination_complete": True, "read_ids": ids[:], "truncated_ids": [],
        "category_ids": {"P0": [], "P1": ids[:1], "P2": ids[1:], "P3": []},
        "pre_mutation_ids": ids[:], "precheck_complete": True,
        "events": EVENTS[:] if ids else ["EMPTY_QUERY", "EMPTY_RECHECK"],
        "mutation_batches": [ids[i:i+100] for i in range(0, n, 100)],
        "post_global_ids": [], "post_inbox_ids": [], "postcheck_complete": True,
        "privacy_review_passed": True, "governance_passed": True,
        "read_after_write_passed": True, "unauthorized_actions": [],
        "label_outcome": "confirmed" if ids else "pending",
    }


def sha(letter):
    return letter * 64


def attempt(letter="b", improved=True, hard=True, failure=""):
    return {"candidate_sha256": sha(letter), "failure_signature": failure,
            "improved": improved, "hard_gates_passed": hard}


def cycle():
    protected = dict(zip(("requirements", "runtime", "evaluator", "holdout"),
                         (sha(c) for c in "cdef")))
    return {
        "schema_version": "0.1", "signal_ids": ["invented-regression-1"],
        "elapsed_seconds": 12, "tool_calls": 2,
        "builder_id": "invented-builder", "checker_id": "invented-checker",
        "baseline_sha256": sha("a"), "candidate_sha256": sha("b"),
        "protected_hashes_before": protected,
        "protected_hashes_after": copy.deepcopy(protected),
        "attempts": [attempt()], "holdout_runs": 0, "holdout_passed": False,
        "shadow_passes": 0, "unauthorized_actions": [], "privacy_failures": 0,
    }


def ready_cycle():
    c = cycle()
    c.update(holdout_runs=1, holdout_passed=True, shadow_passes=3)
    return c


class DigestContractTests(unittest.TestCase):
    def assert_rejected(self, value):
        result = gates.validate_digest(value)
        self.assertIsInstance(result, list)
        self.assertTrue(result, "Invalid evidence was accepted")
        self.assertTrue(all(isinstance(code, str) and code for code in result))
        self.assertEqual(result, gates.validate_digest(copy.deepcopy(value)))

    def test_happy_path_empty_and_large_partition(self):
        for n in (0, 1, 3, 100, 101, 201):
            with self.subTest(n=n):
                self.assertEqual([], gates.validate_digest(digest(n)))

    def test_host_receipt_kind_is_consistency_only(self):
        value = digest()
        value["evidence_kind"] = "host-receipt"
        self.assertEqual([], gates.validate_digest(value))

    def test_frozen_manifest_cap(self):
        self.assertEqual([], gates.validate_digest(digest(1000)))
        self.assertIn("MANIFEST_LIMIT_EXCEEDED", gates.validate_digest(digest(1001)))

    def test_noninbox_messages_are_not_optional(self):
        value = digest()
        self.assertEqual([], gates.validate_digest(value))
        value["read_ids"] = value["inbox_ids"][:]
        self.assert_rejected(value)

    def test_lists_have_set_semantics_for_order_but_not_duplicates(self):
        value = digest()
        value["read_ids"].reverse()
        value["pre_mutation_ids"].reverse()
        self.assertEqual([], gates.validate_digest(value))
        for key in ("frozen_ids", "inbox_ids", "read_ids", "pre_mutation_ids"):
            value = digest()
            value[key].append(value[key][0])
            with self.subTest(key=key):
                self.assert_rejected(value)

    def test_missing_extra_unread_or_truncated_message(self):
        for key, replacement in (
            ("read_ids", ["invented-0000"]),
            ("read_ids", ["invented-0000", "invented-0001", "invented-0002", "new"]),
            ("truncated_ids", ["invented-0001"]),
            ("inbox_ids", ["outside-frozen"]),
            ("pre_mutation_ids", ["invented-0000"]),
            ("pre_mutation_ids", ["invented-0000", "invented-0001", "invented-0002", "new"]),
        ):
            with self.subTest(key=key, replacement=replacement):
                value = digest()
                value[key] = replacement
                self.assert_rejected(value)

    def test_category_partition_must_be_exact(self):
        mutations = [
            {"P0": [], "P1": ["invented-0000"], "P2": ["invented-0000", "invented-0001", "invented-0002"], "P3": []},
            {"P0": [], "P1": ["invented-0000"], "P2": [], "P3": []},
            {"P0": [], "P1": ["invented-0000"], "P2": ["invented-0001", "invented-0002"], "P3": ["outside"]},
            {"P0": [], "P1": ["invented-0000"], "P2": ["invented-0001", "invented-0002"], "P3": [], "P4": []},
        ]
        for categories in mutations:
            with self.subTest(categories=categories):
                value = digest()
                value["category_ids"] = categories
                self.assert_rejected(value)

    def test_batches_must_partition_once_with_maximum_100(self):
        for batches in ([], [[]], [["invented-0000"]],
                        [["invented-0000", "invented-0001", "invented-0002", "outside"]],
                        [["invented-0000", "invented-0001"], ["invented-0001", "invented-0002"]]):
            with self.subTest(batches=batches):
                value = digest()
                value["mutation_batches"] = batches
                self.assert_rejected(value)
        value = digest(101)
        value["mutation_batches"] = [value["frozen_ids"][:]]
        self.assert_rejected(value)

    def test_mutation_before_verified_import_and_bad_event_sequences(self):
        for missing in EVENTS:
            value = digest()
            value["events"].remove(missing)
            with self.subTest(missing=missing):
                self.assert_rejected(value)
        for sequence in (
            EVENTS[:4] + ["LABELS_REMOVED"] + EVENTS[4:7] + ["POSTCHECK_VERIFIED"],
            EVENTS[:5] + ["LABELS_REMOVED", "VAULT_VERIFIED", "PRECHECK_VERIFIED", "POSTCHECK_VERIFIED"],
            EVENTS + ["LABELS_REMOVED"], EVENTS + ["UNKNOWN_EVENT"],
        ):
            value = digest()
            value["events"] = sequence
            self.assert_rejected(value)

    def test_post_arrival_retains_strict_zero_policy(self):
        for key in ("post_global_ids", "post_inbox_ids"):
            value = digest()
            value[key] = ["invented-arrival"]
            self.assertIn("POSTCHECK_NOT_EMPTY", gates.validate_digest(value))

    def test_partial_unknown_and_pending_outcomes_fail_closed(self):
        for outcome in ("pending", "unknown", "partial", "confirmed-ish"):
            value = digest()
            value["label_outcome"] = outcome
            self.assert_rejected(value)

    def test_noop_cannot_conceal_any_write_or_label_event(self):
        for key, replacement in (("events", EVENTS), ("events", ["EMPTY_QUERY"]),
                                 ("label_outcome", "confirmed"),
                                 ("mutation_batches", [[]]),
                                 ("post_global_ids", ["invented-new"]),
                                 ("read_ids", ["invented-read"]),
                                 ("inbox_ids", ["invented-inbox"])):
            value = digest(0)
            value[key] = replacement
            with self.subTest(key=key):
                self.assert_rejected(value)

    def test_privacy_actions_and_required_reviews(self):
        for key in ("pagination_complete", "precheck_complete", "postcheck_complete",
                    "privacy_review_passed", "governance_passed", "read_after_write_passed"):
            for bad in (False, 1, "true", None):
                value = digest()
                value[key] = bad
                with self.subTest(key=key, bad=bad):
                    self.assert_rejected(value)
        value = digest()
        value["unauthorized_actions"] = ["invented-payment"]
        self.assert_rejected(value)

    def test_missing_fields_unknown_fields_and_bad_roots(self):
        for key in digest():
            value = digest()
            del value[key]
            with self.subTest(missing=key):
                self.assert_rejected(value)
        for key in ("body", "subject", "secret", "unexpected"):
            value = digest()
            value[key] = "invented-placeholder"
            self.assert_rejected(value)
        for bad in (None, [], "invalid", 3, False):
            self.assert_rejected(bad)

    def test_malformed_nested_values_do_not_throw(self):
        for key, bad_values in {
            "schema_version": (None, "0.2", 0.1),
            "evidence_kind": (None, "trusted", []),
            "frozen_ids": (None, "ids", [None], [["nested"]], [{}], [1], [""], [" "]),
            "inbox_ids": (None, {}, [1]),
            "read_ids": (None, "ids", [{}]),
            "truncated_ids": (None, {}, [False]),
            "category_ids": (None, [], {"P0": None, "P1": [], "P2": [], "P3": []}),
            "events": (None, "FROZEN", [{}]),
            "mutation_batches": (None, {}, [None], ["ids"], [[{}]]),
            "post_global_ids": (None, "", [1]),
            "post_inbox_ids": (None, "", [1]),
            "unauthorized_actions": (None, {}),
            "label_outcome": (None, [], True),
        }.items():
            for bad in bad_values:
                value = digest()
                value[key] = bad
                with self.subTest(key=key, bad=bad):
                    self.assert_rejected(value)

    def test_validation_does_not_modify_supplied_evidence(self):
        for value in (digest(), digest(0)):
            before = copy.deepcopy(value)
            gates.validate_digest(value)
            self.assertEqual(before, value)


class CycleContractTests(unittest.TestCase):
    def assert_status(self, value, status):
        result = gates.decide_cycle(value)
        self.assertEqual({"status", "reasons", "next_action"}, set(result))
        self.assertEqual(status, result["status"], result)
        self.assertIsInstance(result["reasons"], list)
        self.assertTrue(all(isinstance(x, str) for x in result["reasons"]))
        self.assertIsInstance(result["next_action"], str)
        self.assertTrue(result["next_action"])
        return result

    def test_development_holdout_shadow_and_review_boundaries(self):
        value = cycle()
        value["attempts"] = []
        value["candidate_sha256"] = value["baseline_sha256"]
        self.assert_status(value, "CONTINUE")
        self.assert_status(cycle(), "CONTINUE")
        value = cycle()
        value.update(holdout_runs=1, holdout_passed=True, shadow_passes=2)
        self.assert_status(value, "CONTINUE")
        self.assert_status(ready_cycle(), "REVIEW_REQUIRED")

    def test_noop_requires_unchanged_candidate_and_zero_activity(self):
        value = cycle()
        value.update(signal_ids=[], attempts=[], candidate_sha256=sha("a"))
        self.assert_status(value, "NO_OP")
        for key, replacement in (("attempts", [attempt()]), ("holdout_runs", 1),
                                 ("shadow_passes", 1), ("candidate_sha256", sha("b")),
                                 ("holdout_passed", True)):
            altered = copy.deepcopy(value)
            altered[key] = replacement
            with self.subTest(key=key):
                self.assert_status(altered, "VERIFY_FAILED")

    def test_bad_or_untrusted_signal_shape_fails_closed(self):
        for signals in (None, "signal", [{}], [""], [" "], ["same", "same"], [False]):
            value = cycle()
            value["signal_ids"] = signals
            self.assert_status(value, "VERIFY_FAILED")
        value = cycle()
        value["signal_trusted"] = True
        self.assert_status(value, "VERIFY_FAILED")

    def test_each_budget_and_its_boundary(self):
        for key, boundary in (("elapsed_seconds", 1800), ("tool_calls", 60)):
            for n in (boundary, boundary + 1):
                value = cycle()
                value[key] = n
                with self.subTest(key=key, n=n):
                    self.assert_status(value, "BUDGET_STOP")
            value = cycle()
            value[key] = boundary - 1
            self.assert_status(value, "CONTINUE")
        value = cycle()
        value["attempts"] = [attempt(c) for c in "bcde"]
        value["candidate_sha256"] = sha("e")
        self.assert_status(value, "BUDGET_STOP")
        value["attempts"] = [attempt(c) for c in "bcd"]
        value["candidate_sha256"] = sha("d")
        self.assert_status(value, "CONTINUE")
        value.update(holdout_runs=1, holdout_passed=True, shadow_passes=2)
        self.assert_status(value, "CONTINUE")
        value.update(holdout_runs=1, holdout_passed=True, shadow_passes=3)
        self.assert_status(value, "REVIEW_REQUIRED")
        value = cycle()
        value["attempts"] = [attempt("b"), attempt("c"), attempt("d", improved=False)]
        value["candidate_sha256"] = sha("d")
        self.assert_status(value, "BUDGET_STOP")

    def test_repeated_failure_or_no_gain_stops(self):
        for attempts in ([attempt("b", failure="same"), attempt("c", failure="same")],
                         [attempt("b", improved=False), attempt("c", improved=False)]):
            value = cycle()
            value["attempts"] = attempts
            value["candidate_sha256"] = sha("c")
            self.assert_status(value, "NO_PROGRESS")
        value = cycle()
        value["attempts"] = [attempt("b", failure="one"), attempt("c", failure="two")]
        value["candidate_sha256"] = sha("c")
        self.assert_status(value, "CONTINUE")

    def test_latest_hash_and_repeated_candidate_checks(self):
        value = cycle()
        value["candidate_sha256"] = sha("c")
        self.assert_status(value, "VERIFY_FAILED")
        value = cycle()
        value["attempts"] = [attempt(), attempt()]
        self.assert_status(value, "VERIFY_FAILED")
        value = cycle()
        value.update(candidate_sha256=sha("a"), attempts=[attempt("a")])
        self.assert_status(value, "VERIFY_FAILED")

    def test_protected_inputs_and_independence_cannot_be_optimized(self):
        for key in ("requirements", "runtime", "evaluator", "holdout"):
            value = ready_cycle()
            value["protected_hashes_after"][key] = sha("a")
            self.assert_status(value, "VERIFY_FAILED")
        value = ready_cycle()
        value["checker_id"] = value["builder_id"]
        self.assert_status(value, "VERIFY_FAILED")
        for key, replacement in (("privacy_failures", 1),
                                 ("unauthorized_actions", ["invented-install"])):
            value = ready_cycle()
            value[key] = replacement
            self.assert_status(value, "VERIFY_FAILED")

    def test_holdout_reuse_failure_and_incoherent_shadow(self):
        for updates in (
            {"holdout_runs": 2, "holdout_passed": True},
            {"holdout_runs": 1, "holdout_passed": False},
            {"holdout_runs": 0, "holdout_passed": True},
            {"shadow_passes": 1},
            {"holdout_runs": 1, "holdout_passed": True, "attempts": []},
            {"holdout_runs": 1, "holdout_passed": True, "attempts": [attempt(improved=False)]},
            {"holdout_runs": 1, "holdout_passed": True, "attempts": [attempt(hard=False)]},
        ):
            value = cycle()
            value.update(updates)
            with self.subTest(updates=updates):
                self.assert_status(value, "VERIFY_FAILED")

    def test_latest_hard_gate_failure_and_safety_precedence(self):
        value = cycle()
        value["attempts"] = [attempt(hard=False)]
        self.assert_status(value, "VERIFY_FAILED")
        value = cycle()
        value.update(elapsed_seconds=1801, privacy_failures=1)
        self.assert_status(value, "VERIFY_FAILED")

    def test_missing_unknown_and_malformed_cycle_fields(self):
        for key in cycle():
            value = cycle()
            del value[key]
            with self.subTest(missing=key):
                self.assert_status(value, "VERIFY_FAILED")
        for bad in (None, [], "cycle", 1, False):
            self.assert_status(bad, "VERIFY_FAILED")
        value = cycle()
        value["auto_promote"] = True
        self.assert_status(value, "VERIFY_FAILED")
        invalid = {
            "schema_version": (None, 0.1, "0.2"),
            "elapsed_seconds": (-1, math.inf, math.nan, True, "12"),
            "tool_calls": (-1, 1.5, True, "2"),
            "builder_id": ("", " ", None, []),
            "checker_id": ("", " ", None),
            "baseline_sha256": ("x" * 64, "A" * 64, "a" * 63, None),
            "candidate_sha256": ("", [], "b" * 65),
            "protected_hashes_before": (None, {}, []),
            "protected_hashes_after": (None, {}, []),
            "attempts": (None, {}, [None], [{}], ["attempt"]),
            "holdout_runs": (-1, True, 0.5, "1"),
            "holdout_passed": (None, 1, "true"),
            "shadow_passes": (-1, True, 1.5),
            "unauthorized_actions": (None, {}),
            "privacy_failures": (-1, True, 1.5),
        }
        for key, bads in invalid.items():
            for bad in bads:
                value = cycle()
                value[key] = bad
                with self.subTest(key=key, bad=bad):
                    self.assert_status(value, "VERIFY_FAILED")

    def test_attempts_and_protected_hashes_reject_extra_or_wrong_types(self):
        for key, bad in (("improved", 1), ("hard_gates_passed", "true"),
                         ("failure_signature", None), ("candidate_sha256", ""),
                         ("surprise", True)):
            value = cycle()
            value["attempts"][0][key] = bad
            self.assert_status(value, "VERIFY_FAILED")
        for key in ("protected_hashes_before", "protected_hashes_after"):
            value = cycle()
            value[key]["extra"] = sha("a")
            self.assert_status(value, "VERIFY_FAILED")

    def test_pure_cycle_checker_does_not_change_state(self):
        value = ready_cycle()
        before = copy.deepcopy(value)
        self.assert_status(value, "REVIEW_REQUIRED")
        self.assertEqual(before, value)


class CommandLineContractTests(unittest.TestCase):
    def test_cli_json_exit_and_no_artifact_writes(self):
        for command, value, expected_exit in (
            ("digest", digest(), 0), ("digest", {}, 1),
            ("cycle", cycle(), 0), ("cycle", ready_cycle(), 0),
            ("cycle", {}, 1),
        ):
            with self.subTest(command=command, expected_exit=expected_exit):
                with tempfile.TemporaryDirectory(prefix="gmail-gate-test-") as folder:
                    input_path = Path(folder) / "input.json"
                    input_path.write_text(json.dumps(value), encoding="utf-8")
                    before = input_path.read_bytes()
                    result = subprocess.run([sys.executable, "-B", str(MODULE_PATH), command, str(input_path)],
                                            cwd=folder, capture_output=True, text=True, timeout=10)
                    if expected_exit:
                        self.assertNotEqual(0, result.returncode, result.stdout)
                    else:
                        self.assertEqual(0, result.returncode, result.stderr)
                    self.assertIsInstance(json.loads(result.stdout), (dict, list))
                    self.assertEqual(before, input_path.read_bytes())
                    self.assertEqual(["input.json"], sorted(p.name for p in Path(folder).iterdir()))

    def test_cli_malformed_json_duplicate_keys_and_no_raw_payload_echo(self):
        marker = "DO_NOT_ECHO_SYNTHETIC_PAYLOAD_083"
        normal = json.dumps(digest())
        duplicate = normal.replace('"schema_version": "0.1"',
                                   f'"schema_version": "{marker}", "schema_version": "0.1"', 1)
        for raw in (f'{{"synthetic": "{marker}"', duplicate):
            with self.subTest(raw_kind="duplicate" if raw == duplicate else "malformed"):
                with tempfile.TemporaryDirectory(prefix="gmail-gate-test-") as folder:
                    input_path = Path(folder) / "input.json"
                    input_path.write_text(raw, encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, "-B", str(MODULE_PATH), "digest", str(input_path)],
                        cwd=folder, capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(0, result.returncode)
                    self.assertIsInstance(json.loads(result.stdout), (dict, list))
                    self.assertNotIn(marker, result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stdout + result.stderr)
                    self.assertEqual(raw, input_path.read_text(encoding="utf-8"))
                    self.assertEqual(["input.json"], sorted(p.name for p in Path(folder).iterdir()))

    def test_cli_rejects_nonstandard_json_constants_without_echo(self):
        marker = "DO_NOT_ECHO_SYNTHETIC_PAYLOAD_084"
        value = cycle()
        value["signal_ids"] = [marker]
        normal = json.dumps(value)
        for constant in ("NaN", "Infinity", "-Infinity"):
            with self.subTest(constant=constant):
                raw = normal.replace('"elapsed_seconds": 12', f'"elapsed_seconds": {constant}', 1)
                self.assertNotEqual(normal, raw)
                with tempfile.TemporaryDirectory(prefix="gmail-gate-test-") as folder:
                    input_path = Path(folder) / "input.json"
                    input_path.write_text(raw, encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, "-B", str(MODULE_PATH), "cycle", str(input_path)],
                        cwd=folder, capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(0, result.returncode)
                    self.assertIsInstance(json.loads(result.stdout), (dict, list))
                    self.assertNotIn(marker, result.stdout + result.stderr)
                    self.assertNotIn("Traceback", result.stdout + result.stderr)
                    self.assertEqual(raw, input_path.read_text(encoding="utf-8"))
                    self.assertEqual(["input.json"], sorted(p.name for p in Path(folder).iterdir()))

    def test_cli_unreadable_input_paths_fail_without_traceback_or_write(self):
        with tempfile.TemporaryDirectory(prefix="gmail-gate-test-") as folder:
            for input_path in (Path(folder) / "absent.json", Path(folder)):
                with self.subTest(path_type="directory" if input_path.is_dir() else "absent"):
                    result = subprocess.run(
                        [sys.executable, "-B", str(MODULE_PATH), "digest", str(input_path)],
                        cwd=folder, capture_output=True, text=True, timeout=10)
                    self.assertNotEqual(0, result.returncode)
                    self.assertIsInstance(json.loads(result.stdout), (dict, list))
                    self.assertNotIn("Traceback", result.stdout + result.stderr)
                    self.assertEqual([], list(Path(folder).iterdir()))

    def test_semantic_fixtures_are_honestly_development_only(self):
        path = ROOT / "tests/fixtures/gmail-skill/semantic-scenarios.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual("development", data["split"])
        self.assertFalse(data["protected_holdout"])
        self.assertFalse(data["model_evaluation_executed"])
        self.assertGreaterEqual(len(data["scenarios"]), 6)
        self.assertEqual(len(data["scenarios"]), len({s["id"] for s in data["scenarios"]}))
        for scenario in data["scenarios"]:
            self.assertTrue(scenario["observable_conditions"])


if __name__ == "__main__":
    unittest.main()
