# Данные, обучение и жизненный цикл моделей - план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Организовать воспроизводимую подготовку датасетов, дообучение и оценку detector/tracker, хранение артефактов и контролируемую активацию/откат версий модели.

**Architecture:** Данные, checkpoint и логи обучения хранятся вне Git/PostgreSQL; в репозитории сохраняются manifests, конфигурации и код. Каждая версия модели привязана к checksum, источникам/лицензиям, версии датасета и отчёту оценки. Активация допускается только после явного quality gate и smoke-test.

**Tech Stack:** Python 3.11+, PyTorch, RT-DETRv2 candidate, CVAT-compatible annotations, JSON manifests, pytest; локальный artifact directory как MVP с абстракцией для object storage.

**Spec:** `docs/superpowers/specs/2026-12-18-person-line-crossing-design.md`; CV metrics - `docs/superpowers/plans/2026-12-18-person-line-crossing-core.md`; model API integration - `docs/superpowers/plans/2026-12-18-person-line-crossing-platform.md`.

## Global Constraints

- Не обучать detector с нуля как обязательное условие первого запуска; сначала оценить готовый checkpoint на разрешённых целевых видео.
- Разделять train/validation/test по целым роликам, камерам или сессиям, не по соседним кадрам одного ролика.
- Хранить best и last checkpoint, config, seed, зависимости, логи и метрики каждого запуска.
- Не активировать модель только на основании train loss; основная приёмка - event-level качество.
- Для любого кода, весов, датасета и зависимости отдельно проверять лицензию/условия.
- RT-DETRv2 repo code Apache-2.0 не даёт автоматической гарантии лицензии его checkpoint или исходных данных.
- CrowdHuman исключён из production/commercial dataset по опубликованным ограничениям без отдельного разрешения.
- Веса и видео не коммитить; для артефактов использовать SHA-256.
- Порог quality gate задаётся после baseline и согласования оборудования, не придумывается заранее.

## Review Focus

- Повторяющиеся кадры из одного ролика не попадают в разные split; тест: `test_split_is_grouped_by_source_video`.
- Невалидная или отсутствующая лицензия блокирует release candidate; тест: `test_model_release_requires_license_evidence`.
- Изменение checkpoint после регистрации обнаруживается по SHA-256; тест: `test_artifact_checksum_mismatch_is_rejected`.
- Модель с плохими event metrics не активируется; тест: `test_quality_gate_blocks_candidate_promotion`.
- Сбой во время активации не оставляет систему без рабочей версии; тест: `test_failed_activation_keeps_previous_model_active`.

---

### Task 1: Схемы manifest для dataset, training run и model artifact

**Files:**
- Create: `mlops/src/mlops/manifests.py`, `mlops/src/mlops/licenses.py`
- Test: `mlops/tests/test_manifests.py`, `test_license_policy.py`

**Interfaces:**
- Dataset manifest: version, source, license_id, permission_evidence, annotation_schema, source_video_ids, split_manifest, sha256.
- Model manifest: architecture, weights_path, sha256, source_url, code_license, weights_license, dataset_versions, class_map, inference_config, evaluation_report.
- Training run: config, seed, code revision, dependency lock hash, dataset version, best/last paths, logs and metrics.

- [ ] **Step 1: Write failing schema tests** - обязательные поля, недопустимое отсутствие license evidence, invalid hash и неизвестные split labels.
- [ ] **Step 2: Run tests** - `cd mlops && pytest tests/test_manifests.py tests/test_license_policy.py -q`; ожидается FAIL.
- [ ] **Step 3: Implement typed schemas and license policy** - сохранять ссылки/документы подтверждения лицензии, не делать вывод о правах только по лицензии GitHub-кода.
- [ ] **Step 4: Run tests** - schema и policy tests должны пройти.
- [ ] **Step 5: Commit** - `feat: define dataset and model manifests`.

### Task 2: Проверка источников, разметки и split по видео

**Files:**
- Create: `mlops/src/mlops/datasets/validate.py`, `split.py`, `cvat_import.py`
- Test: `mlops/tests/datasets/test_validate.py`, `test_split.py`, `test_cvat_import.py`

**Interfaces:**
- `validate_dataset(manifest, annotations) -> ValidationReport`
- `split_by_group(items, group_key, ratios, seed) -> SplitManifest`
- Импорт аннотаций преобразует CVAT-compatible boxes к class person и нормализованной структуре.

- [ ] **Step 1: Write failing data tests** - invalid bbox, missing media, duplicate frame, split leakage, empty split, unknown class.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement validator/import/split** - split определяется source video/camera session, seed фиксируется и сохраняется в manifest.
- [ ] **Step 4: Run tests** - гарантировать отсутствие group leakage и детерминированность результата.
- [ ] **Step 5: Commit** - `feat: validate annotations and version dataset splits`.

### Task 3: Artifact store и checksum

**Files:**
- Create: `mlops/src/mlops/artifacts/store.py`, `checksum.py`
- Test: `mlops/tests/artifacts/test_store.py`

**Interfaces:**
- `ArtifactStore.put(source_path, artifact_key) -> ArtifactRecord`
- `ArtifactStore.get(artifact_key) -> Path`
- `sha256_file(path) -> str`
- MVP store использует отдельный локальный volume; интерфейс допускает будущий S3-compatible backend.

