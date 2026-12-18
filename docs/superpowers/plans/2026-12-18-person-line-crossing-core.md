# Ядро детектирования пересечения виртуальной линии - план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Создать автономное Python-ядро, которое принимает кадры видео, находит людей, связывает детекции в треки и регистрирует подтверждённое пересечение конечного отрезка виртуальной линии.

**Architecture:** Чистая геометрия и машина состояний пересечения не зависят от нейросети и OpenCV. Детектор, трекер и источник видео подключаются через интерфейсы; первый end-to-end сценарий запускается на локальном видеофайле и может быть проверен на синтетических траекториях.

**Tech Stack:** Python 3.11+, pytest, NumPy, OpenCV, PyTorch; RT-DETRv2 как первый кандидат детектора, ByteTrack как первый кандидат трекера. Версии библиотек фиксируются после smoke-тестов совместимости и записываются в lock-файл.

**Spec:** `docs/superpowers/specs/2026-12-18-person-line-crossing-design.md`

## Global Constraints

- Точка человека по умолчанию - нижняя центральная точка bbox: `((x1 + x2) / 2, y2)`.
- Координаты линии хранятся нормализованными относительно исходного разрешения кадра.
- Событие возможно только при пересечении конечного отрезка линии, а не бесконечной прямой.
- Используются dead band/hysteresis, подтверждение несколькими наблюдениями и cooldown.
- Время пересечения интерполируется; время подтверждения хранится отдельно.
- Потерянный до подтверждения трек не создаёт событие.
- Track ID ограничен камерой/сессией и не является идентификатором человека.
- Веса и видео не помещаются в Git; происхождение и лицензия каждого checkpoint фиксируются отдельно.
- Стационарная камера - допущение MVP; re-identification и биометрия исключены.

## Review Focus

- Траектория пересекает бесконечную прямую вне конечного отрезка - событие отсутствует; тест: `test_crossing_supporting_line_outside_segment_is_ignored`.
- Касание линии, движение вдоль неё или колебания в dead band не создают событие; тесты: `test_touch_and_move_along_line_do_not_count`, `test_dead_band_jitter_does_not_count`.
- Детектор/трекер теряет объект во время подтверждения - кандидат сбрасывается; тест: `test_track_lost_before_confirmation_drops_candidate`.
- Разрешение видео меняется, а линия остаётся в той же относительной позиции; тест: `test_normalized_line_scales_with_frame_size`.
- После cooldown новый реальный переход должен учитываться, но повторные наблюдения одного перехода - нет; тесты: `test_cooldown_allows_later_crossing`, `test_one_crossing_emits_only_one_event`.

---

### Task 1: Создать каркас Python-пакета и CI

**Files:**
- Create: `pyproject.toml`, `src/linecrossing/__init__.py`, `tests/__init__.py`, `.github/workflows/ci.yml`
- Create: `README.md` с локальным запуском тестов и оговоркой про веса

**Interfaces:**
- Пакет импортируется как `linecrossing`.
- Проверки запускаются командами `pytest -q` и `ruff check .`.

- [ ] **Step 1: Write the failing test** - создать `tests/test_package.py::test_package_imports`, импортирующий `linecrossing`.
- [ ] **Step 2: Run test to verify it fails** - `pytest tests/test_package.py -q`; ожидается ошибка импорта.
- [ ] **Step 3: Implement the package scaffold** - настроить src-layout, pytest, Ruff и минимальный CI workflow на Python 3.11.
- [ ] **Step 4: Run checks** - `pytest -q && ruff check .`; ожидается PASS.
- [ ] **Step 5: Commit** - `chore: scaffold vision core and CI`.

### Task 2: Типы предметной области и геометрия

**Files:**
- Create: `src/linecrossing/domain.py`, `src/linecrossing/geometry.py`
- Test: `tests/unit/test_geometry.py`, `tests/unit/test_domain.py`

**Interfaces:**
- `FrameSize(width: int, height: int)`
- `Point(x: float, y: float)`, `BoundingBox(x1, y1, x2, y2)`, `Detection(bbox: BoundingBox, confidence: float, class_id: int)`
- `CrossingDirection` enum: `A_TO_B`, `B_TO_A`; `VirtualLine(id, camera_id, start_normalized, end_normalized, enabled_directions: frozenset[CrossingDirection], dead_band_px, confirmation_observations, cooldown_seconds)`
- `TrackObservation(camera_id, session_id: UUID, track_id, frame_number, timestamp, bbox, confidence)`
- `CrossingEvent(event_id: UUID, camera_id, session_id: UUID, line_id, track_id, direction, crossed_at, confirmed_at, confidence)`
- `footpoint(bbox: BoundingBox) -> Point`
- `line_to_pixels(line: VirtualLine, size: FrameSize) -> tuple[Point, Point]`
- `signed_distance(point: Point, line_start: Point, line_end: Point) -> float` возвращает знаковое перпендикулярное расстояние в пикселях.
- `segments_intersect(a1, a2, b1, b2) -> bool` учитывает касание конечных точек с заданным численным допуском.
- Положительная сторона ориентированной линии определяется знаком векторного произведения от start к end; переход отрицательная→положительная сторона обозначается A→B.

