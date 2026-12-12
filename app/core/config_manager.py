# -*- coding: utf-8 -*-
"""Configuración de aplicación y puente con los ajustes nativos de deemix."""

import base64
import copy
import json
import logging
import sys
import threading
from pathlib import Path

from deemix.settings import DEFAULTS as DEEMIX_DEFAULTS, load as load_deemix_settings, save as save_deemix_settings
from app.core.paths import get_config_dir, get_default_downloads_dir

log = logging.getLogger(__name__)

APP_CONFIG_DEFAULTS = {
    "accessibility": {
        "speech_announcements": True,
        "braille_announcements": True,
        "notice_mode": "voz",          # voz | mensaje | ambos
        "progress_step": 25,           # 25 = cada 25%, 0 = solo inicio y fin, -1 = silencioso
        "colnav_row_num": True,
        "colnav_col_header": True,
        "colnav_cell_value": True,
    },
    "player": {
        "volume": 80,
        "seek_step_sec": 5,
        "seek_big_sec": 15,
    },
    "account": {
        "arl_protected": "",
        "arl_plain": "",
    },
    "general": {
        "last_search_type": "track",
        "max_search_results": 40,
    },
}


def _protect_secret(secret: str) -> tuple[str, str]:
    """Protege la cookie ARL en Windows usando DPAPI si está disponible."""
    if not secret:
        return "", ""
    if sys.platform == "win32":
        try:
            import win32crypt
            blob = win32crypt.CryptProtectData(secret.encode("utf-8"), "DeemixAccessARL", None, None, None, 0)
            return base64.b64encode(blob).decode("ascii"), ""
        except Exception as e:
            log.debug(f"DPAPI no disponible, usando guardado estándar: {e}")
    return "", secret


def _unprotect_secret(protected: str, plain: str) -> str:
    if protected and sys.platform == "win32":
        try:
            import win32crypt
            raw = base64.b64decode(protected.encode("ascii"))
            _desc, data = win32crypt.CryptUnprotectData(raw, None, None, None, 0)
            return data.decode("utf-8")
        except Exception as e:
            log.warning(f"No se pudo descifrar ARL con DPAPI: {e}")
    return plain or ""


