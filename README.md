# Экзаменатор

Лабораторная работа: разработка одного приложения двумя подходами с помощью
Codex и собственной обвязки. Вайб-версия реализована и проверена в Docker;
Для независимой SDD-версии подготовлены документы и выполнена T-01:
каркас Django/Docker работает на [localhost:8001](http://localhost:8001).
Учебные функции ещё не реализованы. [Документы и запуск SDD](sdd/README.md).

## Вайб-приложение

Работающий адрес: [http://localhost:8000](http://localhost:8000).
[Запуск, возможности и админка](vibe/README.md) · [Отчёт разработки](docs/vibe-report.md).

```powershell
.\.venv\Scripts\python.exe harness/init_env.py vibe
.\.venv\Scripts\python.exe harness/compose.py vibe up -d --build --wait
.\.venv\Scripts\python.exe harness/compose.py vibe exec -T web python manage.py seed_demo
```

## Структура

- `vibe/` — итеративная версия: Django + PostgreSQL + Docker Compose.
- `sdd/` — независимая SDD-версия, дополнительно Valkey.
- `harness/` — собственный MCP-сервер, проверки и средства запуска Codex.
- `.agents/skills/exam-workflow/` — собственный проектный Skill.
- `AGENTS.md` — инструкции для агента.
- `docs/` — условия, общий функционал, отчёты и свидетельства проверок.

## Настройка обвязки

Нужны Python 3.12+, Git и Codex CLI. Для приложений потребуется Docker с Compose v2.
Команды выполняются в PowerShell из корня репозитория:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r harness/requirements-lock.txt
.\.venv\Scripts\python.exe harness/configure_codex.py
.\.venv\Scripts\python.exe harness/check.py setup
.\.venv\Scripts\python.exe harness/smoke_mcp.py
```

Конфиг создаётся только для проекта в `.codex/config.toml`; пользовательские
настройки и авторизация не изменяются. После перемещения проекта конфиг нужно
сгенерировать заново. Codex должен доверять проекту для загрузки его настроек.

Запуск отдельной интерактивной сессии с режимом MCP:

```powershell
.\.venv\Scripts\python.exe harness/launch_codex.py setup
# Позднее: vibe или sdd вместо setup
```

Модель берётся из настроек Codex, либо передаётся явно через `--model MODEL_ID`.
Фактическую модель следует сохранить из интерфейса сессии; обвязка её не угадывает.
В текущей уже открытой сессии новое MCP-подключение может потребовать перезапуска.

## Документы

- [Требования лабораторной](docs/assignment.md)
- [Общий функционал](docs/product-brief.md)
- [Настройка и проверка обвязки](docs/agent-setup.md)
- [Журнал разработки](docs/development-log.md)
- [Реальная проверка MCP и Skill из Codex](docs/evidence/codex-verification.md)
- [Установка и настройка Docker](docs/docker-setup.md)

Проверка Docker Engine, Compose и учебной инфраструктуры:

```powershell
.\.venv\Scripts\python.exe -X utf8 harness/check_docker.py
```

Проверка скачивает `hello-world`, PostgreSQL 16 и Valkey 8, поднимает временный
Compose-проект `exam-harness-smoke`, проверяет SQL и кеш, затем удаляет свои
контейнеры и сеть. Порты на хост не публикуются, данные БД временные.
Скрипт находит Docker и в стандартной установке текущего пользователя, если PATH
в уже открытом терминале ещё не обновился.

Файл `requirements-lock.txt` фиксирует проверенное окружение Python 3.12 на Windows.
Для другой ОС используйте `harness/requirements.txt` и отдельно сохраните разрешённые
версии: Windows-зависимости из lock-файла на другой ОС не устанавливаются.

Команды запуска SDD-версии будут добавлены после её независимой реализации.

