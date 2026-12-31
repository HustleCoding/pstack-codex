---
name: interrogate
description: "Use for \"interrogate\", \"adversarial review\", \"panel review\", \"challenge this\", \"stress test this code\", \"find blind spots\", or \"tear this apart\". Multiple LLM reviewers challenge changes from independent angles."
---

# Interrogate

Use independent contexts and the configured reasoning efforts, not assigned personas. The deliverable is a synthesized verdict. Do NOT auto-apply changes.

Follow the [Astra 6.3 routing rules](../setup-pstack/SKILL.md#routing) for every child.

## Step 1, Determine Scope

Identify what to review from context:

- If the user points at specific files or a diff, use that.
- If on a feature branch, run `git diff main...HEAD` (or the appropriate base branch) for the full changeset.
- If the user's message references recent work, gather the relevant files.

Package the diff or file contents with any surrounding context files the reviewers need to understand the code.

## Step 2, Intent

Before spawning reviewers, state the intent in one clear paragraph from the user's message, commit messages, the PR description if one exists, and the code. If you're unsure about the intent, ask the user before proceeding.

## Step 3, Spawn Reviewers

Launch one Codex collaboration reviewer per entry in model route `interrogate reviewers`, bounded by available slots. Keep all seats even though the model is the same. Each receives the same prompt, evidence, and rubric and is told the task is read-only. Do not invent a read-only spawn parameter.

Use fresh contexts and name the tasks `pstack_reviewer_1`, `pstack_reviewer_2`, and so on for the [routing audit](../poteto-mode/references/independent-checks.md#audit-a-completed-turn). When the panel supplies the review for a high-impact change, give it the original requirements without the author's rationale. A panel cannot replace the separate live check.

Read `references/reviewer-prompt.md` and fill in the same template for every reviewer with the stated intent, the diff or file contents, the rubric from `references/rubric.md`, and the code-quality lens from `references/code-quality-review.md`.

## Step 4, Synthesize

Merge duplicate findings and attribute each to the reviewer labels and efforts that raised it. Check the evidence behind every finding, including lone reports. Note disagreements. Agreement between runs of one model is not independent confirmation of a bug.

## Step 5, Lead Judgment

You are the lead reviewer, a pragmatic senior engineer, not a neutral aggregator. Read `references/lead-judgment.md` for the full framework. Put every finding in one of four buckets, with the reviewers that raised it and a one-line rationale.

- **Act on**. Real issues affecting correctness, security, or maintainability given the actual goals. They would block a real PR.
- **Consider**. Legitimate, but you're not sure they outweigh the cost of addressing them now. Worth the user's attention.
- **Noted**. Technically valid but not actionable. Context-dependent, premature optimization, or low-impact at this stage.
- **Dismissed**. Wrong, nitpicky, or missing context, with a brief reason.

## Output Format

### Intent
> [The stated intent paragraph from Step 2]

### Reviewers
- Reviewer [label]: [model and effort], [N findings] (one bullet per reviewer)

### Act On
[Each: description, which reviewers raised it, why it matters.]

### Consider
[Each: description, which reviewers raised it, the tradeoff.]

### Noted
[Brief list.]

### Dismissed
[Each with a brief rationale.]

### Agreement Map
[Where reviewers agreed and diverged, and what that pattern tells us.]
