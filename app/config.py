from __future__ import annotations

import logging
from configparser import ConfigParser
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]


def load_config(base_dir: Path = BASE_DIR) -> ConfigParser:
    config = ConfigParser()
    config.read(base_dir / "config.ini")
    return config


def configure_logging(config: ConfigParser, base_dir: Path = BASE_DIR) -> None:
    log_path = (base_dir / config.get("logging", "log_file_path", fallback="logs/app.log")).resolve()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=log_path,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )
