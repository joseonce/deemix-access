# -*- coding: utf-8 -*-
"""Salida de voz y braille para lectores de pantalla (NVDA, JAWS, Narrador, VoiceOver)."""

import logging
import threading
import wx

log = logging.getLogger(__name__)

_output = None
_output_lock = threading.Lock()


def _get_output():
    global _output
    if _output is not None:
        return _output
    with _output_lock:
        if _output is None:
            try:
                from accessible_output2.outputs.auto import Auto
                _output = Auto()
            except Exception as e:
                log.debug(f"No se pudo inicializar accessible_output2: {e}")
                _output = False
    return _output


def speak(texto: str, interrupt: bool = False):
    """Envía texto al lector de pantalla y línea braille si está habilitado en configuración."""
    if not texto:
        return
    try:
        from app.core.config_manager import config
        if not config.get("accessibility", "speech_announcements", True):
            return
        usar_braille = bool(config.get("accessibility", "braille_announcements", True))
    except Exception:
        usar_braille = True

    out = _get_output()
    if out and out is not False:
        try:
            out.speak(texto, interrupt=interrupt)
        except Exception as e:
            log.debug(f"Error en out.speak: {e}")
        if usar_braille:
            try:
                out.braille(texto)
            except Exception:
                pass


def llamar_en_ui(func, *args, **kwargs):
    """Ejecuta una función de forma segura en el hilo principal de wx."""
    try:
        if wx.GetApp() and not wx.IsMainThread():
            wx.CallAfter(func, *args, **kwargs)
        else:
            func(*args, **kwargs)
    except Exception as e:
        log.debug(f"Error en llamar_en_ui: {e}")


def notificar(texto: str, interrupt: bool = True, parent=None, titulo: str = ""):
    """Anuncia un resultado importante por voz y opcionalmente en cuadro de mensaje."""
    if not texto:
        return
    try:
        from app.core.config_manager import config
        modo = config.get("accessibility", "notice_mode", "voz")
    except Exception:
        modo = "voz"

    if modo in ("voz", "ambos"):
        speak(texto, interrupt=interrupt)
    if modo in ("mensaje", "ambos"):
        def _mostrar():
            wx.MessageBox(texto, titulo or "DeemixAccess", wx.OK | wx.ICON_INFORMATION, parent=parent)
        llamar_en_ui(_mostrar)
