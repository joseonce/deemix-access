# -*- coding: utf-8 -*-
"""Visor HTML accesible para el manual de usuario y atajos de teclado."""

import webbrowser
import wx
import wx.html

from app.core.paths import get_docs_dir
from app.core.speech import speak
from app.ui.accessible_controls import habilitar_escape_cierre


class AyudaHtmlDialog(wx.Dialog):
    """Muestra documentación HTML con botón directo para abrirla en el navegador del sistema."""

    def __init__(self, parent, titulo: str, html_path):
        super().__init__(parent, title=titulo, size=(820, 620),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER, name=titulo)
        self._html_path = html_path
        sizer = wx.BoxSizer(wx.VERTICAL)

        self.viewer = wx.html.HtmlWindow(self, name=_("Contenido de la ayuda"))
        try:
            self.viewer.LoadPage(str(html_path))
        except Exception:
            self.viewer.SetPage(f"<p>No se pudo cargar {html_path}</p>")
        sizer.Add(self.viewer, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_nav = wx.Button(self, label=_("Abrir en el &navegador web (recomendado para tablas)"))
        b_nav.SetHelpText(_("Abre el archivo HTML en tu navegador predeterminado para navegar por encabezados, enlaces y tablas con total comodidad."))
        b_nav.Bind(wx.EVT_BUTTON, lambda e: webbrowser.open(html_path.resolve().as_uri()))
        btns.Add(b_nav, 0, wx.ALL, 5)
        btns.AddStretchSpacer()
        b_close = wx.Button(self, wx.ID_CLOSE, _("&Cerrar"))
        b_close.SetHelpText(_("Cierra esta ventana de ayuda."))
        b_close.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        btns.Add(b_close, 0, wx.ALL, 5)
        sizer.Add(btns, 0, wx.EXPAND | wx.ALL, 4)

        self.SetSizer(sizer)
        self.CenterOnParent()
        habilitar_escape_cierre(self)


def abrir_ayuda_html(nombre_archivo: str, titulo: str, parent=None, abrir_en_navegador: bool = True):
    """Abre el archivo HTML de ayuda (por defecto en el navegador web, ideal para NVDA/JAWS/VoiceOver)."""
    ruta = get_docs_dir() / f"{nombre_archivo}.html"
    if not ruta.is_file():
        speak(_("No se encontró el archivo de ayuda."), interrupt=True)
        return
    if abrir_en_navegador:
        try:
            webbrowser.open(ruta.resolve().as_uri())
            speak(_("Abriendo {0} en el navegador web.").format(titulo), interrupt=True)
            return
        except Exception:
            pass
    dlg = AyudaHtmlDialog(parent, titulo, ruta)
    dlg.ShowModal()
    dlg.Destroy()