class ConfigManager:
    """Gestiona tanto la configuración accesible de la GUI como config.json de deemix."""

    def __init__(self):
        self._lock = threading.RLock()
        self._config_dir = get_config_dir()
        self._app_file = self._config_dir / "app_config.json"
        self._deemix_dir = self._config_dir / "deemix"
        self._deemix_dir.mkdir(parents=True, exist_ok=True)
        self._spotify_dir = self._deemix_dir / "spotify"
        self._spotify_file = self._spotify_dir / "config.json"
        self._data = copy.deepcopy(APP_CONFIG_DEFAULTS)
        self._deemix_settings = copy.deepcopy(DEEMIX_DEFAULTS)
        self._deemix_settings["downloadLocation"] = str(get_default_downloads_dir())
        self.load()

    def load(self):
        with self._lock:
            if self._app_file.is_file():
                try:
                    raw = json.loads(self._app_file.read_text(encoding="utf-8"))
                    if isinstance(raw, dict):
                        for sec, vals in raw.items():
                            if isinstance(vals, dict) and isinstance(self._data.get(sec), dict):
                                self._data[sec].update(vals)
                            else:
                                self._data[sec] = vals
                except Exception as e:
                    log.error(f"Error leyendo {self._app_file}: {e}")

            cfg_json = self._deemix_dir / "config.json"
            first_init = not cfg_json.is_file()
            try:
                loaded = load_deemix_settings(self._deemix_dir)
                if first_init:
                    loaded["downloadLocation"] = str(get_default_downloads_dir())
                    loaded["syncedLyrics"] = True
                    loaded["saveArtwork"] = True
                    loaded["tags"]["syncedLyrics"] = True
                    save_deemix_settings(loaded, self._deemix_dir)
                self._deemix_settings = loaded
            except Exception as e:
                log.error(f"Error cargando ajustes de deemix: {e}")

            self._asegurar_config_spotify()

    def _asegurar_config_spotify(self):
        try:
            self._spotify_dir.mkdir(parents=True, exist_ok=True)
            if not self._spotify_file.is_file():
                plantilla = {
                    "clientId": "",
                    "clientSecret": "",
                    "fallbackSearch": True,
                    "redirectUri": "http://127.0.0.1:8888/callback",
                }
                self._spotify_file.write_text(json.dumps(plantilla, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            log.error(f"Error preparando config.json de Spotify: {e}")

    def save(self):
        with self._lock:
            self._app_file.write_text(json.dumps(self._data, indent=2, ensure_ascii=False), encoding="utf-8")
            try:
                save_deemix_settings(self._deemix_settings, self._deemix_dir)
            except Exception as e:
                log.error(f"Error guardando ajustes de deemix: {e}")

    def get(self, section: str, key: str, default=None):
        with self._lock:
            return self._data.get(section, {}).get(key, default)

    def set(self, section: str, key: str, value, save_now: bool = True):
        with self._lock:
            if section not in self._data or not isinstance(self._data[section], dict):
                self._data[section] = {}
            self._data[section][key] = value
            if save_now:
                self.save()

    def get_arl(self) -> str:
        with self._lock:
            acc = self._data.get("account", {})
            return _unprotect_secret(acc.get("arl_protected", ""), acc.get("arl_plain", "")).strip()

    def set_arl(self, arl: str):
        with self._lock:
            prot, plain = _protect_secret((arl or "").strip())
            self._data.setdefault("account", {})["arl_protected"] = prot
            self._data["account"]["arl_plain"] = plain
            self.save()

    def get_deemix_dir(self) -> Path:
        return self._deemix_dir

    def get_spotify_config_file(self) -> Path:
        self._asegurar_config_spotify()
        return self._spotify_file

    def get_spotify_user_cache_file(self) -> Path:
        self._asegurar_config_spotify()
        return self._spotify_dir / ".user-auth-cache"

    def get_spotify_settings(self) -> dict:
        with self._lock:
            self._asegurar_config_spotify()
            defaults = {
                "clientId": "",
                "clientSecret": "",
                "fallbackSearch": True,
                "redirectUri": "http://127.0.0.1:8888/callback",
            }
            try:
                raw = json.loads(self._spotify_file.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    defaults.update({
                        "clientId": str(raw.get("clientId", "") or "").strip(),
                        "clientSecret": str(raw.get("clientSecret", "") or "").strip(),
                        "fallbackSearch": bool(raw.get("fallbackSearch", True)),
                        "redirectUri": str(raw.get("redirectUri", "") or "http://127.0.0.1:8888/callback").strip(),
                    })
            except Exception as e:
                log.error(f"Error leyendo config.json de Spotify: {e}")
            return defaults

    def update_spotify_settings(
        self,
        client_id: str,
        client_secret: str,
        fallback_search: bool = True,
        redirect_uri: str = "http://127.0.0.1:8888/callback",
    ):
        with self._lock:
            self._spotify_dir.mkdir(parents=True, exist_ok=True)
            data = {
                "clientId": (client_id or "").strip(),
                "clientSecret": (client_secret or "").strip(),
                "fallbackSearch": bool(fallback_search),
                "redirectUri": (redirect_uri or "http://127.0.0.1:8888/callback").strip(),
            }
            self._spotify_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def get_deemix_settings(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._deemix_settings)

    def update_deemix_settings(self, nuevos: dict):
        with self._lock:
            for k, v in nuevos.items():
                if k == "tags" and isinstance(v, dict):
                    self._deemix_settings.setdefault("tags", {}).update(v)
                else:
                    self._deemix_settings[k] = v
            self.save()


config = ConfigManager()
