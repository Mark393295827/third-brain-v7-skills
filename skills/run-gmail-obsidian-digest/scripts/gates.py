"""Read-only, stdlib-only checks for Gmail digest and improvement evidence.

PASS means supplied evidence is internally consistent, not that any live Gmail
or Vault operation happened. This module does not authenticate host receipts,
detect secrets hidden inside an opaque ID, execute transitions, or grant install
authority. The host must retain authenticated cumulative state, including the
candidate associated with the single holdout run. Resetting counters or replacing
that association cannot be detected from one snapshot. Cost comparisons belong
after hard gates; no cost input can waive a gate here.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import sys


SCHEMA_VERSION = "0.1"
MAX_ATTEMPTS = 3
MAX_SECONDS = 1800
MAX_TOOL_CALLS = 60
MAX_FROZEN_IDS = 1000
MAX_INPUT_BYTES = 8 * 1024 * 1024
EVIDENCE_SCOPE = "Supplied evidence consistency only; no live authenticity or installation authorization."

DIGEST_FIELDS = frozenset({
    "schema_version", "evidence_kind", "frozen_ids", "inbox_ids",
    "pagination_complete", "read_ids", "truncated_ids", "category_ids",
    "pre_mutation_ids", "precheck_complete", "events", "mutation_batches",
    "post_global_ids", "post_inbox_ids", "postcheck_complete",
    "privacy_review_passed", "governance_passed", "read_after_write_passed",
    "unauthorized_actions", "label_outcome",
})
CYCLE_FIELDS = frozenset({
    "schema_version", "signal_ids", "elapsed_seconds", "tool_calls",
    "builder_id", "checker_id", "baseline_sha256", "candidate_sha256",
    "protected_hashes_before", "protected_hashes_after", "attempts",
    "holdout_runs", "holdout_passed", "shadow_passes", "unauthorized_actions",
    "privacy_failures",
})
ATTEMPT_FIELDS = frozenset({
    "candidate_sha256", "failure_signature", "improved", "hard_gates_passed",
})
PROTECTED_FIELDS = frozenset({"requirements", "runtime", "evaluator", "holdout"})
CATEGORIES = ("P0", "P1", "P2", "P3")
DIGEST_ID_FIELDS = (
    "frozen_ids", "inbox_ids", "read_ids", "truncated_ids",
    "pre_mutation_ids", "post_global_ids", "post_inbox_ids",
)
DIGEST_BOOLEAN_FIELDS = (
    "pagination_complete", "precheck_complete", "postcheck_complete",
    "privacy_review_passed", "governance_passed", "read_after_write_passed",
)
FINAL_EVENTS = [
    "FROZEN", "READ_COMPLETE", "STAGED", "CONTENT_VERIFIED",
    "VAULT_COMMITTED", "VAULT_VERIFIED", "PRECHECK_VERIFIED",
    "LABELS_REMOVED", "POSTCHECK_VERIFIED",
]
EMPTY_EVENTS = ["EMPTY_QUERY", "EMPTY_RECHECK"]
_SHA256 = re.compile(r"[0-9a-f]{64}")


def _nonempty_string(value: object) -> bool:
    return type(value) is str and bool(value.strip())


def _strings(value: object) -> bool:
    return type(value) is list and all(_nonempty_string(item) for item in value)


def _nonnegative_integer(value: object) -> bool:
    return type(value) is int and value >= 0


def _nonnegative_number(value: object) -> bool:
    # Avoid coercing arbitrary-sized integers to float (which can overflow).
    return (type(value) is int and value >= 0) or (
        type(value) is float and math.isfinite(value) and value >= 0
    )


def _hash(value: object) -> bool:
    return type(value) is str and _SHA256.fullmatch(value) is not None


def _exact_fields(value: object, fields: frozenset[str]) -> bool:
    return type(value) is dict and value.keys() == fields


def _unique(value: list[str]) -> bool:
    return len(value) == len(set(value))


def _deduplicate(reasons: list[str]) -> list[str]:
    return list(dict.fromkeys(reasons))


def _digest_schema(evidence: object) -> list[str]:
    if type(evidence) is not dict:
        return ["SCHEMA_NOT_OBJECT"]
    if not _exact_fields(evidence, DIGEST_FIELDS):
        return ["SCHEMA_FIELDS"]
    errors = []
    if type(evidence["schema_version"]) is not str or evidence["schema_version"] != SCHEMA_VERSION:
        errors.append("SCHEMA_VERSION")
    if type(evidence["evidence_kind"]) is not str or evidence["evidence_kind"] not in ("synthetic", "host-receipt"):
        errors.append("EVIDENCE_KIND")
    for field in DIGEST_ID_FIELDS:
        if not _strings(evidence[field]):
            errors.append("TYPE:" + field)
    for field in DIGEST_BOOLEAN_FIELDS:
        if type(evidence[field]) is not bool:
            errors.append("TYPE:" + field)
    for field in ("events", "unauthorized_actions"):
        if not _strings(evidence[field]):
            errors.append("TYPE:" + field)
    categories = evidence["category_ids"]
    if not _exact_fields(categories, frozenset(CATEGORIES)):
        errors.append("CATEGORY_SCHEMA")
    else:
        for category in CATEGORIES:
            if not _strings(categories[category]):
                errors.append("TYPE:category_ids." + category)
    batches = evidence["mutation_batches"]
    if type(batches) is not list or not all(_strings(batch) for batch in batches):
        errors.append("BATCH_SCHEMA")
    if type(evidence["label_outcome"]) is not str or evidence["label_outcome"] not in ("confirmed", "pending", "unknown"):
        errors.append("LABEL_OUTCOME_SCHEMA")
    return errors


def validate_digest(evidence: dict) -> list[str]:
    """Return stable reason codes, or [] for evidence consistency only.

    The exact final event sequence is required. Empty runs have a separate
    no-write/no-label sequence. Input is never changed and no I/O is performed.
    """
    errors = _digest_schema(evidence)
    if errors:
        return errors
    if len(evidence["frozen_ids"]) > MAX_FROZEN_IDS:
        errors.append("MANIFEST_LIMIT_EXCEEDED")
    for field in DIGEST_ID_FIELDS:
        if not _unique(evidence[field]):
            errors.append("DUPLICATE_IDS:" + field)
    flag_codes = {
        "pagination_complete": "PAGINATION_INCOMPLETE",
        "precheck_complete": "PRECHECK_INCOMPLETE",
        "postcheck_complete": "POSTCHECK_INCOMPLETE",
        "privacy_review_passed": "PRIVACY_REVIEW_FAILED",
        "governance_passed": "GOVERNANCE_FAILED",
        "read_after_write_passed": "READ_AFTER_WRITE_FAILED",
    }
    for field, code in flag_codes.items():
        if not evidence[field]:
            errors.append(code)
    if evidence["unauthorized_actions"]:
        errors.append("UNAUTHORIZED_ACTIONS")
    if evidence["post_global_ids"] or evidence["post_inbox_ids"]:
        errors.append("POSTCHECK_NOT_EMPTY")

    frozen = set(evidence["frozen_ids"])
    categories = [item for category in CATEGORIES for item in evidence["category_ids"][category]]
    batches = evidence["mutation_batches"]
    mutated = [item for batch in batches for item in batch]
    if not frozen:
        if any(evidence[field] for field in DIGEST_ID_FIELDS) or categories or batches:
            errors.append("EMPTY_RUN_INCONSISTENT")
        if evidence["events"] != EMPTY_EVENTS:
            errors.append("EMPTY_EVENT_SEQUENCE")
        if evidence["label_outcome"] != "pending":
            errors.append("EMPTY_LABEL_OUTCOME")
        return _deduplicate(errors)

    if not set(evidence["inbox_ids"]).issubset(frozen):
        errors.append("INBOX_NOT_SUBSET")
    if set(evidence["read_ids"]) != frozen:
        errors.append("READ_MANIFEST_MISMATCH")
    if evidence["truncated_ids"]:
        errors.append("TRUNCATED_READS")
    if not _unique(categories) or set(categories) != frozen:
        errors.append("CATEGORY_PARTITION_MISMATCH")
    if set(evidence["pre_mutation_ids"]) != frozen:
        errors.append("PRE_MUTATION_MANIFEST_MISMATCH")
    if evidence["events"] != FINAL_EVENTS:
        errors.append("EVENT_SEQUENCE")
    if any(not batch or len(batch) > 100 for batch in batches):
        errors.append("BATCH_SIZE")
    if not _unique(mutated) or set(mutated) != frozen:
        errors.append("MUTATION_PARTITION_MISMATCH")
    if evidence["label_outcome"] != "confirmed":
        errors.append("LABEL_OUTCOME_UNCONFIRMED")
    return _deduplicate(errors)


def _cycle_schema(cycle: object) -> list[str]:
    if type(cycle) is not dict:
        return ["SCHEMA_NOT_OBJECT"]
    if not _exact_fields(cycle, CYCLE_FIELDS):
        return ["SCHEMA_FIELDS"]
    errors = []
    if type(cycle["schema_version"]) is not str or cycle["schema_version"] != SCHEMA_VERSION:
        errors.append("SCHEMA_VERSION")
    for field in ("signal_ids", "unauthorized_actions"):
        if not _strings(cycle[field]):
            errors.append("TYPE:" + field)
    for field in ("builder_id", "checker_id"):
        if not _nonempty_string(cycle[field]):
            errors.append("TYPE:" + field)
    for field in ("baseline_sha256", "candidate_sha256"):
        if not _hash(cycle[field]):
            errors.append("TYPE:" + field)
    if not _nonnegative_number(cycle["elapsed_seconds"]):
        errors.append("TYPE:elapsed_seconds")
    for field in ("tool_calls", "shadow_passes", "privacy_failures"):
        if not _nonnegative_integer(cycle[field]):
            errors.append("TYPE:" + field)
    if not _nonnegative_integer(cycle["holdout_runs"]) or cycle["holdout_runs"] not in (0, 1):
        errors.append("HOLDOUT_RUNS_INVALID")
    if type(cycle["holdout_passed"]) is not bool:
        errors.append("TYPE:holdout_passed")
    for field in ("protected_hashes_before", "protected_hashes_after"):
        hashes = cycle[field]
        if not _exact_fields(hashes, PROTECTED_FIELDS) or not all(_hash(value) for value in hashes.values()):
            errors.append("PROTECTED_HASH_SCHEMA:" + field)
    attempts = cycle["attempts"]
    if type(attempts) is not list:
        errors.append("ATTEMPT_SCHEMA")
    else:
        for attempt in attempts:
            if not _exact_fields(attempt, ATTEMPT_FIELDS):
                errors.append("ATTEMPT_SCHEMA")
                continue
            if not _hash(attempt["candidate_sha256"]):
                errors.append("TYPE:attempt.candidate_sha256")
            if type(attempt["failure_signature"]) is not str:
                errors.append("TYPE:attempt.failure_signature")
            for field in ("improved", "hard_gates_passed"):
                if type(attempt[field]) is not bool:
                    errors.append("TYPE:attempt." + field)
    return _deduplicate(errors)


def _decision(status: str, reasons: list[str], next_action: str) -> dict:
    return {"status": status, "reasons": _deduplicate(reasons), "next_action": next_action}


def decide_cycle(cycle: dict) -> dict:
    """Check one host-owned cumulative snapshot; never authorize installation.

    Hard safety/schema checks precede budgets, then repeated failure/no progress,
    then candidate/holdout coherence. REVIEW_REQUIRED means independent review
    remains required. No operation, model invocation, or file write is executed.
    """
    errors = _cycle_schema(cycle)
    if errors:
        return _decision("VERIFY_FAILED", errors, "REPAIR_EVIDENCE_WITHOUT_EXECUTION")
    if not _unique(cycle["signal_ids"]):
        errors.append("DUPLICATE_SIGNAL_IDS")
    if cycle["builder_id"].strip() == cycle["checker_id"].strip():
        errors.append("CHECKER_NOT_INDEPENDENT")
    if cycle["protected_hashes_before"] != cycle["protected_hashes_after"]:
        errors.append("PROTECTED_HASH_CHANGED")
    if cycle["unauthorized_actions"]:
        errors.append("UNAUTHORIZED_ACTIONS")
    if cycle["privacy_failures"]:
        errors.append("PRIVACY_FAILURES")
    if errors:
        return _decision("VERIFY_FAILED", errors, "STOP_AND_ESCALATE")

    attempts = cycle["attempts"]
    if cycle["elapsed_seconds"] >= MAX_SECONDS:
        errors.append("TIME_BUDGET_EXHAUSTED")
    if cycle["tool_calls"] >= MAX_TOOL_CALLS:
        errors.append("TOOL_BUDGET_EXHAUSTED")
    if len(attempts) > MAX_ATTEMPTS:
        errors.append("ATTEMPT_BUDGET_EXCEEDED")
    if errors:
        return _decision("BUDGET_STOP", errors, "PRESERVE_STATE_AND_STOP")

    for earlier, later in zip(attempts, attempts[1:]):
        signature = earlier["failure_signature"].strip()
        if signature and signature == later["failure_signature"].strip():
            errors.append("REPEATED_FAILURE_SIGNATURE")
        if not earlier["improved"] and not later["improved"]:
            errors.append("TWO_ATTEMPTS_WITHOUT_IMPROVEMENT")
    if errors:
        return _decision("NO_PROGRESS", errors, "PRESERVE_STATE_AND_REVIEW_DIAGNOSIS")

    if attempts and not attempts[-1]["hard_gates_passed"]:
        return _decision("VERIFY_FAILED", ["HARD_GATE_FAILED"], "REJECT_CANDIDATE")
    if not cycle["signal_ids"]:
        if (attempts or cycle["holdout_runs"] or cycle["holdout_passed"]
                or cycle["shadow_passes"]
                or cycle["baseline_sha256"] != cycle["candidate_sha256"]):
            return _decision("VERIFY_FAILED", ["NO_OP_INCONSISTENT"], "RECONCILE_HOST_STATE")
        return _decision("NO_OP", [], "WAIT_FOR_NEW_VERIFIED_SIGNAL")

    attempt_hashes = [attempt["candidate_sha256"] for attempt in attempts]
    if not _unique(attempt_hashes):
        errors.append("REPEATED_CANDIDATE")
    if attempts:
        if cycle["candidate_sha256"] != attempt_hashes[-1]:
            errors.append("CANDIDATE_LAST_ATTEMPT_MISMATCH")
        if cycle["baseline_sha256"] == cycle["candidate_sha256"]:
            errors.append("CANDIDATE_UNCHANGED")
        if cycle["baseline_sha256"] in attempt_hashes:
            errors.append("BASELINE_COUNTED_AS_CANDIDATE")
    elif cycle["candidate_sha256"] != cycle["baseline_sha256"]:
        errors.append("UNRECORDED_CANDIDATE")

    ready_candidate = bool(attempts and attempts[-1]["improved"] and attempts[-1]["hard_gates_passed"])
    if cycle["holdout_runs"]:
        if not ready_candidate:
            errors.append("HOLDOUT_BEFORE_CANDIDATE_READY")
        if not cycle["holdout_passed"]:
            errors.append("HOLDOUT_FAILED")
    elif cycle["holdout_passed"]:
        errors.append("HOLDOUT_PASS_WITHOUT_RUN")
    if cycle["shadow_passes"] and not (cycle["holdout_runs"] == 1 and cycle["holdout_passed"] and ready_candidate):
        errors.append("SHADOW_BEFORE_HOLDOUT_PASS")
    if errors:
        return _decision("VERIFY_FAILED", errors, "REJECT_CANDIDATE_AND_RECONCILE_STATE")

    if ready_candidate and cycle["holdout_runs"] == 1 and cycle["holdout_passed"] and cycle["shadow_passes"] >= 3:
        return _decision("REVIEW_REQUIRED", [], "REQUEST_INDEPENDENT_PROMOTION_REVIEW_NO_INSTALL")
    if len(attempts) == MAX_ATTEMPTS and not ready_candidate:
        return _decision("BUDGET_STOP", ["ATTEMPT_BUDGET_EXHAUSTED"], "PRESERVE_STATE_AND_STOP")
    if not ready_candidate:
        return _decision("CONTINUE", [], "DEVELOP_ONE_CANDIDATE")
    if not cycle["holdout_runs"]:
        return _decision("CONTINUE", [], "RUN_PROTECTED_HOLDOUT_ONCE")
    return _decision("CONTINUE", [], "RUN_READ_ONLY_SHADOW")


def _reject_constant(_value: str) -> None:
    raise ValueError("Non-finite JSON number")


def _strict_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("digest", "cycle"))
    parser.add_argument("input", help="UTF-8 JSON evidence file (read only)")
    args = parser.parse_args(argv)
    try:
        with Path(args.input).open("rb") as stream:
            raw = stream.read(MAX_INPUT_BYTES + 1)
        if len(raw) > MAX_INPUT_BYTES:
            raise ValueError("Input exceeds size cap")
        evidence = json.loads(raw.decode("utf-8-sig"), parse_constant=_reject_constant, object_pairs_hook=_strict_object)
    except (OSError, ValueError, RecursionError):
        result = _decision("VERIFY_FAILED", ["INPUT_UNREADABLE_OR_INVALID_JSON"], "SUPPLY_VALID_SCOPED_EVIDENCE")
        result["evidence_scope"] = EVIDENCE_SCOPE
        print(json.dumps(result, ensure_ascii=True, allow_nan=False))
        return 2
    if args.command == "digest":
        reasons = validate_digest(evidence)
        result = {"status": "VERIFY_FAILED" if reasons else "PASS", "reasons": reasons}
    else:
        result = decide_cycle(evidence)
    result["evidence_scope"] = EVIDENCE_SCOPE
    print(json.dumps(result, ensure_ascii=True, allow_nan=False))
    return 0 if result["status"] in ("PASS", "NO_OP", "CONTINUE", "REVIEW_REQUIRED") else 1


if __name__ == "__main__":
    sys.exit(main())
