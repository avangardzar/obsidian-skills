"""Maintain the checked-in Codex plugin. Only sync needs upstream Git objects."""
import argparse
import difflib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/obsidiant"
LOCK = ROOT / "obsidiant-upstream.json"
ROUTER = Path("skills/obsidiant/SKILL.md")
SOURCE = "plugins/obsidian/"
NAME = r"[a-z0-9]+(?:-[a-z0-9]+)*"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(plugin, upstream):
    """Check the complete candidate before writing anything to the working tree."""
    for path in plugin.rglob("*"):
        require(not path.is_symlink(), f"Символьная ссылка в пакете: {path}")
    root = plugin / "skills"
    router = plugin / ROUTER
    skills = {p.name for p in root.iterdir() if p.is_dir()}
    require("obsidiant" in skills and "obsidiant" not in upstream["skills"], "Проверьте точку входа")
    require(set(upstream["skills"]) <= skills - {"obsidiant"}, "Проверьте список исходных навыков")
    require(re.fullmatch(r"[a-f0-9]{40}", upstream["commit"]), "Укажите полный SHA коммита")
    instructions = router.read_text()
    links = re.findall(r"\[([^]]+)\]\(([^)]+)\)", instructions)
    routes = re.findall(r"^\| [^|\n]+ \| \[([^]]+)\]\((\.\./[^/]+/SKILL.md)\) \|$",
                        instructions, re.MULTILINE)
    expected = [(s, f"../{s}/SKILL.md") for s in skills - {"obsidiant"}]
    require(sorted(routes) == sorted(expected), "Для каждого навыка нужна одна ссылка [имя](../имя/SKILL.md)")
    targets = {(router.parent / link).resolve() for _, link in links}
    files = set(root.rglob("*.md")) - {router}
    require(targets == files, f"Проверьте пути из таблиц: {sorted(map(str, targets ^ files))}")
    for name in sorted(skills):
        entry = root / name / "SKILL.md"
        require(len(name) <= 64 and re.fullmatch(NAME, name), f"Недопустимое имя: {name}")
        header = entry.read_text().split("---\n", 2)
        require(len(header) == 3 and not header[0] and header[2].strip(), f"Проверьте заголовок и текст {entry}")
        meta = yaml.safe_load(header[1])
        require(isinstance(meta, dict) and meta.get("name") == name and
                isinstance(meta.get("description"), str) and meta["description"].strip()
                and "disable-model-invocation" not in meta, f"Проверьте метаданные {entry}")
        policy = yaml.safe_load((entry.parent / "agents/openai.yaml").read_text())
        require(isinstance(policy, dict) and isinstance(policy.get("policy"), dict)
                and policy["policy"].get("allow_implicit_invocation") is False,
                f"Нужен ручной режим Codex для {name}")
        if entry == router:
            continue
        for link in re.findall(r"\]\(([^)]+\.md)\)", header[2]):
            if link.startswith(("https://", "http://")):
                continue
            ref = (entry.parent / link).resolve()
            require(ref.is_relative_to(entry.parent / "references") and ref in targets,
                    f"Проверьте справочник {name}/{link}")
    return len(skills)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True)


def snapshot(commit, selected):
    listing = git("ls-tree", "-r", "-z", commit, "--", SOURCE + "skills")
    files = {}
    for record in listing.split("\0"):
        if not record:
            continue
        metadata, raw = record.split("\t", 1)
        path = Path(raw.removeprefix(SOURCE))
        if path.parts[1] not in selected:
            continue
        mode, kind, oid = metadata.split()
        require(mode == "100644" and kind == "blob" and
                (path.parts[2:] == ("SKILL.md",) or
                 (path.parts[2] == "references" and path.suffix == ".md")),
                f"Нужна ручная проверка нового материала: {path}")
        files[path] = oid
    for name in selected:
        require(Path("skills", name, "SKILL.md") in files, f"В {commit} нет навыка {name}")
    return files


