# -*- coding: utf-8 -*-
"""Controles wxPython optimizados para lectores de pantalla (NVDA, JAWS, Narrador, VoiceOver)."""

import logging
import wx
from app.core.config_manager import config
from app.core.speech import speak

log = logging.getLogger(__name__)

# Habilitar SimpleHelpProvider para que SetHelpText() / GetHelpText() funcionen en toda la app.
try:
    if wx.HelpProvider.Get() is None:
        wx.HelpProvider.Set(wx.SimpleHelpProvider())
except Exception:
    pass


def describir_control_enfocado(ventana=None):
    """Anuncia por voz la ayuda contextual (Ctrl+H) del control enfocado."""
    win = ventana or wx.Window.FindFocus()
    if not win:
        speak(_("No hay ningún control enfocado."), interrupt=True)
        return

    _names_genericos = {
        "check", "checkBox", "button", "text", "textctrl", "choice", "comboBox", "combo",
        "listCtrl", "listctrl", "listBox", "treeCtrl", "slider", "spinCtrl", "panel", "radioBox",
    }
    nombre = ""
    try:
        n = (win.GetName() or "").strip()
        if n and n not in _names_genericos:
            nombre = n
    except Exception:
        pass
    if not nombre:
        try:
            lbl = (win.GetLabel() or "").replace("&", "").strip()
            if lbl:
                nombre = lbl
        except Exception:
            pass
    if not nombre:
        try:
            hermanos = list(win.GetParent().GetChildren()) if win.GetParent() else []
            if win in hermanos:
                for previo in reversed(hermanos[:hermanos.index(win)]):
                    if isinstance(previo, wx.StaticText):
                        txt = (previo.GetLabel() or "").replace("&", "").strip().rstrip(":")
                        if txt:
                            nombre = txt
                        break
        except Exception:
            pass

    ayuda = (getattr(win, "ayuda_texto", "") or "").strip()
    if not ayuda:
        try:
            ayuda = (win.GetHelpText() or "").strip()
        except Exception:
            ayuda = ""
    if not ayuda:
        try:
            tt = win.GetToolTip()
            if tt:
                ayuda = (tt.GetTip() or "").strip()
        except Exception:
            pass

    if not ayuda:
        if isinstance(win, wx.Button):
            wid = win.GetId()
            lbl = (win.GetLabel() or "").replace("&", "").replace("...", "").strip().lower()
            if wid == wx.ID_OK or lbl in ("aceptar", "guardar"):
                ayuda = _("Confirma y guarda los cambios de esta ventana. Pulsa Espacio o Intro para activar.")
            elif wid == wx.ID_CANCEL or lbl == "cancelar":
                ayuda = _("Descarta los cambios y cierra esta ventana (atajo: Escape).")
            elif wid == wx.ID_CLOSE or lbl == "cerrar":
                ayuda = _("Cierra esta ventana y vuelve a la anterior (atajo: Escape).")
            else:
                ayuda = _("Botón para ejecutar «{0}». Pulsa Espacio o Intro para activarlo.").format(nombre) if nombre else _("Botón. Pulsa Espacio o Intro para activarlo.")
        elif isinstance(win, wx.RadioBox):
            sel = win.GetStringSelection()
            ayuda = _("Grupo de opciones (actual: {0}). Usa las flechas para elegir una.").format(sel)
        elif isinstance(win, wx.CheckBox):
            est = _("Marcada") if win.GetValue() else _("Desmarcada")
            ayuda = _("Casilla de verificación ({0}). Pulsa Espacio para cambiar.").format(est)
        elif isinstance(win, (wx.Choice, wx.ComboBox)):
            ayuda = _("Lista desplegable. Usa flechas arriba y abajo para elegir una opción.")
        elif isinstance(win, wx.ListCtrl):
            if win.GetColumnCount() > 1:
                ayuda = _("Lista con columnas. Flechas arriba y abajo para moverte, izquierda y derecha para leer columna a columna, Ctrl+1 a 9 para leer columnas concretas e Intro o Aplicaciones para actuar.")
            else:
                ayuda = _("Lista. Flechas arriba y abajo para moverte e Intro o Aplicaciones para actuar.")
        elif isinstance(win, wx.TreeCtrl):
            ayuda = _("Árbol de navegación. Flechas arriba y abajo para elegir sección y Tab para ir a su contenido.")
        elif isinstance(win, wx.Slider):
            ayuda = _("Control deslizante. Usa flechas izquierda y derecha para ajustar el valor.")
        elif isinstance(win, wx.SpinCtrl):
            ayuda = _("Campo numérico. Escribe un número o usa flechas arriba y abajo.")
        elif isinstance(win, wx.TextCtrl):
            if win.HasFlag(wx.TE_READONLY):
                ayuda = _("Cuadro de texto de solo lectura. Usa las flechas para leer o copiar.")
            else:
                ayuda = _("Cuadro de edición de texto. Escribe normalmente y usa Tab para avanzar.")

    etiqueta = nombre or _("este control")
    speak(_("Ayuda sobre {0}: {1}").format(etiqueta, ayuda) if ayuda else etiqueta, interrupt=True)


