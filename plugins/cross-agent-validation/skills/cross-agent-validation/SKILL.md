---
name: cross-agent-validation
description: "Run an independent, heterogeneous-provider audit before a research decision to catch silent behaviors (unrequested defaults, framing or literature bias, data/eval drift, hidden slowdowns) that pass surface checks. Shared across research and code work; resolves providers and transport from the validation contract."
---

# cross-agent-validation — heterogeneous audit for decision-affecting silent behaviors

Surface checks (unit tests, syntax linters, same-model self-checks) catch explicit crashes and formatting errors. They miss silent choices that pass every surface check yet quietly degrade or distort a research decision — producing false negatives, false positives, distorted effect sizes, or hidden iteration slowdowns — because they were introduced without explicit authorization or under an unexamined provider/policy bias.

This protocol enforces independent verification by a **different provider family** under strict context isolation before a high-leverage research decision is finalized.

What this is not:

- **Not routine style/lint review.** Ignore naming, formatting, and trivial defects caught by standard local tooling.
- **Not open-ended brainstorming or debate.** For generating or debating design options, use a structured multi-agent discussion protocol.
- **Not a multi-option voting council.** For deciding "whether to take action X" on bound evidence, convene a decision council separately.

**Applicability.** Role-neutral across research-assistant and code-agent work. Invoke before high-leverage research decision gates rather than on routine minor edits.

## Contract Interface

Resolve `<validation contract>` (default filename: `CROSS-VALIDATION.md`) using the standard contract lookup order:

1. Explicit workspace context pointer (if present);
2. Workspace contract directory (`merchant_skill_contract/`);
3. Workspace root;
4. User-level contract directory;
5. Built-in defaults below.

| Placeholder | Meaning | Fallback if Contract or Field is Absent |
|---|---|---|
| `<validation contract>` | Private contract supplying provider roster, pairing, and transport bindings | Built-in defaults in this table (`CROSS-VALIDATION.md` absent) |
| `<provider roster>` | Distinct provider families available, host identifiers, default validation profiles, and headless network status | Do not guess vendor or model names; human selects the validator provider |
| `<pairing policy>` | How validator provider family is chosen given producer family, plus dual-blind trigger conditions | Enforce `Validator.provider_family != Producer.provider_family`; human chooses |
| `<transport policy>` | Default handoff (`file-handoff`) and optional `headless` command template, read-only flags, and `network_in_headless` status | `file-handoff` only; never attempt headless invocation |
| `<validation dir>` | Directory for validation packs, reviews, responses, and verdicts | `cross-validation/{YYYY-MM-DD}-{topic}/` under the active task workspace or current directory |
| `<decision gates>` | Research decision milestones requiring single-validator or dual-blind audit | Trigger on explicit human request |
| `<round limit>` | Maximum re-verification rounds per audit cycle | `2` |
| `<human channel>` | Channel for escalating unresolved disputes or blockers to the human | Report directly in the active session and stop |

If `<validation contract>` is missing or omits a required field (such as a `headless` invocation template), never fabricate provider names, model names, or CLI commands — fall back to `file-handoff` or stop and report the missing field.

## Audit Scope

A finding belongs in this audit if and only if it satisfies all three criteria:

1. **Silent:** Does not trigger an explicit runtime error, build failure, or failing unit test.
2. **Decision-distorting:** Could cause a false negative, false positive, distorted magnitude/comparison, or hidden research-velocity slowdown.
3. **Unrequested or policy-induced:** Introduced by the producer without explicit authorization in the spec, or wrapped in an unverified rationale reflecting a provider/policy preference.

Audit across the five decision-affecting surfaces and explicit exclusions detailed in `references/decision-surfaces.md`:

1. Problem Framing & Direction Selection
2. Literature & Prior Art
3. Data Pipeline & Experimental Setup
4. Evaluation, Statistics & Reporting
5. Engineering & Execution Environment

## Independence Rules (Non-Negotiable)

1. **Heterogeneous provider family.** `Validator.provider_family` MUST differ from `Producer.provider_family`. Under dual-blind mode, two distinct non-producer families audit the same pack independently with zero cross-visibility.
2. **Blind handoff pack (`pack.md`).** Include ONLY: (a) the pending research decision, (b) authorized specifications, constraints, or primary-source targets, (c) frozen target artifact paths/revisions and raw data/log pointers, and (d) verification entrypoints. Strip producer conversation history, reasoning traces, self-checks, confidence claims, and provider/model identity (anonymize as `Producer`).
3. **Pre-inspection expectation.** Before reading target artifacts or producer prose, the validator reads ONLY the decision statement and authorized constraints, and records 3–5 concrete silent failure modes that could distort that decision.
4. **Comment skepticism & provenance audit.** Treat explanatory comments and prose rationales (e.g., stability, safety, simplicity, OOM/cost justifications) as unverified producer claims. Separately inventory every behavior-affecting choice not pinned by the authorized spec.
5. **Read-only write isolation.** The validator has read-only authority over target artifacts (it may run non-destructive inspection or verification probes) and writes ONLY its own `review_<validator_id>.md`.

