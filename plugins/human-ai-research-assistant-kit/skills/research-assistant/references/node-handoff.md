# Node Handoff

Moves the ownership of one task between nodes without moving session transcripts. State travels through git; continuity across the switch is carried by `HANDOFF.md`. Two entry points: `/handoff-to <node> [task directory]` runs the Departure pipeline and `/takeover [task directory] [--force]` runs the Arrival pipeline. Both run on the main thread only: a worker or sub-agent never runs them and never runs the sync tool (the workspace orchestration contract's rule for state and hand-off duties).

## Layering

Three layers, one owner each:

| Layer | What it is | Role here |
|---|---|---|
| Tool | The sync tool the contract names: one command with subcommands for status, sync-in, handoff, takeover, snapshot and an optional mirror push | Performs every cross-node write. This reference only calls it. |
| Contract | `MULTI-NODE-SOP.md`, resolved per SKILL.md Doc Resolution; owned by the human | Defines the nodes, the routines, the prohibitions, the fault table and the skill interface below. It wins over this reference and over the tool; a mismatch is reported to the human, not repaired from here. |
| Skill | This reference | Orders the contract's routines into one pipeline per command and adds the checks below. It grants no authority the contract withholds. |

This reference carries no environment facts: no node names, host names, user names, paths, remote names, script or log file names. Every such value comes from the contract's skill interface section, read at the start of every run. A value the contract does not declare is missing, not guessed: the command stops with the Contract incomplete row of the failure table. The examples in this file that look like values (`<state repo>`, `<L:state>`) are placeholders, never defaults.

## Contract interface

The contract's skill interface section declares the values below. Placeholders in angle brackets are used throughout this reference with these meanings.

| Placeholder | What the contract declares |
|---|---|
| `<labels>` | The set of node labels. `<this node>` is the label on the first line of `<status>` output. |
| `<canonical node>` | The node that holds the canonical copy of the vault (the note store) and publishes it to the center. |
| `<conn:node>` | For each node, the ssh destination to reach it from the current node, or "none" when nothing connects to it (the human then runs `/takeover` there and every ssh-dependent step is skipped). The route from the current node is this node's own ssh setup; the probes below are the test. |
| `<tool>` | Path of the sync tool. Its subcommand names: `<status>` with its brief flag, `<in>`, `<handoff>`, `<takeover>`, `<snapshot>`, optional `<mirror>`; the spelling of the force flag, which only `<takeover>` accepts; the markers its output uses for failure and warning lines, written `<FAIL>` and `<WARN>` here; the repository line names in `<status>` output, written `<L:state>`, `<L:workspace>`, `<L:records>`, `<L:vault>`, and the names of the report-only repositories. |
| `<state repo>` | The git repository that carries the task ownership records and the auto-memory directory. Inside it: `<owner record>`, the path of one task's ownership record, written with the task directory name as `<task>` (a missing record means the task has no owner); `<center remote>`, its remote name for the center; the rule that extracts the owner label from the record (the reference assumes the first field of the first line unless the contract says otherwise). |
| `<center probe>` | The command that proves the center is reachable from the current node; it may differ per node. |
| `<workspace root>` | The research workspace repository. |
| `<records repo>` | The git repository holding the task directories, one per task, each with `worklog.md`, `STATUS.md` and `HANDOFF.md` (the three files of the agent-workspace skill). |
| `<handoff headings>` | The three headings `HANDOFF.md` uses for minimum context, waiting on the human, and next step. |
| `<vault clone>` | The vault git repository on a remote node; on `<canonical node>` the repository that the publish routine writes. |
| `<vault readiness check>` | On `<canonical node>`: the read-only commands and the criterion that the vault is published to the center, including how a pending pull-back (the center holds vault commits from a remote node that the human has not pulled back yet) is recognised. |
| `<vault publish command>` | On `<canonical node>`: the command that publishes the vault to the center, with the contract's statement whether `/handoff-to` counts as the human's approval to run it once; or "human only". |
| `<pull-back name>` | The name the human knows the reverse vault sync by. Used in reminders only; the assistant never runs it. |
| `<memory check>` | The settings file and key that must point auto-memory at `<state repo>`, and the expected value. |
| `<login probe>` | The command template, run over ssh, that proves the assistant CLI on a target node is logged in. |
| `<kit probe>` | The command template, run over ssh, that prints the installed version of this kit on a target node; `<kit min version>`, the first version carrying these commands; `<fallback opening>`, the first message to type in a session where the commands do not exist. |
| `<post-handoff step>` | A command run on a named node after a successful hand-over (for example a mirror push to a secondary copy), or "none". |
| `<sections>` | The headings of the contract sections this reference reads: node table, ownership rules, start-of-work routine, end-of-work routine, write-vault routine, prohibitions, fault table, automatic hand-off, skill interface. |
| `<fault rows>` | The names of the fault-table rows cited here: node not enabled, task ownership conflict, merge conflict, fast-forward failure, center unreachable, expired login. |

Before the first step read these parts of the contract and skip the rest: the skill interface section, the node table, the ownership rules, the start-of-work and end-of-work routines, the write-vault routine (only when departing from a remote node), the prohibitions, the fault table, and the automatic hand-off section. Node state comes from a fresh `<tool> <status> --brief` (no network access, so `ahead` and `behind` reflect the last fetch) and from the probes below.

### Tool behaviour this reference relies on

The contract confirms the behaviour below for its tool; a mismatch is the Contract incomplete row. "Ends here" means nothing later in the list ran.

| Call | Order of work | Exit code |
|---|---|---|
| `<status>` and `<status> --brief` | No network, writes nothing. Line 1: this node's label, the project, and the number of tasks owned by this node and by other nodes (totals, with the count of unparseable records when there are any). Without the brief flag: then one line per task whose directory still exists, owned by any node (task directory, owner line, last-update line of `STATUS.md`), then one note line. With it: then only the tasks owned by this node, at most the 10 whose directory name carries the newest date, one line each (task directory and owner line); only when this node owns more than 10, one more line follows saying how many are not listed. Then one line per repository, normally with `dirty=`, `ahead=`, `behind=`; `ahead` and `behind` read "unknown" when the remote reference is missing, and a repository that is only a shadow copy may read `dirty=n/a`. Checksum lines and node-specific lines follow. | 0, except for an unrecognised node or a bad argument. |
| `<in>` | Takes no argument; the force flag is an error that points to `<takeover>`. 1. `<state repo>`: commit the memory directory, fetch, fast-forward or merge; a fetch failure or a merge conflict ends here. 2. Every other repository except the vault: fetch and fast-forward, or merge where the contract's sync mode allows it; a failure in one does not stop the others. 3. Print the `HANDOFF.md` files changed by the update and the complete task list with owner lines (not cut off at 10). After step 1 it writes the node label into the git configuration of `<state repo>`; it never writes an owner record. | 0 when no repository step failed, otherwise non-zero. |
| `<handoff> <task> <node>` | 1. Argument checks: the target label is valid and is not this node; the task directory exists. 2. `<state repo>` sync as in `<in>` step 1; a failure ends here with nothing pushed. 3. The task's owner label must equal `<this node>`; otherwise ends here. 4. Commit, merge and push `<records repo>`, staging only what this node may write; then the task directory must have no uncommitted change and `<records repo>` must have `ahead=0`, and the pre-push check must pass; otherwise ends here with the ownership unchanged. 5. Report-only scan of the other repositories (`<workspace root>` included): dirty and ahead are reported; none of them is committed, merged or pushed. 6. Write the owner record as `<node>`, commit that file alone, push to the center. The ownership changes only when the center accepts the push; a rejected change is undone locally and retried up to three rounds. 7. Print the hand-over complete line. | 0 only when the last line reports the hand-over complete. Nothing about ownership changes before step 6; a failure before it leaves this node the owner and the same command can be run again. |
| `<takeover> [force] <task>` | 1. Sync `<state repo>` and `<records repo>`; a failure ends here with the ownership unchanged. 2. The owner is already this node: print an OK line and the path of the task's `HANDOFF.md`. 3. No owner: write the owner record as this node, push. 4. Another node owns the task: without the force flag, fail and print the owner line; with it, write the owner record as this node. After a forced write, sync `<records repo>` once more and say that the task directory's incoming changes should be read. | 0 only when the center names this node as the owner. The same call without the force flag is the online ownership check: it changes nothing when this node already owns the task. |
| `<snapshot>` | Commit the memory directory; sync `<state repo>` (a failure ends here and `<records repo>` is not committed); stage in `<records repo>` only the task directories owned by this node, directories without an owner (registered to this node first) and entries outside task directories; a change in a task directory of another node is not staged and gives a `<FAIL>` line; the pre-push check; push `<records repo>` and `<state repo>`; report-only scan of the other repositories. | 0 only when `<records repo>` and `<state repo>` have reached the center; no ownership is ever taken from another node. |
| `<mirror>` | Plain push of the synced repositories to a secondary copy; reports how far it lags the center. | Always 0; failures are warnings. |

### Task owner labels

The local owner label of a task is read from the committed version of its `<owner record>` in `<state repo>`, never from the working-tree file: an uncommitted or hand-edited file is not trusted. The center's owner label is the same field in the copy of the center's branch as last fetched (Departure item 5 refreshes it):

```bash
git -C <state repo> show HEAD:<owner record> | head -n 1 | cut -d' ' -f1
git -C <state repo> show refs/remotes/<center remote>/<branch>:<owner record> | head -n 1 | cut -d' ' -f1
```

A record that does not exist in the committed version (`git show` fails) means no owner. A record whose first field is not a valid node label is a failure, not "no owner": the tool neither reads it as unowned nor rewrites it, and the human decides. The two labels differ after another node changed the owner since this node's last fetch. After an interrupted push whose outcome the tool reports as unconfirmed they may still agree: when the tool has undone its local ownership commit, and because a failed push does not move the remote-tracking reference, both copies can still name the old owner while the center holds the new one. A third case: the tool reports that HEAD was advanced by a concurrent run and that it did not undo its local ownership commit. That commit is a pending ownership change: it does not disappear, the tool and the pre-write check on this node already read the new owner from it, and the next `<snapshot>` on this node (or a push by the other run) sends it to the center, which may still name the former owner until then. Treat it as a handoff or takeover that is pending, not as unchanged ownership: this node does not write the task directory, does not retry, and reports to the human; once the other run has ended, run `<in>` and check with the second command above that the change has reached the center. In every case this node does not write the task directory until `<in>` has refreshed the data and the owner line has been read again. The pending state ends only with the next `<snapshot>` on this node: if the scheduled `<snapshot>` was stopped before the handoff, say so in the report to the human.

### Additions to the contract's routines

They change order and add checks; they add no permission:

1. Reachability, login and kit-version probes, and on `<canonical node>` the vault readiness check, run before anything is written or pushed. A failed probe here leaves the ownership where it is.
2. The vault step runs before the three files are written, so `HANDOFF.md` can name its commit.
3. The target is prepared over ssh (`<in>` there) while the human is still at this node.
4. The ownership check reads a freshly fetched copy of the center's owner record (Departure item 5), because `<status>` does not touch the network.

## Preconditions

### Departure

All must hold before step 1. A miss ends the pipeline with nothing written or pushed and the ownership where it was.

1. The contract resolves, its skill interface section declares every placeholder used by the steps that apply to this node, and the parts named above have been read.
2. This node is enabled (fault row node not enabled): `<tool>` is executable; `git -C <state repo> remote` lists `<center remote>`; `<records repo>/.git` exists; `<tool> <status> --brief` exits 0.
3. `<node>` is a label in `<labels>`, is not `<this node>`, and is a node row (an entry of the node table without a label, such as a secondary copy, is not a target). Checkpointing in place is `<snapshot>`, not a hand-off.
4. The center is reachable: `<center probe>` exits 0.
5. This node owns the task of item 6, on refreshed data. `<status>` does not touch the network, so the center's copy is fetched first (it updates remote-tracking references only):

   ```bash
   GIT_TERMINAL_PROMPT=0 GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10' git -C <state repo> fetch -q <center remote>
   ```

   A failed fetch, after one retry, is the Center unreachable row. Then the local owner label and the center's label (Task owner labels above) must both equal `<this node>`.
6. The task directory is identifiable: the command argument when one was given; otherwise the directory under `<records repo>` that this session has been continuing. It must exist under `<records repo>`. None or several candidates: ask which; do not create a directory for the hand-off.
7. The target answers. Skipped when `<conn:node>` is "none". `ssh -n -o BatchMode=yes -o ConnectTimeout=10 <conn:node> 'test -x <tool>'` exits 0. Keep its stderr: exit 255 means no ssh connection, and the error line tells an offline target from a route this node lacks.
8. The target login is valid (same skip): `<login probe>` over `ssh -n -o BatchMode=yes -o ConnectTimeout=10 <conn:node>` exits 0 and prints something. Use a login shell inside the probe when the contract's template does not already (a bare ssh command may lack the CLI on its PATH); `-n` gives the CLI an empty stdin so it does not wait for input; wrap it in a timeout.
9. Memory path (a warning, not a stop): `<memory check>` yields the expected value. Anything else, a missing file or a missing key included, means this node's memory entries are not in `<state repo>` and `<handoff>` does not carry them: say so in the report. Never copy memory files by hand.
10. Kit version on the target (a warning, not a stop; same skip as items 7 and 8): `<kit probe>` over ssh. The command `/takeover` exists only from `<kit min version>` on. Nothing printed, or a failed command, means unknown: step 6 then gives both first messages.

When the human states that they verified the target themselves, items 7, 8 and 10 and Departure step 5 are skipped and the statement is recorded in the worklog entry.

### Arrival

1. The contract resolves, its skill interface section is complete for this node, and the parts named above have been read.
2. This node is enabled (Departure item 2). If not, apply the fault row node not enabled: write nothing.
3. The recognised arguments are an optional task directory and `--force`, and `--force` only when the human typed it in this `/takeover` message.

## Departure pipeline

Run the steps in order. A failing step ends the pipeline there: use its row in the failure table and never retry with a stronger flag. Every earlier step is safe to repeat in a later run.

### Step 1: vault

On `<canonical node>` (it always departs to a remote node). Run `<vault readiness check>`; record its timestamp for the report. Three outcomes:

- Ready: continue.
- Ready with a pending pull-back: continue; record "pending pull-back" for step 3 and the report, and remind the human to run `<pull-back name>` after returning.
- Not ready: when the contract declares `<vault publish command>` and states that `/handoff-to` counts as approval, run it once, then run `<vault readiness check>` again; still not ready, or no such command declared: the pipeline ends here with nothing written. The human runs the publish routine themselves and then `/handoff-to` again. The assistant never runs `<pull-back name>`.

On a remote node: read the `<L:vault>` line of `<status> --brief`. `dirty=0` and `ahead=0`: nothing to push. Otherwise follow the contract's write-vault routine over the pending paths (identity check, author check, staging by path, staged-path check, commit, push, one rebase-pull on rejection). With `dirty=0` and `ahead` above 0 the commits already exist: only the plain push and the rebase rule of that routine apply. Record the pushed commit for step 3:

```bash
git -C <vault clone> log -1 --format='%h %s'
```

### Step 2: workspace repository (read-only)

`<handoff>` neither checks, commits nor pushes `<workspace root>`: the task travels through `<records repo>`, and `<workspace root>` is a global resource that the contract synchronises on its own terms. This step only lists what stays behind.

```bash
git -C <workspace root> status --porcelain
git -C <workspace root> log --format='%h %s' '@{upstream}..HEAD'
```

Record both lists for step 3 (a missing upstream is recorded as such). Nothing is staged or committed here, and a non-empty list does not stop the pipeline. These paths and commits do not reach the target with this hand-off. When the human wants some of them on the target, they ask for a commit and a push under the contract's commit rule; the target then receives them with `<in>`. Never `git add -A`, `git add .` or `git commit -a`, and never touch git identity settings.

### Step 3: three files

Follow trigger T5 of the `agent-workspace` skill for the task directory found in the preconditions: update `worklog.md`, `STATUS.md` and `HANDOFF.md`, and rewrite `HANDOFF.md` as of now instead of appending. The content comes from this session's own knowledge; the human is not asked to dictate it. `HANDOFF.md` must hold:

- the three sections under `<handoff headings>`, each non-empty ("nothing" is a valid entry for waiting on the human; add the next-step heading when the file has none);
- the target node and the time; this line also makes `HANDOFF.md` differ from its previous version, which is how the arrival lookup (a `HANDOFF.md` changed by the update) finds this directory;
- the vault commit from step 1 (hash and subject) with the reminder that the human runs `<pull-back name>` after returning to `<canonical node>`, or the line "pending pull-back" from step 1;
- the uncommitted paths and unpushed commits of `<workspace root>` from step 2, stated as not travelling with this hand-off (an empty list is stated as empty);
- the capabilities this task depends on that are bound to one node, as the contract's node table describes them (for example a repository that only one node may write, or a reference-manager library), filled in from the task's content; no mechanical check backs this line;
- the watch scripts and scheduled actions of this task that are still running on this node, with how to start them again on the target; they are stopped before step 4, and the target starts them again only as needed;
- the artifacts that do not travel through git (files excluded by the ignore rules) and how to obtain them: only the tracked text layer travels, and a single small file that must travel is added to git under the contract's rule for ignored files;
- pointers to `STATUS.md` and `worklog.md`, not copies of them.

Do not try to record the ownership commit that `<handoff>` will create; it postdates the file. Before going on, check that each of the three sections has at least one non-blank line outside HTML comments. A section that cannot be written from this session's knowledge ends the pipeline here.

Then stop the watch scripts and scheduled actions listed above, and write the worklog entry in the fixed format below, and any pending auto-memory entries, now: both travel with `<handoff>`, and after a successful `<handoff>` this node writes nothing more to the task directory.

### Step 4: hand over

```bash
<tool> <handoff> <task> <node>
```

Never with a force flag; the contract reserves forcing to the human. Read the whole output, not only the last line.

- Exit 0 with the hand-over complete line: continue, including when the output has `<FAIL>` lines about other tasks or other repositories, which the tool reports without stopping this task's hand-over; relay them verbatim as a separate report item, and treat the hand-over as done only after the verification below passes. A `<FAIL>` line that names this task still ends the pipeline. Any other exit: end the pipeline, relay the `<FAIL>` lines verbatim, and use the failure table.
- When the pipeline ends here with this node still the owner of the task (the rows of this step whose ownership handed over is No or not confirmed, except the row where another node owns the task), start again the watch scripts and scheduled actions that step 3 stopped. If the tool reported the ownership state as unconfirmed, or that HEAD was advanced by a concurrent run, first run `<in>` and read the owner line again; when it does not name this node, start nothing. Then run `<tool> <takeover> <task>` without a force flag, the contract's online ownership check, and on exit 0 start only what `HANDOFF.md` lists. When the check fails, start nothing and classify it: the owner is another node: report a task ownership conflict; the center cannot be reached: report it with the center unreachable row; any other `<FAIL>` line: use the failure table row that matches it. Record in the Failure sub-section of the departure entry which watch scripts were started again, or that nothing was restarted and why, only while this node is still the owner and no unconfirmed ownership state is pending (the tool undid its local change and did not report the state as unconfirmed, or `<in>` and the owner line then show this node). Otherwise report it to the human only, and record it after `<in>` shows this node as the owner.
- Relay every `<WARN>` line in the report (oversized files; dirty or ahead report-only repositories, `<workspace root>` included). Report-only repositories are for the human to commit and push.
- Verify: `<tool> <status>` without the brief flag (the brief list shows only the tasks owned by this node, so it can no longer list this one) must list the task with the owner label `<node>` and show `ahead=0` on the `<L:state>` and `<L:records>` lines; the owner label read from the freshly fetched center copy (Task owner labels) must equal `<node>`. Any miss: the hand-off is not confirmed; do not say it is done.
- When `<post-handoff step>` names this node, run it once. Relay its warnings and never wait on it.

From here on this node writes nothing more to the task directory. Other tasks and the global resources are not affected.

### Step 5: prepare the target

Skipped when `<conn:node>` is "none", or when the human stated that they verified the target themselves.

```bash
ssh -n -o BatchMode=yes -o ConnectTimeout=10 <conn:node> 'timeout 180 <tool> <in>'
ssh -n -o BatchMode=yes -o ConnectTimeout=10 <conn:node> '<tool> <status>'
```

Never with a force flag. The first call exits 0: it brings the repositories there up to date and takes no ownership. The second call has no brief flag, which could cut the task off the list. In its output the task must be listed as owned by `<node>`; collect any `dirty=`, `ahead=` or `behind=` above 0 for the report. Do not start the assistant CLI there and do not run its vault clone step; both belong to arrival.

### Step 6: report

One message, in the conversation language. Where the contract defines a closing-report layout, use it and make sure these items are present:

- the hand-off: task directory, from, to, time, and the owner line from step 4; "handed over" only after the step 4 verification passed;
- the commits moved: the vault commit, the records repo (`git -C <records repo> log -1 --format='%h %s'`), the state repo (`git -C <state repo> log -1 --format='%h %s'`); and the paths and commits of `<workspace root>` that did not travel (step 2);
- the path of the `HANDOFF.md` written in step 3;
- what to type on the target: for a remote node a terminal multiplexer session when the contract names one, then `cd <workspace root>` and the assistant CLI; for a node with `<conn:node>` "none" only the second line. The first message in the new session is `/takeover <task directory>` when the kit probe (item 10) printed `<kit min version>` or later. When it printed an earlier version the command does not exist there: the first message is `<fallback opening>`, with the probed version given as the reason. When the probe printed nothing or was skipped, give both: `/takeover <task directory>`, and `<fallback opening>` for the case that the session answers that the command is unknown;
- remaining risks, each stated or "none": every `<WARN>` line from `<handoff>` and `<post-handoff step>`, and every `<FAIL>` line that a completed `<handoff>` printed about other tasks or repositories; target `<status>` lines with `dirty=` or `ahead=` above 0; the memory-path warning; a pending pull-back (the human runs `<pull-back name>` on `<canonical node>`); on `<canonical node>`, the timestamp of the vault readiness check; the node-bound capabilities and the watch scripts named in `HANDOFF.md`; the login probe passed at a stated time and can still expire later.

## Arrival pipeline

### Step 1: sync and take the task

```bash
<tool> <in>
```

Read the whole output. Exit 0: continue. Any other exit: use the failure table.

Then fix the task directory: the command argument when one was given. Without one, the candidates are the paths in the `<in>` output that end in `/HANDOFF.md`, lie under `<records repo>/`, and belong to a directory whose owner line in the complete task list printed by `<in>` names this node. Exactly one: take it. None or several: ask which task to continue; never use file times or directory-name order (the agent-workspace date spelling does not zero-pad months and days, so name order is wrong).

```bash
<tool> <takeover> [force] <task>
```

Add the force flag only when the human typed `--force` in this `/takeover` message. The flag is their decision, so there is no second confirmation round; first show the owner line and state in one sentence what the flag does (once the former owner has refreshed its ownership data, its writes to this task are blocked, and what it has not pushed does not reach the center). Never add it on a retry or on any other basis. Read the whole output. Exit 0: continue. Any other exit: use the failure table. After a forced takeover, read the task directory's incoming changes that the tool points to: a snapshot of the former owner that was already under way may have reached the center.

### Step 2: check

Run `<tool> <status>` without the brief flag. The task must be listed as owned by this node; otherwise stop (task ownership conflict). Collect for the report: every `<WARN>` line of `<in>` and `<takeover>` (a missing repository is skipped with a warning); `dirty=`, `ahead=` or `behind=` above 0 on `<L:workspace>` or `<L:records>`; a memory path that fails `<memory check>` (this node would then read other memory than the rest); any checksum line of `<status>` that does not report agreement (copy nothing).

### Step 3: vault clone (remote nodes only)

```bash
git -C <vault clone> pull --rebase
```

Uncommitted changes make git refuse: list them, stash nothing, discard nothing. A conflict: `git -C <vault clone> rebase --abort`, resolve nothing. Either result is an exception in the report and does not stop work that does not depend on the vault. `<canonical node>` skips this step: its vault repository belongs to the publish and pull-back routines.

### Step 4: read HANDOFF.md

Read the `HANDOFF.md` of the task directory fixed in step 1 (the path `<takeover>` printed), then `STATUS.md` and the top entries of `worklog.md` in the reading order it gives. Check that the three sections under `<handoff headings>` are non-empty.

### Step 5: record and resume

Write the takeover entry in the task's `worklog.md` (format below; this node owns the task now). Then restate in at most five lines, which carry the contract's start-of-work report fields: node, task and owner line, and sync result; exceptions; the `HANDOFF.md` read with what waits on the human; the current step; the next step. Continue with the next step without asking for confirmation. Items waiting on the human are listed; work that does not depend on them proceeds. Watch scripts and scheduled actions that `HANDOFF.md` lists are started again only as the next step needs them, after the contract's online ownership check.

When the task was already owned by this node, `/takeover` is the contract's ordinary start-of-work routine for that task.

## Boundaries

State, not sessions.

- Session transcripts are never moved; the target starts a new session and continues from `HANDOFF.md`.
- Out of scope: everything the contract's scope statement lists as not travelling between nodes.
- Auto-memory moves only inside `<state repo>` (`<handoff>` and `<snapshot>` commit it). On a node that fails `<memory check>` the entries are not carried; the skill reports that and never copies memory files by hand.
- The pipelines start from `/handoff-to` and `/takeover`, or from the human's explicit request to hand a task to a named node. A remark that the session is ending is not a target. A context compaction triggers only the three-file update of step 3, never `<handoff>`.

Task ownership.

- The owner of a task changes only through `<handoff>` (departure) and `<takeover>` (arrival) and is never edited by hand. Two writers on one task are possible only through a force the human decided on. The skill passes the force flag to `<takeover>` only when the human typed `--force` in `/takeover`.
- When the owner of a task is not this node, this node writes nothing to that task directory and does not advance the task (bus batches, dispatch, watch scripts, research logs for it). Other tasks and the global resources are written as the contract allows.

Repositories.

- Report-only repositories (papers, code, delivery bus, plugin source, as the contract lists them, and `<workspace root>` for `<handoff>`) are only reported by `<handoff>` and `<snapshot>`; the skill never commits or pushes them on this account. Where the contract makes a repository read-only on remote nodes, that holds here.
- The vault moves only by git: `<canonical node>` to the center by the publish routine; a remote node to the center by the write-vault routine; the center to `<canonical node>` only when the human runs `<pull-back name>`. On `<canonical node>` the skill runs `<vault publish command>` only under the condition in Step 1 and otherwise reads. It never writes the canonical vault from a remote node, never runs `<pull-back name>`, and never runs backup or scheduler commands the contract reserves to the human.
- `<records repo>` must already be a git repository. The skill never runs `git init`, `git clone` or the tool's bootstrap to repair a node.
- No force push anywhere; no `git add -A`, `git add .` or `git commit -a` in `<workspace root>` or the vault; no change to git identity; secondary copies are written only through `<post-handoff step>` or `<mirror>`.
- A secondary copy or a public hosting service is never a relay when the center is unreachable.

Nodes.

- Both ends must be online: the departing node reaches the center, and the target answers ssh with a valid login. An expired login ends the hand-off before any state moves; the assistant cannot perform an interactive login, and credentials are never copied between nodes.
- A node the contract marks as available on demand (powered on when needed) is not a target for an unattended trip; the contract names the always-on alternatives. A node with `<conn:node>` "none" skips the ssh steps, and the human runs `/takeover` there.
- The commands exist only where the installed kit is `<kit min version>` or later. Where the contract says a node's kit copy is not updated by `<in>`, the kit there changes only when the human updates it. Where `/takeover` is missing, the first message in the new session is `<fallback opening>`: it runs the contract's start-of-work routine without this reference's preconditions and fixed worklog entry.
- The workspace write gate stays in force.

## Failure table

Report each failure in the contract's fault-report layout, in the conversation language; the last column lists what it must contain. Connectivity failures get one retry. Record the failure in the worklog only when this node owns the task and no unconfirmed ownership state is pending; otherwise report it to the human only. "Ends at" names the step; "Ownership handed over" answers for the center.

### Departure

| Failure | Detected by | Ends at | Ownership handed over | Tell the human |
|---|---|---|---|---|
| Contract not found | Doc Resolution finds no `MULTI-NODE-SOP.md` | Preconditions | No | It is missing from the contract directory and the legacy root; nothing ran; place it or point `RESEARCH-CONTEXT.md` at it. |
| Contract incomplete | The skill interface section is missing, or does not declare a placeholder that a step for this node needs, or describes tool behaviour that differs from the table above | Preconditions | No | Which placeholder or behaviour; nothing ran; the contract is the human's to complete; the skill guesses no value. |
| Node not enabled | `<tool>` missing or not executable; `git -C <state repo> remote` does not list `<center remote>`; `<records repo>/.git` missing; `<status>` exits non-zero | Preconditions | No | Which of these holds; the node is not enabled; the assistant does not bootstrap, clone or `git init`. |
| Invalid target | `<node>` is not in `<labels>`, is an unlabelled row, or equals `<this node>` | Preconditions | No | The valid labels; staying on this node needs no hand-off (`<snapshot>` checkpoints in place). |
| This node does not own the task | After the fetch of item 5, the local owner label or the center's label differs from `<this node>`, or the record is missing | Preconditions | No (nothing to hand over: this node does not own it) | Both owner lines verbatim (local, and the center's); nothing was written; the force flag of `<takeover>` on this node is the human's own command, after they know the former owner no longer writes. The center names this node while the local record names another: the local copy is out of date and a plain `<in>` updates it. The local record names this node while the center names another: that node took the task after this node's last sync; report it as the fault row task ownership conflict says, with the unpushed commits and uncommitted changes in the task directory listed, and let the human decide. |
| Center unreachable | `<center probe>` fails twice, or the `git fetch` of item 5 fails twice | Preconditions | No | The center cannot be reached; nothing changed; no secondary copy or hosting service is used as a relay; retry when the connection returns. |
| No single task directory | No argument, and none or several candidates under `<records repo>`; or the argument names no directory there | Preconditions | No | Which directories qualify; ask which one is handed over; no directory is created for the hand-off. |
| Target unreachable or not enabled | The `test -x` probe exits 255 (no ssh connection) or 1 (no `<tool>` there) | Preconditions | No | Which of the two, with the ssh error line verbatim. Exit 255 has two causes: the target is offline (the contract's node table says which nodes are on demand and which are always on), or this node has no route to it (`Host key verification failed`, `Could not resolve hostname`): the route from this node is the human's to set up. They set it up and run `/handoff-to` again, or state that they verified the node themselves (`<tool>` present, login valid); the statement is recorded in the worklog entry, and items 7, 8 and 10 and step 5 are skipped. |
| Target login invalid | The login probe exits non-zero (124 means timed out) or prints nothing | Preconditions | No | The login on `<node>` needs an interactive login that the assistant cannot do; no state moved; the same override as above (fault row expired login). |
| Required section cannot be written | One of the three sections would stay empty because this session lacks the facts | Step 3 | No | Which section and which fact is missing; ask only for that. |
| Vault not ready on `<canonical node>` | `<vault readiness check>` reports not ready, after `<vault publish command>` when the contract allows it | Step 1 | No | The check's output; the publish routine the human runs (and `<pull-back name>` first when the check reports a pending pull-back that blocks publishing); then `/handoff-to` again. |
| Vault push failed on a remote node | A stop condition of the write-vault routine: wrong identity, the author check prints a line, a staged path outside the allowed prefixes, a push rejected after the one rebase-pull, or a rebase conflict (`git rebase --abort` first) | Step 1 | No | The condition and the paths; no force; the contract's merge-conflict and divergence handling; the hand-off waits. |
| `<handoff>` refused: another node owns the task | `<handoff>` exits non-zero; the center's owner label differs from `<this node>` | Step 4, before any push | No | The owner line verbatim; nothing was pushed; the local edits stay uncommitted; this node writes nothing more to the task; `<takeover>` with the force flag is the human's own command. |
| `<handoff>` refused: state repo not syncable | `<handoff>` exits non-zero with a `<FAIL>` line for `<L:state>`; both owner labels are `<this node>`. A `<FAIL>` line naming a missing repository or remote is the node-not-enabled case. | Step 4, before any push | No | The `<FAIL>` line; nothing was pushed; merge conflict: the contract's merge-conflict handling (no reset, no force); no connection: the contract's center-unreachable handling. |
| `<handoff>` stopped before the ownership write | `<handoff>` exits non-zero with a `<FAIL>` line for `<L:records>` (add, commit, merge or push), or with the message that the task content has not all reached the center; the owner label is `<this node>` | Step 4 | No | The repository and what was already pushed; the ownership is unchanged; a refused push means the center holds commits this node lacks (no force; the human decides); once the cause is fixed the same `/handoff-to` can run again, and a repository already pushed needs no push. |
| Pre-push check failed | `<handoff>` exits non-zero with a `<FAIL>` line saying that unpushed commits changed the task directory of another node and that directory differs from the center | Step 4 | No | The line verbatim and the directory named; nothing was pushed, so this task's hand-over stops with it; report it as the fault row task ownership conflict says, listing the unpushed commits; the human decides what to keep. |
| Ownership write not accepted | `<handoff>` exits non-zero at its last action with a `<FAIL>` line for `<L:state>` or a message that the write was not accepted; the owner label is `<this node>` | Step 4, last action | No: the ownership is unchanged; in the concurrent case below the change is pending | The line verbatim; the tool has undone the rejected local change; once the cause is gone the same `/handoff-to` can run again unchanged, except in the concurrent case below. When the tool reports the ownership state as unconfirmed (a push was sent and its outcome is unknown), this node does not write the task directory until `<in>` has refreshed the data and the owner line has been read. When the message says that HEAD was advanced by a concurrent run, the tool did not undo its local ownership commit: it is a pending ownership change that the next `<snapshot>` on this node (or a push by the other run) sends to the center, and this node already reads the target as the owner. Do not retry the `/handoff-to`, write nothing to the task directory, do not restart the watchers, and report to the human; once the other run has ended, run `<in>` and run Step 4's Verify (the owner line shows the target and ahead is 0). The pending state ends only with the next `<snapshot>` on this node: if the scheduled `<snapshot>` was stopped before the handoff, report that to the human; the human decides whether to give up the change, and this node does not reset it. Record the failure in the worklog only while this node is still the owner and no pending state exists (the tool undid its local change and reported none, or `<in>` and the owner line then show this node); otherwise report it to the human only and record it after `<in>` shows this node as the owner. A recorded entry reaches the center with the next `<snapshot>` or with the retry. |
| Verification failed after `<handoff>` | The owner label read after the fetch is not `<node>`, or `<status>` shows `ahead=` not 0 (or unknown) on `<L:state>` or `<L:records>` | Step 4, verify | Not confirmed; treat as No | The lines verbatim; do not say the hand-off is done; handle it as the contract's center-unreachable row says. |
| Target preparation failed | The remote `<in>` exits non-zero (124: timed out; 255: no connection), or the task is not listed as owned by `<node>` there | Step 5 | Yes: the center names the target as the owner. If the remote output shows another node as the owner, report a task ownership conflict instead. | The hand-off is complete on the center; the target is not pre-synced; `/takeover` there runs `<in>` itself; the remote `<FAIL>` lines verbatim. |

### Arrival

| Failure | Detected by | Ends at | Ownership taken | Tell the human |
|---|---|---|---|---|
| Contract not found, contract incomplete, or node not enabled | As in the departure rows of these names | Preconditions | Nothing taken | As in the departure rows of these names. |
| Task owned by another node | `<takeover>` exits non-zero with a `<FAIL>` line that names the owner; the owner label differs from `<this node>` | Step 1 | Not taken; owner unchanged | The owner line verbatim; nothing written; `/takeover <task directory> --force` is the way when the human knows the former owner no longer writes; its effect is that, once the former owner has refreshed its ownership data, its writes to this task are blocked and what it has not pushed does not reach the center. |
| State repo not syncable | `<in>` or `<takeover>` exits non-zero with a `<FAIL>` line for `<L:state>` printed before the list of changed `HANDOFF.md` files (the run stopped there) | Step 1 | Unknown; unchanged | The line verbatim. Merge conflict: stop; the tool leaves the repository as it was; no reset or manual merge. No connection: one retry, then work may continue from the last synced state only when the local owner label is `<this node>`, with "not synced" in the report; otherwise treat it as a task ownership conflict. |
| Records repo not updated | `<in>` or `<takeover>` prints a `<FAIL>` line for `<L:records>` (merge conflict, refused fast-forward, or not a repository) | Step 1 | Not taken | Stop: this repository decides what to resume. It is untouched; show `git -C <records repo> status --short`; no stash, checkout, reset or merge by hand (fault rows merge conflict and fast-forward failure). |
| Another repository not updated | `<in>` prints a `<FAIL>` line for `<L:workspace>` or a report-only repository | Step 1; the other repositories were still processed | Not affected | The name; the repository is untouched; work that does not depend on it may continue; it is an exception in the report. |
| Takeover did not happen | `<takeover>` exits non-zero for a reason other than the owner row: a `<FAIL>` line printed after the sync, or the message that the ownership write was not accepted | Step 1 | No: the ownership keeps its former value, except in the concurrent case, where the change is pending | The lines verbatim; the tool has undone the rejected local change, except when the message says that HEAD was advanced by a concurrent run (the local ownership commit is then kept and not undone); after the cause is handled the human issues `/takeover` again (with `--force` only if they type it). When the tool reports the ownership state as unconfirmed, this node does not write the task directory until `<in>` has refreshed the data and the owner line has been read. When it reports that HEAD was advanced by a concurrent run, the kept commit is a pending ownership change (the owner is already this node on the local record); the human does not issue `/takeover` again unchanged: once the other run has ended, run `<in>` and check that the owner line shows this node and ahead is 0 (Task owner labels), and if the scheduled `<snapshot>` was stopped, report that to the human. |
| Vault clone step failed | `git pull --rebase` refuses (uncommitted changes) or conflicts | Step 3 | Already owned by this node | Uncommitted: the list, nothing stashed or discarded. Conflict: `rebase --abort` done, nothing resolved. It is an exception in the report; work that does not depend on the vault continues. |
| No single HANDOFF.md, or an incomplete one | Step 1 yields none or several candidates and no argument was given, or the task's `HANDOFF.md` is missing, or a required section is empty or missing | Step 1 or step 4 | Already owned by this node when `<takeover>` ran; otherwise not taken | The candidates, or the empty section; ask which task continues. For an empty section: the departing side did not meet its rule; continue only from the next-step list of `STATUS.md` when it is non-empty. |

## Worklog entries

Fixed format. The newest entry goes directly under the title of the task's `worklog.md` (agent-workspace skill). Write it in the worklog's own language and heading style; the fields and their order do not change. Times are ISO 8601 with offset (`date +%Y-%m-%dT%H:%M:%S%z`).

Departure entry, written in step 3 before `<handoff>`. After a successful `<handoff>` this node no longer owns the task and writes nothing more to it: the results of steps 4 and 5 go to the human in the report and are recorded by the target in its takeover entry.

```markdown
## <date as the worklog writes it> (hand-off <from> to <to>)

**Hand-off <from> to <to>: in progress | stopped at step <n>.**

### Hand-off steps
- preconditions: target ssh <ok | skipped>; target login <ok | skipped | confirmed by the human>; target kit <version | unknown | skipped>; memory path <in state repo | not in state repo, entries not carried>
- step 1 vault: <commit hash and subject | nothing pending | ready at <check timestamp> | published by <vault publish command> at <time> | pending pull-back>
- step 2 workspace: <uncommitted paths and unpushed commits listed in HANDOFF.md, N paths and M commits | clean>
- step 3 three files: updated; the three sections non-empty
- step 4 handoff: about to run at <ISO time>

### Failure
- step <n>; command; exit code; first <FAIL> line verbatim; ownership handed over: no | yes
- watch scripts and scheduled actions stopped in step 3: <started again (names) | none were running | not started again: reason>
```

The Failure sub-section is added only when a failure happens up to and including `<handoff>`: this node still owns the task on the center, and the entry reaches the center with the next `<snapshot>` or with the retry. It is written only under the condition of Departure step 4 (this node is still the owner and no unconfirmed ownership state is pending); otherwise the failure goes to the human only. A rerun after a failure keeps the earlier Failure lines and updates the status line and the step lines of the same entry instead of adding a second entry.

Arrival entry, written in arrival step 5 after `<takeover>` exited 0:

```markdown
## <date as the worklog writes it> (takeover on <node>)

**Took over on <node> from <former owner> at <ISO time>.**

### Takeover steps
- in: exit 0; updated repositories <names | none>
- takeover: exit 0; owner line <verbatim>; forced <yes | no>
- vault clone: <pulled | skipped (canonical node) | refused: uncommitted changes | conflict, rebase aborted>
- handoff read: <path>; exceptions <none | list>
```

A failure that stops arrival is recorded only when this node owns the task (after a `<takeover>` that exited 0); otherwise it goes to the human only.
