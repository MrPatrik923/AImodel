# Backend, хранение и видеопотоки - план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Предоставить FastAPI-сервис с PostgreSQL, управлением камерами и линиями, журналом событий и отдельными worker-процессами для локального видео/RTSP и нескольких стационарных камер.

**Architecture:** API управляет конфигурацией и хранением; inference worker независимо читает источники, вызывает ядро CV и передаёт события в сервис хранения. Поток одной камеры изолирован от остальных, а API остаётся доступным при перезапуске или сбое worker.

**Tech Stack:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy 2, Alembic, PostgreSQL, Docker Compose; pytest и интеграционные проверки с отдельной тестовой БД.

**Spec:** `docs/superpowers/specs/2026-12-18-person-line-crossing-design.md`; интерфейсы ядра - `docs/superpowers/plans/2026-12-18-person-line-crossing-core.md`.

## Global Constraints

- Секреты RTSP не возвращать из API и не писать в логи; хранить зашифрованными ключом вне репозитория.
- Использовать роли admin/operator/viewer и проверять разрешения на каждом защищённом endpoint.
- Хранить конфигурацию и события в PostgreSQL; большие видео и веса - вне БД и Git.
- Worker инференса отделён от API-процесса.
- Для RTSP предусмотрены timeout, ограниченные повторы подключения, health state и счётчик отброшенных кадров.
- Track ID уникален только для camera session; cross-camera identity matching отсутствует.
- Снимки событий отключены по умолчанию; TLS включается для удалённого доступа.
- Не объявлять количество камер/FPS/latency гарантированными до нагрузки на целевом оборудовании.

## Review Focus

- Неверный или недоступный RTSP endpoint не блокирует API и переводит камеру в деградированное состояние; тест: `test_camera_worker_retries_and_reports_unavailable`.
- Переполнение очереди наблюдаемо и не накапливает неограниченную задержку; тест: `test_frame_queue_drops_oldest_and_counts_drops`.
- Оператор не может менять права/пользователей или читать секреты источников; тесты: `test_operator_cannot_manage_roles`, `test_camera_secret_is_never_returned`.
- Фильтры событий не смешивают камеры, линии и направления; тест: `test_event_filters_are_composed`.
- Ошибка БД/worker не делает событие ложным подтверждённым ответом API; тест: `test_event_write_failure_is_reported_and_retried_safely`.

---

### Task 1: Backend scaffold, настройки и CI для PostgreSQL

**Files:**
- Create: `backend/pyproject.toml`, `backend/src/app/main.py`, `backend/src/app/config.py`
- Create: `backend/tests/test_health.py`, `.github/workflows/backend-ci.yml`

**Interfaces:**
- `GET /api/v1/health` возвращает состояние API.
- Settings читаются из environment; секреты не имеют default-значений в коде.

- [ ] **Step 1: Write failing tests** - health endpoint возвращает HTTP 200 и JSON schema с компонентом API.
- [ ] **Step 2: Run tests** - `cd backend && pytest tests/test_health.py -q`; ожидается FAIL.
- [ ] **Step 3: Implement scaffold** - FastAPI app factory, config validation, CORS allowlist из переменных окружения.
- [ ] **Step 4: Run tests and lint** - `cd backend && pytest -q && ruff check .`.
- [ ] **Step 5: Commit** - `chore: scaffold backend service`.

### Task 2: PostgreSQL модели и миграции

**Files:**
- Create: `backend/src/app/db/session.py`, `backend/src/app/db/models.py`, `backend/alembic.ini`, `backend/alembic/versions/0001_initial.py`
- Test: `backend/tests/integration/test_schema.py`

**Interfaces:**
- Таблицы первой миграции: cameras, virtual_lines, crossing_events, users, roles, audit_logs.
- Время хранится в UTC с timezone-aware типами; line endpoints - нормализованные числа.
- Событие хранит event_id (UUID primary key), camera_session_id (UUID), track_id, crossed_at и confirmed_at отдельно; camera_session_id меняется при каждом запуске потока, чтобы ephemeral track ID не конфликтовали после reconnect/restart.
- Повторная доставка одного event_id идемпотентна; ограничение unique по event_id предотвращает дубли без сравнения floating-point timestamps.

- [ ] **Step 1: Write failing schema tests** - проверить foreign keys, уникальные ID, timezone поля, диапазон координат и удаление/деактивацию связанных сущностей.
- [ ] **Step 2: Run test** - тестовая БД должна показать ожидаемое отсутствие таблиц.
- [ ] **Step 3: Implement SQLAlchemy models and Alembic migration** - миграции должны применяться с пустой БД и быть повторяемыми.
- [ ] **Step 4: Run integration tests** - `docker compose -f compose.test.yml up -d db && pytest tests/integration/test_schema.py -q`.
- [ ] **Step 5: Commit** - `feat: add PostgreSQL schema and migrations`.

### Task 3: Репозитории и сохранение событий

**Files:**
- Create: `backend/src/app/repositories/cameras.py`, `lines.py`, `events.py`
- Test: `backend/tests/integration/test_repositories.py`

**Interfaces:**
- Репозитории предоставляют create/get/update/list для камер и линий, append/list для crossing events.
- Список событий поддерживает фильтры camera_id, line_id, direction, crossed_at диапазон и пагинацию.
- Запись события идемпотентна по event_id, назначенному CrossingEngine один раз при формировании события; повторная доставка того же объекта worker не создаёт дубль.

