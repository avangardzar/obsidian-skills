"""Exercise the maintainer CLI against a disposable Git history without network access."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class Maintenance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        shutil.copytree(ROOT / "plugins", self.repo / "plugins")
        shutil.copytree(ROOT / "scripts", self.repo / "scripts")
        # Commit a separate upstream tree into the temporary Git history.
        self.upstream = self.repo / "upstream"
        self.source = self.upstream / "plugins/obsidian/skills"
        self.skills = self.repo / "plugins/obsidiant/skills"
        self.lock = self.repo / "obsidiant-upstream.json"
        data = json.loads((ROOT / self.lock.name).read_text())
        self.source.mkdir(parents=True)
        shutil.copy(self.skills.parent / "LICENSE", self.source.parent)
        for name in data["skills"]:
            shutil.copytree(self.skills / name, self.source / name,
                            ignore=shutil.ignore_patterns("agents"))
        self.git("init", "-q")
        self.commit()
        data["commit"] = self.git("rev-parse", "HEAD")
        self.lock.write_text(json.dumps(data))

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Test", "-c",
                                        "user.email=test@example.com", *args],
                                       cwd=self.repo, text=True).strip()

    def commit(self):
        self.git(f"--work-tree={self.upstream}", "add", "plugins/obsidian")
        self.git("commit", "-qm", "upstream snapshot")

    def cli(self, *args, success=True):
        result = subprocess.run([sys.executable, "scripts/obsidiant.py", *args], cwd=self.repo,
                                text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def snapshot(self):
        return {p: p.read_bytes() for p in [self.lock, *self.skills.rglob("*")] if p.is_file()}

    def test_preview_apply_and_repeat(self):
        body = self.repo / "body.md"
        body.write_text("Проверь даты.")
        self.cli("add", "local-dates", "--when", "Проверить даты", "--instructions", body)
        original = self.snapshot()
        for rel in ("json-canvas/SKILL.md", "json-canvas/references/EXAMPLES.md"):
            with (self.source / rel).open("a") as out:
                out.write("\nUpstream addition\n")
        self.commit()
        shutil.rmtree(self.upstream)
        self.assertIn("Upstream addition", self.cli("sync", "HEAD"))
        self.assertEqual(original, self.snapshot())
        self.cli("sync", "HEAD", "--apply")
        changed = self.snapshot()
        for path, content in original.items():
            if path == self.lock:
                self.assertEqual(json.loads(changed[path])["commit"], self.git("rev-parse", "HEAD"))
            elif path in [self.skills / "json-canvas" / rel for rel in ("SKILL.md", "references/EXAMPLES.md")]:
                self.assertEqual(changed[path], content + b"\nUpstream addition\n")
            else:
                self.assertEqual(changed[path], content)
        self.cli("sync", "HEAD", "--apply")
        self.assertEqual(changed, self.snapshot())

    def test_conflict_keeps_all_files_and_pin(self):
        for folder, text in [(self.source, "upstream"), (self.skills, "local")]:
            p = folder / "knap/SKILL.md"
            p.write_text(p.read_text() + text + "\n")
        p = self.source / "defuddle/SKILL.md"
        p.write_text(p.read_text() + "unrelated change\n")
        self.commit()
        original = self.snapshot()
        self.assertIn("knap/SKILL.md", self.cli("sync", "HEAD", "--apply", success=False))
        self.assertEqual(original, self.snapshot())

    def test_new_upstream_assets_need_review(self):
        (self.source / "defuddle/run.sh").write_text("exit 1")
        self.commit()
        original = self.snapshot()
        self.assertIn("run.sh", self.cli("sync", "HEAD", "--apply", success=False))
        self.assertEqual(original, self.snapshot())

    def test_upstream_cannot_add_a_link_to_another_skill(self):
        with (self.source / "knap/SKILL.md").open("a") as out:
            out.write("\n[Invoke CLI](../obsidian-cli/SKILL.md)\n")
        self.commit()
        original = self.snapshot()
        self.assertIn("obsidian-cli/SKILL.md", self.cli("sync", "HEAD", "--apply", success=False))
        self.assertEqual(original, self.snapshot())

    def test_reject_duplicate_invalid_names_and_implicit_policy(self):
        for name in ("knap", "../escape", "Upper"):
            original = self.snapshot()
            self.cli("add", name, "--when", "Карта", "--instructions", self.lock, success=False)
            self.assertEqual(original, self.snapshot())
        policy = self.skills / "knap/agents/openai.yaml"
        policy.write_text("policy:\n  allow_implicit_invocation: true\n")
        self.assertIn("knap", self.cli("check", success=False))