- [ ] **Step 1: Write failing artifact tests** - upload/copy, checksum, отсутствующий файл, overwrite policy и обнаружение повреждённого файла.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement artifact store** - запись атомарна через temporary file + rename; никакие веса не попадают в git tree.
- [ ] **Step 4: Run tests** - повторить на временной директории.
- [ ] **Step 5: Commit** - `feat: add artifact storage and integrity checks`.

### Task 4: Baseline evaluation и сравнительный эксперимент

**Files:**
- Create: `mlops/src/mlops/evaluation/detection.py`, `tracking.py`, `events.py`, `report.py`
- Test: `mlops/tests/evaluation/test_reports.py`, `test_quality_gate.py`

**Interfaces:**
- Отчёт включает detection precision/recall/mAP, tracking IDF1/HOTA/ID switches при наличии GT, event precision/recall/F1, direction errors, duplicates, latency, FPS и CPU/GPU/RAM.
- Отчёт всегда указывает видео/dataset manifest, model SHA, detector/tracker versions, hardware и config.

- [ ] **Step 1: Write failing report tests** - полнота полей, воспроизводимость report metadata, quality gate и отсутствие метрик без ground truth.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement evaluation harness** - сначала baseline готовой модели, затем сравнение альтернатив на одном и том же split.
- [ ] **Step 4: Run tests and dry-run** - выполнить на синтетическом fixture; реальная оценка требует разрешённого размеченного видео.
- [ ] **Step 5: Commit** - `feat: add reproducible model evaluation reports`.

### Task 5: Fine-tuning pipeline и сохранение training runs

**Files:**
- Create: `mlops/src/mlops/training/config.py`, `runner.py`, `checkpoint.py`
- Create: `mlops/scripts/train.py`, `mlops/scripts/evaluate.py`
- Test: `mlops/tests/training/test_checkpoint.py`, `test_training_metadata.py`

**Interfaces:**
- `TrainingConfig` содержит model init checkpoint, dataset version, epochs, batch size, learning rate, seed, device и output directory.
- Сохраняются best/last, optimizer/scheduler state при поддержке trainer, logs, config, seed, environment lock hash и code revision.
- Training pipeline не скачивает датасеты самовольно и не отправляет видео сторонним сервисам.

- [ ] **Step 1: Write failing training tests** - metadata completeness, best/last checkpoint naming, seed propagation and resume metadata.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement runner** - адаптировать официальный RT-DETRv2 training code через изолированный слой; конкретные hyperparameters выбираются после baseline, не зашивать универсальные значения.
- [ ] **Step 4: Run tests and CPU smoke test** - unit тесты на mock trainer; короткий CPU smoke-test только на маленьком разрешённом fixture, полноценное обучение требует согласованного GPU.
- [ ] **Step 5: Commit** - `feat: add reproducible fine-tuning runner`.

### Task 6: Реестр версий и контролируемое продвижение модели

**Files:**
- Create: `mlops/src/mlops/registry/service.py`, `promotion.py`, `rollback.py`
- Modify: backend model_versions schema/repository/API from platform plan
- Test: `mlops/tests/registry/test_promotion.py`, `test_rollback.py`

**Interfaces:**
- `register_model(manifest) -> ModelVersion`
- `promote_model(version_id, quality_report) -> ActivationResult`
- `rollback_model() -> ModelVersion`
- API-контракт: `GET /api/v1/models`, `POST /api/v1/models/{version_id}/activate`, `POST /api/v1/models/rollback`.
- Переключение active model атомарно; предыдущая версия сохраняется до завершения smoke-test нового worker.

- [ ] **Step 1: Write failing registry tests** - checksum/license gate, плохие event metrics, успешная активация, worker warmup failure и rollback.
- [ ] **Step 2: Run tests** - ожидается FAIL.
- [ ] **Step 3: Implement registry and promotion** - activation только через admin endpoint; сохранить audit trail и автора операции.
- [ ] **Step 4: Run tests** - проверка fault injection: сбой до/после переключения не должен оставлять активную невалидную модель.
- [ ] **Step 5: Commit** - `feat: add model registry promotion and rollback`.

### Task 7: Документация экспериментов и policy datasets

**Files:**
- Create: `docs/data-governance.md`, `docs/model-release.md`, `mlops/examples/model-manifest.example.json`, `mlops/examples/dataset-manifest.example.json`

- [ ] **Step 1: Write documentation checks** - примеры manifests должны проходить schema validation.
- [ ] **Step 2: Run checks** - ожидается FAIL при неполной документации/примерах.
- [ ] **Step 3: Document allowed-data workflow** - указать, что CrowdHuman нельзя использовать для коммерческого production без отдельного разрешения; COCO/MOT files and weights требуют отдельной проверки прав; целевые CCTV требуют согласия/правомерного основания.
- [ ] **Step 4: Run full MLOps checks** - `cd mlops && pytest -q`.
- [ ] **Step 5: Commit** - `docs: document dataset governance and model release`.

## Definition of Done

- Каждый dataset/model artifact имеет manifest, SHA-256, источник и лицензионные сведения.
- Dataset split сгруппирован по исходному видео/камере; утечки между split блокируются тестом.
- Есть воспроизводимый baseline report и скрипт обучения/оценки.
- Модель нельзя активировать без валидного checkpoint, license evidence, smoke-test и event-level quality gate.
- Rollback сохраняет последнюю рабочую версию и фиксируется в audit log.