- [ ] **Step 1: Write failing repository tests** - создать линию, сохранить событие, получить его по фильтрам и проверить изоляцию разных камер.
- [ ] **Step 2: Run tests** - ожидается FAIL при отсутствии репозиториев.
- [ ] **Step 3: Implement repositories** - бизнес-валидация выполняется до записи; чтение с пагинацией и стабильной сортировкой по crossed_at/id.
- [ ] **Step 4: Run integration tests** - повторить тесты на PostgreSQL.
- [ ] **Step 5: Commit** - `feat: persist cameras lines and crossing events`.

### Task 4: Аутентификация, RBAC, секреты и аудит

**Files:**
- Create: `backend/src/app/security/auth.py`, `rbac.py`, `secrets.py`, `audit.py`
- Test: `backend/tests/security/test_authorization.py`, `test_secret_redaction.py`

**Interfaces:**
- Роли: admin, operator, viewer.
- Admin управляет пользователями/ролями; operator настраивает камеры/линии; viewer читает доступные сведения и события.
- RTSP credentials шифруются ключом из secret manager/environment и никогда не сериализуются в публичную схему.

- [ ] **Step 1: Write failing security tests** - запрет неразрешённых действий, отсутствие паролей в response/logs и аудит изменения линии/камеры.
- [ ] **Step 2: Run tests** - ожидается FAIL до middleware/dependencies.
- [ ] **Step 3: Implement security layer** - применить dependency authorization на уровне маршрутов и объектных ресурсов; не хранить ключ шифрования в БД.
- [ ] **Step 4: Run security tests** - проверить все роли и redaction.
- [ ] **Step 5: Commit** - `feat: add RBAC secret protection and audit trail`.

### Task 5: REST API камер, линий, событий и статистики

**Files:**
- Create: `backend/src/app/api/v1/cameras.py`, `lines.py`, `events.py`, `stats.py`, `schemas.py`
- Test: `backend/tests/api/test_cameras_api.py`, `test_lines_api.py`, `test_events_api.py`

**Interfaces:**
- CRUD: `/api/v1/cameras`, `/api/v1/cameras/{camera_id}`, `/api/v1/cameras/{camera_id}/lines`.
- Preview: `GET /api/v1/cameras/{camera_id}/snapshot` возвращает последний кадр как `image/jpeg`, если worker доступен.
- Events: `GET /api/v1/events` с фильтрами и pagination.
- Stats: `GET /api/v1/stats/crossings` с period/camera/line/direction.
- В ответах нет RTSP-паролей и внутренних ключей.

- [ ] **Step 1: Write failing API tests** - успешные CRUD, 404, 422, роли, фильтры, пагинация и запрет выдачи секретов.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement API routers** - Pydantic response schemas отделены от SQLAlchemy моделей.
- [ ] **Step 4: Run API tests** - все endpoints проверяются через FastAPI TestClient и тестовую PostgreSQL.
- [ ] **Step 5: Commit** - `feat: expose camera line and event APIs`.

### Task 6: Worker manager, RTSP и многокамерный runtime

**Files:**
- Create: `backend/src/app/workers/manager.py`, `camera_worker.py`, `frame_queue.py`, `backend/src/app/runtime/status.py`
- Test: `backend/tests/workers/test_frame_queue.py`, `test_camera_worker.py`, `test_multi_camera.py`

**Interfaces:**
- `CameraRuntimeManager.start(camera_id)`, `stop(camera_id)`, `status(camera_id)`.
- При каждом старте worker генерирует camera_session_id (UUID), передаёт его в Frame/TrackObservation/CrossingEvent и использует в идемпотентной записи событий. Worker передаёт TrackerUpdate.lost_track_ids в pipeline для сброса незавершённых переходов.
- Очередь имеет ограниченную ёмкость и явно считает dropped_frames.
- Worker использует VideoSource и VisionPipeline из core-пакета; ошибки одной камеры не останавливают другие.

- [ ] **Step 1: Write failing runtime tests** - reconnect budget, stop cancellation, independent camera workers, queue overflow/drop counter and health states.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement manager and workers** - ограниченные повторы с backoff, timeout чтения, graceful shutdown, явные состояния connecting/online/degraded/offline.
- [ ] **Step 4: Run tests** - все runtime проверки проходят на fake RTSP source; живой RTSP нужен только для отдельного разрешённого smoke-test.
- [ ] **Step 5: Commit** - `feat: add isolated multi-camera workers and RTSP lifecycle`.

### Task 7: Docker Compose, readiness и эксплуатационные метрики

**Files:**
- Create: `compose.yml`, `backend/Dockerfile`, `docs/operations.md`
- Modify: `backend/src/app/main.py`
- Test: `backend/tests/api/test_readiness.py`

**Interfaces:**
- Services: api, inference-worker, postgres; frontend service добавляется отдельным изменением в UI plan.
- `GET /api/v1/health` отделён от `GET /api/v1/readiness`.
- Метрики включают camera state, FPS, latency, reconnects, dropped frames, active workers.

- [ ] **Step 1: Write failing readiness tests** - readiness возвращает not-ready при недоступной БД или неподготовленном worker.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement Compose and probes** - API и inference worker запускаются отдельными командами/контейнерами; healthcheck БД не подменяет readiness приложения.
- [ ] **Step 4: Verify deployment** - `docker compose config`, затем `docker compose up --build -d`; проверить health/readiness, миграции и graceful shutdown.
- [ ] **Step 5: Commit** - `feat: package backend database and inference worker`.

## Definition of Done

- API и inference worker запускаются независимо; падение worker не завершает API.
- Интеграционные тесты проходят на PostgreSQL.
- RBAC применяется ко всем защищённым операциям; секреты не попадают в API-ответы и логи.
- RTSP reconnect и dropped frames наблюдаемы; несколько камер изолированы друг от друга.
- Compose запускает сервисы с миграциями, health/readiness и документированными настройками.
