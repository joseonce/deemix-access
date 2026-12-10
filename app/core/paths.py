# -*- coding: utf-8 -*-
"""Rutas portables multiplataforma (Windows y macOS) para DeemixAccess."""

import sys
from pathlib import Path


def _es_macos() -> bool:
    return sys.platform == "darwin"


def get_root_dir() -> Path:
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        if _es_macos() and exe_dir.name == "MacOS" and exe_dir.parent.name == "Contents":
            # Carpeta contenedora del paquete .app en macOS
            return exe_dir.parent.parent.parent
        return exe_dir
    return Path(__file__).resolve().parent.parent.parent


ROOT_DIR = get_root_dir()


def _get_app_data_base() -> Path:
    if _es_macos():
        return Path.home() / "Library" / "Application Support" / "DeemixAccess"
    return get_root_dir() / "data"


def get_data_path(*subpaths: str) -> Path:
    base = _get_app_data_base()
    p = base.joinpath(*subpaths)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def get_config_dir() -> Path:
    d = _get_app_data_base() / "config"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_logs_dir() -> Path:
    if _es_macos():
        d = Path.home() / "Library" / "Logs" / "DeemixAccess"
    else:
        d = get_root_dir() / "data" / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_default_downloads_dir() -> Path:
    if _es_macos():
        d = Path.home() / "Music" / "DeemixAccess"
    else:
        d = get_root_dir() / "Descargas"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_docs_dir() -> Path:
    candidatos = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidatos.append(Path(meipass) / "data" / "docs")

    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidatos.extend([
            exe_dir / "data" / "docs",
            exe_dir / "_internal" / "data" / "docs",
        ])
        if _es_macos():
            contents_dir = exe_dir.parent
            candidatos.extend([
                contents_dir / "Resources" / "data" / "docs",
                contents_dir / "Frameworks" / "data" / "docs",
            ])

    root = get_root_dir()
    candidatos.extend([
        root / "data" / "docs",
        root / "_internal" / "data" / "docs",
    ])

    for c in candidatos:
        if c.is_dir():
            return c
    d = root / "data" / "docs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def inicializar_directorios():
    for d in (get_config_dir(), get_logs_dir(), get_default_downloads_dir()):
        d.mkdir(parents=True, exist_ok=True)
