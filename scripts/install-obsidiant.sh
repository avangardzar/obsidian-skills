#!/usr/bin/env bash
set -euo pipefail

# Standalone Codex skills have no plugin prefix. Keep all relative paths intact.
plugin="$(cd "$(dirname "$0")/../plugins/obsidiant" && pwd)"
skills="$HOME/.agents/skills"
target="$skills/obsidiant"
mkdir -p "$skills"
if [[ -e "$target" || -L "$target" ]]; then
  echo "Каталог уже существует, установка отменена: $target" >&2
  exit 1
fi

stage="$(mktemp -d "$skills/.obsidiant.XXXXXXXX")"
trap 'rm -rf -- "$stage"' EXIT
cp -R "$plugin/skills/." "$stage/"
cp "$plugin/LICENSE" "$stage/"
mv "$stage/obsidiant" "$stage/Obsidiant"
sed -i 's/^name: obsidiant$/name: Obsidiant/' "$stage/Obsidiant/SKILL.md"
sed -i 's/obsidiant:obsidiant/Obsidiant/' "$stage/Obsidiant/agents/openai.yaml"
mv -T --no-clobber "$stage" "$target"
[[ ! -d "$stage" ]]
echo "Установлены \$Obsidiant и семь навыков в $target"
