# -*- coding: utf-8 -*-
"""Punto de entrada principal de DeemixAccess."""

import os
import sys
import warnings

warnings.filterwarnings("ignore", message=r".*chardet.*", module="requests")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.i18n import inicializar_i18n
inicializar_i18n()

from app.core.paths import inicializar_directorios
from app.core.logger import configurar_logging


def _procesar_consulta_version() -> bool:
    """Permite verificar la versión real compilada en el ejecutable sin abrir interfaz gráfica."""
    args = sys.argv[1:]
    target = None
    for i, arg in enumerate(args):
        if arg == "--write-version" and i + 1 < len(args):
            target = args[i + 1]
            break
        if arg.startswith("--write-version="):
            target = arg.split("=", 1)[1]
            break
    if target is None:
        return False
    from app.core.version import APP_VERSION
    os.makedirs(os.path.dirname(os.path.abspath(target)), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        f.write(APP_VERSION)
    return True


def main():
    if _procesar_consulta_version():
        return
    from app.services.updater import confirm_update_ready

    confirm_update_ready()
    inicializar_directorios()
    configurar_logging()

    import wx
    app = wx.App(False)
    try:
        wx.HelpProvider.Set(wx.SimpleHelpProvider())
    except Exception:
        pass

    # Atajo global Ctrl+H: ayuda contextual en cualquier ventana o diálogo
    def _on_global_char_hook(event):
        try:
            if (
                event.ControlDown()
                and not event.AltDown()
                and not event.ShiftDown()
                and event.GetKeyCode() in (ord("H"), ord("h"))
            ):
                from app.ui.accessible_controls import describir_control_enfocado
                describir_control_enfocado()
                return
        except Exception:
            pass
        event.Skip()

    app.Bind(wx.EVT_CHAR_HOOK, _on_global_char_hook)

    from app.ui.main_frame import MainFrame
    frame = MainFrame()
    app.SetTopWindow(frame)
    frame.Show()
    confirm_update_ready()
    wx.CallAfter(confirm_update_ready)
    app.MainLoop()


if __name__ == "__main__":
    main()
