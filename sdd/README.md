# Экзаменатор — SDD-версия

T-01–T-17 завершены агентом. Каталог, карточки, самооценка, тесты, личный кабинет
и кеш Valkey реализованы. [Ревью человека](../docs/human-review.md) завершено: пользовательские сценарии проверены, замечаний нет.
[Приёмка AC-01–14](../docs/sdd-acceptance.md) · [Отчёт процесса](../docs/sdd-report.md).

## Установка и запуск

Нужны Docker Desktop (Linux containers), Python 3.12+ и Git. Из корня репозитория:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r harness/requirements-lock.txt
.\.venv\Scripts\python.exe harness/init_env.py sdd
.\.venv\Scripts\python.exe harness/compose.py sdd up -d --build --wait --wait-timeout 120
.\.venv\Scripts\python.exe harness/compose.py sdd exec -T web python manage.py seed_demo
.\.venv\Scripts\python.exe harness/compose.py sdd ps
```

Windows lock-файл фиксирует окружение обвязки; на другой ОС используйте
harness/requirements.txt. Зависимости приложения устанавливаются внутри образа.
[Каталог](http://localhost:8001/) · [Регистрация](http://localhost:8001/accounts/register/)
· [Кабинет](http://localhost:8001/me/) · [Админка](http://localhost:8001/admin/).

Миграции применяются автоматически сервисом migrate. seed_demo добавляет
2 предмета, 4 темы и 12 вопросов, не создавая аккаунтов. Повтор сохраняет
переименования, правки вариантов и удаления благодаря реестру DemoMaterial.
Администратор создаётся вами интерактивно, общего пароля нет:

```powershell
.\.venv\Scripts\python.exe harness/compose.py sdd exec web python manage.py createsuperuser
```

init_env создаёт случайные секреты в игнорируемом sdd/.env и не перезаписывает
существующий файл. Секреты не входят в Git/образ. Смена пароля в .env сама по себе
не меняет пароль уже существующей БД. Настройки без секретов — в .env.example.

## Сценарии

Гость читает каталог, ищет предметы/темы и видит вопросы. После регистрации
можно раскрывать карточки и сохранять «Знаю / Повторить». Повторная отметка
обновляет одну вашу запись. После последней карточки — текущие итоги темы;
есть пропуск без отметки.

«Начать тест» создаёт независимый снимок пригодных вопросов и вариантов.
Карточки без вариантов исключаются. Каждый ответ принимается за текущий вопрос;
повтор запроса не отвечает за следующий. После завершения доступны процент
с ROUND_HALF_UP и разбор. Правки/удаления оригиналов не меняют снимок.
Незавершённый тест продолжается из кабинета после повторного входа.

Кабинет показывает собственные отметки, неотмеченные вопросы и попытки,
со страницами по 20 записей. Изменения — POST с CSRF, выход также POST.
Админка проверяет 0 либо 2–6 вариантов с одним правильным. Непустую тему/предмет
удалить нельзя. Поддерживаемые записи каталога — learning.services либо
catalog_write с touch; произвольные ORM/SQL-обходы не инвалидируют кеш.

## Кеш и инфраструктура

PostgreSQL — источник данных. Кеш Valkey содержит только общий каталог,
описания и счётчики. TTL 60 секунд; ключ включает revision из PostgreSQL.
Тёплый запрос: один SQL ревизии без чтения строк каталога. Commit инвалидирует
старое поколение, rollback его сохраняет. Поздний refill старого ключа не влияет
на новые чтения. При ошибке get/set/delete используются данные PostgreSQL;
таймауты по 0,3 с, автоматические повторы Redis отключены.
Личные данные, правильные ответы и HTML не входят в общий кеш.

Compose-проект exam-sdd, собственный том exam-sdd_postgres_data, порт
127.0.0.1:8001. PostgreSQL/Valkey наружу не публикуются. DEBUG=false,
Gunicorn/WhiteNoise, непривилегированный web. /health/ возвращает 200 при
готовности БД/миграций и 503 при отказе; probe ограничен четырьмя секундами.
Кеш не обязателен для готовности. Valkey расходуемый, без постоянного тома,
лимит памяти 128 MB. Это локальное HTTP-окружение; публичный HTTPS не настраивался.

## Проверки

```powershell
.\.venv\Scripts\python.exe harness/check.py sdd
.\.venv\Scripts\python.exe -m pip install -r harness/requirements-browser.txt
.\.venv\Scripts\python.exe harness/check_sdd_final_browser.py
.\.venv\Scripts\python.exe harness/check_sdd_cache_outage.py
.\.venv\Scripts\python.exe harness/check_sdd_install.py
.\.venv\Scripts\python.exe harness/check_sdd_performance.py
```

Полный контрольный прогон: 121 тест PostgreSQL/Valkey, check и проверка миграций.
Для Edge-сценария нужен установленный Microsoft Edge. Проверка outage кратковременно
останавливает только SDD cache и восстанавливает его в finally. Install поднимает
новый проект на 18001, затем удаляет только его временный том; порт должен быть
свободен. Performance использует отдельные БД/namespace и HTTP worker внутри
существующего web, не меняет учебные данные. Не запускайте несколько полных
прогонов Django одновременно: они используют одно имя test_БД.

[Результаты T-13](../docs/evidence/sdd-t13-report.md) ·
[Браузер T-14](../docs/evidence/sdd-t14-report.md) ·
[Установка T-15](../docs/evidence/sdd-t15-report.md) ·
[Замеры T-16](../docs/evidence/sdd-t16-report.md).
Временные пользователи, материалы и проверочные БД удаляются помощниками.

## Остановка и сохранность

```powershell
.\.venv\Scripts\python.exe harness/compose.py sdd stop
.\.venv\Scripts\python.exe harness/compose.py sdd up -d --wait --wait-timeout 120
```

stop и обычный down сохраняют PostgreSQL-том. down -v удаляет данные и не нужен
для штатной остановки. Сохранность аккаунта, отметки и начатого теста после
restart db/web фактически проверена в отдельном чистом окружении T-15.

## Документы разработки

[Спецификация](specs/spec.md) → [план](specs/plan.md) → [задачи](specs/tasks.md).
Их коммиты предшествуют исходникам. Ревью каждого этапа — в specs/reviews/,
промпты — docs/prompts/, фактические логи/JSON/скриншоты — docs/evidence/.
Ревью агента не заменяет ревью человека. Используется exam-workflow и MCP
exam-harness; текущий SDK-контекст отделён от ранней проверки вызова MCP моделью.
