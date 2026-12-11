---
name: setup-pstack
description: Configure pstack for Codex, including delegation limits, review fan-out, memory sources, verification tools, and GitHub follow-through. Use for setup-pstack, "configure pstack", or changing how pstack runs in Codex.
---

# Setup pstack for Codex

When configuring pstack, write `~/.codex/pstack/config.md`. For routing alone, read the next section without running setup.

## Routing

Before spawning, read `~/.codex/pstack/config.md`. Use the example below for missing routes or entries that do not specify `gpt-6.3-astra`. Use **only** `gpt-6.3-astra`. Verify the live schema, then pass `model` and `reasoning_effort` separately on a fresh child with `fork_turns: "none"` and minimal task-local context. Full-history forks inherit both fields. Only inherit when overrides are unavailable and the parent is confirmed to be `gpt-6.3-astra`; disclose the inherited effort. If neither is possible, report the unavailable route.

## 1. Inspect the runtime

Check the capabilities available in the current Codex session:

- collaboration tools and the maximum number of concurrent agents
- thread and memory lookup tools
- browser or computer-use tools
- GitHub or `gh` access
- Bun when the user wants bundled PR monitoring
- the `skill-creator` and verification skills

Verify `gpt-6.3-astra` and its reasoning efforts against the live Codex model list. This port uses only that model. A full-history fork inherits both settings and cannot select a different effort.

## 2. Load current configuration

Read `~/.codex/pstack/config.md` if present. Preserve runtime preferences and compatible effort overrides. When upgrading older routes, replace other models and inheritance aliases with the explicit Astra routes below. Use the role defaults for the old stock configuration.

## 3. Choose budget and recommend settings

Use balanced by default. Keep the role-specific efforts and distinct panel entries. For an explicit budget, apply unlimited (max), large (xhigh), medium (high), or small (medium) to child routes, including each panel seat. Use the highest supported effort at or below the requested target on the same model. Report unsupported choices. Identify retired routes such as `how critics` and `cross-judge` before dropping them.

Show the proposed values and the reason for any meaningful change. Prefer the smallest useful fan-out. Three independent candidates or reviewers is the default when parallel judgment matters, bounded by the session's concurrency limit. Use one agent for narrow work and no subagent when delegation would add no independent value.

If the user already asked to apply your recommendations, write them without another confirmation. Ask only when a preference would materially change behavior and cannot be inferred.

## 4. Write the configuration

Use this shape, adjusted to the capabilities you verified:

```md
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
```

Keep the file factual. Omit unavailable integrations instead of leaving aspirational settings.

Recheck the live schema before writing. If Astra 6.3 is unavailable, report it rather than selecting any other model.

Keep the route names stable. Each entry is `gpt-6.3-astra@reasoning_effort`. Panel entries are comma-separated; launch one fresh child per entry in order, even when models match. The parent recommendation cannot change the active task. Follow the runtime policy above for clients without overrides.

## 5. Confirm and offer verification

Report the path written and the effective settings. Check whether the active project already has `.codex/skills/verify-*` or another real-user verification harness. If none exists, mention `create-verification-skill` once. If the work involves a race, a state machine, or a property tests rarely reach, mention `create-formal-verification-skill`. Create a project verification skill when the user asks.
