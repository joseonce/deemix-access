# -*- coding: utf-8 -*-
"""Configuración de logging para DeemixAccess."""

import logging
from logging.handlers import RotatingFileHandler
from app.core.paths import get_logs_dir


def configurar_logging(debug: bool = False):
    nivel = logging.DEBUG if debug else logging.INFO
    log_path = get_logs_dir() / "deemix_access.log"
    handlers = [
        RotatingFileHandler(str(log_path), maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"),
        logging.StreamHandler(),
    ]
    logging.basicConfig(
        level=nivel,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
