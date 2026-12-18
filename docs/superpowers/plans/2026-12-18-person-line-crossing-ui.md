# Веб-интерфейс оператора - план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Создать React-интерфейс для просмотра камер, настройки виртуальных линий, мониторинга обработки и анализа журнала пересечений.

**Architecture:** UI является клиентом версионированного REST API и не содержит алгоритма детекции или подсчёта событий. Геометрия линии хранится в нормализованных координатах кадра; компоненты можно тестировать на mock API и синтетических кадрах.

**Tech Stack:** React, TypeScript, Vite, TanStack Query, React Router, Vitest/Testing Library, Playwright; Docker image для production build.

**Spec:** `docs/superpowers/specs/2026-12-18-person-line-crossing-design.md`; API contracts - `docs/superpowers/plans/2026-12-18-person-line-crossing-platform.md`.

## Global Constraints

- Все действия настройки выполняются через backend API; бизнес-логика не дублируется на клиенте.
- Линия задаётся двумя точками и отправляется в нормализованных координатах [0, 1].
- Визуализация корректно масштабируется под размер контейнера и исходного кадра.
- Роли admin/operator/viewer ограничивают доступ к действиям; скрытие кнопки не заменяет серверную проверку.
- Не отображать и не логировать RTSP-пароли.
- Не добавлять распознавание личности, лица или межкамерное сопоставление человека.

## Review Focus

- На resize preview линия остаётся на тех же относительных координатах; тест: `line-editor-preserves-normalized-coordinates-on-resize`.
- Невалидная/нулевой длины линия не сохраняется; тест: `line-editor-rejects-zero-length-line`.
- Ошибка API не выглядит как успешное сохранение; тест: `line-editor-shows-save-error-and-keeps-draft`.
- Фильтры журнала сочетаются и сохраняются в URL query; тест: `event-filters-compose-and-roundtrip`.
- Viewer не может менять камеру или линию даже прямым вызовом UI action; тест: `viewer-cannot-edit-camera-or-line`.

---

### Task 1: React/TypeScript scaffold и тестовая среда

**Files:**
- Create: `frontend/package.json`, `frontend/vite.config.ts`, `frontend/tsconfig.json`, `frontend/src/main.tsx`, `frontend/src/App.tsx`
- Create: `frontend/src/test/setup.ts`, `frontend/src/App.test.tsx`

**Interfaces:**
- Application shell содержит router, query client и error boundary.
- Проверки: `npm run test`, `npm run lint`, `npm run build`.

- [ ] **Step 1: Write failing test** - приложение показывает навигационную оболочку и понятное состояние загрузки.
- [ ] **Step 2: Run test** - `cd frontend && npm run test -- --run`; ожидается FAIL.
- [ ] **Step 3: Implement scaffold** - настроить Vite, TypeScript strict mode, Vitest и Testing Library.
- [ ] **Step 4: Run checks** - test, lint, build должны пройти.
- [ ] **Step 5: Commit** - `chore: scaffold React operator interface`.

### Task 2: Типы API, клиент и авторизация

**Files:**
- Create: `frontend/src/api/types.ts`, `client.ts`, `auth.ts`
- Test: `frontend/src/api/client.test.ts`, `auth.test.ts`

**Interfaces:**
- Типы Camera, VirtualLine, CrossingEvent, CameraStatus и paged response соответствуют backend schemas; preview кадра загружается из `GET /api/v1/cameras/{camera_id}/snapshot`.
- API client добавляет auth token, корректно обрабатывает 401/403/422/5xx и не включает credentials источника в client state.

- [ ] **Step 1: Write failing tests** - сериализация фильтров, обработка ошибок, token expiry и редактирование прав viewer/operator/admin.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement API client** - централизовать base URL и error mapping; не хранить RTSP secret в браузерном состоянии.
- [ ] **Step 4: Run tests** - повторить API/auth tests.
- [ ] **Step 5: Commit** - `feat: add typed API client and auth guards`.

### Task 3: Список камер и статус потока

**Files:**
- Create: `frontend/src/features/cameras/CameraListPage.tsx`, `CameraCard.tsx`, `cameraQueries.ts`
- Test: `frontend/src/features/cameras/CameraListPage.test.tsx`

**Interfaces:**
- Показывать имя камеры, состояние online/degraded/offline, разрешение, FPS и dropped frames при наличии данных.
- Admin/operator могут добавлять и редактировать камеры; viewer - только просматривать.

- [ ] **Step 1: Write failing tests** - список, loading/empty/error states, статусы и RBAC actions.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement camera list** - polling состояния с настраиваемым интервалом и отменой запросов при уходе со страницы.
- [ ] **Step 4: Run tests** - проверить доступ для каждой роли.
- [ ] **Step 5: Commit** - `feat: add camera overview and stream status`.