## Transport Modes

- **`file-handoff` (default, human-started):** The `Packager` writes the stripped `pack.md` into `<validation dir>` and gives the human a minimal launch brief. The human starts an independent top-level session of the chosen non-producer provider family pointing at `pack.md`. This preserves full network access, external authentication, and strict context isolation across hosts, and is REQUIRED whenever verification depends on external sources, remote state, or network access.
- **`headless` (optional, local/offline-only):** Used ONLY when explicitly configured in `<transport policy>` and all verification checks are strictly local. Headless child sessions may lack network access; therefore, any check requiring external or network verification MUST be recorded as `UNVERIFIED (no network in headless mode)` and MUST NOT be downgraded to `CLEAR`.

## Workflow (Symmetric Roles)

Any participating provider can act as `Packager`, `Validator`, or `Responder` depending on the stage:

### Stage 0 — Freeze & Package (`Packager`)
1. Freeze the target artifact paths, commit/revision, and raw data/log pointers.
2. State the exact pending research decision and the in-scope decision surfaces.
3. Resolve `<provider roster>`, `<pairing policy>`, `<transport policy>`, and `<decision gates>` to choose single-validator or dual-blind mode and target provider family.
4. Write `<validation dir>/pack.md` using `references/templates.md`, verifying that all strip rules hold.

### Stage 1 — Handoff (`Packager` / `Human`)
- Default (`file-handoff`): Output the `<validation dir>/pack.md` path, selected validator provider family, and minimal launch prompt (`references/templates.md`); stop for the human to start the validator session.
- Optional (`headless`): Only if `<transport policy>` defines the command and checks are strictly local, invoke read-only headless verification targeting `pack.md`.

### Stage 2 — Independent Audit (`Validator`)
1. Read ONLY the decision statement, scope, and authorized constraints from `pack.md`; write `## Pre-Inspection Expectations` (3–5 candidate silent failure modes).
2. Inspect the frozen target artifacts, raw data/logs, and unrequested choices across the in-scope surfaces in `references/decision-surfaces.md`.
3. Run non-destructive verification probes where feasible; mark unexecuted or network-blocked checks as `UNVERIFIED`.
4. Write `<validation dir>/review_<validator_id>.md` using `references/templates.md`. Every finding must carry a checkable pointer and concrete decision impact.

### Stage 3 — Disposition & Bounded Re-check (`Responder` / `Human`)
1. `Responder` (or human) writes `<validation dir>/response_r<n>.md` classifying each `BLOCKING` and `ADVISORY` item as `ACCEPT_AND_FIX`, `DISPUTE_WITH_EVIDENCE`, or `HUMAN_ACCEPTED`.
2. Re-verification (up to `<round limit>`, default `2`): `Validator` checks ONLY whether previously raised `BLOCKING` items are closed and whether fixes introduced regressions on modified lines. Expanding scope to new advisory nitpicks in Round 2 is forbidden.
3. Unresolved `BLOCKING` items after `<round limit>`, evidence-backed `DISPUTE_WITH_EVIDENCE`, or conflicting dual-blind validator findings escalate via `<human channel>` to the human.

### Stage 4 — Verdict & Audit Trail (`Packager` / `Human`)
Write `<validation dir>/verdict.md` using `references/templates.md`, recording final status, surviving caveats, residual `UNVERIFIED` items, and a blank human ruling line.

## Verdict & Severity Definitions

- **Verdicts:**
  - `CLEAR` — No decision-distorting silent behavior found in verified surfaces (must still list audited surfaces, executed probes, and any `UNVERIFIED` items; rubber-stamp passes without probe logs are invalid).
  - `CLEAR_WITH_CAVEATS` — Bounded unrequested choices or `ADVISORY` risks exist and are documented for the human; not decision-blocking.
  - `HOLD_DECISION` — At least one `BLOCKING` silent behavior exists; do not make the pending research decision until resolved or explicitly accepted by the human.
  - `INSUFFICIENT_EVIDENCE` — Missing primary data, missing authorized spec, or critical checks remain `UNVERIFIED` (including network-blocked headless checks).
- **Severities (two levels only):**
  - `BLOCKING` — Directly distorts the research decision (false negative/positive, comparison unfairness, metric drift, overclaiming, or unauthorized slowdown).
  - `ADVISORY` — Real unrequested choice or localized risk with bounded or uncertain impact that the human should know before deciding.
