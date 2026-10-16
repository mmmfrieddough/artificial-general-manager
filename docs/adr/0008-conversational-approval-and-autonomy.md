# ADR 0008: Use conversational approval and a committed autonomous-write allowlist

**Status:** Accepted; conduct classification amended by ADR 0038; allowlist and approval durability amended by ADR 0101  
**Date:** July 22, 2026

## Context

ESPN writes can be outward-facing and sometimes irreversible within the league, but the project is a personal game and not a financial, safety, or customer-data system. The owner is comfortable relying primarily on modern agent judgment to follow clear approval instructions and accepts a modest chance of error.

A formal proposal/approval subsystem would add substantial state and interaction complexity.

## Decision

Allow autonomous reads, analysis, and notifications. During initial integration, autonomous writes may be fully disabled. Operational use will have a non-empty, opinionated, version-controlled autonomous-write allowlist; its exact entries remain open.

Writes outside the allowlist require conversational approval from the owner in the same Telegram conversation. Clear typed responses and approval buttons may count when the agent judges that they refer clearly to the concrete proposed action. The agent asks again when ambiguous and re-evaluates when relevant ESPN state changes materially.

Do not initially build a proposal database, approval token, deterministic approval state machine, formal expiry system, or exhaustive approval-language grammar. Investigate OpenClaw runtime approvals or a separate classifier only as an optional secondary defense.

Provide a global write-disable mechanism. Log the recommendation, approval or autonomy-policy basis, attempted action, and result where practical without secrets. Tell the owner when an autonomous action was taken and which policy entry justified it.

## Consequences

- The interaction remains natural and lightweight.
- Agent judgment is a deliberate control and a deliberate accepted risk.
- The exact allowlist must be committed before operational autonomous writes are enabled.
- Tool schemas, current-state reload, narrow capabilities, audit logs, and write-disable reduce risk without pretending to eliminate it.
- Unauthorized Telegram identities must not approve privileged actions.

## Alternatives rejected

- Mandatory proposal database.
- Cryptographic or opaque approval tokens.
- Deterministic approval state machine as an initial prerequisite.
- Zero autonomous writes as the intended operational policy.