- [ ] **Step 1: Write failing tests** - покрыть footpoint, валидацию нормализованных точек, обе стороны линии, пересечение конечного сегмента, непересечение и касание.
- [ ] **Step 2: Run tests** - `pytest tests/unit/test_domain.py tests/unit/test_geometry.py -q`; ожидается FAIL до реализации функций.
- [ ] **Step 3: Implement domain and geometry** - использовать простые типизированные dataclass/enum; отвергать нулевую длину линии и координаты вне [0, 1].
- [ ] **Step 4: Run tests** - повторить команды; все геометрические тесты должны пройти без зависимости от OpenCV/PyTorch.
- [ ] **Step 5: Commit** - `feat: add line geometry and domain types`.

### Task 3: Машина состояний CrossingEngine

**Files:**
- Create: `src/linecrossing/crossing.py`
- Test: `tests/unit/test_crossing.py`

**Interfaces:**
- `CrossingEngine.process(observation: TrackObservation, line: VirtualLine, frame_size: FrameSize) -> CrossingEvent | None`
- `CrossingEngine.on_track_lost(camera_id: str, session_id: UUID, track_id: int) -> None`
- Состояние изолировано ключом camera_id + session_id + line_id + track_id; первый трековый объект задаёт начальную сторону, сам по себе перехода не создаёт.

- [ ] **Step 1: Write failing tests** - тесты A→B/B→A, запрет направления, dead band, подтверждение N наблюдениями, finite-segment validation, потеря трека, cooldown, timestamp interpolation и отсутствие дубликатов.
- [ ] **Step 2: Run tests** - `pytest tests/unit/test_crossing.py -q`; ожидается FAIL.
- [ ] **Step 3: Implement CrossingEngine** - фиксировать последнюю устойчивую точку; начать candidate при выходе на противоположную сторону за dead band; подтвердить только после заданного числа наблюдений; проверить пересечение конечного сегмента; вычислить долю пересечения по знаковым расстояниям и интерполировать время между ограничивающими наблюдениями.
- [ ] **Step 4: Run tests** - `pytest tests/unit/test_geometry.py tests/unit/test_crossing.py -q`; все сценарии Review Focus должны пройти.
- [ ] **Step 5: Commit** - `feat: implement debounced line crossing engine`.

### Task 4: Контракты видео, детектора и трекера

**Files:**
- Create: `src/linecrossing/interfaces.py`, `src/linecrossing/video.py`, `src/linecrossing/pipeline.py`
- Test: `tests/unit/test_video_source.py`, `tests/unit/test_pipeline.py`

**Interfaces:**
- `Frame(camera_id, session_id: UUID, frame_number, timestamp, image)`
- `VideoSource.read() -> Frame | None`, `VideoSource.close() -> None`
- `PersonDetector.detect(frame: Frame) -> list[Detection]`
- `TrackerUpdate(observations: tuple[TrackObservation, ...], lost_track_ids: tuple[int, ...])`
- `MultiObjectTracker.update(detections: list[Detection], timestamp, frame_size: FrameSize) -> TrackerUpdate`, `reset() -> None`; все observations получают session_id текущего worker, а потерянные ID возвращаются явно, чтобы очистить незавершённые candidate states.
- `VisionPipeline.process(frame: Frame) -> list[CrossingEvent]`; pipeline применяет текущие линии камеры ко всем observations и очищает CrossingEngine через on_track_lost для каждого потерянного track ID.

- [ ] **Step 1: Write failing tests** - fake source должен сохранить порядок кадров и timestamp; fake detector/tracker должны подтвердить последовательность вызовов; пустые детекции не должны генерировать события.
- [ ] **Step 2: Run tests** - `pytest tests/unit/test_video_source.py tests/unit/test_pipeline.py -q`; ожидается FAIL.
- [ ] **Step 3: Implement interfaces and file source** - реализовать OpenCV-источник видеофайла; ресурсы освобождать через close/context manager; все внешние зависимости подменяемы в тестах.
- [ ] **Step 4: Run tests** - повторить команды и полный unit-набор.
- [ ] **Step 5: Commit** - `feat: add pluggable video and vision pipeline interfaces`.

