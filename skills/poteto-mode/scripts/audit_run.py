#!/usr/bin/env python3
"""Audit one completed Codex turn's routing, not work quality or release approval."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
from uuid import UUID

sys.dont_write_bytecode = True
from pstack_routes import MODEL, MODEL_ROUTE_VALUE, model_routes


ROLES = {"reviewer": "interrogate reviewers", "verifier": "swarm workers", "reader": "swarm workers"}
ROLE_NAME = re.compile(r"pstack_(" + "|".join(ROLES) + r")(?:_[a-z0-9][a-z0-9_]*)?")
BUDGET_EFFORT = {"small": "medium", "medium": "high", "large": "xhigh", "unlimited": "max"}


class Inconclusive(Exception):
    """Evidence is absent, incomplete or unsupported."""


class Mismatch(Exception):
    """Observed routing contradicts a requirement."""


def need(condition, reason):
    if not condition:
        raise Inconclusive(reason)


def check(condition, reason):
    if not condition:
        raise Mismatch(reason)


@dataclass
class Turn:
    id: str
    root: str
    done: bool = False
    settings: list = field(default_factory=list)
    contexts: list = field(default_factory=list)
    usage: list = field(default_factory=list)
    spawns: dict = field(default_factory=dict)
    activity: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    def summary(self, thread, root, responses):
        need(self.root and None not in self.spawns.values(), "incomplete turn or spawn metadata")
        check(self.root == root, "turn belongs to another request")
        if self.errors:
            raise Mismatch(self.errors[0])
        need(self.done and self.contexts and self.usage, "missing completion, context or usage")
        model, effort = self.contexts[0]
        check(model == MODEL, "unexpected turn model")
        need(MODEL_ROUTE_VALUE.fullmatch(f"{model}@{effort}"), "unsupported effort")
        for pair in self.contexts + self.settings:
            check(pair == (model, effort), "conflicting turn settings")
        for owner, used, response, tokens in self.usage:
            check(owner == thread and used == model, "usage thread or model mismatch")
            need(isinstance(response, str) and response.strip() and type(tokens) is int and tokens > 0,
                 "missing response evidence")
            check(response not in responses, "reused response")
            responses.add(response)
        return dict(thread=thread, turn=self.id, model=model, effort=effort, responses=len(self.usage))


def read_log(home, path, thread, parent=None, *, exclude_root=None):
    """Keep only routing evidence. A child rollout can start with copied parent events."""
    path = Path(path).resolve()
    need(path.name.endswith(thread + ".jsonl") and path.is_relative_to(home)
         and path.relative_to(home).parts[0] in ("sessions", "archived_sessions"),
         "unrecognized rollout path")
    turns, current, pending = {}, None, []
    with path.open(encoding="utf-8") as stream:
        first = json.loads(next(stream))
        meta = first["payload"]
        check(first["type"] == "session_meta" and meta["id"] == thread
              and meta.get("parent_thread_id") == parent, "session identity mismatch")
        start = meta.get("subagent_history_start_ordinal", 1)
        fresh = start == 1 and not meta.get("forked_from_id")
        check(fresh or (parent and meta.get("forked_from_id") == parent and start > 1),
              "ambiguous history boundary")
        for index, line in enumerate(stream, 1):
            if index < start:
                continue
            # A reused worker can record a new turn even if the lead lost its activity event.
            if exclude_root and exclude_root not in line and '"task_started"' not in line:
                continue
            row = json.loads(line)
            kind, data = row["type"], row["payload"]
            event = data.get("type")
            if exclude_root:
                if kind == "event_msg" and event == "task_started":
                    need(data.get("root_turn_id"), "cannot attribute prior worker activity")
                if kind in ("event_msg", "turn_context", "token_usage_record"):
                    check(data.get("root_turn_id") != exclude_root, "missing lead activity for child turn")
                continue
            if kind == "session_meta":
                raise Mismatch("unexpected inherited history")
            if kind == "event_msg" and event == "task_started":
                key = data["turn_id"]
                check(key not in turns and str(UUID(key)) == key, "invalid or repeated turn")
                current = turns[key] = Turn(key, data.get("root_turn_id"), settings=pending)
                pending = []
            elif kind == "event_msg" and event == "thread_settings_applied":
                settings = data["thread_settings"]
                check(data["thread_id"] == thread, "settings thread mismatch")
                target = pending if not current or current.done else current.settings
                target.append((settings["model"], settings["reasoning_effort"]))
            elif kind == "event_msg" and event == "item_completed":
                item = data["item"]
                if item["type"] == "SubAgentActivity":
                    check(data["thread_id"] == thread, "activity thread mismatch")
                    # Completion notifications can arrive after the lead's final message.
                    turn = turns[data["turn_id"]]
                    if item["kind"] == "started" and (turn is not current or turn.done):
                        turn.errors.append("late child start")
                    turn.activity.append(item)
            elif kind in ("turn_context", "token_usage_record") or (kind == "event_msg" and event == "task_complete"):
                turn = turns[data["turn_id"]]
                if turn is not current or turn.done or turn.root != data.get("root_turn_id"):
                    turn.errors.append("conflicting turn identity or completion")
                if kind == "turn_context":
                    turn.contexts.append((data["model"], data["effort"]))
                elif kind == "token_usage_record":
                    turn.usage.append((data["thread_id"], data["model"], data["response_id"],
                                       data["usage"]["output_tokens"]))
                else:
                    if data.get("status") not in (None, "completed", "success"):
                        turn.errors.append("unsuccessful turn")
                    turn.done = True
            elif kind == "event_msg" and event in ("error", "turn_aborted", "model_reroute", "model_rerouted"):
                turns.get(data.get("turn_id"), current).errors.append("runtime error, abort or reroute")
            elif kind == "response_item" and event == "configuration_update" and current and not current.done:
                if data.get("model", MODEL) != MODEL:
                    current.errors.append("model changed")
                if "reasoning" in data:
                    current.settings.append((MODEL, data["reasoning"]["effort"]))
            elif (kind == "response_item" and event == "function_call" and data.get("name") == "spawn_agent"
                  and data.get("namespace", "collaboration") == "collaboration"):
                call = data["call_id"]
                info = data.get("internal_chat_message_metadata_passthrough") or {}
                check(current and not current.done and info.get("turn_id", current.id) == current.id
                      and call and call not in current.spawns, "invalid spawn attribution")
                try:
                    args = json.loads(data["arguments"])
                except (KeyError, ValueError, TypeError):
                    current.spawns[call] = None
                    continue
                # Codex may encrypt message contents. Never derive roles from conversation text.
                current.spawns[call] = (args.get("task_name", ""),
                                        args.get("fork_turns"), args.get("model"), args.get("reasoning_effort"))
    return turns, fresh, meta.get("agent_path")


def inspect_child(home, path, child, lead, root, events, responses):
    turns, fresh, agent_path = read_log(home, path, child, lead)
    selected = [t for t in turns.values() if t.root == root.id]
    need(selected, "missing child turn")
    starts = [item for item in events if item["kind"] == "started"]
    check(not starts or (len(starts) == 1 and starts[0] is events[0]), "invalid child start")
    need(events[0]["kind"] in ("started", "interacted"), "missing start or interaction")
    completed = [item for item in events if item["kind"] == "completed"]
    need(events[-1]["kind"] == "completed", "missing child completion")
    check([item["id"] for item in completed] == ["subagent-completed-" + t.id for t in selected],
          "child turns differ from completion evidence")

    role = route = seat = None
    first = selected[0]
    fresh = fresh and first is next(iter(turns.values())) and bool(starts)
    if starts:
        start = starts[0]
        name, fork, model, effort = root.spawns.get(start["id"], ("", None, None, None))
        marker = ROLE_NAME.fullmatch(name)
        if marker:
            role = marker[1]
            route = ROLES[role]
            if role == "reviewer":
                numbered = re.match(r"pstack_reviewer_([0-9]+)(?:_|$)", name)
                seat = int(numbered[1]) if numbered else 1
            check(all(p in (None, "/root/" + name) for p in (agent_path, start.get("agent_path"))),
                  "role name differs from child path")
            check(fresh and fork == "none", "independent role did not start fresh")
    result = []
    for turn, end in zip(selected, completed):
        summary = turn.summary(child, root.id, responses)
        pair = summary["model"], summary["effort"]
        check(end.get("model") in (None, pair[0]) and end.get("reasoning_effort") in (None, pair[1]),
              "conflicting child completion settings")
        if role:
            check(not turn.spawns and not any(i["kind"] == "started" for i in turn.activity),
                  "independent worker delegated")
        if starts and turn is first:
            check(model in (None, pair[0]) and effort in (None, pair[1]), "spawn overrides differ from child")
            advertised = start.get("model"), start.get("reasoning_effort")
            if advertised != pair:
                check(not role, "independent activity differs from child")
                check(advertised[0] in (None, MODEL), "unexpected start model")
                summary["warning"] = "start metadata differs from child turn"
                if MODEL_ROUTE_VALUE.fullmatch(f"{advertised[0]}@{advertised[1]}"):
                    summary["start_effort"] = advertised[1]
        result.append(dict(summary, role=role, route=route, seat=seat, fresh=fresh and turn is first))
    return result


def check_routes(children, routes, required):
    observed = Counter()
    for run in children:
        role = run["role"]
        if not role:
            continue
        seats = routes[run["route"]]
        seat = run["seat"] if role == "reviewer" else 1
        check(1 <= seat <= len(seats), f"unknown {role} seat")
        check((run["model"], run["effort"]) == seats[seat - 1],
              f"{role} effort does not match seat {seat}")
        if run["fresh"]:
            observed[role, seat] += 1
    for role, count in Counter(required).items():
        if role == "reviewer":
            check(all(observed[role, n] for n in range(1, count + 1)), "missing required reviewer seat")
        else:
            check(observed[role, 1] >= count, f"missing required {role}")


def audit(args, report):
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex").resolve()
    routes, errors = model_routes(args.config or home / "pstack/config.md")
    need(not errors, "invalid or missing routing configuration")
    if args.budget:
        report["budget"] = args.budget
        effort = BUDGET_EFFORT[args.budget]
        routes = {route: [(model, effort) for model, _ in seats] for route, seats in routes.items()}
    parent = str(args.parent)
    # Read-only SQLite can still create WAL sidecars on a closed database.
    uri = (home / "state_5.sqlite").as_uri() + "?mode=ro"
    if (home / "state_5.sqlite-wal").exists():
        need((home / "state_5.sqlite-shm").exists(), "missing live database index")
    else:
        uri += "&immutable=1"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        lead = db.execute("SELECT rollout_path FROM threads WHERE id=?", (parent,)).fetchone()
        edges = db.execute("""SELECT e.child_thread_id, t.rollout_path FROM thread_spawn_edges e
                              LEFT JOIN threads t ON t.id=e.child_thread_id
                              WHERE e.parent_thread_id=?""", (parent,)).fetchall()
    need(lead, "unknown parent thread")
    turns, _, _ = read_log(home, lead[0], parent)
    need(turns, "no recorded turn")
    if not args.turn and len(turns) != 1:
        raise Inconclusive("select --turn last or one of: " + ", ".join(list(turns)[-10:]))
    key = next(reversed(turns)) if args.turn in (None, "last") else args.turn
    need(key in turns, "unknown lead turn")
    root, responses = turns[key], set()
    report["parent"] = root.summary(parent, key, responses)
    paths = dict(edges)
    known = Counter(item["agent_thread_id"] for t in turns.values() for item in t.activity if item["kind"] == "started")
    check(len(paths) == len(edges) and paths.keys() <= known.keys(), "unaccounted child edge")
    grouped = defaultdict(list)
    for item in root.activity:
        need(item["kind"] in ("started", "interacted", "completed"), "unsupported child activity")
        check(item.get("status") in (None, "completed", "success"), "unsuccessful child activity")
        grouped[item["agent_thread_id"]].append(item)
    launched = [i["id"] for i in root.activity if i["kind"] == "started"]
    check(len(set(launched)) == len(launched), "duplicate spawn activity")
    children = report["children"] = []
    for child, events in grouped.items():
        check(child in paths and child != parent and str(UUID(child)) == child and known[child] == 1,
              "invalid child edge or duplicate start")
        children.extend(inspect_child(home, paths[child], child, parent, root, events, responses))
    need(root.spawns.keys() == set(launched), "missing spawn call or start activity")
    earlier = set()
    for turn in turns.values():
        if turn is root:
            break
        earlier.update(item["agent_thread_id"] for item in turn.activity)
    for child in sorted(earlier - grouped.keys()):
        need(paths.get(child), "cannot rule out reuse of an unindexed worker")
        read_log(home, paths[child], child, parent, exclude_root=key)
    check(not args.solo or not grouped, "expected a solo run")
    check(len({key, *(c["turn"] for c in children)}) == len(children) + 1, "reused child turn")
    check_routes(children, routes, args.require)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parent", type=UUID)
    parser.add_argument("--turn", metavar="UUID|last", help="required when the thread has several turns")
    parser.add_argument("--config", type=Path, help="override $CODEX_HOME/pstack/config.md")
    parser.add_argument("--budget", choices=BUDGET_EFFORT, help="explicit child budget requested for this turn")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--require", nargs="+", choices=sorted(ROLES), default=[], action="extend")
    mode.add_argument("--solo", action="store_true")
    args = parser.parse_args()
    result = {}
    try:
        audit(args, result)
        code = 0
    except Mismatch as exc:
        code, result["reason"] = 1, str(exc)
    except Inconclusive as exc:
        code, result["reason"] = 2, str(exc)
    except (OSError, sqlite3.Error, ValueError, KeyError, AttributeError, IndexError, TypeError,
            RuntimeError, StopIteration):
        # Exception messages may contain paths or private conversation data.
        code, result["reason"] = 2, "missing or unreadable local evidence"
    print(json.dumps(dict(scope="routing", status=("PASS", "FAIL", "INCONCLUSIVE")[code], **result),
                     sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