### Task 4: Редактор виртуальной линии на preview

**Files:**
- Create: `frontend/src/features/lines/LineEditor.tsx`, `LineCanvas.tsx`, `lineGeometry.ts`, `lineQueries.ts`
- Test: `frontend/src/features/lines/LineEditor.test.tsx`, `lineGeometry.test.ts`

**Interfaces:**
- `toNormalizedPoint(pointer, bounds) -> {x, y}`
- `toCanvasPoint(normalizedPoint, bounds) -> {x, y}`
- `validateLine(start, end) -> ValidationResult`
- Линия поддерживает направления A→B/B→A; пороги dead band, confirmation count и cooldown валидируются backend.

- [ ] **Step 1: Write failing tests** - drag/tap двух точек, clamp за пределами кадра, resize roundtrip, нулевая длина, загрузка существующей линии и восстановление draft после API failure.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement editor** - хранить draft в normalized coordinates; размеры контейнера влияют только на отрисовку, не на сохранённые значения.
- [ ] **Step 4: Run tests** - проверить desktop/mobile layout и клавиатурное управление альтернативными полями координат.
- [ ] **Step 5: Commit** - `feat: add normalized virtual line editor`.

### Task 5: Журнал событий и фильтры

**Files:**
- Create: `frontend/src/features/events/EventLogPage.tsx`, `EventFilters.tsx`, `eventQueries.ts`
- Test: `frontend/src/features/events/EventLogPage.test.tsx`

**Interfaces:**
- Фильтры: camera, line, direction, from/to; пагинация и сортировка по времени пересечения.
- Фильтры отражаются в URL query parameters для копируемых ссылок.

- [ ] **Step 1: Write failing tests** - комбинации фильтров, сброс, URL roundtrip, пустая выборка и API error.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement event log** - показывать crossed_at и confirmed_at отдельно; не путать время пересечения со временем подтверждения.
- [ ] **Step 4: Run tests** - убедиться, что фильтры согласованы с backend API.
- [ ] **Step 5: Commit** - `feat: add filterable crossing event log`.

### Task 6: Статистика, debug preview и модельная страница

**Files:**
- Create: `frontend/src/features/dashboard/StatsPage.tsx`, `frontend/src/features/debug/CameraDebugView.tsx`, `frontend/src/features/models/ModelVersionsPage.tsx`
- Test: соответствующие `*.test.tsx` для страниц

**Interfaces:**
- Статистика строится по API aggregates за выбранный период и группируется по камере/линии/направлению.
- Debug preview отображает bbox и track ID, только когда backend предоставляет debug stream.
- ModelVersionsPage потребляет `GET /api/v1/models`, `POST /api/v1/models/{version_id}/activate` и `POST /api/v1/models/rollback` из MLOps API; до их реализации показывает понятное empty/disabled состояние, не фиктивные данные.

- [ ] **Step 1: Write failing tests** - проверка агрегатов, debug overlay и пустого состояния списка моделей.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement pages** - исключить тяжёлую обработку видео/моделей из browser thread.
- [ ] **Step 4: Run tests** - страницы работают на mock API и backend integration environment.
- [ ] **Step 5: Commit** - `feat: add statistics debug and model pages`.

### Task 7: E2E, доступность и production build

**Files:**
- Create: `frontend/e2e/camera-line-flow.spec.ts`, `frontend/e2e/event-log.spec.ts`
- Modify: `frontend/Dockerfile`, `compose.yml`

- [ ] **Step 1: Write failing Playwright flows** - admin создаёт камеру/линию; оператор просматривает события; viewer не видит/не может выполнить write actions.
- [ ] **Step 2: Run e2e** - тесты должны падать до готовых flows.
- [ ] **Step 3: Implement fixes and production container** - провести accessibility review для label, focus, keyboard and contrast.
- [ ] **Step 4: Verify** - `npm run test -- --run && npm run lint && npm run build`; запустить Playwright против Compose stack.
- [ ] **Step 5: Commit** - `test: add operator UI end-to-end coverage`.

## Definition of Done

- Оператор может настроить линию на кадре, сохранить её и увидеть актуальную конфигурацию после перезагрузки.
- Viewer не может выполнять write actions; backend также защищает endpoints.
- Журнал позволяет фильтровать события по всем обязательным полям.
- Интерфейс корректно обрабатывает загрузку, пустые данные, ошибки и деградацию камеры.
- Unit, integration и E2E проверки проходят; production build собирается в контейнер.
