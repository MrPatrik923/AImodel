"""Run a reproducible local RT-DETRv2 fine-tuning job."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.mlops.training import TrainingConfig, run_training


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path, help="Local training JSON config")
    args = parser.parse_args()
    raw = json.loads(args.config.read_text(encoding="utf-8"))
    config = TrainingConfig.model_validate(raw)
    report = run_training(config)
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
