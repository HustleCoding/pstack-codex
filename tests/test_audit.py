import importlib.util
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pstack_audit", ROOT / "scripts/audit.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


class AuditTests(unittest.TestCase):
    def routes(self, transform=lambda text: text):
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "config.md"
            config.write_text(transform((ROOT / "config.example.md").read_text()))
            return audit.model_routes(config)

    def test_recommended_routes_are_astra_only_with_distinct_efforts(self):
        routes, errors = self.routes()
        self.assertEqual(errors, [])
        self.assertEqual({model for entries in routes.values() for model, _ in entries}, {"gpt-6.3-astra"})
        self.assertEqual({effort for entries in routes.values() for _, effort in entries},
                         {"low", "medium", "high", "xhigh", "max"})
        for role in (*audit.PANEL_ROUTE_COUNT_SETTINGS, "arena cross-judge pool"):
            with self.subTest(role=role):
                self.assertEqual(len({effort for _, effort in routes[role]}), 3)

    def test_only_explicit_astra_routes_are_accepted(self):
        for role in ("recommendation", "default child", "interrogate reviewers", "arena cross-judge pool"):
            for value in ("gpt-6.2-astra@high", "gpt-6.2-sol@medium", "gpt-6-luna@high",
                          "claude-opus-5-5@high", "inherit-parent", "auto", "gpt-6.3-astra@invalid"):
                with self.subTest(role=role, value=value):
                    _, errors = self.routes(lambda text: re.sub(
                        rf"(?m)^- {role}: [^ ,\n]+", f"- {role}: {value}", text))
                    self.assertTrue(any(value in error for error in errors), errors)

    def test_invalid_last_panel_seat_is_rejected(self):
        _, errors = self.routes(lambda text: re.sub(
            r"(?m)^(- arena runners: .+, )[^,\n]+$", r"\1gpt-6.2-sol@high", text))
        self.assertTrue(any("arena runners" in error for error in errors), errors)

    def test_supported_efforts_are_accepted(self):
        for effort in ("low", "medium", "high", "xhigh", "max", "ultra", "persistent"):
            with self.subTest(effort=effort):
                routes, errors = self.routes(lambda text: re.sub(
                    r"(?m)^- default child: .+$", f"- default child: gpt-6.3-astra@{effort}", text))
                self.assertEqual(errors, [])
                self.assertEqual(routes["default child"], [("gpt-6.3-astra", effort)])

    def test_panel_count_mismatch_is_rejected(self):
        _, errors = self.routes(lambda text: text.replace("- default review panel: 3", "- default review panel: 2"))
        self.assertTrue(any("interrogate reviewers needs 2 entries" in error for error in errors))

    def test_duplicate_route_is_rejected(self):
        _, errors = self.routes(lambda text: text.replace("## Model routes\n", "## Model routes\n\n- default child: gpt-6.3-astra@low\n"))
        self.assertTrue(any("duplicate model route" in error for error in errors))

    def test_single_role_cannot_be_a_panel(self):
        _, errors = self.routes(lambda text: re.sub(
            r"(?m)^- default child: .+$", "- default child: gpt-6.3-astra@low, gpt-6.3-astra@high", text))
        self.assertTrue(any("default child needs exactly one" in error for error in errors))

    def test_duplicate_frontmatter_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate frontmatter"):
            audit.frontmatter("---\nname: first\nname: second\ndescription: test\n---\n")

    def test_workflow_does_not_override_astra(self):
        for name in (ROOT / "manifest.txt").read_text().splitlines():
            for path in (ROOT / "skills" / name).rglob("*.md"):
                if "node_modules" in path.parts:
                    continue
                with self.subTest(path=path):
                    models = re.findall(r"\bgpt-\d[\w.-]*", path.read_text(), re.I)
                    self.assertFalse(set(models) - {"gpt-6.3-astra"}, models)

    def test_broken_reference_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            skills = Path(folder)
            for name in (ROOT / "manifest.txt").read_text().splitlines():
                (skills / name).mkdir()
                (skills / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: test\n---\n")
            with (skills / "correct/SKILL.md").open("a") as file:
                file.write("Read [missing](references/missing.md).\n")
                file.write("See [eval](../poteto-mode/playbooks/eval.md).\n")
                file.write("See [missing](../poteto-mode/playbooks/missing.md).\n")
            playbooks = skills / "poteto-mode/playbooks"
            playbooks.mkdir()
            (playbooks / "eval.md").write_text("Eval")
            result = subprocess.run([str(ROOT / "scripts/audit.py"), "--skills-root", str(skills)], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing Markdown target references/missing.md", result.stdout)
            self.assertIn("missing Markdown target ../poteto-mode/playbooks/missing.md", result.stdout)
            self.assertNotIn("missing referenced path playbooks/eval.md", result.stdout)


if __name__ == "__main__":
    unittest.main()
