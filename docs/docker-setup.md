# Docker для лабораторной

## Установленная среда

Docker Desktop 4.101.0 (247714), Docker Engine/CLI 29.10.1,
Docker Compose 5.8.1. Установлено для текущего пользователя на Windows 11 Pro
в `%LOCALAPPDATA%\Programs\DockerDesktop`, backend WSL 2, Linux containers,
контекст `desktop-linux`. Используется существующий WSL 2.6.1 с ядром
6.6.87.2-microsoft-standard-WSL2. Собственный дистрибутив Docker создан установщиком.

Установщик получен из официального пакета `Docker.DockerDesktop` через winget;
SHA-256 совпал с опубликованным манифестом:
`a0b3689ecab384bd17db0d34c1ae4c9ff84e3923a309473d42e1d4c7b930a492`.
Журнал установки завершился строкой `Installation succeeded`.
Дополнительная прямая копия установщика не запускалась, её хеш также совпал.

Новый Docker запущен в фоне. Перезагрузка Windows не выполнялась.
Не менялись глобальные параметры WSL, существующий Ubuntu и настройки авторизации.

## Команды проверки

В новом PowerShell после установки:

```powershell
docker version
docker compose version
docker info --format '{{.OSType}}'
.\.venv\Scripts\python.exe -X utf8 harness/check_docker.py
```

Если Docker Desktop остановлен, запустить его из меню Windows и дождаться Engine.
В уже открытом Codex PATH может оставаться старым. Скрипты находят установленный
`docker.exe` и добавляют его каталог в PATH дочерних процессов, чтобы работал
`docker-credential-desktop`. Авторизация Docker при этом не отключается.

## Проверочный проект

`harness/compose.smoke.yaml` запускается под именем `exam-harness-smoke`.
PostgreSQL 16 хранит тестовые данные в tmpfs, Valkey 8 работает без сохранения.
Нет публикации портов, монтирования исходников и доступа к данным приложений.
Скрипт проверяет `hello-world`, SQL `SELECT 1`, `PING`, `SET` и `GET`, затем вызывает
`down` только для этого проекта. Образы остаются в локальном кеше Docker.

Настоящие `vibe/` и `sdd/` будут иметь отдельные Compose-проекты и постоянные тома
PostgreSQL. Их конфигурации создаются на соответствующем этапе разработки.

## Особенности первой настройки

Первый старт Docker занял несколько минут на создание диска и загрузку внутренней
Linux-среды; ранняя проверка превысила таймаут. После готовности Engine была
обнаружена и исправлена проблема PATH с credential helper в старой сессии Codex.
Журналы попыток сохранены в `docs/evidence/local/`.
Итоговая проверка завершилась успешно: PostgreSQL вернул `1`, Valkey — `PONG`,
`OK` и `verified`; тестовый проект удалён. [Результаты](evidence/docker-checks.md).

## Документация

- [Установка Docker Desktop на Windows](https://docs.docker.com/desktop/setup/install/windows-install/)
- [Права и установка для текущего пользователя](https://docs.docker.com/desktop/setup/install/windows-permission-requirements/)
- [Compose: запуск с ожиданием готовности](https://docs.docker.com/reference/cli/docker/compose/up/)
