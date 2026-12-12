# Обсидиант для Codex

Обсидиант помогает работать с хранилищем Obsidian из чата Codex. Вызовите **`$obsidiant:obsidiant`** и опишите результат. Агент выберет инструкции по [таблице маршрутов](plugins/obsidiant/skills/obsidiant/SKILL.md), прочитает нужные файлы с диска и выполнит задачу. Если вы уже знаете нужный навык, вызовите его напрямую.

```text
$obsidiant:obsidiant В ~/Notes/Проекты создай заметку «Запуск» с Mermaid
и связанную редактируемую карту «Этапы». Этапы — идея, макет, тест.
```

Эта команда объединяет Markdown и Canvas. Обычное сообщение без команды не активирует навыки Обсидианта.

## Установка

Проверено на Ubuntu с Codex CLI 0.177.3. Для работы с файлами откройте в Codex папку с доступом к нужному разделу хранилища. Сам плагин содержит инструкции и справочники. Внешние программы нужны только для отдельных операций.

**Из GitHub** выполните в терминале

```sh
codex plugin marketplace add avangardzar/obsidian-skills
codex plugin add obsidiant@obsidian-skills
```

**Из локальной копии** выполните в корне этого репозитория

```sh
codex plugin marketplace add "$PWD"
codex plugin add obsidiant@obsidian-skills
```

Подключите один источник. Если каталог `obsidian-skills` уже добавлен, проверьте его адрес через `codex plugin marketplace list`. Оригинал и форк используют одинаковое имя каталога. Пакет `obsidian` в нём независим и имеет свои настройки автоматического выбора.

Откройте новый чат и введите `$obsidiant:`. Для проверки без записи файлов попросите

```text
$obsidiant:obsidiant Какие навыки нужны для заметки и редактируемой карты?
Только объясни выбор.
```

## Ручные команды

| Команда | Задача |
| --- | --- |
| [`$obsidiant:obsidiant`](plugins/obsidiant/skills/obsidiant/SKILL.md) | Выбрать инструкции, объединить операции, разобрать сценарий из репозитория |
| [`$obsidiant:obsidian-markdown`](plugins/obsidiant/skills/obsidian-markdown/SKILL.md) | Заметка, свойства, ссылки, таблицы и Mermaid |
| [`$obsidiant:json-canvas`](plugins/obsidiant/skills/json-canvas/SKILL.md) | Редактируемая карта `.canvas` с карточками и стрелками |
| [`$obsidiant:obsidian-bases`](plugins/obsidiant/skills/obsidian-bases/SKILL.md) | Представление `.base`, фильтры, формулы и сводки |
| [`$obsidiant:obsidian-cli`](plugins/obsidiant/skills/obsidian-cli/SKILL.md) | Работа с открытым приложением через Obsidian CLI |
| [`$obsidiant:obsidian-headless`](plugins/obsidiant/skills/obsidian-headless/SKILL.md) | Явно запрошенные операции Sync и Publish через `ob` |
| [`$obsidiant:defuddle`](plugins/obsidiant/skills/defuddle/SKILL.md) | Извлечение текста статьи через `defuddle` |
| [`$obsidiant:knap`](plugins/obsidiant/skills/knap/SKILL.md) | Заполнение шаблона данными JSON или CSV через `knap` |

[Примеры задач, границы доступа и диагностика](docs/obsidiant.md)

## Обновление установленного плагина

Для каталога из GitHub сначала обновите его снимок.

```sh
codex plugin marketplace upgrade obsidian-skills
```

Для локального каталога обновите файлы в подключённой папке. Затем в обоих случаях установите актуальную версию и откройте новый чат.

```sh
codex plugin add obsidiant@obsidian-skills
```

## Разработка

- [Сопровождение форка](docs/maintenance.md) описывает импорт из оригинала, добавление навыка, проверки и выпуск версии.
- [AGENTS.md](AGENTS.md) задаёт порядок работы агента в репозитории.
- [Зафиксированный источник](obsidiant-upstream.json) указывает коммит и список импортируемых навыков.

Обсидиант основан на [obsidianmd/obsidian-skills](https://github.com/obsidianmd/obsidian-skills). В папке [plugins/obsidian](plugins/obsidian/) сохранён исходный плагин. Лицензия [MIT](LICENSE).
