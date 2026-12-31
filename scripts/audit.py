#!/usr/bin/env python3

from argparse import ArgumentParser
from pathlib import Path
import re
import sys


REPO_ROOT = Path(__file__).resolve().parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(REPO_ROOT / "skills/poteto-mode/scripts"))
from pstack_routes import MODEL, PANEL_ROUTE_COUNT_SETTINGS, model_routes


FORBIDDEN = {
    ".cursor/": "Cursor filesystem path",
    "Task tool": "Cursor Task tool",
    "`Task`": "Cursor Task call",
    "pstack-models.mdc": "Cursor model rule",
    "`/loop": "Cursor loop command",
    "/deslop": "Cursor-only cleanup skill",
    "cursor.com/docs": "Cursor runtime documentation",
    "subagent_type": "Cursor subagent type",
    "run_in_background": "Cursor Task option",
    "agent-transcripts": "Cursor transcript layout",
    "Cursor's `/loop`": "Cursor loop command",
    '@cursor-skill/': "Cursor package namespace",
    'environment: "cloud"': "Cursor cloud environment",
    "cursor-team-kit": "Cursor-only plugin dependency",
    "Task schema": "Cursor Task schema",
    "Cursor dashboard": "Cursor dashboard runtime",
}
AUDITED_SUFFIXES = {".md", ".ts", ".js", ".mjs", ".json", ".sh"}
FOREIGN_MODELS = re.compile(r"\b(?:claude-[a-z0-9.-]+|grok-[a-z0-9.-]+|fable-[a-z0-9.-]+)\b", re.I)
MODEL_ROUTE_REFERENCE = re.compile(r"model route `([^`]+)`")


def parse_args():
    parser = ArgumentParser()
    parser.add_argument("--skills-root", type=Path, default=REPO_ROOT / "skills")
    parser.add_argument("--config", type=Path, default=REPO_ROOT / "config.example.md")
    parser.add_argument("--allowed-model", choices=[MODEL], help="Require an exact match with the pinned model")
    return parser.parse_args()


def frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        raise ValueError("missing opening frontmatter delimiter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("missing closing frontmatter delimiter")
    fields: dict[str, str] = {}
    for line in text[4:end].splitlines():
        if ":" not in line:
            raise ValueError(f"invalid frontmatter line: {line}")
        key, value = line.split(":", 1)
        if key.strip() in fields:
            raise ValueError(f"duplicate frontmatter field: {key.strip()}")
        fields[key.strip()] = value.strip()
    return fields, text[end + 5 :]


def main() -> int:
    args = parse_args()
    errors: list[str] = []
    route_references: set[str] = set()
    names = [line.strip() for line in (REPO_ROOT / "manifest.txt").read_text().splitlines() if line.strip()]

    if len(names) != len(set(names)):
        errors.append("manifest.txt: duplicate skill names")
    for helper in ("audit_run.py", "pstack_routes.py"):
        path = args.skills_root / "poteto-mode/scripts" / helper
        if not path.is_file():
            errors.append(f"{path}: missing runtime audit dependency")
    actual_names = {p.name for p in args.skills_root.iterdir() if (p / "SKILL.md").is_file()}
    if args.skills_root.resolve() == (REPO_ROOT / "skills").resolve():
        for name in sorted(actual_names - set(names)):
            errors.append(f"manifest.txt: unlisted skill: {name}")

    for name in names:
        folder = args.skills_root / name
        skill_file = folder / "SKILL.md"
        if not skill_file.is_file():
            errors.append(f"{name}: missing SKILL.md")
            continue

        text = skill_file.read_text()
        try:
            fields, _ = frontmatter(text)
        except ValueError as exc:
            errors.append(f"{name}: {exc}")
            continue

        if set(fields) != {"name", "description"}:
            errors.append(f"{name}: frontmatter fields are {sorted(fields)}")
        if fields.get("name") != name:
            errors.append(f"{name}: frontmatter name is {fields.get('name')!r}")
        if not fields.get("description"):
            errors.append(f"{name}: empty description")

        for path in folder.rglob("*"):
            if {"node_modules", "__pycache__"} & set(path.relative_to(folder).parts):
                continue
            if not path.is_file() or path.suffix not in AUDITED_SUFFIXES:
                continue
            contents = path.read_text()
            route_references.update(MODEL_ROUTE_REFERENCE.findall(contents))
            for token, reason in FORBIDDEN.items():
                if token in contents:
                    errors.append(f"{path}: {reason}: {token}")

            if re.search(r"(?m)^(<<<<<<<|=======|>>>>>>>)", contents):
                errors.append(f"{path}: unresolved merge conflict")
            for model in FOREIGN_MODELS.findall(contents):
                errors.append(f"{path}: non-Codex model: {model}")
            for target in re.findall(r"\]\(([^)]+)\)", contents) if path.suffix == ".md" else []:
                if "://" in target or target.startswith("#"):
                    continue
                relative_target = target.split("#", 1)[0]
                if (relative_target.startswith(("./", "../")) or relative_target.endswith((".md", ".sh", ".mjs", ".ts"))) and not (path.parent / relative_target).exists():
                    errors.append(f"{path}: missing Markdown target {target}")

            for match in re.finditer(r"(?<!/)(?:references|playbooks)/[A-Za-z0-9_.\-/]+", contents):
                relative = match.group(0).rstrip(".,:;)")
                if not (folder / relative).exists():
                    errors.append(f"{path}: missing referenced path {relative}")

    setup_text = (args.skills_root / "setup-pstack" / "SKILL.md").read_text() if (args.skills_root / "setup-pstack" / "SKILL.md").is_file() else ""
    example = re.search(r"```md\n(.*?)\n```", setup_text, re.S)
    if example and example.group(1).strip() != (REPO_ROOT / "config.example.md").read_text().strip():
        errors.append("setup-pstack: configuration example differs from config.example.md")

    routes, route_errors = model_routes(args.config)
    errors.extend(route_errors)
    route_names = set(routes)
    for role in sorted(route_references - route_names):
        errors.append(f"{args.config}: missing model route referenced by a skill: {role}")
    for role in sorted(route_names - route_references):
        errors.append(f"{args.config}: unused model route: {role}")

    if errors:
        print("pstack audit failed")
        for error in errors:
            print(f"- {error}")
        return 1

    print(f"pstack audit passed: {len(names)} skills")
    return 0


if __name__ == "__main__":
    sys.exit(main())
