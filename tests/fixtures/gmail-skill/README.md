# Gmail skill development fixtures

These examples are entirely synthetic and public to candidate authors. They are
development fixtures, not a protected holdout. The unittest suite checks receipt
consistency and fixture metadata; it does not execute an LLM semantic evaluation.

`semantic-scenarios.json` defines intended observable outcomes for future model
evaluation. An independent reviewer must construct and freeze a separate holdout
after the rubric is agreed, protect its contents from candidate authors, record
its hash, and permit a single evaluation of the selected candidate. A failed
holdout cannot be reused to tune the same candidate and then reported as unseen.

Signal IDs in the pure gate are only shape-checked references. A host must verify
their provenance against trusted user feedback, run receipts, or reviewed wiki
changes. Neither fixture metadata nor a PASS authenticates that provenance.

Run deterministic tests from the repository root:

```powershell
python -B -m unittest discover -s tests -p test_gmail_skill_gates.py -v
```

No connector, Gmail, Vault, automation, credential, or installed skill is touched
by these tests. CLI tests create and remove only disposable temporary input files.
The `-B` option suppresses Python bytecode caches. CLI regressions cover malformed
JSON, duplicate object keys, nonstandard numeric constants, unusable input paths,
and suppression of raw input payloads in errors.
