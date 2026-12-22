# -*- coding: utf-8 -*-
"""Gestor de cola de descargas accesible sobre el motor deemix."""

import logging
import queue
import threading
import uuid as uuid_mod
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from deemix import generateDownloadObject
from deemix.downloader import Downloader
try:
    from deemix.plugins.spotify import Spotify
except ImportError:
    Spotify = None

from app.core.config_manager import config
from app.core.speech import llamar_en_ui, speak
from app.services.deezer_service import bitrate_desde_clave, deezer_service, etiqueta_bitrate
from app.services.spotify_service import spotify_service

log = logging.getLogger(__name__)


@dataclass
class QueueEntry:
    """Representa una tarea individual o colección en la cola de descargas."""
    job_id: str
    link: str
    title: str
    artist: str
    item_type: str
    bitrate: int
    status: str = "En cola"        # En cola | Descargando | Completada | Error | Cancelada
    progress: int = 0
    downloaded: int = 0
    failed: int = 0
    total: int = 1
    error_msg: str = ""
    download_obj: object = field(default=None, repr=False)


class _DeemixListener:
    """Receptor de eventos de progreso/errores de deemix.Downloader."""

    def __init__(self, manager: "DownloadManager", entry: QueueEntry):
        self.manager = manager
        self.entry = entry
        self._last_spoken_pct = -1

    def send(self, key: str, value=None):
        if key == "updateQueue" and isinstance(value, dict):
            self.manager._handle_deemix_event(self.entry, value, self)
        elif key == "downloadInfo":
            log.debug("downloadInfo: %s", value)


