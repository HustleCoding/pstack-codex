# pstack configuration for Codex

## Parent task

- runtime: Codex
- recommendation: gpt-6.3-astra@xhigh for daily coding and final synthesis
- boundary: pstack cannot change the active task model or reasoning effort; select them when starting the task

## Budget

- profile: balanced
- policy: balanced preserves the per-role efforts below; unlimited, large, medium, and small target max, xhigh, high, and medium respectively, using a supported effort at or below the target
- verified: 2026-12-11 from the active Codex collaboration schema

## Model routes

- default child: gpt-6.3-astra@medium
- routine work: gpt-6.3-astra@medium
- complex work: gpt-6.3-astra@xhigh
- bug-fix: gpt-6.3-astra@high
- perf-issue: gpt-6.3-astra@xhigh
- hillclimb: gpt-6.3-astra@high
- hardest tasks: gpt-6.3-astra@max
- how explorers: gpt-6.3-astra@medium
- how explainer: gpt-6.3-astra@high
- why investigators: gpt-6.3-astra@medium
- why synthesizer: gpt-6.3-astra@high
- arena runners: gpt-6.3-astra@medium, gpt-6.3-astra@high, gpt-6.3-astra@xhigh
- architect runners: gpt-6.3-astra@high, gpt-6.3-astra@xhigh, gpt-6.3-astra@max
- interrogate reviewers: gpt-6.3-astra@high, gpt-6.3-astra@xhigh, gpt-6.3-astra@max
- arena cross-judge pool: gpt-6.3-astra@max, gpt-6.3-astra@xhigh, gpt-6.3-astra@high
- reflect tooling: gpt-6.3-astra@low
- reflect judgment: gpt-6.3-astra@high
- reflect divergent: gpt-6.3-astra@xhigh
- reflect synthesizer: gpt-6.3-astra@high
- swarm workers: gpt-6.3-astra@medium

## Runtime policy

- model routing: only gpt-6.3-astra; use a fresh child with minimal task-local context, fork_turns: "none", and the route's model and reasoning_effort. Never substitute another model. If overrides are unavailable, inherit only from a confirmed gpt-6.3-astra parent and report the actual effort. Otherwise report the unavailable route.
- maximum parallel children: 3
- default arena candidates: 3
- default review panel: 3
- simple investigations: main agent
- complex investigations: up to 3 parallel explorers, then parent synthesis
- swarm: use bounded parallel workers for coverage, races, and exploration; use arena for design bakeoffs
- subagent isolation: separate output paths or worktrees for writers
- memory source: Codex memory index first, scoped task history second
- verification: real artifact plus focused automated checks
- browser verification: installed browser, computer-use, or project verification skill
- pull request creation: only when the user or active workflow authorizes publication
- pull request follow-through: inspect checks and review feedback until the requested terminal state
- PR monitoring: bundled watch-pr with Bun and authenticated gh
- merge authority: require an explicit request to merge, land, ship, or enable merge when ready
- external writes: stay inside the user's request and existing authority
- prose: unslop