def sync(candidate, upstream, revision):
    old = upstream["commit"]
    new = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").strip()
    require(git("merge-base", old, new).strip() == old, "Указанный коммит не продолжает историю оригинала")
    before = snapshot(old, upstream["skills"])
    after = snapshot(new, upstream["skills"])
    require(before.keys() == after.keys(),
            f"Состав справочников изменился. Согласуйте пути вручную: {sorted(before.keys() ^ after.keys())}")
    license_path = SOURCE + "LICENSE"
    require(git("show", f"{new}:{license_path}") == (candidate / "LICENSE").read_text(),
            "Условия лицензии изменились. Проверьте их до импорта.")
    for path, oid in after.items():
        if oid == before[path]:
            continue
        # Three-way merge retains local instructions. Conflicts never reach the plugin.
        base, incoming = candidate.parent / "base", candidate.parent / "incoming"
        base.write_text(git("cat-file", "blob", before[path]))
        incoming.write_text(git("cat-file", "blob", oid))
        merged = subprocess.run(["git", "merge-file", "-p", candidate / path, base, incoming],
                                text=True, stdout=subprocess.PIPE)
        if merged.returncode:
            print(merged.stdout)
            raise ValueError(f"Конфликт в {path}. Рабочая копия сохранена.")
        (candidate / path).write_text(merged.stdout)
    upstream["commit"] = new
    print(f"{old} → {new}")


def add(candidate, name, when, instructions):
    require(len(name) <= 64 and re.fullmatch(NAME, name), "Нужно имя вида reading-list")
    require(when.strip() and len(when) <= 1024 and not any(c in when for c in "\r\n|[]"),
            "Условие должно быть одной строкой таблицы до 1024 символов")
    body = instructions.read_text().strip()
    require(body and not body.startswith("---"), "Передайте текст инструкции без заголовка YAML")
    directory = candidate / "skills" / name
    require(not directory.exists(), f"Навык {name} уже существует")
    (directory / "agents").mkdir(parents=True)
    (directory / "agents/openai.yaml").write_text("policy:\n  allow_implicit_invocation: false\n")
    (directory / "SKILL.md").write_text(
        f"---\nname: {json.dumps(name)}\ndescription: {json.dumps(when, ensure_ascii=False)}\n---\n\n"
        f"Работай только при явном вызове `$obsidiant:{name}` (локально `${name}`) пользователем или по таблице "
        "Обсидианта для текущего поручения. Не добавляй другие навыки.\n\n"
        f"{body}\n")
    router = candidate / ROUTER
    lines = router.read_text().splitlines(keepends=True)
    rows = [i for i, line in enumerate(lines) if "](../" in line and "/SKILL.md)" in line]
    require(rows, "Не найдена таблица маршрутов")
    lines.insert(rows[-1] + 1, f"| {when} | [{name}](../{name}/SKILL.md) |\n")
    router.write_text("".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check")
    update = commands.add_parser("sync")
    update.add_argument("revision", help="локальная ссылка Git или SHA оригинала")
    update.add_argument("--apply", action="store_true", help="записать проверенные изменения")
    create = commands.add_parser("add")
    create.add_argument("name")
    create.add_argument("--when", required=True)
    create.add_argument("--instructions", required=True, type=Path)
    args = parser.parse_args()
    upstream = json.loads(LOCK.read_text())
    count = validate(PLUGIN, upstream)
    if args.command == "check":
        print(f"Проверено навыков: {count}")
        return
    with tempfile.TemporaryDirectory() as temp:
        candidate = Path(temp) / "obsidiant"
        shutil.copytree(PLUGIN, candidate)
        if args.command == "sync":
            sync(candidate, upstream, args.revision)
        else:
            add(candidate, args.name, args.when, args.instructions)
        validate(candidate, upstream)
        changes = {}
        for file in sorted(candidate.rglob("*")):
            if file.is_file():
                dest = PLUGIN / file.relative_to(candidate)
                if not dest.exists() or file.read_bytes() != dest.read_bytes():
                    changes[dest] = file.read_text()
        if args.command == "sync":
            for dest, text in changes.items():
                name = str(dest.relative_to(ROOT))
                print("".join(difflib.unified_diff(dest.read_text().splitlines(True),
                              text.splitlines(True), fromfile=name, tofile=name)), end="")
            if not args.apply:
                print("Предпросмотр. Для записи повторите команду с --apply и указанным SHA.")
                return
            changes[LOCK] = json.dumps(upstream, ensure_ascii=False, indent=2) + "\n"
        for dest, text in changes.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)
            print(dest.relative_to(ROOT))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError, yaml.YAMLError) as exc:
        raise SystemExit(str(exc))
