# Person Line Crossing Detection

Система детектирования пересечения человеком виртуальной линии в кадре стационарной камеры.

## Разработка

Требуется Python 3.11 или новее.

    python -m venv .venv
    source .venv/bin/activate
    python -m pip install -e ".[dev]"
    pytest -q
    ruff check .

Для чтения видеофайлов через OpenCV установите дополнительную группу vision:

    python -m pip install -e ".[vision]"

Для запуска детектора RT-DETRv2 и трекера:

    python -m pip install -e ".[detection,tracking]"

RT-DETRv2 загружается из локального каталога checkpoint через RTDETRv2Detector.from_pretrained(path).
Загрузка из сети при этом отключена. Проверьте лицензии кода, конкретных весов, обучающих
данных и зависимостей раздельно.

Адаптер ByteTrack подключается к официальной реализации FoundationVision через
ByteTrackAdapter.from_official(...). Репозиторий ByteTrack и его зависимости устанавливаются
отдельно; сторонний код и веса не копируются в этот проект.

## Данные и модели

Не добавляйте частные видеозаписи, датасеты, веса моделей, секреты RTSP или рабочие
артефакты в Git. Пути data/, datasets/, recordings/, models/ и artifacts/ исключены
через .gitignore.

Manifest каждой модели должен содержать SHA-256, источник, лицензии кода и весов,
версию датасета, конфигурацию инференса и отчёт оценки. Подробнее: docs/models/README.md.

## Текущее состояние

Реализация ведётся в ветке feature/person-line-crossing. Утверждённая архитектура,
планы и спецификация находятся в docs/superpowers/.


## Offline video runner

Copy examples/offline_config.json and change the virtual line coordinates to match
the camera frame. Then run:

    line-crossing \
      --video /path/to/authorized-video.mp4 \
      --camera-id entrance-01 \
      --config examples/offline_config.json \
      --model /srv/models/rtdetrv2-person \
      --output ./output/crossings.jsonl \
      --device cuda

The checkpoint path must be local. The output is JSONL with one confirmed event
per line. The CLI requires OpenCV, RT-DETRv2 and the official ByteTrack runtime.
