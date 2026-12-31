"""Exercise the installed audit's CLI with isolated, multi-turn Codex records."""

import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/poteto-mode/scripts/audit_run.py"
MODEL = "gpt-6.3-astra"


def uid():
    return str(uuid4())


def event(kind, **fields):
    return dict(type="event_msg", payload=dict(type=kind, **fields))


def turn(thread, effort="xhigh", root=None):
    key = uid()
    ids = dict(turn_id=key, root_turn_id=root or key)
    return [
        event("task_started", **ids),
        dict(type="turn_context", payload=dict(model=MODEL, effort=effort, **ids)),
        dict(type="token_usage_record", payload=dict(thread_id=thread, model=MODEL, response_id=uid(),
                                                    usage=dict(output_tokens=9), **ids)),
        event("task_complete", **ids),
    ]


class RunAuditTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.config = self.home / "pstack/config.md"
        self.config.parent.mkdir()
        shutil.copyfile(ROOT / "config.example.md", self.config)
        (self.home / "sessions").mkdir()
        self.db = sqlite3.connect(self.home / "state_5.sqlite")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT);
            CREATE TABLE thread_spawn_edges (parent_thread_id TEXT, child_thread_id TEXT);
        """)
        self.logs = {}
        self.parent = self.thread()
        self.lead = self.logs[self.parent]
        self.first = self.start_turn()

    def thread(self, **meta):
        thread = uid()
        self.logs[thread] = [dict(type="session_meta", payload=dict(id=thread, **meta))]
        path = self.home / "sessions" / f"rollout-{thread}.jsonl"
        self.db.execute("INSERT INTO threads VALUES (?,?)", (thread, str(path)))
        return thread

    def start_turn(self):
        self.lead.extend(turn(self.parent))
        self.current = self.lead[-1]["payload"]["turn_id"]
        return self.current

    def activity(self, child, kind, key, **extra):
        item = dict(type="SubAgentActivity", kind=kind, id=key, agent_thread_id=child, **extra)
        return event("item_completed", turn_id=self.current, thread_id=self.parent, item=item)

    def spawn(self, name, effort="medium", *, fork="none"):
        child = self.thread(parent_thread_id=self.parent, agent_path=f"/root/{name}")
        self.db.execute("INSERT INTO thread_spawn_edges VALUES (?,?)", (self.parent, child))
        call = uid()
        args = dict(task_name=name, fork_turns=fork, model=MODEL, reasoning_effort=effort,
                    message="private-brief pstack_reviewer pstack_verifier pstack_reader")
        spawn = dict(type="response_item", payload=dict(type="function_call", namespace="collaboration",
                     name="spawn_agent", call_id=call, arguments=json.dumps(args)))
        self.lead[-1:-1] = [
            spawn,
            self.activity(child, "started", call, model=MODEL, reasoning_effort=effort, agent_path=f"/root/{name}"),
        ]
        self.complete(child, effort)
        return child

    def complete(self, child, effort):
        rows = turn(child, effort, self.current)
        self.logs[child].extend(rows)
        completion = "subagent-completed-" + rows[0]["payload"]["turn_id"]
        self.lead.insert(-1, self.activity(child, "completed", completion))

    def audit(self, expected, *args, script=SCRIPT):
        self.db.commit()
        for thread, rows in self.logs.items():
            path = self.home / "sessions" / f"rollout-{thread}.jsonl"
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))
        proc = subprocess.run([sys.executable, script, self.parent, *args], env=dict(os.environ, CODEX_HOME=str(self.home)),
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertNotIn("private-brief", proc.stdout)
        self.assertNotIn(str(self.home), proc.stdout)
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], ["PASS", "FAIL", "INCONCLUSIVE"][expected])
        self.assertEqual(result["scope"], "routing")
        return result

    def test_fresh_checks_follow_config_not_hardcoded_efforts(self):
        self.config.write_text(self.config.read_text().replace("swarm workers: gpt-6.3-astra@medium",
                                                               "swarm workers: gpt-6.3-astra@high"))
        self.spawn("pstack_reviewer_pr1", "high")
        self.spawn("pstack_verifier", "high")
        self.spawn("pstack_reader_2", "high")
        result = self.audit(0, "--require", "reviewer", "verifier", "reader")
        self.assertEqual(result["parent"]["turn"], self.first)
        workers = {w["role"]: (w["effort"], w["route"]) for w in result["children"]}
        self.assertEqual(workers, {"reviewer": ("high", "interrogate reviewers"),
                                   "verifier": ("high", "swarm workers"), "reader": ("high", "swarm workers")})
        self.assertTrue(all(w["fresh"] and w["model"] == MODEL and w["responses"] == 1 for w in result["children"]))

    def test_does_not_pool_roles_across_turns(self):
        self.spawn("pstack_reviewer", "high")
        last = self.start_turn()
        self.spawn("pstack_verifier")
        self.assertIn(self.first, self.audit(2)["reason"])
        self.audit(0, "--turn", self.first, "--require", "reviewer")
        self.audit(0, "--turn", "last", "--require", "verifier")
        for key in (self.first, last):
            self.audit(1, "--turn", key, "--require", "reviewer", "verifier")
        self.audit(2, "--turn", uid())

    def test_no_fallback_to_previous_completed_turn(self):
        self.spawn("pstack_reader")
        self.start_turn()
        self.lead.pop()
        self.audit(2, "--turn", "last", "--require", "reader")
        self.audit(0, "--turn", self.first, "--require", "reader")

    def test_followup_is_not_a_fresh_review_and_late_completion_is_attributed_by_turn(self):
        child = self.spawn("pstack_reviewer", "high")
        self.lead[-1], self.lead[-2] = self.lead[-2], self.lead[-1]
        self.start_turn()
        self.lead.insert(-1, self.activity(child, "interacted", uid()))
        self.complete(child, "high")
        self.audit(0, "--turn", self.first, "--require", "reviewer")
        result = self.audit(0, "--turn", "last")
        self.assertFalse(result["children"][0]["fresh"])
        self.audit(1, "--turn", "last", "--require", "reviewer")
        self.audit(1, "--turn", "last", "--solo")

    def test_one_worker_cannot_fill_two_seats(self):
        self.spawn("pstack_reviewer", "high")
        self.audit(1, "--require", "reviewer", "reviewer")
        self.audit(1, "--require", "reviewer", "verifier")

    def test_solo_turn_and_free_text_cannot_supply_a_role(self):
        self.audit(0, "--solo")
        self.spawn("ordinary_worker")
        self.audit(1, "--solo")
        self.audit(1, "--require", "reader")
        self.audit(0)

    def test_requested_or_actual_fork_cannot_count_as_independent(self):
        key = self.spawn("pstack_reader", fork="all")
        self.audit(1, "--require", "reader")
        args = self.lead[4]["payload"]
        args["arguments"] = args["arguments"].replace('"all"', '"none"')
        self.logs[key][0]["payload"].update(forked_from_id=self.parent, subagent_history_start_ordinal=2)
        self.logs[key].insert(1, event("turn_aborted"))
        self.audit(1, "--require", "reader")

    def test_rejects_bad_route_and_reports_observed_settings(self):
        self.spawn("pstack_verifier", "max")
        result = self.audit(1, "--require", "verifier")
        self.assertEqual(result["children"][0]["effort"], "max")

    def test_rejects_spoofed_identity(self):
        child = self.spawn("pstack_verifier")
        self.logs[child][0]["payload"]["agent_path"] = "/root/pstack_reader"
        self.audit(1, "--require", "verifier")

    def test_absent_role_preserves_evidence_for_roles_that_ran(self):
        self.spawn("pstack_verifier")
        result = self.audit(1, "--require", "reviewer", "verifier")
        self.assertEqual(result["children"][0]["role"], "verifier")

    def test_missing_parent_followup_cannot_turn_a_worker_run_into_solo(self):
        child = self.spawn("pstack_reviewer", "high")
        self.start_turn()
        self.logs[child].extend(turn(child, "high", self.current))
        self.audit(1, "--turn", "last", "--solo")
        self.db.execute("DELETE FROM thread_spawn_edges")
        self.audit(2, "--turn", "last", "--solo")

    def test_completion_without_start_still_identifies_an_earlier_worker(self):
        child = self.spawn("pstack_reader")
        self.lead.pop(5)
        self.db.execute("DELETE FROM thread_spawn_edges")
        self.start_turn()
        self.logs[child].extend(turn(child, "medium", self.current))
        self.audit(2, "--turn", "last", "--solo")

    def test_unattributed_worker_turn_is_not_evidence_of_solo_work(self):
        child = self.spawn("pstack_reader")
        self.start_turn()
        rows = turn(child, "medium", self.current)
        for row in rows:
            row["payload"].pop("root_turn_id")
        self.logs[child].extend(rows)
        self.audit(2, "--turn", "last", "--solo")

    def test_older_turn_with_no_spawn_details_does_not_block_a_new_turn(self):
        self.spawn("pstack_reader")
        self.lead[4]["payload"]["arguments"] = "private-brief"
        self.lead[1]["payload"].pop("root_turn_id")
        self.start_turn()
        self.audit(0, "--turn", "last", "--solo")
        self.audit(2, "--turn", self.first)

    def test_budget_override_is_explicit_and_never_changes_saved_routes(self):
        baseline = self.config.read_bytes()
        self.spawn("pstack_reviewer", "medium")
        self.spawn("pstack_verifier", "medium")
        self.audit(1, "--require", "reviewer", "verifier")
        result = self.audit(0, "--budget", "small", "--require", "reviewer", "verifier")
        self.assertEqual(result["budget"], "small")
        self.audit(1, "--budget", "large")
        self.assertEqual(self.config.read_bytes(), baseline)

    def test_missing_spawn_does_not_count_as_generic_evidence(self):
        self.spawn("pstack_reader")
        self.lead.pop(4)
        result = self.audit(2)
        self.assertEqual(result["children"][0]["effort"], "medium")
        self.audit(2, "--require", "reader")

    def test_swapping_numbered_reviewers_is_not_a_valid_panel(self):
        for i, effort in enumerate(("max", "xhigh", "high"), 1):
            self.spawn(f"pstack_reviewer_{i}", effort)
        self.audit(1, "--require", "reviewer", "reviewer", "reviewer")

    def test_panel_and_individual_review_use_configured_seats(self):
        self.spawn("pstack_reviewer", "max")
        self.audit(1, "--require", "reviewer")
        self.start_turn()
        self.spawn("pstack_reviewer_3", "max")
        self.spawn("pstack_reviewer_1", "high")
        panel = ("--turn", "last", "--require", "reviewer", "reviewer", "reviewer")
        self.audit(1, *panel)
        self.spawn("pstack_reviewer_2", "xhigh")
        self.audit(0, *panel)

    def test_equal_efforts_cannot_hide_a_missing_seat(self):
        self.spawn("pstack_reviewer_1", "high")
        self.spawn("pstack_reviewer_1_retry", "high")
        self.spawn("pstack_reviewer_3", "high")
        panel = ("--budget", "medium", "--require", "reviewer", "reviewer", "reviewer")
        self.audit(1, *panel)
        self.spawn("pstack_reviewer_2", "high")
        self.audit(0, *panel)

    def test_inspectable_installed_audit_and_missing_dependency(self):
        proc = subprocess.run([ROOT / "scripts/install.sh"], env=dict(os.environ, CODEX_HOME=str(self.home)),
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        skills = self.home / "skills"
        script = self.home / SCRIPT.relative_to(ROOT)
        self.spawn("pstack_reader")
        self.audit(0, "--require", "reader", script=script)
        script.with_name("pstack_routes.py").unlink()
        proc = subprocess.run([ROOT / "scripts/audit.py", "--skills-root", skills], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("pstack_routes.py", proc.stdout)

    def test_parent_model_and_child_usage_must_match_astra(self):
        child = self.spawn("pstack_reader")
        self.lead[2]["payload"]["model"] = "other"
        self.audit(1)
        self.lead[2]["payload"]["model"] = MODEL
        self.logs[child][3]["payload"]["model"] = "other"
        self.audit(1)

    def test_generic_start_hint_never_replaces_observed_effort(self):
        self.spawn("explorer", "ultra")
        self.lead[4]["payload"]["arguments"] = json.dumps(dict(task_name="explorer"))
        self.lead[5]["payload"]["item"]["reasoning_effort"] = "xhigh"
        worker = self.audit(0)["children"][0]
        self.assertEqual((worker["start_effort"], worker["effort"]), ("xhigh", "ultra"))
        self.assertIn("warning", worker)

    def test_aborted_child_and_settings_changes_cannot_pass(self):
        key = self.spawn("pstack_reader")
        self.logs[key].insert(-1, event("turn_aborted"))
        self.audit(1, "--require", "reader")
        self.logs[key][-2] = event("thread_settings_applied", thread_id=key,
                                   thread_settings=dict(model=MODEL, reasoning_effort="max"))
        self.audit(1, "--require", "reader")

    def test_missing_index_stays_missing(self):
        self.db.close()
        (self.home / "state_5.sqlite").unlink()
        result = subprocess.run([sys.executable, SCRIPT, self.parent],
                                env=dict(os.environ, CODEX_HOME=str(self.home)), capture_output=True, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertFalse((self.home / "state_5.sqlite").exists())

    def test_missing_evidence_and_unfinished_worker_do_not_pass(self):
        child = self.spawn("pstack_verifier")
        self.logs[child].pop()
        self.audit(2)
        self.logs[child].pop()
        self.audit(2)
        self.lead.pop(-2)
        self.audit(2)

    def test_missing_edge_or_reused_usage_does_not_pass(self):
        child = self.spawn("pstack_reader")
        usage = self.logs[child][3]["payload"]
        usage["response_id"] = self.lead[3]["payload"]["response_id"]
        self.audit(1)
        usage["response_id"] = uid()
        self.db.execute("DELETE FROM thread_spawn_edges")
        self.audit(1)

    def test_unrelated_log_path_and_invalid_config_stay_private(self):
        child = self.spawn("pstack_verifier")
        self.db.execute("UPDATE threads SET rollout_path=? WHERE id=?", (str(self.home / "private-brief"), child))
        self.audit(2)
        self.config.write_text("private-brief")
        self.audit(2)


if __name__ == "__main__":
    unittest.main()
