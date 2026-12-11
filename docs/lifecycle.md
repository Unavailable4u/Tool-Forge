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

`forge.verifying`, `forge.rejected`, `forge.verified`, `forge.promoted`, `forge.approval.requested`, `forge.approval.granted`, `forge.approval.denied`, `forge.deprecated`, `forge.quarantined`, `forge.released`, `forge.rolled_back`.
