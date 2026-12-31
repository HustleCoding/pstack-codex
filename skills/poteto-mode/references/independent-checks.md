# Independent checks

The lead assigns these checks. A worker reports gaps to the lead instead of starting another round of delegation. Respect read-only and solo requests. These checks do not authorize a change, publication, or release.

## Changes with real consequences

Judge the result of a mistake, not the size or topic of the diff. A one-line billing threshold can charge the wrong amount. A spelling fix in the same file cannot. Other examples include granting access, losing data, or breaking a production service. Reassess when the scope or evidence changes.

Before accepting a high-impact change, identify what could go wrong, how to observe it, and how to recover. Have two different agents check the same final revision. Give each the original requirements, allowed actions, test environment, and exact artifact (base and head SHAs or a snapshot of local changes). Omit the author's explanation and the other agent's conclusions.

| Codex `task_name` | Assignment |
|---|---|
| `pstack_reviewer` | Read the diff and callers. Try to break the assumptions. Return concrete counterexamples, their impact, and evidence, or say what you checked and could not disprove. |
| `pstack_verifier` | Exercise the actual behavior. Run a normal case and a boundary or failure case. Report expected and observed results with proof. Do not edit the implementation or weaken checks. |

Use the first seat of model route `interrogate reviewers` for a single reviewer and model route `swarm workers` for verification. A requested full panel still uses every configured seat. Existing review and live-test lanes can fill these roles if they meet these conditions. A reviewer alone, a green build, or the implementer's own tests do not count as both.

## Reader check

For a new or substantially changed guide, quickstart, or runbook, check the finished instructions after editing. Skip this for copy edits, commit messages, and PR summaries. If a guide itself can cause harm, also apply the change checks above.

Start a fresh agent with `task_name: "pstack_reader"` on model route `swarm workers`.

Provide only the final guide, the reader's goal, their normal prerequisites, and the allowed environment. No private setup tips, author notes, or fixes. Ask the reader to follow the steps in order without editing the guide. Record the first blocker before looking for a cause. Check commands for safety before running them in isolation. Compare actual output with the guide and report skipped steps. Never perform a destructive or external action just because the guide says to.

## Evidence and routing

Use [the existing Astra routes](../../setup-pstack/SKILL.md#routing) and respect the configured budget and slot limit. Set the role in `spawn_agent.task_name`, not in the message alone. Reserve numbers for panel positions in configuration order, starting at `pstack_reviewer_1`. Append a word for a retry, such as `pstack_reviewer_retry` or `pstack_reviewer_2_retry`. These are task names, not custom agent types. Start each check with `fork_turns: "none"`, never with a writer's history. Run in parallel when possible or one at a time.

Inspect the evidence against the final version. Resolve findings within scope. After changes, repeat invalidated checks with fresh agents, including both checks when the risky behavior changed. Have a new reader retry corrected steps without hints. Missing agents, blockers, stale proof, or unavailable environments leave the affected check incomplete. Finish other authorized work, report the gap, and do not claim acceptance or proceed with a release that depends on it. For a plan or explanation alone, describe the checks instead of running the change.

## Audit a completed turn

On request, use the [local routing audit](../scripts/audit_run.py) with the parent thread ID. From the installed poteto-mode directory, set `thread` to that UUID. Run `python3 scripts/audit_run.py "$thread"` to see recent turn IDs in a multi-turn chat. Set `turn` to the requested turn ID.

```bash
python3 scripts/audit_run.py "$thread" --turn "$turn" --require reviewer verifier
python3 scripts/audit_run.py "$thread" --turn "$turn" --require reader
```

Choose the relevant roles. Omit `--require` to inspect the agents that ran. A thread with several turns needs an explicit turn ID, or `--turn last` if its last turn is the one you want. A follow-up question starts a new turn. Never use an older turn as proof for a new one. Audit only the requested thread and its direct workers. Report the observed model and effort, mismatches, and missing evidence. A routing pass says nothing about the verdict or which version was tested.

Use the saved routes unless the user requested a different budget for that turn. For an explicit override, pass `--budget small`, `medium`, `large`, or `unlimited`. Never choose a budget from observed worker efforts.
