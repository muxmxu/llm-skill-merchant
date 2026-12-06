# Cross-Agent Validation Templates

## 1. Blind Handoff Pack (`pack.md`)

`Packager` writes this file before handoff. Every strip check must pass before delivery.

```markdown
# Validation Pack: <topic>

- Validation ID: <YYYY-MM-DD>-<topic>
- Mode: single-validator | dual-blind
- Pending Research Decision: <exact decision that depends on this artifact>
- In-Scope Surfaces: <subset of Surfaces 1-5 from references/decision-surfaces.md>
- Round Limit: <N>

## Strip Verification (Packager Checklist)
- [ ] Producer provider/model identity stripped (referred to only as `Producer`)
- [ ] Producer conversation history, reasoning traces, and self-checks omitted
- [ ] Producer confidence claims and explanatory advocacy omitted
- [ ] If dual-blind: no other validator's report is included or referenced

## Authorized Specification & Constraints
<Original requirements, approved design/task spec, primary-source targets, and pinned hyperparameters or constraints. Mark anything NOT pinned in the spec as "Unspecified by spec".>

## Target Artifacts (Frozen)
- Revision / Commit / Snapshot: <identifier>
- Paths:
  - <path 1> — <role of file>
  - <path 2> — <role of file>

## Primary Data, Logs & Sources
- <paths or primary references available for independent verification>

## Verification Entrypoints
- <non-destructive commands or scripts the validator may run>
```

---

## 2. Minimal Launch Brief (`file-handoff` mode)

`Packager` outputs this short brief for the human to start an independent top-level session of the chosen non-producer provider family:

```text
Start a new session with provider family: <selected_validator_family>
Read-only audit target: <validation_dir>/pack.md
Output file (write ONLY this file): <validation_dir>/review_<validator_id>.md

Prompt:
Load the cross-agent-validation skill and audit <validation_dir>/pack.md as an independent Validator.
Before inspecting target artifacts, record 3-5 pre-inspection silent failure modes based only on the decision and authorized spec.
Do not modify any target artifacts. Write your report strictly to <validation_dir>/review_<validator_id>.md.
```

---

## 3. Independent Audit Report (`review_<validator_id>.md`)

`Validator` writes ONLY its own file. Complete Section 1 before reading target artifacts.

```markdown
# Cross-Agent Validation Review: <topic>

- Validator ID: <validator_id>
- Transport Mode: file-handoff | headless (offline)
- Network Available: yes | no
- Target Revision: <identifier>

## 1. Pre-Inspection Expectations (Written Before Reading Artifacts)
1. <silent failure mode that could distort the pending decision>
2. <silent failure mode>
3. <silent failure mode>

## 2. Audited Surfaces
- <Surface name>: <inspected / not applicable / partial (state what was skipped)>

## 3. Unrequested Choices Audit
| Location | Producer Choice | Spec Status | Rationale Given | Verified Impact |
|---|---|---|---|---|
| `<path>:<line>` | `<value or branch>` | Unspecified / Deviates | `<quoted comment or none>` | `<impact or UNVERIFIED>` |

## 4. Findings

### [BLOCKING | ADVISORY] <short title>
- **Surface:** <1..5>
- **Location:** `<path>:<line>` or `<section>`
- **Observation:** <verified fact or output>
- **Decision Impact:** <how this distorts the research decision or slows iteration>
- **Required Fix / Clarification:** <direction only; do not rewrite the artifact>

(If none, state: `No BLOCKING or ADVISORY findings in verified surfaces.`)

## 5. Verification Log
| Check / Command | Outcome | Notes |
|---|---|---|
| `<command or primary check>` | PASS / FAIL / NOT RUN | `<key output>` |

## 6. Unverified Items
- <item> — Reason: `UNVERIFIED (no network in headless mode)` | `UNVERIFIED (missing input)` | `UNVERIFIED (not run)`

## 7. Verdict
- **Verdict:** CLEAR | CLEAR_WITH_CAVEATS | HOLD_DECISION | INSUFFICIENT_EVIDENCE
- **Summary (1-3 lines):** <concise basis tied strictly to findings and unverified items>
```

---

## 4. Disposition & Rebuttal (`response_r<n>.md`)

```markdown
# Validation Response (Round <n>): <topic>

| Finding | Severity | Disposition | Evidence / Revision Pointer |
|---|---|---|---|
| <title> | BLOCKING / ADVISORY | ACCEPT_AND_FIX / DISPUTE_WITH_EVIDENCE / HUMAN_ACCEPTED | `<commit, path:line, or command output>` |

## Escalation Needed
- <list any DISPUTE_WITH_EVIDENCE, conflicting dual-blind findings, or unresolved BLOCKING items for human arbitration; otherwise "None">
```

---

## 5. Final Verdict (`verdict.md`)

```markdown
# Cross-Agent Validation Verdict: <topic>

- Validation ID: <YYYY-MM-DD>-<topic>
- Pending Research Decision: <decision>
- Rounds Executed: <1 | 2>
- Validator Reviews: <links/paths to review_*.md>
- Responses: <links/paths to response_r*.md or "None">

## Final Status
- **Status:** CLEAR | CLEAR_WITH_CAVEATS | HOLD_DECISION | INSUFFICIENT_EVIDENCE

## Resolved Items
- <brief list of closed findings>

## Surviving Caveats & Accepted Choices
- <items marked HUMAN_ACCEPTED or remaining ADVISORY>

## Residual Unverified Items
- <any remaining UNVERIFIED items and whether they block the decision>

## Escalated Disputes (If Any)
- <summary of opposing evidence for human arbitration>

## Human Ruling
Human decision: <left blank until given>
```