### Task 5: Подключить RT-DETRv2 и ByteTrack через адаптеры

**Files:**
- Create: `src/linecrossing/detectors/rtdetrv2.py`, `src/linecrossing/trackers/bytetrack.py`
- Create: `tests/unit/test_rtdetr_adapter.py`, `tests/unit/test_bytetrack_adapter.py`
- Create: `docs/models/README.md` с форматом карточки модели

**Interfaces:**
- `RTDETRv2Detector.detect(frame: Frame) -> list[Detection]`
- `ByteTrackAdapter.update(detections, timestamp, frame_size: FrameSize) -> TrackerUpdate`; camera_id и session_id задаются при создании адаптера.
- Класс person ID задаётся конфигурацией модели; пороги confidence и device также конфигурируются.

- [ ] **Step 1: Write failing tests** - проверить фильтрацию только person, преобразование координат, confidence и корректное преобразование выходов трекера в TrackObservation.
- [ ] **Step 2: Run tests** - `pytest tests/unit/test_rtdetr_adapter.py tests/unit/test_bytetrack_adapter.py -q`; ожидается FAIL.
- [ ] **Step 3: Implement adapters** - изолировать vendor-specific API внутри адаптеров; версии зависимостей зафиксировать после smoke-test; checkpoint принимать только из внешнего пути.
- [ ] **Step 4: Run tests** - выполнить unit-тесты; отдельно запустить опциональный smoke-test с `MODEL_PATH` только если пользователь предоставил разрешённый checkpoint и manifest.
- [ ] **Step 5: Commit** - `feat: add RT-DETRv2 and ByteTrack adapters`.

### Task 6: Offline runner и интеграционный тест

**Files:**
- Create: `src/linecrossing/cli.py`, `tests/integration/test_video_pipeline.py`
- Modify: `README.md`

**Interfaces:**
- CLI принимает путь к видео, camera_id, JSON-конфигурацию линии и локальный путь к модели; выводит JSONL событий и summary. Конфигурационный пример: `examples/offline_config.json`.
- Тестовый сценарий должен поддерживать fake detector/tracker, чтобы работать в CI без GPU и checkpoint.

- [ ] **Step 1: Write failing integration test** - синтетическая последовательность кадров/треков должна дать ровно одно событие с верным направлением и временем.
- [ ] **Step 2: Run test** - `pytest tests/integration/test_video_pipeline.py -q`; ожидается FAIL.
- [ ] **Step 3: Implement CLI and pipeline wiring** - не смешивать обработку ошибок чтения, инференс и сериализацию события.
- [ ] **Step 4: Run test and manual smoke test** - интеграционный тест должен пройти; реальный ролик запускается только при наличии разрешённого локального файла и модели.
- [ ] **Step 5: Commit** - `feat: add offline video crossing runner`.

### Task 7: Метрики и воспроизводимый benchmark

**Files:**
- Create: `src/linecrossing/evaluation/events.py`, `src/linecrossing/evaluation/timing.py`
- Test: `tests/unit/test_event_metrics.py`, `tests/unit/test_timing_metrics.py`

**Interfaces:**
- `evaluate_crossing_events(predictions, ground_truth, tolerance: timedelta) -> EventEvaluation` сопоставляет события один-к-одному по камере, линии и допуску времени; предпочтение отдаётся совпадающему направлению. Track ID не сравнивается.
- `summarize_latencies(latencies_ms) -> RuntimeMetrics` возвращает число кадров, суммарное время, среднюю задержку, nearest-rank p95 и FPS; при нулевом времени FPS равен 0.

- [ ] **Step 1: Write failing metric tests** - проверки граничного временного допуска, дубликатов, пропусков и ошибочного направления.
- [ ] **Step 2: Run tests** - ожидается FAIL на отсутствующих функциях.
- [ ] **Step 3: Implement metrics** - возвращать типизированные отчёты EventEvaluation и RuntimeMetrics; формирование полного benchmark JSON с конфигурацией эксперимента остаётся задаче MLOps.
- [ ] **Step 4: Run all checks** - `pytest -q && ruff check .`.
- [ ] **Step 5: Commit** - `test: add event-level evaluation metrics`.

## Definition of Done

- Unit и integration тесты проходят в CI без GPU и приватных видео.
- Для целевого разрешённого ролика можно воспроизвести JSONL событий и benchmark report.
- Модель, веса и версия адаптера имеют отдельный manifest с SHA-256, источником и лицензией.
- Ни один тест не требует передачи видеоданных сторонним сервисам.
