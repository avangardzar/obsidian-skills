"""Verify what Codex actually installs, including offline reference resolution."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = {p.parent.name for p in (ROOT / "plugins/obsidiant/skills").glob("*/SKILL.md")} - {"obsidiant"}


class SkillPackage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(os.environ, HOME=temp.name, CODEX_HOME=temp.name)

    def codex(self, *args):
        process = subprocess.run(["codex", "plugin", *args, "--json"], cwd=self.home,
                                 env=self.env, text=True, capture_output=True, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        return json.loads(process.stdout)

    def list_skills(self):
        from queue import Queue
        from threading import Thread

        server = subprocess.Popen(["codex", "app-server", "--stdio"], cwd=self.home,
                                  env=self.env, text=True, stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        replies = Queue()

        def read():
            for line in server.stdout:
                event = json.loads(line)
                if "id" in event and "method" not in event:
                    replies.put(event)

        reader = Thread(target=read, daemon=True)
        reader.start()
        try:
            def send(message):
                print(json.dumps(message), file=server.stdin, flush=True)

            send(dict(id=1, method="initialize", params={
                "clientInfo": {"name": "obsidiant-test", "version": "1"}}))
            self.assertIn("result", replies.get(timeout=15))
            send(dict(method="initialized", params={}))
            send(dict(id=2, method="skills/list", params={"forceReload": True}))
            entries = replies.get(timeout=15)["result"]["data"]
        finally:
            server.stdin.close()
            server.wait(timeout=10)
            reader.join(timeout=3)
            server.stdout.close()

        return [s for e in entries for s in e["skills"] if s["enabled"]]

    def check_installation(self, root, entry_name, prefix="", routes=SKILLS):
        available = self.list_skills()
        skills = [s for s in available if Path(s["path"]).is_relative_to(root)]
        expected = {prefix + name: root / name / "SKILL.md" for name in routes | {entry_name}}
        self.assertCountEqual([s["name"] for s in skills], expected.keys())
        if prefix:
            self.assertCountEqual([s["name"] for s in available
                                   if s["pluginId"] == "obsidiant@obsidian-skills"], expected.keys())
        self.assertCountEqual(root.rglob("SKILL.md"), expected.values())
        for skill in skills:
            path = Path(skill["path"])
            self.assertEqual(path, expected[skill["name"]])
            policy = (path.parent / "agents/openai.yaml").read_text()
            self.assertRegex(policy, r"(?m)^policy:\n  allow_implicit_invocation: false$")
            self.assertNotIn("disable-model-invocation", path.read_text().split("---", 2)[1])
            if skill["name"] == prefix + entry_name:
                self.assertEqual(skill["interface"]["defaultPrompt"].split()[0], "$" + skill["name"])

        # The user can select all packaged skills, but the model's automatic catalog omits them.
        prompt = subprocess.run(["codex", "debug", "prompt-input", "Создай заметку и Canvas в Obsidian"],
                                cwd=self.home, env=self.env, text=True, capture_output=True,
                                timeout=30, check=True)
        catalog = [c["text"] for item in json.loads(prompt.stdout) for c in item.get("content", [])
                   if c.get("text", "").startswith("<skills_instructions>")]
        self.assertTrue(catalog)
        for name in expected:
            self.assertNotIn(f"- {name}:", "\n".join(catalog))

        # Every reference, including conditional material, must be reachable directly.
        entry = expected[prefix + entry_name]
        links = re.findall(r"\[([^]]+)\]\(([^)]+)\)", entry.read_text())
        paths = {label: (entry.parent / url).resolve(strict=True) for label, url in links}
        self.assertCountEqual(paths.values(), [p for p in root.rglob("*.md") if p != entry])
        for route in routes:
            self.assertEqual(paths[route], expected[prefix + route])
        self.assertIn(entry.parent / "references/analysis.md", paths.values())
        for path in paths.values():
            self.assertTrue(path.read_text().strip(), path)
            for link in re.findall(r"\]\((references/[^)]+)\)", path.read_text()):
                ref = (path.parent / link).resolve(strict=True)
                self.assertTrue(ref.is_relative_to(path.parent / "references"))
                self.assertIn(ref, paths.values())

    def test_marketplace_plugin(self):
        self.codex("marketplace", "add", str(ROOT))
        package = Path(self.codex("add", "obsidiant@obsidian-skills")["installedPath"])
        self.check_installation(package / "skills", "obsidiant", "obsidiant:")
        for path in package.rglob("*"):
            if path.is_file() and path.name != "LICENSE":
                self.assertIn(path.suffix, (".md", ".yaml", ".json"), path)

    def test_upgrade_with_local_skill(self):
        repo = self.home / "fork"
        for folder in (".agents/plugins", "plugins", "scripts"):
            shutil.copytree(ROOT / folder, repo / folder)
        shutil.copy(ROOT / "obsidiant-upstream.json", repo)
        manifest = repo / "plugins/obsidiant/plugin.json"
        current = manifest.read_text()
        manifest.write_text(json.dumps({**json.loads(current), "version": "0.0.1"}))
        self.codex("marketplace", "add", str(repo))
        self.codex("add", "obsidiant@obsidian-skills")

        manifest.write_text(current)
        body = repo / "body.md"
        body.write_text("Проверь ссылки и перечисли отсутствующие заметки.")
        subprocess.run([sys.executable, "scripts/obsidiant.py", "add", "test-links",
                        "--when", "Проверить ссылки", "--instructions", body.name],
                       cwd=repo, env=self.env, check=True, capture_output=True)
        result = self.codex("add", "obsidiant@obsidian-skills")
        self.assertEqual(result["version"], json.loads(current)["version"])
        self.check_installation(Path(result["installedPath"]) / "skills", "obsidiant",
                                "obsidiant:", SKILLS | {"test-links"})

    def test_standalone_command(self):
        install = [ROOT / "scripts/install-obsidiant.sh"]
        subprocess.run(install, env=self.env, cwd=self.home, check=True, capture_output=True)
        package = self.home / ".agents/skills/obsidiant"
        entry = package / "Obsidiant/SKILL.md"
        self.check_installation(package, "Obsidiant")

        entry.write_text("local changes")
        retry = subprocess.run(install, env=self.env, cwd=self.home, capture_output=True)
        self.assertNotEqual(retry.returncode, 0)
        self.assertEqual(entry.read_text(), "local changes")
