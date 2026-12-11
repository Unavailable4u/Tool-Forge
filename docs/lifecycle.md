# Tool lifecycle

Versions are immutable. A tool name points to at most one `active` version. The table of transitions, with the event each one
returns, is in `registry.md`; this page is the same state machine as a diagram, and a test keeps the two equal to the code.

```mermaid
stateDiagram-v2
    [*] --> submitted
    submitted --> verifying
    verifying --> rejected: a gate failed
    verifying --> verified_basic: a gate was skipped (no LLM, no Docker)
    verifying --> verified: G1..G6 passed
    verified_basic --> active: operator promotes (reason required)
    verified_basic --> pending_approval: manifest asks for network or secrets (G5 skipped, the request says so)
    verified --> pending_approval: manifest asks for network or secrets
    verified --> active: no sensitive permission, auto promotion allowed
    pending_approval --> active: operator approves
    pending_approval --> rejected: operator denies or timeout
    active --> deprecated: newer version promoted
    active --> quarantined: runtime violation or failure rate over threshold
    quarantined --> active: operator releases (reason required)
    deprecated --> active: operator rolls back (reason required)
```

## Event catalogue

`forge.submitted`, `forge.verifying`, `forge.rejected`, `forge.verified`, `forge.verification.aborted`, `forge.promoted`, `forge.approval.requested`, `forge.approval.granted`, `forge.approval.denied`, `forge.deprecated`, `forge.quarantined`, `forge.released`, `forge.rolled_back`, `forge.call.started`, `forge.call.finished`. Each gate also writes `forge.gate.started` and then
`forge.gate.passed`, `forge.gate.failed` or `forge.gate.skipped`. MiniLocker-native events from `Watch` and the sandbox are kept as is.

### Verification events

One ledger file per run, `ledgers/<tool>@<version>/verify-<run id>.jsonl`. `forge.submitted` carries the `code_sha`, who submitted, a
summary of the declared permissions, the run id and whether the run resumed an earlier one. `forge.verifying`, `forge.verified` and
`forge.rejected` are the lifecycle moves. Each gate writes `forge.gate.started` and then `forge.gate.passed`, `forge.gate.failed` or
`forge.gate.skipped` with its summary and numbers. `forge.verification.aborted` means the sandbox was unavailable: the version stays
`verifying` and the same submission resumes it. Hashes, counts and labels only; never source text, secret matches or sandbox output.

### Operator events

`toolforge promote` writes `forge.promoted` (with the operator's reason) to `ledgers/<tool>@<version>/operator.jsonl`, and `forge.deprecated` to the
same file of the version that the promotion replaced. The actor is `operator`. Operator actions write to this same file.

### Containment and Blast Radius events

`toolforge quarantine` writes `forge.quarantined` and `toolforge release` writes `forge.released` (both with the operator's reason, actor
`operator`) to the version's `operator.jsonl`; releasing also writes `forge.deprecated` to a sibling it displaced. The runtime tripwire writes
`forge.quarantined` there too, with actor `forge`, the call id and the decoy labels, when a real call touches a decoy. G6 writes no event of its own
beyond the usual `forge.gate.*` ones; the pipeline adds a Blast Radius report next to the ledgers, `blast-radius.json` (`report/blast_radius.py`).
G6 runs with the network closed, so it does not measure egress; real calls do (see the approval events below).

### Approval events

A verified version that asks for network hosts or secrets moves to `pending_approval` and the pipeline writes `forge.approval.requested` to the
verification ledger (with `approval_id`, the requested permissions, the skipped gates and the expiry). The request ends in one of two
ways, each written to the version's `operator.jsonl`: `forge.approval.granted` (actor `operator`, with the reason), or
`forge.approval.denied` (actor `operator` with the reason; actor `forge` for a timeout, a failed live example, or a brokered secret with no
broker service; the payload says which). `toolforge approvals` is the only way to grant or deny; no MCP tool can.
`forge.call.started` carries `network` (`none` or the declared hosts) and `secrets` (the declared service names), and `forge.call.finished`
carries `real_secret_audit` (`clean`, `found` or `not_measured`). See `docs/approvals.md`.

### Call events

Each call writes `forge.call.started` before its sandbox exists and `forge.call.finished` after it is gone, to
`ledgers/<tool>@<version>/<call-id>.jsonl` (`ledgers/_dev/...` for `--dev-unverified`); the sandbox's own events go to the same chain
while it is open. `started` carries the call id, tool label, `code_sha`, the SHA-256 and size of the arguments, the number and size
of files, the limits and the network rule. `finished` carries `ok`, the error type, the host-measured `duration_ms`, `truncated`,
`sandbox_timed_out`, `result_bytes` and the audit summary (`cleanup_ok`, `egress_attempts`, `decoy_events`, `real_secret_audit`). Argument values, file
names, results and output text never enter the ledger. A call that cannot write `started` does not run.
