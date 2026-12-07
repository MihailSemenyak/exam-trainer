# Проверка MCP и Skill из Codex — 2026-12-07

## Результат

PASS: настоящая LLM-сессия Codex CLI 0.164.0 прочитала собственный Skill и
AGENTS.md через MCP, выполнила запрошенные инструменты и завершилась с кодом 0.
Это отдельная проверочная сессия, запущенная по запросу пользователя.

## Фактические вызовы

| Сервер | Инструмент | Аргументы | Результат |
|---|---|---|---|
| exam-harness | read_document | name=skill | completed, error=null |
| exam-harness | read_document | name=instructions | completed, error=null |
| exam-harness | project_status | — | completed, error=null |
| exam-harness | list_documents | — | completed, error=null |
| exam-harness | read_document | name=assignment | completed, error=null |
| exam-harness | read_document | name=brief | completed, error=null |
| exam-harness | read_document | name=setup | completed, error=null |

Сервер подтвердил режим setup и наличие пяти разрешённых документов.
Сводка извлечена из событий `item.completed` в реальном JSONL-журнале:
[codex-mcp-calls.json](codex-mcp-calls.json).

## Применение Skill

Модель получила текст Skill из файла репозитория через `read_document(name=skill)`.
В итоговом ответе она указала применение правил: работать в режиме setup,
проверять обвязку без разработки приложения, читать документы через MCP,
сообщать только фактические результаты. Наблюдаемые события соответствуют этому:
семь успешных MCP-вызовов, ноль shell-вызовов, завершённый turn. Изменения приложения
не запрашивались и не выполнялись.

Это подтверждает чтение и применение инструкции в данном сценарии; более сложные
сценарии разработки Skill будут проверяться при дальнейшей работе. Автоматический
выбор Skill без явного `$exam-workflow` отдельно не тестировался.

## Особенность CLI

Первый запуск успешно вызвал MCP, но чтение файлов через shell не удалось:
`registered Core launch requires an installed app`. Для проверки добавлены
разрешённые документы `skill` и `instructions` в режим setup MCP. Повторный запуск
прочитал их через MCP и не использовал shell. Проблема shell отдельного CLI
этим не исправлена; в основной сессии настольного Codex shell работает.

Исходные журналы и итоговые ответы обоих запусков находятся в игнорируемых
`docs/evidence/local/codex-verification/` и
`docs/evidence/local/codex-verification-mcp-skill/`. Авторизация и модель взяты из
настроек Codex без изменений. Точный ID модели в JSONL не указан и не угадывается.