class DownloadManager:
    """Cola en segundo plano con pausado, cancelación, reintento y anuncios hablados."""

    def __init__(self):
        self._lock = threading.RLock()
        self._entries: Dict[str, QueueEntry] = {}
        self._order: List[str] = []
        self._pending_ids: "queue.Queue[str]" = queue.Queue()
        self._paused = False
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._stop_requested = False
        self._callbacks: List[Callable[[], None]] = []
        self._worker = threading.Thread(target=self._worker_loop, daemon=True, name="DeemixQueueWorker")
        self._worker.start()

    def suscribir(self, callback: Callable[[], None]):
        with self._lock:
            if callback not in self._callbacks:
                self._callbacks.append(callback)

    def _notificar_ui(self):
        with self._lock:
            cbs = list(self._callbacks)
        for cb in cbs:
            llamar_en_ui(cb)

    @property
    def paused(self) -> bool:
        return self._paused

    def toggle_pausa(self) -> bool:
        with self._lock:
            self._paused = not self._paused
            if self._paused:
                self._pause_event.clear()
                speak(_("Cola de descargas pausada. La descarga activa terminará o esperará al reanudar."), interrupt=True)
            else:
                self._pause_event.set()
                speak(_("Cola de descargas reanudada."), interrupt=True)
            self._notificar_ui()
            return self._paused

    def listar_entradas(self) -> List[QueueEntry]:
        with self._lock:
            return [self._entries[jid] for jid in self._order if jid in self._entries]

    def resumen_estado(self) -> Dict[str, int]:
        with self._lock:
            vals = list(self._entries.values())
            return {
                "total": len(vals),
                "activas": sum(1 for e in vals if e.status == "Descargando"),
                "pendientes": sum(1 for e in vals if e.status == "En cola"),
                "completadas": sum(1 for e in vals if e.status == "Completada"),
                "errores": sum(1 for e in vals if e.status == "Error"),
            }

    def encolar_enlace(self, link: str, title: str = "", artist: str = "",
                       item_type: str = "", bitrate_override: Optional[int] = None) -> QueueEntry:
        settings = config.get_deemix_settings()
        bitrate = bitrate_override if bitrate_override is not None else bitrate_desde_clave(settings.get("maxBitrate", 3))
        jid = uuid_mod.uuid4().hex[:12]
        entry = QueueEntry(
            job_id=jid,
            link=link.strip(),
            title=title or link.strip(),
            artist=artist or "-",
            item_type=item_type or _("Enlace"),
            bitrate=bitrate,
            status=_("En cola"),
        )
        with self._lock:
            self._entries[jid] = entry
            self._order.append(jid)
        self._pending_ids.put(jid)
        self._notificar_ui()
        return entry

    def encolar_varios(self, items: List[Dict[str, str]], bitrate_override: Optional[int] = None) -> int:
        count = 0
        for it in items:
            link = it.get("link") or ""
            if link:
                self.encolar_enlace(
                    link,
                    title=it.get("title", ""),
                    artist=it.get("artist", ""),
                    item_type=it.get("type", ""),
                    bitrate_override=bitrate_override,
                )
                count += 1
        return count

    def cancelar(self, job_id: str) -> bool:
        with self._lock:
            entry = self._entries.get(job_id)
            if not entry:
                return False
            if entry.status in (_("Completada"), _("Cancelada")):
                return False
            entry.status = _("Cancelada")
            if entry.download_obj is not None:
                entry.download_obj.isCanceled = True
        self._notificar_ui()
        speak(_("Descarga cancelada: {0}").format(entry.title), interrupt=True)
        return True

    def reintentar(self, job_id: str) -> bool:
        with self._lock:
            entry = self._entries.get(job_id)
            if not entry or entry.status not in (_("Error"), _("Cancelada")):
                return False
            entry.status = _("En cola")
            entry.progress = 0
            entry.downloaded = 0
            entry.failed = 0
            entry.error_msg = ""
            entry.download_obj = None
        self._pending_ids.put(job_id)
        self._notificar_ui()
        speak(_("Reintentando descarga: {0}").format(entry.title), interrupt=True)
        return True

    def limpiar_finalizadas(self) -> int:
        with self._lock:
            quitar = [
                jid for jid, e in self._entries.items()
                if e.status in (_("Completada"), _("Cancelada"), _("Error"))
            ]
            for jid in quitar:
                self._entries.pop(jid, None)
            self._order = [jid for jid in self._order if jid in self._entries]
        self._notificar_ui()
        return len(quitar)

    def detener(self):
        self._stop_requested = True
        self._pause_event.set()
        with self._lock:
            for e in self._entries.values():
                if e.download_obj is not None:
                    e.download_obj.isCanceled = True
        self._pending_ids.put("")

    def _worker_loop(self):
        while not self._stop_requested:
            try:
                jid = self._pending_ids.get(timeout=0.5)
            except queue.Empty:
                continue
            if self._stop_requested or not jid:
                continue
            self._pause_event.wait()
            if self._stop_requested:
                break

            with self._lock:
                entry = self._entries.get(jid)
                if not entry or entry.status != _("En cola"):
                    continue
                if not deezer_service.logged_in:
                    entry.status = _("Error")
                    entry.error_msg = _("No hay sesión iniciada con cookie ARL.")
                    self._notificar_ui()
                    speak(_("No se puede descargar {0}: inicia sesión con tu cookie ARL.").format(entry.title), interrupt=False)
                    continue
                entry.status = _("Descargando")
                entry.progress = 0
            self._notificar_ui()
            self._ejecutar_descarga(entry)

    @staticmethod
    def _obtener_plugins() -> dict:
        plugins = {}
        if Spotify is not None:
            try:
                sp = Spotify(configFolder=config.get_deemix_dir())
                sp.setup()
                plugins["spotify"] = sp
            except Exception as e:
                log.warning("No se pudo inicializar el plugin de Spotify: %s", e)
        return plugins

    def _ejecutar_descarga(self, entry: QueueEntry):
        listener = _DeemixListener(self, entry)
        try:
            settings = config.get_deemix_settings()
            es_spotify = spotify_service.es_enlace_spotify(entry.link)
            if es_spotify:
                def _on_sp_status(title: str, artist: str, item_type: str, total: int):
                    with self._lock:
                        if title:
                            entry.title = title
                        if artist:
                            entry.artist = artist
                        if item_type:
                            entry.item_type = item_type
                        entry.total = max(1, int(total or 1))
                    self._notificar_ui()
                    if item_type == "spotify_playlist":
                        speak(
                            _("Convirtiendo lista de Spotify en pistas de Deezer: {0} ({1} pistas)").format(
                                title or entry.title, max(1, int(total or 1))
                            ),
                            interrupt=False,
                        )

                dl_obj = spotify_service.generar_objeto_descarga(
                    deezer_service.dz,
                    entry.link,
                    entry.bitrate,
                    settings,
                    listener=listener,
                    is_canceled_cb=lambda: entry.status == _("Cancelada"),
                    on_status=_on_sp_status,
                )
            else:
                plugins = self._obtener_plugins()
                dl_obj = generateDownloadObject(
                    deezer_service.dz,
                    entry.link,
                    entry.bitrate,
                    plugins=plugins,
                    listener=listener,
                )
                if getattr(dl_obj, "__type__", "") == "Convertable":
                    plugin = plugins.get(getattr(dl_obj, "plugin", ""))
                    if not plugin:
                        raise RuntimeError(_("No hay ningún plugin disponible para convertir este enlace."))
                    speak(
                        _("Convirtiendo lista de Spotify en pistas de Deezer: {0}").format(
                            getattr(dl_obj, "title", None) or entry.title
                        ),
                        interrupt=False,
                    )
                    dl_obj = plugin.convert(deezer_service.dz, dl_obj, settings, listener=listener)

            with self._lock:
                if entry.status == _("Cancelada"):
                    return
                entry.download_obj = dl_obj
                entry.title = getattr(dl_obj, "title", None) or entry.title
                entry.artist = getattr(dl_obj, "artist", None) or entry.artist
                entry.item_type = getattr(dl_obj, "type", None) or entry.item_type
                entry.total = max(1, int(getattr(dl_obj, "size", 1) or 1))
            self._notificar_ui()

            step = int(config.get("accessibility", "progress_step", 25))
            if step >= 0:
                speak(_("Iniciando descarga: {0} ({1})").format(entry.title, etiqueta_bitrate(entry.bitrate)), interrupt=False)

            Downloader(deezer_service.dz, dl_obj, settings, listener=listener).start()

            with self._lock:
                if entry.status == _("Cancelada") or getattr(dl_obj, "isCanceled", False):
                    entry.status = _("Cancelada")
                else:
                    entry.downloaded = int(getattr(dl_obj, "downloaded", 0) or 0)
                    entry.failed = int(getattr(dl_obj, "failed", 0) or 0)
                    errores = getattr(dl_obj, "errors", []) or []
                    if entry.downloaded == 0 and (entry.failed > 0 or errores):
                        entry.status = _("Error")
                        entry.error_msg = errores[0].get("message", _("Error descargando pista")) if errores else _("Todas las pistas fallaron")
                        if step >= 0:
                            speak(_("Error al descargar {0}: {1}").format(entry.title, entry.error_msg), interrupt=False)
                    else:
                        entry.progress = 100
                        entry.status = _("Completada")
                        if step >= 0:
                            if entry.failed > 0:
                                speak(_("Descarga completada con {0} fallos: {1}").format(entry.failed, entry.title), interrupt=False)
                            else:
                                speak(_("Descarga completada: {0}").format(entry.title), interrupt=False)
        except Exception as e:
            log.exception("Error ejecutando descarga %s", entry.link)
            with self._lock:
                if entry.status != _("Cancelada"):
                    entry.status = _("Error")
                    entry.error_msg = str(e)
            step = int(config.get("accessibility", "progress_step", 25))
            if step >= 0:
                speak(_("Error en descarga {0}: {1}").format(entry.title, e), interrupt=False)
        finally:
            self._notificar_ui()

    def _handle_deemix_event(self, entry: QueueEntry, data: dict, listener: _DeemixListener):
        changed = False
        with self._lock:
            if "progress" in data:
                pct = max(0, min(100, int(data["progress"])))
                if pct != entry.progress:
                    entry.progress = pct
                    changed = True
                    step = int(config.get("accessibility", "progress_step", 25))
                    if step > 0 and 0 < pct < 100:
                        bucket = (pct // step) * step
                        if bucket > 0 and bucket > listener._last_spoken_pct:
                            listener._last_spoken_pct = bucket
                            speak(_("{0}: {1}%").format(entry.title, bucket), interrupt=False)
            if data.get("downloaded"):
                entry.downloaded += 1
                changed = True
            if data.get("failed"):
                entry.failed += 1
                if data.get("error") and not entry.error_msg:
                    entry.error_msg = str(data["error"])
                changed = True
        if changed:
            self._notificar_ui()


download_manager = DownloadManager()
