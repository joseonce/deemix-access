# -*- coding: utf-8 -*-
"""Reproductor de vistas previas y audio local accesible (Windows y macOS) mediante wx.media."""

import logging
import os
import sys
import tempfile
import threading
from pathlib import Path
from typing import Callable, List, Optional

import requests
import wx
import wx.media

from app.core.config_manager import config
from app.core.speech import llamar_en_ui, speak
from app.services.deezer_service import deezer_service, formato_duracion

log = logging.getLogger(__name__)


class PreviewPlayer:
    """Gestiona reproducción de previews HTTP (MP3 30s) y archivos locales."""

    def __init__(self):
        self._ctrl: Optional[wx.media.MediaCtrl] = None
        self._callbacks: List[Callable[[], None]] = []
        self._current_title = ""
        self._current_artist = ""
        self._current_track_id = ""
        self._temp_file: Optional[Path] = None
        self._loading = False
        self._load_seq = 0
        self._lock = threading.RLock()

    def bind_parent(self, parent: wx.Window):
        """Crea el MediaCtrl oculto ligado a la ventana principal (debe llamarse en el hilo UI)."""
        if self._ctrl is not None:
            return
        try:
            ctrl = self._crear_media_ctrl(parent)
            if ctrl is None:
                log.error("No se pudo inicializar ningún backend de wx.media.MediaCtrl.")
                self._ctrl = None
                return
            ctrl.Hide()
            self._ctrl = ctrl
            vol = max(0, min(100, int(config.get("player", "volume", 80)))) / 100.0
            self._ctrl.SetVolume(vol)
            self._ctrl.Bind(wx.media.EVT_MEDIA_LOADED, self._on_loaded)
            self._ctrl.Bind(wx.media.EVT_MEDIA_FINISHED, self._on_finished)
            self._ctrl.Bind(wx.media.EVT_MEDIA_STOP, lambda e: self._notificar())
        except Exception as e:
            log.error(f"No se pudo inicializar wx.media.MediaCtrl: {e}")
            self._ctrl = None

    @staticmethod
    def _crear_media_ctrl(parent: wx.Window) -> Optional[wx.media.MediaCtrl]:
        """Crea MediaCtrl eligiendo el backend funcional de la plataforma."""
        backends = [wx.media.MEDIABACKEND_WMP10, ""] if sys.platform == "win32" else [""]
        for backend in backends:
            try:
                ctrl = wx.media.MediaCtrl()
                if ctrl.Create(parent, size=(0, 0), szBackend=backend):
                    log.info("MediaCtrl inicializado con backend: %s", backend or "predeterminado")
                    return ctrl
            except Exception as e:
                log.warning("Fallo creando MediaCtrl con backend %r: %s", backend, e)
        return None

    def suscribir(self, cb: Callable[[], None]):
        with self._lock:
            if cb not in self._callbacks:
                self._callbacks.append(cb)

    def _notificar(self):
        with self._lock:
            cbs = list(self._callbacks)
        for cb in cbs:
            llamar_en_ui(cb)

    def esta_reproduciendo(self) -> bool:
        if not self._ctrl:
            return False
        return self._ctrl.GetState() == wx.media.MEDIASTATE_PLAYING

    def esta_pausado(self) -> bool:
        if not self._ctrl:
            return False
        return self._ctrl.GetState() == wx.media.MEDIASTATE_PAUSED

    def hay_medio(self) -> bool:
        if not self._ctrl:
            return False
        return self._ctrl.GetState() in (wx.media.MEDIASTATE_PLAYING, wx.media.MEDIASTATE_PAUSED)

    def estado_texto(self) -> str:
        if self._loading:
            return _("Cargando vista previa: {0}").format(self._current_title)
        if not self._ctrl or not self._current_title:
            return _("Sin reproducción activa")
        st = self._ctrl.GetState()
        pos = max(0, self._ctrl.Tell() // 1000)
        dur = max(0, self._ctrl.Length() // 1000)
        etq = _("Reproduciendo") if st == wx.media.MEDIASTATE_PLAYING else (
            _("Pausado") if st == wx.media.MEDIASTATE_PAUSED else _("Detenido")
        )
        return _("{0}: {1} - {2} ({3} / {4})").format(
            etq, self._current_artist or "-", self._current_title,
            formato_duracion(pos), formato_duracion(dur)
        )

    def cargar_preview_url(
        self,
        url: str,
        title: str,
        artist: str = "",
        track_id: str = "",
        resolver_url_cb: Optional[Callable[[], str]] = None,
    ):
        if self.esta_pausado() and track_id and track_id == self._current_track_id and self._temp_file and self._temp_file.is_file():
            self._ctrl.Play()
            speak(_("Reanudado"), interrupt=True)
            self._notificar()
            return
        if not url and not track_id and resolver_url_cb is None:
            speak(_("Esta pista no dispone de vista previa de audio."), interrupt=True)
            return
        with self._lock:
            self._load_seq += 1
            seq = self._load_seq
            self._current_title = title
            self._current_artist = artist
            self._current_track_id = track_id
            self._loading = True
        self._notificar()
        speak(_("Cargando vista previa: {0}").format(title), interrupt=True)

        def _bg():
            try:
                target_url = (url or "").strip()
                if not target_url and resolver_url_cb is not None:
                    target_url = (resolver_url_cb() or "").strip()
                elif not target_url and track_id:
                    target_url = deezer_service.obtener_url_preview({"type": "track", "id": track_id})
                if not target_url:
                    with self._lock:
                        if seq == self._load_seq:
                            self._loading = False
                    self._notificar()
                    speak(_("Esta pista no dispone de vista previa de audio."), interrupt=True)
                    return

                r = requests.get(target_url, timeout=20)
                if r.status_code in (403, 410) and track_id:
                    fresh_url = deezer_service.obtener_url_preview({"type": "track", "id": track_id, "preview": ""})
                    if fresh_url and fresh_url != target_url:
                        r = requests.get(fresh_url, timeout=20)
                r.raise_for_status()
                fd, tmp_name = tempfile.mkstemp(prefix="deemix_prev_", suffix=".mp3")
                os.close(fd)
                p = Path(tmp_name)
                p.write_bytes(r.content)
                llamar_en_ui(self._reproducir_archivo_temporal, p, seq)
            except Exception as e:
                log.exception("Error descargando vista previa")
                with self._lock:
                    if seq == self._load_seq:
                        self._loading = False
                self._notificar()
                speak(_("No se pudo cargar la vista previa: {0}").format(e), interrupt=True)

        threading.Thread(target=_bg, daemon=True).start()

    def _limpiar_temporal(self):
        if self._temp_file and self._temp_file.is_file():
            try:
                self._temp_file.unlink()
            except Exception:
                pass
        self._temp_file = None

    def _reproducir_archivo_temporal(self, path: Path, seq: int):
        with self._lock:
            stale = (seq != self._load_seq)
        if stale:
            try:
                path.unlink()
            except Exception:
                pass
            return
        if not self._ctrl:
            with self._lock:
                self._loading = False
            try:
                path.unlink()
            except Exception:
                pass
            speak(_("El reproductor de vista previa no está disponible."), interrupt=True)
            self._notificar()
            return
        self._ctrl.Stop()
        self._limpiar_temporal()
        self._temp_file = path
        with self._lock:
            self._loading = False
        if not self._ctrl.Load(str(path)):
            speak(_("No se pudo reproducir el archivo de vista previa."), interrupt=True)
        self._notificar()

    def _on_loaded(self, event):
        if self._ctrl:
            vol = max(0, min(100, int(config.get("player", "volume", 80)))) / 100.0
            self._ctrl.SetVolume(vol)
            if not self._ctrl.Play():
                log.warning("MediaCtrl.Play() devolvió False para %s", self._current_title)
                speak(_("No se pudo reproducir el archivo de vista previa."), interrupt=True)
            else:
                speak(_("Reproduciendo vista previa: {0}").format(self._current_title), interrupt=True)
            self._notificar()

    def _on_finished(self, event):
        speak(_("Vista previa finalizada."), interrupt=False)
        self._notificar()

    def reproducir(self) -> bool:
        if not self._ctrl:
            return False
        st = self._ctrl.GetState()
        if st == wx.media.MEDIASTATE_PLAYING:
            speak(_("Ya se está reproduciendo: {0}").format(self._current_title), interrupt=True)
            return True
        if st == wx.media.MEDIASTATE_PAUSED:
            self._ctrl.Play()
            speak(_("Reanudado"), interrupt=True)
            self._notificar()
            return True
        if self._temp_file and self._temp_file.is_file():
            self._ctrl.Play()
            speak(_("Reproduciendo vista previa: {0}").format(self._current_title), interrupt=True)
            self._notificar()
            return True
        return False

    def pausar_o_reanudar(self) -> bool:
        if not self._ctrl:
            return False
        st = self._ctrl.GetState()
        if st == wx.media.MEDIASTATE_PLAYING:
            self._ctrl.Pause()
            speak(_("Pausado"), interrupt=True)
            self._notificar()
            return True
        if st == wx.media.MEDIASTATE_PAUSED:
            self._ctrl.Play()
            speak(_("Reanudado"), interrupt=True)
            self._notificar()
            return True
        speak(_("No hay ninguna reproducción en curso."), interrupt=True)
        return False

    def toggle_pausa(self):
        if self.hay_medio():
            self.pausar_o_reanudar()
        elif not self.reproducir():
            speak(_("No hay ninguna vista previa cargada."), interrupt=True)

    def detener(self):
        with self._lock:
            self._load_seq += 1
            self._loading = False
        if self._ctrl:
            self._ctrl.Stop()
        speak(_("Reproducción detenida."), interrupt=True)
        self._notificar()

    def buscar_relativo(self, segundos: int):
        if not self._ctrl or not self.hay_medio():
            return False
        dur = max(0, self._ctrl.Length())
        pos = max(0, self._ctrl.Tell())
        nuevo = max(0, min(dur, pos + int(segundos * 1000)))
        self._ctrl.Seek(nuevo)
        speak(_("{0} de {1}").format(formato_duracion(nuevo // 1000), formato_duracion(dur // 1000)), interrupt=True)
        self._notificar()
        return True

    def establecer_volumen(self, pct: int):
        pct = max(0, min(100, int(pct)))
        config.set("player", "volume", pct)
        if self._ctrl:
            self._ctrl.SetVolume(pct / 100.0)
        self._notificar()

    def cerrar(self):
        with self._lock:
            self._load_seq += 1
            self._loading = False
        if self._ctrl:
            try:
                self._ctrl.Stop()
            except Exception:
                pass
        self._limpiar_temporal()


preview_player = PreviewPlayer()
