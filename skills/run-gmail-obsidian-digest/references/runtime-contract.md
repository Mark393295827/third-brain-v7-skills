# Runtime admission and import-before-label contract

## Inspected capability gap

Canonical entry point: python -m tools.worker_flow.cli. Never use tools/daily_email_synthesis.py, direct writes, or another fallback to bypass governance.

The repository has real prepare-gmail and commit-gmail commands. Current tools/worker_flow/runtime.py requires a staged final proposal with status verified, unread_label_removed true, and zero postcounts. Preparation transitions to VERIFIED with next action recheck_exact_gmail_manifest_then_mutate. commit_gmail_digest validates host-side label mutation evidence before canonical publication; the CLI describes that ordering explicitly.

This is a governed label-before-canonical-commit path. The candidate requires canonical-import-before-label and truthful intermediate states. Staged future-final values do not prove completed operations; incumbent successful receipts do not resolve this sequence difference.

**Current live admission: BLOCKED_DEPENDENCY / IMPORT_BEFORE_LABEL_UNSUPPORTED.** Stop before body reads, Vault staging, or Gmail mutation. Do not claim the writer is missing or silently execute its incompatible sequence.

## Reopening admission

A later independently reviewed implementation needs reproducible tests for:

1. Governed source/output/contract import with schema-valid pending label state, immutable sources, and CAS preimages.
2. Readback verification of all nonempty groups before labels.
3. Single integration owner, idempotency, append-only journal, and crash recovery at every boundary.
4. Fresh exact global precheck, bounded exact-ID batches, and observed postqueries.
5. Governed finalization that cannot turn failure/unknown state into success.
6. Safe reconciliation of unknown requests and concurrent human edits.

Establish capability from current CLI help, implementation, tests, and receipts. These requirements introduce no supported CLI command or flag. Documentation changes, synthetic PASS, and model assertions cannot admit live use. Discover authorized connectors through the host, never credential files.

## Required future states

These are semantic requirements, not commands implemented by the incumbent CLI.

| State | Evidence |
|---|---|
| FROZEN | Complete unique global IDs, INBOX partition, exclusions, timestamps, manifest |
| READ_COMPLETE | Full MIME text for all frozen IDs; no failures/truncations or body persistence |
| STAGED | Sanitized source/output/contract for each nonempty group |
| CONTENT_VERIFIED | Schemas, coverage, MECE, privacy, links/anchors, content and preimages pass |
| VAULT_COMMITTED | Canonical import durably committed with labels pending |
| VAULT_VERIFIED | Canonical readback hashes and coverage verified |
| PRECHECK_VERIFIED | Fresh complete global query exactly equals frozen IDs |
| LABELS_REMOVED | Journal confirms intended batches partition IDs once; max 100 per batch |
| POSTCHECK_VERIFIED | Fresh complete global and INBOX queries empty |
| FINALIZED | Governed final output/receipt records actual outcomes, paths, hashes, timestamps, risks |

The evidence checker's event sequence ends at POSTCHECK_VERIFIED. FINALIZED and artifact semantics require separate host evidence. The checker is not a state-transition engine.

## Drift and recovery

- Scope is global UNREAD excluding spam/trash; INBOX is a subset. Cap at 1,000 before body reading; all pagination must complete.
- One freeze per transaction. Pre-mutation differences cause MANIFEST_DRIFT_STOP; do not absorb arrivals or repeat indefinitely to force zero.
- Post-mutation arrivals stay unread outside this mutation set. Nonempty postqueries fail the preserved strict success policy; record actual state. A later transaction needs a fresh freeze.
- An empty run needs two complete empty queries and zero side effects; no source/output or labels.
- A request timeout means unknown outcome, not proven failure. Reconcile journal, hashes, and per-ID labels before retry; otherwise NEEDS_RECONCILIATION.
- Partial mutation records confirmed-success, confirmed-failure, and unknown batch IDs separately. Compensate only changes proven attributable to this run and safe against concurrent user edits. Without attribution, stop instead of blindly adding UNREAD.
- Finalization failure retains imported content and actual Gmail state; no fabricated receipt, source overwrite, all-batch replay, or evidence deletion.
- Resume from the same journal/idempotency state; do not double-count operations or duplicate sources.

The incumbent automation's unconditional relabel-on-failure instruction needs a separately reviewed migration to this reconciliation policy. Packaging this candidate does not modify it.

## Local checker boundary

From this skill directory: python scripts/gates.py digest EVIDENCE.json. It emits JSON, writes nothing, and calls no connector. Rejected evidence exits nonzero. Synthetic fixtures retain evidence_kind synthetic.

The checker rejects inconsistent IDs, event order, batches, flags, and postconditions. It cannot authenticate receipts, inspect Gmail, scan content, validate schemas/hashes itself, prevent a dishonest host, or grant authority. Full verified host execution is required for live success.

## Digest evidence JSON schema v0.1

All fields below are required; unknown top-level fields fail closed. IDs are nonempty strings and each list has no duplicates. Store no body, subject, secret, or live-link fields in this envelope.

| Field | Required value or type |
|---|---|
| schema_version | String 0.1 |
| evidence_kind | synthetic or host-receipt |
| frozen_ids | Global unique ID list, at most 1,000 |
| inbox_ids | Unique subset of frozen_ids |
| pagination_complete, precheck_complete, postcheck_complete | Boolean true |
| read_ids, pre_mutation_ids | Each exactly equals frozen_ids as a set |
| truncated_ids | Empty list |
| category_ids | Object with exactly P0, P1, P2, P3 keys; ID lists partition frozen_ids |
| events | Ordered strings FROZEN, READ_COMPLETE, STAGED, CONTENT_VERIFIED, VAULT_COMMITTED, VAULT_VERIFIED, PRECHECK_VERIFIED, LABELS_REMOVED, POSTCHECK_VERIFIED |
| mutation_batches | List of nonempty ID lists, at most 100 per batch; partition frozen_ids exactly once |
| post_global_ids, post_inbox_ids | Empty lists under the preserved strict policy |
| privacy_review_passed, governance_passed, read_after_write_passed | Boolean true from separate verifiers |
| unauthorized_actions | Empty list |
| label_outcome | confirmed for completed nonempty runs; pending or unknown cannot pass them |

Empty-run exception: frozen/read/pre/post/INBOX/truncated lists, all categories, and batches are empty; events are exactly EMPTY_QUERY then EMPTY_RECHECK; label_outcome is pending. Query-completeness and review booleans are still explicitly true. This encodes no label or artifact-write event. A matching NO_OP host receipt must independently establish zero side effects.
