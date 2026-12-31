# pstack for Codex

This repository ports [pstack](https://github.com/cursor/plugins/tree/main/pstack) from Cursor to Codex.

The engineering principles and playbooks remain pstack's. The runtime integration is native Codex:

- Codex collaboration agents instead of Cursor `Task` and `poteto-agent`
- GPT-6.3 Astra only, with reasoning effort selected by role
- Codex memory and task history instead of Cursor transcript paths
- Codex browser, computer-use, GitHub, and automation tools
- `.codex/skills` for global and project-local skills

The port tracks upstream **0.15.51** ([latest pstack change](https://github.com/cursor/plugins/commit/aa9d1dfec8a1e0a24e6cd71fb4f85d8ce66e75cb)) and includes **59 skills**. This update adds `reframe`, `no-prose`, Lean 4 proof charts, and stronger controls for blinded evaluations. See [the port record](docs/upstream-port.md) for Codex adaptations.

## Install

```bash
git clone https://github.com/HustleCoding/pstack-codex.git
cd pstack-codex
./scripts/install.sh
```

The installer validates the source, then backs up any same-named global skills before writing to `~/.codex/skills`. It preserves unrelated skills and existing pstack configuration. `./scripts/install.sh --dry-run` shows the changes without writing files. Local dependency caches are excluded.

Restart Codex or start a new task after installation so the refreshed skill catalog loads.

## Configure

Ask Codex:

```text
Use setup-pstack and configure pstack with your recommended Codex settings.
```

The setup skill writes [these routes](config.example.md) to `~/.codex/pstack/config.md`. All roles use **`gpt-6.3-astra`**. The balanced profile varies only reasoning effort:

| Role | Reasoning effort |
|---|---|
| Tooling review | `low` |
| Routine work, exploration, swarm workers | `medium` |
| Bug fixes, hillclimbing, explanations, investigation synthesis | `high` |
| Parent, complex implementation, performance work | `xhigh` |
| Hardest tasks | `max` |
| Arena candidates | `medium`, `high`, `xhigh` |
| Architecture and review panels | `high`, `xhigh`, `max` |

Choose Astra 6.3 for the parent in Codex. Routes cannot change a running chat. Each panel seat gets a fresh context and a separate effort setting, not a different model. If the client cannot set overrides, pstack may inherit only from a confirmed Astra 6.3 parent and reports the actual effort. Otherwise the route is unavailable. The live slot limit and configured maximum bound parallelism.

The installer preserves existing settings. To migrate a previous profile, run `setup-pstack` and check the active installation with:

```bash
./scripts/audit.py --skills-root "$HOME/.codex/skills" --config "$HOME/.codex/pstack/config.md"
```

## Use

Start rigorous work with:

```text
Use poteto-mode. Diagnose this bug, prove the root cause, fix it, and verify on the real surface.
```

You can also invoke focused skills such as `how`, `why`, `architect`, `arena`, `swarm`, `interrogate`, `blast-radius`, `tdd`, and `teach`. Use `ketchup` to catch up on a long chat, `in-your-own-words` to check the agent understands the goal, and `sharpen` to rewrite a prompt before sending it.

For changes that affect billing, permissions, or other high-impact behavior, `poteto-mode` asks one agent to challenge the diff and another to exercise the final version. For a new or substantially revised guide, `technical-writing` asks a fresh reader to follow the steps. Both use the existing Astra routes. [Audit a completed turn](docs/usage.md#audit-a-completed-turn) to check which agents actually ran.

PR monitoring uses the bundled `poteto-mode` watcher. It requires Bun and an authenticated GitHub CLI:

```bash
bun --version
gh auth status
```

The watcher installs its pinned dependencies on first use and reads GitHub state without granting merge authority. Babysit stops at merge-ready. Shipping requires an explicit request to merge, land, or enable merge when ready.

Read the [Codex usage guide](docs/usage.md) for prompting, verification, longer runs, and repeated mistakes. Ask `Use poteto-help` for one prompt tailored to your task. Help answers the question without starting that workflow.

Balanced keeps the configured role efforts. Explicit child budgets override them: unlimited targets max, large xhigh, medium high, and small medium. Setup checks the live schema and never switches models.

## Check upstream

```bash
./scripts/check-upstream.sh
```

The script compares this port's recorded upstream commit with the current `cursor/plugins` main branch. It reports pstack changes without modifying the port.

After porting an upstream update, replace `UPSTREAM_COMMIT` with the reviewed upstream commit and run:

```bash
./scripts/audit.py
```

## Validate

```bash
./scripts/audit.py
python3 -m unittest discover -s tests -v
```

The audit checks skill discovery, frontmatter, references, runtime dependencies, and model routes. Tests exercise unsupported models and efforts, panel efforts and rejection of implicit model selection, incomplete plans, and installation with backup and config preservation. GitHub Actions also runs the bundled PR watcher tests and strict typecheck.

The Multi-phase plan playbook includes a complete checklist template. Check a filled plan with:

```bash
node skills/poteto-mode/scripts/check-plan.mjs /path/to/plan.md
```

The Codex checker accepts a stated positive lane count and screenshots or terminal receipts. Choose lanes by the behavior being proved and run them within the runtime's capacity.

## Attribution

pstack was created by [Lauren Tan](https://github.com/poteto) and is published in the [Cursor plugins repository](https://github.com/cursor/plugins/tree/main/pstack) under the MIT License. This repository is an independent Codex port and is not affiliated with Cursor or OpenAI.
