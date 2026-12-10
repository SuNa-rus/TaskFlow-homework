# TaskFlow API

Учебный REST API управления задачами команды. Практическое задание `TASK.md` и домашняя работа от 30.11.2026: CI и логирование.

## Стек

Python 3.12, FastAPI, PostgreSQL 16, SQLAlchemy 2, Alembic, Docker Compose. CI: GitHub Actions, Ruff, Bandit, Pytest.

## Запуск

Требуется Docker с Compose. В корне проекта:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose ps
curl.exe http://localhost:8000/health
```

Ожидаемый ответ: `{"status":"ok"}`. Swagger UI: <http://localhost:8000/docs>.
Миграции применяются автоматически при старте API. PostgreSQL хранит данные в именованном томе `pgdata`. `docker compose down` останавливает сервисы, не удаляя данные. Не используйте `down -v`, если хотите сохранить данные.

Значения в `.env.example` — только примеры для локальной разработки. При изменении учетных данных БД нужно также изменить `DATABASE_URL`; пароль с особыми символами необходимо URL-кодировать. Файл `.env` не коммитится.

## REST API

Для каждого из пяти ресурсов `users`, `projects`, `labels`, `tasks`, `comments` доступны GET списка, GET по ID, POST, PATCH и DELETE по `/v1/<resource>`. Успешные ответы: 200, 201 (создание), 204 (удаление); ошибки: 404, 409, 422.

Примеры для PowerShell:

```powershell
$project = Invoke-RestMethod -Method Post -Uri http://localhost:8000/v1/projects -ContentType 'application/json' -Body '{"name":"Demo"}'
$task = Invoke-RestMethod -Method Post -Uri http://localhost:8000/v1/tasks -ContentType 'application/json' -Body (@{project_id=$project.id;title='CI homework'} | ConvertTo-Json)
Invoke-RestMethod "http://localhost:8000/v1/tasks?project_id=$($project.id)&status=open"
Invoke-RestMethod -Method Patch -Uri "http://localhost:8000/v1/tasks/$($task.id)" -ContentType 'application/json' -Body '{"status":"done"}'
```

Комментарии фильтруются по `task_id`. Удаление проекта каскадно удаляет его задачи и комментарии; удаление исполнителя или метки обнуляет ссылку в задаче. Удаление автора существующего комментария возвращает 409.

## CI: три независимые jobs

Workflow `.github/workflows/ci.yml` выполняется при push, pull request и ручном запуске.

| Job | Команда | Назначение |
| --- | --- | --- |
| Code Style | `ruff check .` | Стиль и базовые ошибки Python |
| Static Analysis | `bandit -r app alembic` | Статический анализ безопасности |
| Automated Tests | `pytest -q` | Проверка API, БД и логирования |

Тестовая job запускает PostgreSQL 16 и проверяет `upgrade → downgrade → upgrade` Alembic. Тесты работают на выделенной БД `taskflow_test`. Вкладка Actions показывает фактический результат каждого job. Никаких токенов для тестовой БД не требуется.

## Логирование

Используется стандартный модуль Python `logging` и именованный logger `taskflow`. Формат: время, уровень, имя логгера, сообщение. В логах не выводятся тела запросов, email, пароли и строки подключения.

| Уровень | Где используется |
| --- | --- |
| DEBUG | Начало HTTP-запроса |
| INFO | Старт/остановка сервиса, успешный запрос, создание/изменение/удаление |
| WARNING | 404, 409 и прочие клиентские ошибки |
| ERROR | Ошибки транзакций, проверки БД и необработанные исключения |
| CRITICAL | Невозможность соединиться с БД при старте приложения |

Переменная `LOG_LEVEL` задает минимальный уровень (по умолчанию INFO). Например, для DEBUG измените строку в `.env` на `LOG_LEVEL=DEBUG`, затем:

```powershell
docker compose up -d --force-recreate api
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/v1/tasks/999999
docker compose logs --tail 100 api
```

Для ERROR будут показаны только ERROR и CRITICAL самого логгера TaskFlow. Ошибочные уровни конфигурации отклоняются. ERROR и CRITICAL безопасно проверяются автоматическими тестами с имитацией отказа БД, без отключения рабочей базы. Uvicorn имеет собственные логгеры.

## Локальные проверки без Docker

В PowerShell, при установленном Python 3.12:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m bandit -r app alembic
.\.venv\Scripts\python.exe -m pytest -q
```

При отсутствии `DATABASE_URL` тесты создают временную SQLite БД через Alembic и удаляют её после завершения. Если переменная задана, допускается только PostgreSQL с выделенной базой `taskflow_test`; SQLite-файлы пользователя не используются. Для локальной проверки с временной SQLite очистите переменную: `Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue`. Это локальная быстрая проверка, не замена PostgreSQL. В CI применяется PostgreSQL. Не запускайте тесты на рабочей базе: они удаляют тестовые записи и таблицы.

## Миграции

В отдельной тестовой среде с заданной `DATABASE_URL`:

```bash
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

`downgrade base` удаляет таблицы и данные; не выполняйте на рабочей БД. Приложение не создает таблицы через `create_all()`.

## Документация logging

- [Python logging](https://docs.python.org/3/library/logging.html)
- [Logger objects](https://docs.python.org/3/library/logging.html#logger-objects)
- [Logging HOWTO](https://docs.python.org/3/howto/logging.html)

## Git Flow: доработка после проверки

Первоначальная версия была опубликована одним коммитом в `main`. При доработке используется Git Flow:

- `main` — стабильная версия проекта;
- `develop` — интеграция проверенных изменений;
- `feature/api-id-validation` — проверка положительных идентификаторов в URL и фильтрах, регрессионные тесты;
- `feature/logging-config` — нормализация `LOG_LEVEL`, безопасная обработка неверного значения и тесты;
- `release/1.1.1` — обновление версии и документации.

Каждая функциональная ветка создаётся от `develop`, изменения разделяются на коммиты реализации и тестов. Перед слиянием Pull Request проверяются три jobs GitHub Actions: Ruff, Bandit, Pytest. Релиз вливается в `main` отдельным PR; затем `main` синхронизируется с `develop`. Для сохранения истории применяется merge commit, а не squash. Исходная история не переписывается.

В версии 1.1.1 неположительные идентификаторы в URL и фильтрах возвращают 422. Неизвестные положительные ID по-прежнему возвращают 404 при запросе отдельной записи. `LOG_LEVEL` допускает разный регистр и пробелы по краям; недопустимое значение не выводится в тексте исключения.


## Версия 1.1.2

Две дополнительные доработки выполнены через отдельные feature-ветки и PR:

- `feature/database-checks`: шаблон новых миграций Alembic, защита тестов от запуска на произвольном SQLite-файле, тесты ограничений на уровне БД (в том числе PostgreSQL-проверка формата цвета). Для создания новой миграции используется `alembic revision -m "description"`.
- `feature/compose-smoke`: проверка сборки и запуска Compose, `/health`, `/docs`, создания проекта и сохранения данных после остановки и повторного запуска контейнеров. Проверка входит в существующую job Automated Tests; общее число jobs остаётся равным трём.

Сценарий `bash tests/smoke-compose.sh` рассчитан на Linux/CI с Docker Compose и свободным портом 8000. Он использует отдельный Compose-проект и удаляет только его тестовый том при завершении. Не запускайте его одновременно с рабочим API на этом порту.

Релиз `release/1.1.2` объединяет изменения в `main`, затем `main` синхронизируется с `develop`. Первоначальные коммиты и предыдущие PR сохраняются.
