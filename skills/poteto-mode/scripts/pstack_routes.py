"""Read and validate the model routes shared by both pstack audits."""
from pathlib import Path
import re

MODEL = "gpt-6.3-astra"
MODEL_ROUTE_VALUE = re.compile(rf"({re.escape(MODEL)})@(low|medium|high|xhigh|max|ultra|persistent)")
PANEL_ROUTE_COUNT_SETTINGS = {
    "arena runners": "default arena candidates",
    "architect runners": "default arena candidates",
    "interrogate reviewers": "default review panel",
}


def model_routes(config_path: Path) -> tuple[dict[str, list[tuple[str, str]]], list[str]]:
    errors: list[str] = []
    routes: dict[str, list[tuple[str, str]]] = {}
    if not config_path.is_file():
        return routes, [f"{config_path}: missing config"]

    text = config_path.read_text()
    recommendations = re.findall(r"(?m)^- recommendation: (.+?) for ", text)
    if len(recommendations) != 1:
        errors.append(f"{config_path}: expected exactly one parent-task recommendation")
    elif not MODEL_ROUTE_VALUE.fullmatch(recommendations[0]):
        errors.append(f"{config_path}: expected {MODEL}@effort for parent task, got {recommendations[0]}")

    marker = "## Model routes\n"
    start = text.find(marker)
    if text.count(marker) != 1:
        return routes, [f"{config_path}: expected exactly one '## Model routes' section"]
    section_start = start + len(marker)
    section_end = text.find("\n## ", section_start)
    section = text[section_start : section_end if section_end >= 0 else len(text)]

    for line in section.splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"- ([a-z][a-z0-9 -]*): (.+)", line)
        if not match:
            errors.append(f"{config_path}: invalid model-route line: {line}")
            continue
        role, raw_values = match.groups()
        if role in routes:
            errors.append(f"{config_path}: duplicate model route: {role}")
            continue

        parsed_values: list[tuple[str, str]] = []
        for raw_value in raw_values.split(", "):
            value_match = MODEL_ROUTE_VALUE.fullmatch(raw_value)
            if not value_match:
                errors.append(f"{config_path}: expected {MODEL}@effort for {role}, got {raw_value}")
                continue
            parsed_values.append(value_match.groups())
        routes[role] = parsed_values

    for role, count_setting in PANEL_ROUTE_COUNT_SETTINGS.items():
        count_match = re.search(rf"(?m)^- {re.escape(count_setting)}: ([0-9]+)$", text)
        if not count_match:
            errors.append(f"{config_path}: missing panel count setting: {count_setting}")
            continue
        expected_count = int(count_match.group(1))
        actual_count = len(routes.get(role, []))
        if actual_count != expected_count:
            errors.append(f"{config_path}: {role} needs {expected_count} entries, found {actual_count}")

    for role, values in routes.items():
        if role not in PANEL_ROUTE_COUNT_SETTINGS and role != "arena cross-judge pool" and len(values) != 1:
            errors.append(f"{config_path}: {role} needs exactly one route entry")
    if not routes.get("arena cross-judge pool"):
        errors.append(f"{config_path}: empty arena cross-judge pool")
    limit_match = re.search(r"(?m)^- maximum parallel children: ([0-9]+)$", text)
    if not limit_match or int(limit_match.group(1)) < 1:
        errors.append(f"{config_path}: maximum parallel children must be positive")
    return routes, errors