class AccessibleBook(wx.Panel):
    """Contenedor de páginas sin robo de foco al cambiar de sección."""

    def __init__(self, parent, name: str = ""):
        super().__init__(parent, name=name)
        self._pages: list[wx.Window] = []
        self._sel = -1
        self._sizer = wx.BoxSizer(wx.VERTICAL)
        self.SetSizer(self._sizer)

    def AddPage(self, page: wx.Window, text: str = ""):
        page.Hide()
        self._pages.append(page)
        self._sizer.Add(page, 1, wx.EXPAND)
        if self._sel == -1:
            self.ChangeSelection(0)

    def GetPageCount(self) -> int:
        return len(self._pages)

    def GetSelection(self) -> int:
        return self._sel

    def GetPage(self, idx: int) -> wx.Window:
        return self._pages[idx]

    def ChangeSelection(self, idx: int):
        if not (0 <= idx < len(self._pages)) or idx == self._sel:
            return
        if 0 <= self._sel < len(self._pages):
            self._pages[self._sel].Hide()
        self._sel = idx
        self._pages[idx].Show()
        self.Layout()


class AccessibleTextCtrl(wx.TextCtrl):
    """TextCtrl con soporte de `ayuda_texto` para Ctrl+H."""

    def __init__(self, parent, *args, ayuda_texto: str = "", **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.ayuda_texto = ayuda_texto
        if ayuda_texto:
            self.SetHelpText(ayuda_texto)


class AccessibleSlider(wx.Slider):
    """Slider con lectura verbal automática de su valor al cambiar."""

    def __init__(self, parent, *args, unidad: str = "%", ayuda_texto: str = "", **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.unidad = unidad
        self.ayuda_texto = ayuda_texto
        if ayuda_texto:
            self.SetHelpText(ayuda_texto)
        self.Bind(wx.EVT_SLIDER, self._on_change)

    def _on_change(self, event):
        speak(f"{self.GetValue()}{self.unidad}", interrupt=True)
        event.Skip()


class AccessibleListCtrl(wx.ListCtrl):
    """Lista multi-columna con navegación horizontal columna a columna, Ctrl+1..9 y selección con Espacio."""

    def __init__(self, parent, *args, ayuda_texto: str = "", seleccionable: bool = False, col_titulo: int = 0, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.ayuda_texto = ayuda_texto
        self._seleccionable = bool(seleccionable)
        self._col_titulo = col_titulo
        self._marcados: set[int] = set()
        self._textos_orig: dict[int, str] = {}
        if ayuda_texto:
            self.SetHelpText(ayuda_texto)
        self._col_actual = 0
        self.Bind(wx.EVT_KEY_DOWN, self._on_key_down)
        self.Bind(wx.EVT_LIST_ITEM_FOCUSED, self._on_item_focused)

    def DeleteAllItems(self):
        self._marcados.clear()
        self._textos_orig.clear()
        return super().DeleteAllItems()

    def DeleteItem(self, item: int):
        ok = super().DeleteItem(item)
        if ok:
            self._marcados = {
                (i - 1 if i > item else i)
                for i in self._marcados
                if i != item
            }
            self._textos_orig = {
                (i - 1 if i > item else i): txt
                for i, txt in self._textos_orig.items()
                if i != item
            }
        return ok

    def _on_item_focused(self, event):
        if not self or self.IsBeingDeleted():
            return
        try:
            max_cols = max(1, self.GetColumnCount())
        except RuntimeError:
            return
        if self._col_actual >= max_cols:
            self._col_actual = 0
        event.Skip()

    def _on_key_down(self, event):
        kc = event.GetKeyCode()
        ctrl = event.ControlDown()
        alt = event.AltDown()
        shift = event.ShiftDown()

        # Espacio: marcar / desmarcar elemento para descarga en listas seleccionables
        if self._seleccionable and not ctrl and not alt and not shift and kc == wx.WXK_SPACE:
            idx = self.obtener_indice_activo()
            if 0 <= idx < self.GetItemCount():
                self.alternar_marca(idx)
                return

        # Ctrl+1..9: leer columna directa 1..9
        if ctrl and not alt and not shift and ord("1") <= kc <= ord("9"):
            col = kc - ord("1")
            if col < self.GetColumnCount():
                self._anunciar_celda(col)
                return

        # Flechas izquierda/derecha: mover columna actual y leerla
        if not ctrl and not alt and not shift and self.GetColumnCount() > 1:
            if kc == wx.WXK_RIGHT:
                self._col_actual = (self._col_actual + 1) % self.GetColumnCount()
                self._anunciar_celda(self._col_actual)
                return
            if kc == wx.WXK_LEFT:
                self._col_actual = (self._col_actual - 1) % self.GetColumnCount()
                self._anunciar_celda(self._col_actual)
                return

        event.Skip()

    def esta_marcado(self, idx: int) -> bool:
        return idx in self._marcados

    def alternar_marca(self, idx: int) -> bool:
        """Alterna el estado de selección de la fila dada y lo antepone al inicio al navegar."""
        if not self._seleccionable or not (0 <= idx < self.GetItemCount()):
            return False
        nuevo = idx not in self._marcados
        if nuevo:
            orig = self._textos_orig.get(idx)
            if orig is None:
                orig = self.GetItemText(idx, 0)
                self._textos_orig[idx] = orig
            self._marcados.add(idx)
            self.SetItem(idx, 0, _("Seleccionado, {0}").format(orig))
            self.SetItemBackgroundColour(idx, wx.Colour(220, 235, 250))
        else:
            self._marcados.discard(idx)
            orig = self._textos_orig.pop(idx, None)
            if orig is not None:
                self.SetItem(idx, 0, orig)
            self.SetItemBackgroundColour(idx, wx.NullColour)

        col = self._col_titulo if 0 <= self._col_titulo < self.GetColumnCount() else 0
        titulo = (self._textos_orig.get(idx, "") if col == 0 else self.GetItemText(idx, col)).strip()
        if not titulo:
            titulo = (self.GetItemText(idx, col) or "").strip()
        total = len(self.obtener_indices_marcados())
        estado = _("Seleccionado") if nuevo else _("Deseleccionado")
        if titulo:
            speak(_("{0}: {1} ({2} seleccionados)").format(estado, titulo, total), interrupt=True)
        else:
            speak(_("{0} ({1} seleccionados)").format(estado, total), interrupt=True)
        return nuevo

    def _anunciar_celda(self, col: int):
        idx = self.obtener_indice_activo()
        if idx < 0 or idx >= self.GetItemCount():
            speak(_("No hay ningún elemento seleccionado."), interrupt=True)
            return

        col_info = self.GetColumn(col)
        encabezado = (col_info.GetText() or "") if col_info else ""
        valor = (self._textos_orig.get(idx) if col == 0 and idx in self._textos_orig else self.GetItemText(idx, col)) or _("(vacío)")

        ver_fila = config.get("accessibility", "colnav_row_num", True)
        ver_hdr = config.get("accessibility", "colnav_col_header", True)
        ver_val = config.get("accessibility", "colnav_cell_value", True)
        if not (ver_fila or ver_hdr or ver_val):
            ver_val = True

        partes = []
        if ver_fila:
            partes.append(_("Fila {0}").format(idx + 1))
        if ver_hdr and encabezado:
            partes.append(encabezado)
        if ver_val:
            partes.append(valor)
        speak(", ".join(partes), interrupt=True)

    def obtener_indice_activo(self) -> int:
        idx = self.GetFocusedItem()
        if idx == -1:
            idx = self.GetFirstSelected()
        return idx

    def obtener_indices_marcados(self) -> list[int]:
        if not self._seleccionable:
            return []
        n = self.GetItemCount()
        return sorted(i for i in self._marcados if 0 <= i < n)

    def obtener_indices_accion(self) -> list[int]:
        marcados = self.obtener_indices_marcados()
        if marcados:
            return marcados
        if not self._seleccionable:
            idxs = []
            i = self.GetFirstSelected()
            while i != -1:
                idxs.append(i)
                i = self.GetNextSelected(i)
            if idxs:
                return idxs
        foc = self.obtener_indice_activo()
        return [foc] if 0 <= foc < self.GetItemCount() else []


def habilitar_escape_cierre(dlg: wx.Dialog):
    """Permite cerrar un diálogo con la tecla Escape."""
    def _on_key(ev):
        if ev.GetKeyCode() == wx.WXK_ESCAPE:
            if dlg.IsModal():
                dlg.EndModal(wx.ID_CANCEL)
            else:
                dlg.Close()
            return
        ev.Skip()
    dlg.Bind(wx.EVT_CHAR_HOOK, _on_key)


def vincular_atajos_reproductor(win: wx.Window, on_play=None):
    """Vincula Ctrl+R, Ctrl+P, Ctrl+D y Alt+Izquierda/Derecha al reproductor de vistas previas."""
    def _on_key(ev):
        kc = ev.GetKeyCode()
        ctrl = ev.ControlDown()
        alt = ev.AltDown()
        shift = ev.ShiftDown()
        if ctrl and not alt and not shift:
            from app.services.preview_player import preview_player
            if kc in (ord("R"), ord("r")):
                if on_play is not None:
                    on_play()
                elif not preview_player.reproducir():
                    speak(_("Selecciona una canción para reproducir su vista previa."), interrupt=True)
                return
            if kc in (ord("P"), ord("p")):
                preview_player.pausar_o_reanudar()
                return
            if kc in (ord("D"), ord("d")):
                preview_player.detener()
                return
        elif alt and not ctrl and not shift:
            from app.services.preview_player import preview_player
            if kc == wx.WXK_LEFT:
                preview_player.buscar_relativo(-5)
                return
            if kc == wx.WXK_RIGHT:
                preview_player.buscar_relativo(5)
                return
        ev.Skip()

    win.Bind(wx.EVT_CHAR_HOOK, _on_key)


def mostrar_info(parent, mensaje: str, titulo: str = "DeemixAccess"):
    wx.MessageBox(mensaje, titulo, wx.OK | wx.ICON_INFORMATION, parent=parent)


def mostrar_error(parent, mensaje: str, titulo: str = "Error - DeemixAccess"):
    wx.MessageBox(mensaje, titulo, wx.OK | wx.ICON_ERROR, parent=parent)


def confirmar(parent, mensaje: str, titulo: str = "Confirmar") -> int:
    return wx.MessageBox(mensaje, titulo, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION, parent=parent)
