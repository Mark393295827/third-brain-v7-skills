# Chinese digest and artifact contract

Layout source: Vault note wiki/outputs/gmail-digests/2026-09-11-gmail-unread-pyramid-mece-summary.md. It is a presentation exemplar, not current facts. Required fields come from current machine schemas and the active automation. Never copy historical IDs, counts, names, or conclusions.

## Destinations

Resolve the Vault from host/project configuration. Governed staging/commit only. Each nonempty INBOX/non-INBOX group has its own source, output, and contract; the final receipt may cover both. Empty groups produce no notes.

| Group | Source pattern | Output pattern |
|---|---|---|
| INBOX | sources/YYYY-MM/YYYY-MM-DD-gmail-unread-digest.md | wiki/outputs/gmail-digests/YYYY-MM-DD-gmail-unread-pyramid-mece-summary.md |
| Non-INBOX | sources/YYYY-MM/YYYY-MM-DD-HHMM-gmail-noninbox-unread-cleanup.md | wiki/outputs/gmail-digests/YYYY-MM-DD-HHMM-gmail-noninbox-unread-pyramid-mece-summary.md |

Use actual run dates/times. On collision, use a contract-supported time/unique batch suffix. Never overwrite an immutable source or duplicate a resumed committed run.

Source records contain sanitized allowed metadata, derived summary/MECE evidence, and unique block anchors. Validate system/contracts/v8.1/notes/source.schema.json, output.schema.json, and the runtime bundle contract. Bind each source/output to its exact group manifest; global counts/mutation evidence belong in the run receipt. Stop if the runtime cannot represent partitions faithfully.

## Final verified output fields

Required YAML: title, type, contract_version, output_type, status, created, updated, valid_as_of, freshness_status, source_ids, run_id, source_manifest_sha256, global_initial_unread_count, inbox_initial_unread_count, noninbox_initial_unread_count, analyzed_count, unread_label_removed, post_mutation_global_unread_count, post_mutation_inbox_unread_count, verified_at, tags.

- type = output; output_type = gmail-digest; contract_version matches deployment.
- analyzed_count is this document's group count. Initial INBOX + non-INBOX = global; group analyzed counts sum to global.
- Hash the exact group manifest using the runtime's canonical serialization; never invent a convention or reuse another group's hash.
- status = verified, unread_label_removed = true, postcounts, and verified_at require observed completed operations.
- Import-first requires a schema-supported pending/imported state followed by governed finalization. Do not weaken schemas or prefill future success to bypass the current runtime gap.

## Body order

1. Title: Gmail 未读邮件金字塔摘要 — actual run date.
2. 金字塔结论: one bold paragraph with group count/global context, P0/P1 judgment, top theme, action relevance, and evidence limits.
3. 支持 1–4: 2–4 MECE support groups, each starting with count and theme, then priority justification and inference limits. If only one real group exists, stop finalization for a format-policy review; never fabricate a second group, duplicate IDs, or silently waive the current requirement.
4. MECE 分类: four columns 类别 | Count | Priority | 建议, ending in Total. Assign each group ID once; sum to analyzed_count; state P0/P1 totals. Topic rows may span priorities only if per-ID priority accounting remains exact.
5. 行动项: 1–3 numbered items, ordered by priority. Use conditional human verification, optional learning, or explicit no-urgent-action text. Recommendations are not performed actions.
6. 证据边界: precise internal source-register/MECE block links plus wiki/concepts/knowledge-systems/未读邮件处理金字塔 and wiki/sops/sop-unread-email-triage. State report-versus-verification limits, omitted sensitive fields, and external actions not performed.
7. 运行状态: manifest hash, initial global/INBOX/non-INBOX counts, analyzed count, actual UNREAD outcome, postcounts, verification status. An incomplete run cannot display production PASS.

Use Simplified Chinese, short conclusion-first sentences, consistent priorities, and explicit evidence bounds. A polished format is not proof.

## Checks beyond the local evidence script

Exact group/global IDs reconcile; topic and priority partitions both cover the same IDs; source IDs/blocks/links resolve; all material claims are traceable; sensitive text is absent; current schemas pass; no unresolved template tokens remain; readback hashes, contracts, paths, and host timestamps appear in the final receipt.

scripts/gates.py checks a small evidence envelope only. It does not validate Markdown quality, V8.1 schemas, link destinations, connector authenticity, or actual disk hashes; those need separate host/runtime and independent-review evidence.
