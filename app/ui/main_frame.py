# -*- coding: utf-8 -*-
"""Ventana principal accesible de DeemixAccess."""

import logging
import os
import subprocess
import sys
import threading
import webbrowser

import wx
from deezer import TrackFormats

from app.core.config_manager import config
from app.core.speech import llamar_en_ui, notificar, speak
from app.core.version import APP_NAME, APP_VERSION
from app.services.deezer_service import bitrate_desde_clave, deezer_service, etiqueta_bitrate
from app.services.download_manager import download_manager
from app.services.preview_player import preview_player
from app.services.spotify_service import spotify_service
from app.services import updater
from app.ui.accessible_controls import (
    AccessibleBook,
    AccessibleListCtrl,
    AccessibleSlider,
    AccessibleTextCtrl,
    confirmar,
    mostrar_error,
    mostrar_info,
)
from app.ui.dialogs import (
    ArtistAlbumsDialog,
    CollectionTracksDialog,
    LoginArlDialog,
    LyricsDialog,
    agregar_opciones_contextuales_artista_album,
)
from app.ui.html_viewer import abrir_ayuda_html
from app.ui.preferences_dialog import PreferencesDialog

log = logging.getLogger(__name__)


class MainFrame(wx.Frame):
    """Interfaz principal accesible por teclado y lector de pantalla."""

    _TIPOS_BUSQUEDA = [
        ("track", _("Canciones")),
        ("album", _("Álbumes")),
        ("artist", _("Artistas")),
        ("playlist", _("Playlists")),
    ]
    _CALIDADES_URL = [
        (None, _("Predeterminada (según Preferencias)")),
        (TrackFormats.FLAC, _("FLAC (1411 kbps)")),
        (TrackFormats.MP3_320, _("MP3 320 kbps")),
        (TrackFormats.MP3_128, _("MP3 128 kbps")),
    ]

    def __init__(self):
        super().__init__(
            None,
            title=f"{APP_NAME} {APP_VERSION}",
            size=(1020, 680),
            name=f"{APP_NAME} ventana principal",
        )
        self._resultados_busqueda = []
        self._mis_playlists = []
        self._mis_favoritos = []
        self._mis_spotify_favoritos = []
        self._mis_spotify_playlists = []
        self._cola_cache = []

        self._crear_menu()
        self._init_ui()
        self.CreateStatusBar(3)
        self.SetStatusWidths([320, 320, -1])

        preview_player.bind_parent(self)
        preview_player.suscribir(self._actualizar_estado_reproductor)
        download_manager.suscribir(self._actualizar_vista_cola)

        self._timer_repro = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, lambda e: self._actualizar_estado_reproductor(), self._timer_repro)
        self._timer_repro.Start(1000)

        self._registrar_atajos()
        self.Bind(wx.EVT_CLOSE, self._on_cerrar)
        self.CenterOnScreen()

        self._actualizar_barra_estado()
        wx.CallAfter(self._auto_login_inicial)

    # ------------------------------------------------------------------ menú
    def _crear_menu(self):
        mb = wx.MenuBar()

        m_arch = wx.Menu()
        id_pref = m_arch.Append(wx.ID_PREFERENCES, _("&Preferencias...\tCtrl+,")).GetId()
        id_carp = m_arch.Append(wx.ID_ANY, _("Abrir carpeta de &descargas\tCtrl+O")).GetId()
        m_arch.AppendSeparator()
        id_salir = m_arch.Append(wx.ID_EXIT, _("&Salir\tAlt+F4")).GetId()
        mb.Append(m_arch, _("&Archivo"))

        self._menu_cuenta = wx.Menu()
        self._id_menu_arl = wx.NewIdRef()
        self._id_menu_estado = wx.NewIdRef()
        self._id_menu_logout = wx.NewIdRef()
        self._menu_cuenta_logged_in = None
        self._actualizar_menu_cuenta()
        mb.Append(self._menu_cuenta, _("&Cuenta"))

        m_nav = wx.Menu()
        id_s1 = m_nav.Append(wx.ID_ANY, _("Ir al &Buscador\tAlt+2")).GetId()
        id_s2 = m_nav.Append(wx.ID_ANY, _("Ir a la lista de resultados\tAlt+3")).GetId()
        id_ref = m_nav.Append(wx.ID_ANY, _("&Actualizar sección actual\tF5")).GetId()
        mb.Append(m_nav, _("&Navegar"))

        m_dl = wx.Menu()
        id_pausa_q = m_dl.Append(wx.ID_ANY, _("&Pausar / Reanudar cola\tCtrl+Shift+P")).GetId()
        id_limpiar_q = m_dl.Append(wx.ID_ANY, _("&Limpiar completadas y errores")).GetId()
        mb.Append(m_dl, _("&Descargas"))

        m_rep = wx.Menu()
        id_play = m_rep.Append(wx.ID_ANY, _("&Reproducir vista previa\tCtrl+R")).GetId()
        id_pause = m_rep.Append(wx.ID_ANY, _("&Pausar / Reanudar reproducción\tCtrl+P")).GetId()
        id_stop = m_rep.Append(wx.ID_ANY, _("&Detener reproducción\tCtrl+D")).GetId()
        id_rew = m_rep.Append(wx.ID_ANY, _("Retroceder 5 segundos\tAlt+Left")).GetId()
        id_fwd = m_rep.Append(wx.ID_ANY, _("Avanzar 5 segundos\tAlt+Right")).GetId()
        m_rep.AppendSeparator()
        id_status = m_rep.Append(wx.ID_ANY, _("Leer barra de &estado\tCtrl+Shift+B")).GetId()
        mb.Append(m_rep, _("&Reproductor"))

        m_ayuda = wx.Menu()
        id_man = m_ayuda.Append(wx.ID_HELP, _("&Manual de usuario (HTML)\tF1")).GetId()
        id_ataj = m_ayuda.Append(wx.ID_ANY, _("&Atajos de teclado (HTML)\tCtrl+F1")).GetId()
        id_ctx = m_ayuda.Append(wx.ID_ANY, _("Ayuda del &control enfocado\tCtrl+H")).GetId()
        m_ayuda.AppendSeparator()
        id_upd = m_ayuda.Append(wx.ID_ANY, _("Buscar &actualizaciones...")).GetId()
        id_acerca = m_ayuda.Append(wx.ID_ABOUT, _("Acerca de DeemixAccess")).GetId()
        mb.Append(m_ayuda, _("Ay&uda"))

        self.SetMenuBar(mb)

        self.Bind(wx.EVT_MENU, self._on_preferencias, id=id_pref)
        self.Bind(wx.EVT_MENU, lambda e: self._abrir_carpeta_descargas(), id=id_carp)
        self.Bind(wx.EVT_MENU, lambda e: self.Close(), id=id_salir)
        self.Bind(wx.EVT_MENU, lambda e: self._abrir_login_arl(), id=self._id_menu_arl)
        self.Bind(wx.EVT_MENU, lambda e: self._mostrar_info_cuenta(), id=self._id_menu_estado)
        self.Bind(wx.EVT_MENU, lambda e: self._cerrar_sesion(), id=self._id_menu_logout)
        self.Bind(wx.EVT_MENU, lambda e: self._enfocar_buscador(), id=id_s1)
        self.Bind(wx.EVT_MENU, lambda e: self._enfocar_resultados(), id=id_s2)
        self.Bind(wx.EVT_MENU, lambda e: self._actualizar_seccion_actual(), id=id_ref)
        self.Bind(wx.EVT_MENU, lambda e: download_manager.toggle_pausa(), id=id_pausa_q)
        self.Bind(wx.EVT_MENU, lambda e: self._limpiar_cola(), id=id_limpiar_q)
        self.Bind(wx.EVT_MENU, lambda e: self._reproducir_contextual(), id=id_play)
        self.Bind(wx.EVT_MENU, lambda e: preview_player.pausar_o_reanudar(), id=id_pause)
        self.Bind(wx.EVT_MENU, lambda e: preview_player.detener(), id=id_stop)
        self.Bind(wx.EVT_MENU, lambda e: preview_player.buscar_relativo(-5), id=id_rew)
        self.Bind(wx.EVT_MENU, lambda e: preview_player.buscar_relativo(5), id=id_fwd)
        self.Bind(wx.EVT_MENU, lambda e: self._leer_estado_completo(), id=id_status)
        self.Bind(wx.EVT_MENU, lambda e: abrir_ayuda_html("manual_es", _("DeemixAccess — Manual de Usuario"), self), id=id_man)
        self.Bind(wx.EVT_MENU, lambda e: abrir_ayuda_html("teclas_es", _("DeemixAccess — Atajos de Teclado"), self), id=id_ataj)
        self.Bind(wx.EVT_MENU, lambda e: self._ayuda_control_actual(), id=id_ctx)
        self.Bind(wx.EVT_MENU, lambda e: updater.manual_check_for_updates(self), id=id_upd)
        self.Bind(wx.EVT_MENU, self._on_acerca, id=id_acerca)

    def _registrar_atajos(self):
        id_alt1 = wx.NewIdRef()
        id_alt2 = wx.NewIdRef()
        id_alt3 = wx.NewIdRef()
        id_f1 = wx.NewIdRef()
        id_cf1 = wx.NewIdRef()
        id_f5 = wx.NewIdRef()
        id_csb = wx.NewIdRef()
        id_alt_l = wx.NewIdRef()
        id_alt_r = wx.NewIdRef()

        self.Bind(wx.EVT_MENU, lambda e: self.tree_nav.SetFocus(), id=id_alt1)
        self.Bind(wx.EVT_MENU, lambda e: self._enfocar_principal_seccion(), id=id_alt2)
        self.Bind(wx.EVT_MENU, lambda e: self._enfocar_resultados(), id=id_alt3)
        self.Bind(wx.EVT_MENU, lambda e: abrir_ayuda_html("manual_es", _("DeemixAccess — Manual de Usuario"), self), id=id_f1)
        self.Bind(wx.EVT_MENU, lambda e: abrir_ayuda_html("teclas_es", _("DeemixAccess — Atajos de Teclado"), self), id=id_cf1)
        self.Bind(wx.EVT_MENU, lambda e: self._actualizar_seccion_actual(), id=id_f5)
        self.Bind(wx.EVT_MENU, lambda e: self._leer_estado_completo(), id=id_csb)
        self.Bind(wx.EVT_MENU, lambda e: preview_player.buscar_relativo(-5), id=id_alt_l)
        self.Bind(wx.EVT_MENU, lambda e: preview_player.buscar_relativo(5), id=id_alt_r)

        self.SetAcceleratorTable(wx.AcceleratorTable([
            (wx.ACCEL_ALT, ord("1"), id_alt1),
            (wx.ACCEL_ALT, ord("2"), id_alt2),
            (wx.ACCEL_ALT, ord("3"), id_alt3),
            (wx.ACCEL_NORMAL, wx.WXK_F1, id_f1),
            (wx.ACCEL_CTRL, wx.WXK_F1, id_cf1),
            (wx.ACCEL_NORMAL, wx.WXK_F5, id_f5),
            (wx.ACCEL_CTRL | wx.ACCEL_SHIFT, ord("B"), id_csb),
            (wx.ACCEL_ALT, wx.WXK_LEFT, id_alt_l),
            (wx.ACCEL_ALT, wx.WXK_RIGHT, id_alt_r),
        ]))

    def _ayuda_control_actual(self):
        from app.ui.accessible_controls import describir_control_enfocado
        describir_control_enfocado()

    # ------------------------------------------------------------------ UI
    def _init_ui(self):
        panel = wx.Panel(self)
        root = wx.BoxSizer(wx.VERTICAL)

        cuerpo = wx.BoxSizer(wx.HORIZONTAL)
        self.tree_nav = wx.TreeCtrl(
            panel,
            style=wx.TR_HAS_BUTTONS | wx.TR_HIDE_ROOT | wx.TR_LINES_AT_ROOT | wx.TR_SINGLE | wx.TR_FULL_ROW_HIGHLIGHT,
            size=(210, -1), name=_("Navegación principal")
        )
        self.tree_nav.SetHelpText(_("Árbol de secciones de DeemixAccess (atajo: Alt+1). Elige Buscador, Descargar por enlace, Mis Playlists, Mis Favoritos, Favoritos de Spotify, Playlists de Spotify o Cola de descargas."))

        self.book = AccessibleBook(panel, name=_("Área de trabajo"))

        secciones = [
            (_("Buscador"), self._panel_buscador),
            (_("Descargar por enlace"), self._panel_enlaces),
            (_("Mis Playlists"), self._panel_playlists),
            (_("Mis Favoritos"), self._panel_favoritos),
            (_("Favoritos de Spotify"), self._panel_spotify_favoritos),
            (_("Playlists de Spotify"), self._panel_spotify_playlists),
            (_("Cola de descargas"), self._panel_cola),
        ]
        raiz = self.tree_nav.AddRoot("root")
        self._tree_items = []
        for idx, (nombre, constructor) in enumerate(secciones):
            self.book.AddPage(constructor(self.book), nombre)
            it = self.tree_nav.AppendItem(raiz, nombre, data=idx)
            self._tree_items.append(it)
        self.tree_nav.SelectItem(self._tree_items[0])
        self.tree_nav.Bind(wx.EVT_TREE_SEL_CHANGED, self._on_tree_changed)

        cuerpo.Add(self.tree_nav, 0, wx.EXPAND | wx.ALL, 6)
        cuerpo.Add(self.book, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(cuerpo, 1, wx.EXPAND)

        # Barra inferior del reproductor de vista previa
        repro_box = wx.StaticBox(panel, label=_("Reproductor de vista previa"))
        repro = wx.StaticBoxSizer(repro_box, wx.HORIZONTAL)
        self.lbl_repro = wx.StaticText(repro_box, label=_("Sin reproducción activa"))
        repro.Add(self.lbl_repro, 1, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 6)

        self.btn_repro_play = wx.Button(repro_box, label=_("&Reproducir / Pausar"))
        self.btn_repro_play.SetHelpText(_("Reproduce la pista enfocada o pausa/reanuda la vista previa en curso (atajos: Ctrl+R reproducir, Ctrl+P pausar)."))
        self.btn_repro_play.Bind(wx.EVT_BUTTON, lambda e: self._boton_reproducir_pausar())
        repro.Add(self.btn_repro_play, 0, wx.ALL, 4)

        self.btn_repro_stop = wx.Button(repro_box, label=_("&Detener"))
        self.btn_repro_stop.SetHelpText(_("Detiene por completo la vista previa en curso (atajo: Ctrl+D)."))
        self.btn_repro_stop.Bind(wx.EVT_BUTTON, lambda e: preview_player.detener())
        repro.Add(self.btn_repro_stop, 0, wx.ALL, 4)

        repro.Add(wx.StaticText(repro_box, label=_("Volumen:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        self.slider_vol_main = AccessibleSlider(
            repro_box, value=int(config.get("player", "volume", 80)), minValue=0, maxValue=100,
            size=(120, -1), name=_("Volumen vista previa"), unidad="%",
            ayuda_texto=_("Ajusta el volumen de las vistas previas con las flechas izquierda y derecha.")
        )
        self.slider_vol_main.Bind(wx.EVT_SLIDER, self._on_vol_main)
        repro.Add(self.slider_vol_main, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 4)

        root.Add(repro, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        panel.SetSizer(root)
        self.txt_buscar.SetFocus()

    def _on_vol_main(self, event):
        preview_player.establecer_volumen(self.slider_vol_main.GetValue())
        event.Skip()

    def _on_tree_changed(self, event):
        if not self or self.IsBeingDeleted() or not getattr(self, "tree_nav", None):
            return
        try:
            it = event.GetItem()
            if not it.IsOk():
                return
            idx = self.tree_nav.GetItemData(it)
        except RuntimeError:
            return
        if isinstance(idx, int) and 0 <= idx < self.book.GetPageCount():
            self.book.ChangeSelection(idx)
            if idx == 2 and not self._mis_playlists and deezer_service.logged_in:
                self._cargar_playlists()
            elif idx == 3 and not self._mis_favoritos and deezer_service.logged_in:
                self._cargar_favoritos()
            elif idx == 4 and not self._mis_spotify_favoritos and spotify_service.tiene_sesion():
                self._cargar_spotify_favoritos()
            elif idx == 5 and not self._mis_spotify_playlists and spotify_service.tiene_sesion():
                self._cargar_spotify_playlists()
            elif idx == 6:
                self._actualizar_vista_cola()

    # ------------------------------------------------------------------ paneles
    def _panel_buscador(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)

        fila = wx.BoxSizer(wx.HORIZONTAL)
        fila.Add(wx.StaticText(p, label=_("&Buscar:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.txt_buscar = AccessibleTextCtrl(
            p, style=wx.TE_PROCESS_ENTER, name=_("Campo de búsqueda"),
            ayuda_texto=_("Escribe el nombre de una canción, álbum, artista o playlist y pulsa Intro para buscar en Deezer.")
        )
        self.txt_buscar.Bind(wx.EVT_TEXT_ENTER, lambda e: self._ejecutar_busqueda())
        fila.Add(self.txt_buscar, 1, wx.RIGHT, 8)

        fila.Add(wx.StaticText(p, label=_("&Tipo:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.ch_tipo = wx.Choice(p, choices=[e for _k, e in self._TIPOS_BUSQUEDA], name=_("Tipo de búsqueda"))
        self.ch_tipo.SetHelpText(_("Elige si quieres buscar canciones, álbumes, artistas o playlists."))
        self.ch_tipo.SetSelection(0)
        fila.Add(self.ch_tipo, 0, wx.RIGHT, 8)

        self.btn_buscar = wx.Button(p, label=_("B&uscar"))
        self.btn_buscar.SetHelpText(_("Ejecuta la búsqueda en el catálogo de Deezer."))
        self.btn_buscar.Bind(wx.EVT_BUTTON, lambda e: self._ejecutar_busqueda())
        fila.Add(self.btn_buscar, 0)
        s.Add(fila, 0, wx.EXPAND | wx.ALL, 6)

        self.lista_busqueda = AccessibleListCtrl(
            p, style=wx.LC_REPORT | wx.BORDER_SUNKEN, name=_("Resultados de búsqueda"),
            ayuda_texto=_("Lista de resultados. Espacio selecciona para descargar, Intro descarga la selección (o abre canciones de álbum/playlist y álbumes de artista), flechas izquierda/derecha leen columna a columna y Aplicaciones abre el menú completo."),
            seleccionable=True,
            col_titulo=0,
        )
        self.lista_busqueda.InsertColumn(0, _("Título"), width=260)
        self.lista_busqueda.InsertColumn(1, _("Artista / Creador"), width=180)
        self.lista_busqueda.InsertColumn(2, _("Álbum / Tipo"), width=180)
        self.lista_busqueda.InsertColumn(3, _("Duración / Pistas"), width=120)
        self.lista_busqueda.InsertColumn(4, _("Explícito"), width=80)
        self.lista_busqueda.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._activar_resultado())
        self.lista_busqueda.Bind(wx.EVT_CONTEXT_MENU, self._menu_resultado)
        s.Add(self.lista_busqueda, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_dl = wx.Button(p, label=_("&Descargar seleccionado"))
        b_dl.SetHelpText(_("Añade a la cola de descargas los elementos marcados con Espacio, o el elemento enfocado si no hay ninguno marcado."))
        b_dl.Bind(wx.EVT_BUTTON, lambda e: self._descargar_resultados_seleccionados())
        btns.Add(b_dl, 0, wx.ALL, 4)

        b_ver = wx.Button(p, label=_("&Ver pistas / álbumes..."))
        b_ver.SetHelpText(_("Abre las canciones si es un álbum o playlist, o los álbumes si es un artista."))
        b_ver.Bind(wx.EVT_BUTTON, lambda e: self._ver_pistas_resultado())
        btns.Add(b_ver, 0, wx.ALL, 4)

        b_prev = wx.Button(p, label=_("Vista &previa"))
        b_prev.SetHelpText(_("Escucha el adelanto de 30 segundos de la canción enfocada."))
        b_prev.Bind(wx.EVT_BUTTON, lambda e: self._preview_resultado())
        btns.Add(b_prev, 0, wx.ALL, 4)

        b_lyr = wx.Button(p, label=_("Ver &letra..."))
        b_lyr.SetHelpText(_("Muestra la letra normal y sincronizada (.lrc) de la canción seleccionada."))
        b_lyr.Bind(wx.EVT_BUTTON, lambda e: self._ver_letra_resultado())
        btns.Add(b_lyr, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.EXPAND | wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _panel_enlaces(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_(
            "Pega uno o varios enlaces de Deezer o Spotify (uno por línea: playlists, álbumes, canciones o artistas). "
            "Las listas públicas de Spotify funcionan incluso sin configurar credenciales:"
        )), 0, wx.ALL, 8)

        self.txt_urls = AccessibleTextCtrl(
            p, style=wx.TE_MULTILINE, name=_("Enlaces de Deezer o Spotify"),
            ayuda_texto=_("Pega enlaces de deezer.com, deezer.page.link, open.spotify.com, spotify.link, spoti.fi o link.tospotify.com, uno por línea.")
        )
        s.Add(self.txt_urls, 1, wx.EXPAND | wx.ALL, 8)

        fila_q = wx.BoxSizer(wx.HORIZONTAL)
        fila_q.Add(wx.StaticText(p, label=_("Calidad para estos enlaces:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.ch_url_calidad = wx.Choice(p, choices=[e for _v, e in self._CALIDADES_URL], name=_("Calidad para enlaces"))
        self.ch_url_calidad.SetHelpText(_("Permite usar la calidad predeterminada de Preferencias o forzar otra calidad puntual para estos enlaces."))
        self.ch_url_calidad.SetSelection(0)
        fila_q.Add(self.ch_url_calidad, 1)
        s.Add(fila_q, 0, wx.EXPAND | wx.ALL, 8)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_paste = wx.Button(p, label=_("&Pegar del portapapeles"))
        b_paste.SetHelpText(_("Pega automáticamente los enlaces copiados actualmente en el portapapeles."))
        b_paste.Bind(wx.EVT_BUTTON, self._on_pegar_urls)
        btns.Add(b_paste, 0, wx.ALL, 4)

        b_go = wx.Button(p, label=_("&Añadir enlaces a la cola"))
        b_go.SetHelpText(_("Valida los enlaces pegados y los envía inmediatamente a la cola de descargas."))
        b_go.Bind(wx.EVT_BUTTON, lambda e: self._encolar_urls())
        btns.Add(b_go, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _panel_playlists(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_("Tus playlists de Deezer (Intro abre sus pistas, F5 actualiza):")), 0, wx.ALL, 6)

        self.lista_playlists = AccessibleListCtrl(
            p, style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN,
            name=_("Mis Playlists"),
            ayuda_texto=_("Playlists asociadas a tu cuenta de Deezer. Pulsa Intro para ver sus pistas o usa los botones inferiores para descargar.")
        )
        self.lista_playlists.InsertColumn(0, _("Playlist"), width=300)
        self.lista_playlists.InsertColumn(1, _("Autor"), width=180)
        self.lista_playlists.InsertColumn(2, _("Contenido"), width=140)
        self.lista_playlists.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._abrir_playlist_sel())
        s.Add(self.lista_playlists, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_ver = wx.Button(p, label=_("&Ver canciones..."))
        b_ver.SetHelpText(_("Abre un cuadro con todas las pistas de la playlist seleccionada."))
        b_ver.Bind(wx.EVT_BUTTON, lambda e: self._abrir_playlist_sel())
        btns.Add(b_ver, 0, wx.ALL, 4)

        b_dl = wx.Button(p, label=_("&Descargar playlist completa"))
        b_dl.SetHelpText(_("Añade todas las canciones de la playlist seleccionada a la cola de descargas."))
        b_dl.Bind(wx.EVT_BUTTON, lambda e: self._descargar_playlist_sel())
        btns.Add(b_dl, 0, wx.ALL, 4)

        b_ref = wx.Button(p, label=_("Act&ualizar (F5)"))
        b_ref.SetHelpText(_("Vuelve a descargar desde Deezer la lista de tus playlists."))
        b_ref.Bind(wx.EVT_BUTTON, lambda e: self._cargar_playlists())
        btns.Add(b_ref, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _panel_favoritos(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_("Tus canciones favoritas de Deezer (Espacio seleccionar, Intro descargar, Aplicaciones menú, F5 actualizar):")), 0, wx.ALL, 6)

        self.lista_favoritos = AccessibleListCtrl(
            p, style=wx.LC_REPORT | wx.BORDER_SUNKEN,
            name=_("Mis Favoritos"),
            ayuda_texto=_("Canciones marcadas como favoritas en tu cuenta. Espacio selecciona para descargar, Intro descarga la selección (o la pista enfocada) y Aplicaciones abre más opciones."),
            seleccionable=True,
            col_titulo=0,
        )
        self.lista_favoritos.InsertColumn(0, _("Título"), width=260)
        self.lista_favoritos.InsertColumn(1, _("Artista"), width=190)
        self.lista_favoritos.InsertColumn(2, _("Álbum"), width=190)
        self.lista_favoritos.InsertColumn(3, _("Duración"), width=90)
        self.lista_favoritos.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._descargar_favoritos_sel())
        self.lista_favoritos.Bind(wx.EVT_CONTEXT_MENU, self._menu_favorito)
        s.Add(self.lista_favoritos, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_dl = wx.Button(p, label=_("&Descargar seleccionadas"))
        b_dl.SetHelpText(_("Añade a la cola las canciones favoritas seleccionadas con Espacio (o la enfocada si no hay ninguna marcada)."))
        b_dl.Bind(wx.EVT_BUTTON, lambda e: self._descargar_favoritos_sel())
        btns.Add(b_dl, 0, wx.ALL, 4)

        b_all = wx.Button(p, label=_("Descargar &todas las favoritas"))
        b_all.SetHelpText(_("Añade todas tus canciones favoritas cargadas a la cola de descargas."))
        b_all.Bind(wx.EVT_BUTTON, lambda e: self._descargar_todos_favoritos())
        btns.Add(b_all, 0, wx.ALL, 4)

        b_prev = wx.Button(p, label=_("&Vista previa"))
        b_prev.SetHelpText(_("Reproduce la vista previa de 30 segundos de la canción favorita enfocada."))
        b_prev.Bind(wx.EVT_BUTTON, lambda e: self._preview_favorito())
        btns.Add(b_prev, 0, wx.ALL, 4)

        b_ref = wx.Button(p, label=_("Act&ualizar (F5)"))
        b_ref.SetHelpText(_("Recarga tus canciones favoritas desde Deezer."))
        b_ref.Bind(wx.EVT_BUTTON, lambda e: self._cargar_favoritos())
        btns.Add(b_ref, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _panel_spotify_favoritos(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_("Tus canciones favoritas de Spotify (Espacio seleccionar, Intro descargar, Aplicaciones menú, F5 actualizar):")), 0, wx.ALL, 6)

        self.lista_spotify_favs = AccessibleListCtrl(
            p, style=wx.LC_REPORT | wx.BORDER_SUNKEN,
            name=_("Favoritos de Spotify"),
            ayuda_texto=_("Canciones guardadas («Me gusta») en tu cuenta de Spotify. Espacio selecciona para descargar, Intro las descarga mediante Deezer y Aplicaciones abre más opciones."),
            seleccionable=True,
            col_titulo=0,
        )
        self.lista_spotify_favs.InsertColumn(0, _("Título"), width=260)
        self.lista_spotify_favs.InsertColumn(1, _("Artista"), width=190)
        self.lista_spotify_favs.InsertColumn(2, _("Álbum"), width=190)
        self.lista_spotify_favs.InsertColumn(3, _("Duración"), width=90)
        self.lista_spotify_favs.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._descargar_spotify_favs_sel())
        self.lista_spotify_favs.Bind(wx.EVT_CONTEXT_MENU, self._menu_spotify_fav)
        s.Add(self.lista_spotify_favs, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_dl = wx.Button(p, label=_("&Descargar seleccionadas"))
        b_dl.SetHelpText(_("Añade a la cola las canciones favoritas de Spotify marcadas con Espacio (o la enfocada si no hay ninguna marcada)."))
        b_dl.Bind(wx.EVT_BUTTON, lambda e: self._descargar_spotify_favs_sel())
        btns.Add(b_dl, 0, wx.ALL, 4)

        b_all = wx.Button(p, label=_("Descargar &todas"))
        b_all.SetHelpText(_("Añade todas tus canciones favoritas cargadas de Spotify a la cola de descargas."))
        b_all.Bind(wx.EVT_BUTTON, lambda e: self._descargar_todos_spotify_favs())
        btns.Add(b_all, 0, wx.ALL, 4)

        b_prev = wx.Button(p, label=_("&Vista previa"))
        b_prev.SetHelpText(_("Reproduce el adelanto de audio de 30 segundos de la canción de Spotify enfocada."))
        b_prev.Bind(wx.EVT_BUTTON, lambda e: self._preview_spotify_fav())
        btns.Add(b_prev, 0, wx.ALL, 4)

        b_ref = wx.Button(p, label=_("Act&ualizar (F5)"))
        b_ref.SetHelpText(_("Recarga tus canciones favoritas desde Spotify."))
        b_ref.Bind(wx.EVT_BUTTON, lambda e: self._cargar_spotify_favoritos())
        btns.Add(b_ref, 0, wx.ALL, 4)

        self.btn_sp_conectar = wx.Button(p, label=_("C&onectar Spotify..."))
        self.btn_sp_conectar.SetHelpText(_("Autoriza en el navegador el acceso a tus canciones favoritas y playlists de Spotify."))
        self.btn_sp_conectar.Bind(wx.EVT_BUTTON, lambda e: self._conectar_spotify())
        btns.Add(self.btn_sp_conectar, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _panel_spotify_playlists(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_(
            "Tus playlists de Spotify (Intro abre canciones, Espacio selecciona, F5 actualiza) o abre cualquier lista pública por enlace:"
        )), 0, wx.ALL, 6)

        self.lista_spotify_playlists = AccessibleListCtrl(
            p, style=wx.LC_REPORT | wx.BORDER_SUNKEN,
            name=_("Playlists de Spotify"),
            ayuda_texto=_("Playlists de tu cuenta de Spotify. Espacio selecciona para descargar, Intro abre sus canciones (o descarga las seleccionadas), Aplicaciones abre el menú y el botón Abrir enlace permite explorar cualquier playlist pública sin cuenta."),
            seleccionable=True,
            col_titulo=0,
        )
        self.lista_spotify_playlists.InsertColumn(0, _("Playlist"), width=300)
        self.lista_spotify_playlists.InsertColumn(1, _("Autor"), width=180)
        self.lista_spotify_playlists.InsertColumn(2, _("Contenido"), width=140)
        self.lista_spotify_playlists.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._activar_spotify_playlist())
        self.lista_spotify_playlists.Bind(wx.EVT_CONTEXT_MENU, self._menu_spotify_playlist)
        s.Add(self.lista_spotify_playlists, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_ver = wx.Button(p, label=_("&Ver canciones..."))
        b_ver.SetHelpText(_("Abre la lista de pistas de la playlist de Spotify enfocada para preescuchar o descargar canciones sueltas o la lista completa."))
        b_ver.Bind(wx.EVT_BUTTON, lambda e: self._abrir_spotify_playlist_sel())
        btns.Add(b_ver, 0, wx.ALL, 4)

        b_dl = wx.Button(p, label=_("&Descargar playlist(s)"))
        b_dl.SetHelpText(_("Añade a la cola de descargas las playlists de Spotify marcadas con Espacio, o la enfocada si no hay ninguna marcada."))
        b_dl.Bind(wx.EVT_BUTTON, lambda e: self._descargar_spotify_playlists_sel())
        btns.Add(b_dl, 0, wx.ALL, 4)

        self.btn_sp_pl_url = wx.Button(p, label=_("Abrir &enlace de playlist..."))
        self.btn_sp_pl_url.SetHelpText(_("Permite pegar cualquier enlace público de playlist de Spotify para ver sus canciones y descargarlas incluso sin configurar credenciales."))
        self.btn_sp_pl_url.Bind(wx.EVT_BUTTON, lambda e: self._abrir_spotify_playlist_por_url())
        btns.Add(self.btn_sp_pl_url, 0, wx.ALL, 4)

        b_ref = wx.Button(p, label=_("Act&ualizar (F5)"))
        b_ref.SetHelpText(_("Recarga tus playlists desde tu cuenta de Spotify."))
        b_ref.Bind(wx.EVT_BUTTON, lambda e: self._cargar_spotify_playlists())
        btns.Add(b_ref, 0, wx.ALL, 4)

        self.btn_sp_pl_conectar = wx.Button(p, label=_("C&onectar Spotify..."))
        self.btn_sp_pl_conectar.SetHelpText(_("Autoriza en el navegador el acceso a tus playlists y canciones favoritas de Spotify."))
        self.btn_sp_pl_conectar.Bind(wx.EVT_BUTTON, lambda e: self._conectar_spotify())
        btns.Add(self.btn_sp_pl_conectar, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _panel_cola(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_("Cola de descargas (flechas izquierda/derecha leen columna a columna, Ctrl+Shift+B lee resumen):")), 0, wx.ALL, 6)

        self.lista_cola = AccessibleListCtrl(
            p, style=wx.LC_REPORT | wx.LC_SINGLE_SEL | wx.BORDER_SUNKEN,
            name=_("Cola de descargas"),
            ayuda_texto=_("Muestra las descargas en espera, en curso, completadas o con error. Pulsa Aplicaciones o usa los botones inferiores para cancelar o reintentar.")
        )
        self.lista_cola.InsertColumn(0, _("Elemento"), width=260)
        self.lista_cola.InsertColumn(1, _("Artista / Tipo"), width=180)
        self.lista_cola.InsertColumn(2, _("Calidad"), width=130)
        self.lista_cola.InsertColumn(3, _("Estado"), width=120)
        self.lista_cola.InsertColumn(4, _("Progreso"), width=90)
        self.lista_cola.Bind(wx.EVT_CONTEXT_MENU, self._menu_cola)
        s.Add(self.lista_cola, 1, wx.EXPAND | wx.ALL, 6)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_pausa_cola = wx.Button(p, label=_("&Pausar cola"))
        self.btn_pausa_cola.SetHelpText(_("Pausa o reanuda el inicio de descargas pendientes en la cola (atajo: Ctrl+Shift+P)."))
        self.btn_pausa_cola.Bind(wx.EVT_BUTTON, lambda e: download_manager.toggle_pausa())
        btns.Add(self.btn_pausa_cola, 0, wx.ALL, 4)

        b_cancel = wx.Button(p, label=_("&Cancelar seleccionada"))
        b_cancel.SetHelpText(_("Detiene y cancela la descarga seleccionada actualmente."))
        b_cancel.Bind(wx.EVT_BUTTON, lambda e: self._cancelar_cola_sel())
        btns.Add(b_cancel, 0, wx.ALL, 4)

        b_retry = wx.Button(p, label=_("&Reintentar fallida"))
        b_retry.SetHelpText(_("Vuelve a poner en cola una descarga que terminó con error o fue cancelada."))
        b_retry.Bind(wx.EVT_BUTTON, lambda e: self._reintentar_cola_sel())
        btns.Add(b_retry, 0, wx.ALL, 4)

        b_clear = wx.Button(p, label=_("&Limpiar terminadas"))
        b_clear.SetHelpText(_("Quita de la lista visual todas las descargas ya completadas, canceladas o con error."))
        b_clear.Bind(wx.EVT_BUTTON, lambda e: self._limpiar_cola())
        btns.Add(b_clear, 0, wx.ALL, 4)

        b_open = wx.Button(p, label=_("Abrir &carpeta"))
        b_open.SetHelpText(_("Abre en el explorador del sistema la carpeta donde se guardan tus descargas."))
        b_open.Bind(wx.EVT_BUTTON, lambda e: self._abrir_carpeta_descargas())
        btns.Add(b_open, 0, wx.ALL, 4)
        s.Add(btns, 0, wx.ALL, 4)

        p.SetSizer(s)
        return p

    # ------------------------------------------------------------------ acciones cuenta y sesión
    def _auto_login_inicial(self):
        updater.start_background_check(self)
        arl = config.get_arl()
        if not arl:
            speak(_("DeemixAccess listo. Configura tu cookie ARL desde el menú Cuenta (Ctrl+L) para descargar música."), interrupt=False)
            return
        speak(_("Conectando cuenta de Deezer..."), interrupt=False)

        def _bg():
            res = deezer_service.login_arl(arl)
            llamar_en_ui(self._fin_auto_login, res)

        threading.Thread(target=_bg, daemon=True).start()

    def _fin_auto_login(self, res):
        self._actualizar_barra_estado()
        if res.get("ok"):
            u = res["user"]
            speak(_("Conectado a Deezer como {0}, calidad {1}.").format(u["name"], u["quality"]), interrupt=False)
        else:
            speak(_("No se pudo iniciar sesión con la ARL guardada. Revisa Cuenta o Preferencias."), interrupt=False)

    def _abrir_login_arl(self):
        dlg = LoginArlDialog(self)
        dlg.ShowModal()
        dlg.Destroy()
        self._actualizar_barra_estado()

    def _mostrar_info_cuenta(self):
        u = deezer_service.resumen_cuenta()
        if not u["logged_in"]:
            mostrar_info(self, _("No hay sesión iniciada.\nUsa Cuenta → Iniciar sesión / Configurar cookie ARL (Ctrl+L)."), _("Estado de cuenta"))
            return
        mostrar_info(
            self,
            _("Usuario: {0}\nID: {1}\nPaís: {2}\nCalidad máxima: {3}").format(
                u["name"], u.get("id", "-"), u.get("country", "-"), u["quality"]
            ),
            _("Cuenta de Deezer"),
        )

    def _cerrar_sesion(self):
        if confirmar(self, _("¿Cerrar sesión y borrar la cookie ARL guardada?"), _("Cerrar sesión")) == wx.ID_YES:
            deezer_service.logout()
            config.set_arl("")
            self._mis_playlists = []
            self._mis_favoritos = []
            self._actualizar_barra_estado()
            speak(_("Sesión cerrada."), interrupt=True)

    # ------------------------------------------------------------------ búsqueda
    def _ejecutar_busqueda(self):
        q = self.txt_buscar.GetValue().strip()
        if not q:
            speak(_("Escribe algo en el cuadro de búsqueda."), interrupt=True)
            return
        tipo = self._TIPOS_BUSQUEDA[max(0, self.ch_tipo.GetSelection())][0]
        limite = int(config.get("general", "max_search_results", 40))
        self.btn_buscar.Disable()
        speak(_("Buscando en Deezer..."), interrupt=True)

        def _bg():
            try:
                res = deezer_service.buscar(q, tipo=tipo, limite=limite)
                llamar_en_ui(self._pintar_busqueda, res, None)
            except Exception as e:
                llamar_en_ui(self._pintar_busqueda, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar_busqueda(self, res, err):
        self.btn_buscar.Enable()
        if err:
            mostrar_error(self, _("Error buscando en Deezer: {0}").format(err))
            return
        self._resultados_busqueda = res
        self.lista_busqueda.DeleteAllItems()
        for i, it in enumerate(res):
            self.lista_busqueda.InsertItem(i, it.get("title", ""))
            self.lista_busqueda.SetItem(i, 1, it.get("artist", ""))
            self.lista_busqueda.SetItem(i, 2, it.get("album", ""))
            self.lista_busqueda.SetItem(i, 3, it.get("extra", ""))
            self.lista_busqueda.SetItem(i, 4, it.get("explicit", ""))
        if res:
            self.lista_busqueda.Select(0)
            self.lista_busqueda.Focus(0)
            self.lista_busqueda.SetFocus()
            speak(_("{0} resultados encontrados.").format(len(res)), interrupt=True)
        else:
            speak(_("No se encontraron resultados."), interrupt=True)

    def _resultado_indices(self):
        return [i for i in self.lista_busqueda.obtener_indices_accion() if 0 <= i < len(self._resultados_busqueda)]

    def _resultado_activo(self):
        idx = self.lista_busqueda.obtener_indice_activo()
        if 0 <= idx < len(self._resultados_busqueda):
            return self._resultados_busqueda[idx]
        return None

    def _activar_resultado(self):
        if self.lista_busqueda.obtener_indices_marcados():
            self._descargar_resultados_seleccionados()
            return
        it = self._resultado_activo()
        if not it:
            return
        if it["type"] in ("album", "playlist", "artist"):
            self._ver_pistas_resultado()
        else:
            self._descargar_resultados_seleccionados()

    def _descargar_resultados_seleccionados(self):
        idxs = self._resultado_indices()
        if not idxs:
            speak(_("Selecciona al menos un resultado."), interrupt=True)
            return
        items = [self._resultados_busqueda[i] for i in idxs if 0 <= i < len(self._resultados_busqueda)]
        n = download_manager.encolar_varios(items)
        notificar(_("Añadidos {0} elementos a la cola de descargas.").format(n), parent=self)

    def _ver_pistas_resultado(self):
        it = self._resultado_activo()
        if not it:
            return
        if it["type"] == "track":
            speak(_("Es una canción individual. Pulsa Espacio para seleccionarla o Intro para descargarla."), interrupt=True)
            return
        if it["type"] == "artist":
            dlg = ArtistAlbumsDialog(self, it)
        else:
            dlg = CollectionTracksDialog(self, it)
        dlg.ShowModal()
        dlg.Destroy()

    def _preview_resultado(self):
        it = self._resultado_activo()
        if not it:
            return
        if it["type"] != "track":
            speak(_("La vista previa directa está disponible en canciones; abre primero la lista de pistas del álbum o playlist."), interrupt=True)
            return
        preview_player.cargar_preview_url(
            it.get("preview", ""),
            it.get("title", ""),
            it.get("artist", ""),
            track_id=it.get("id", ""),
        )

    def _reproducir_contextual(self):
        idx = self.book.GetSelection()
        if idx == 0 and self._resultado_activo():
            self._preview_resultado()
            return
        if idx == 3 and self._favorito_activo():
            self._preview_favorito()
            return
        if idx == 4 and self._spotify_fav_activo():
            self._preview_spotify_fav()
            return
        if not preview_player.reproducir():
            speak(_("Selecciona una canción para reproducir su vista previa."), interrupt=True)

    def _boton_reproducir_pausar(self):
        if preview_player.hay_medio():
            preview_player.pausar_o_reanudar()
        else:
            self._reproducir_contextual()

    def _ver_letra_resultado(self):
        it = self._resultado_activo()
        if not it or it["type"] != "track":
            speak(_("Selecciona una canción para ver su letra."), interrupt=True)
            return
        dlg = LyricsDialog(self, it)
        dlg.ShowModal()
        dlg.Destroy()

    def _menu_resultado(self, event):
        it = self._resultado_activo()
        if not it:
            return
        m = wx.Menu()
        m_dl = m.Append(wx.ID_ANY, _("Descargar seleccionado(s)"))
        self.Bind(wx.EVT_MENU, lambda e: self._descargar_resultados_seleccionados(), m_dl)
        if it["type"] == "artist":
            m_ver = m.Append(wx.ID_ANY, _("Ver álbumes..."))
            self.Bind(wx.EVT_MENU, lambda e: self._ver_pistas_resultado(), m_ver)
        elif it["type"] in ("album", "playlist"):
            m_ver = m.Append(wx.ID_ANY, _("Ver canciones..."))
            self.Bind(wx.EVT_MENU, lambda e: self._ver_pistas_resultado(), m_ver)
        else:
            m_prev = m.Append(wx.ID_ANY, _("Reproducir vista previa"))
            m_lyr = m.Append(wx.ID_ANY, _("Ver letra..."))
            self.Bind(wx.EVT_MENU, lambda e: self._preview_resultado(), m_prev)
            self.Bind(wx.EVT_MENU, lambda e: self._ver_letra_resultado(), m_lyr)
        agregar_opciones_contextuales_artista_album(m, self, it)
        m_cp = m.Append(wx.ID_ANY, _("Copiar enlace de Deezer"))
        m_web = m.Append(wx.ID_ANY, _("Abrir en Deezer"))
        self.Bind(wx.EVT_MENU, lambda e: self._copiar_texto(it.get("link", ""), _("Enlace copiado.")), m_cp)
        self.Bind(wx.EVT_MENU, lambda e: webbrowser.open(it.get("link", "")), m_web)
        self.PopupMenu(m)
        m.Destroy()

    # ------------------------------------------------------------------ enlaces
    def _on_pegar_urls(self, event):
        if wx.TheClipboard.Open():
            try:
                if wx.TheClipboard.IsSupported(wx.DataFormat(wx.DF_TEXT)):
                    do = wx.TextDataObject()
                    wx.TheClipboard.GetData(do)
                    actual = self.txt_urls.GetValue().strip()
                    nuevo = do.GetText().strip()
                    self.txt_urls.SetValue((actual + "\n" + nuevo).strip() if actual else nuevo)
                    speak(_("Texto pegado desde el portapapeles."), interrupt=True)
            finally:
                wx.TheClipboard.Close()

    def _encolar_urls(self):
        enlaces = deezer_service.extraer_enlaces(self.txt_urls.GetValue())
        if not enlaces:
            mostrar_error(self, _("No se detectó ningún enlace válido de Deezer o Spotify."))
            return
        bitrate = self._CALIDADES_URL[max(0, self.ch_url_calidad.GetSelection())][0]
        for url in enlaces:
            download_manager.encolar_enlace(url, bitrate_override=bitrate)
        self.txt_urls.SetValue("")
        notificar(_("Añadidos {0} enlaces a la cola de descargas.").format(len(enlaces)), parent=self)

    # ------------------------------------------------------------------ playlists y favoritos
    def _cargar_playlists(self):
        if not deezer_service.logged_in:
            speak(_("Inicia sesión con tu cookie ARL para ver tus playlists."), interrupt=True)
            return
        speak(_("Cargando tus playlists..."), interrupt=True)

        def _bg():
            try:
                res = deezer_service.obtener_mis_playlists()
                llamar_en_ui(self._pintar_playlists, res, None)
            except Exception as e:
                llamar_en_ui(self._pintar_playlists, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar_playlists(self, res, err):
        if err:
            mostrar_error(self, err)
            return
        self._mis_playlists = res
        self.lista_playlists.DeleteAllItems()
        for i, pl in enumerate(res):
            self.lista_playlists.InsertItem(i, pl.get("title", ""))
            self.lista_playlists.SetItem(i, 1, pl.get("artist", ""))
            self.lista_playlists.SetItem(i, 2, pl.get("extra", ""))
        if res:
            self.lista_playlists.Select(0)
            self.lista_playlists.Focus(0)
        speak(_("{0} playlists cargadas.").format(len(res)), interrupt=False)

    def _abrir_playlist_sel(self):
        idx = self.lista_playlists.obtener_indice_activo()
        if 0 <= idx < len(self._mis_playlists):
            dlg = CollectionTracksDialog(self, self._mis_playlists[idx])
            dlg.ShowModal()
            dlg.Destroy()

    def _descargar_playlist_sel(self):
        idx = self.lista_playlists.obtener_indice_activo()
        if 0 <= idx < len(self._mis_playlists):
            pl = self._mis_playlists[idx]
            download_manager.encolar_enlace(pl["link"], title=pl["title"], artist=pl["artist"], item_type="playlist")
            notificar(_("Playlist añadida a la cola: {0}").format(pl["title"]), parent=self)

    def _cargar_favoritos(self):
        if not deezer_service.logged_in:
            speak(_("Inicia sesión con tu cookie ARL para ver tus favoritos."), interrupt=True)
            return
        speak(_("Cargando canciones favoritas..."), interrupt=True)

        def _bg():
            try:
                res = deezer_service.obtener_mis_favoritos(limit=100) if False else deezer_service.obtener_mis_favoritos(100)
                llamar_en_ui(self._pintar_favoritos, res, None)
            except Exception as e:
                llamar_en_ui(self._pintar_favoritos, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar_favoritos(self, res, err):
        if err:
            mostrar_error(self, err)
            return
        self._mis_favoritos = res
        self.lista_favoritos.DeleteAllItems()
        for i, t in enumerate(res):
            self.lista_favoritos.InsertItem(i, t.get("title", ""))
            self.lista_favoritos.SetItem(i, 1, t.get("artist", ""))
            self.lista_favoritos.SetItem(i, 2, t.get("album", ""))
            self.lista_favoritos.SetItem(i, 3, t.get("extra", ""))
        if res:
            self.lista_favoritos.Select(0)
            self.lista_favoritos.Focus(0)
        speak(_("{0} canciones favoritas cargadas.").format(len(res)), interrupt=False)

    def _favorito_activo(self):
        idx = self.lista_favoritos.obtener_indice_activo()
        if 0 <= idx < len(self._mis_favoritos):
            return self._mis_favoritos[idx]
        return None

    def _preview_favorito(self):
        t = self._favorito_activo()
        if t:
            preview_player.cargar_preview_url(
                t.get("preview", ""),
                t.get("title", ""),
                t.get("artist", ""),
                track_id=t.get("id", ""),
            )

    def _ver_letra_favorito(self):
        t = self._favorito_activo()
        if not t:
            return
        dlg = LyricsDialog(self, t)
        dlg.ShowModal()
        dlg.Destroy()

    def _menu_favorito(self, event):
        t = self._favorito_activo()
        if not t:
            return
        m = wx.Menu()
        m_dl = m.Append(wx.ID_ANY, _("Descargar seleccionada(s)"))
        m_prev = m.Append(wx.ID_ANY, _("Reproducir vista previa"))
        m_lyr = m.Append(wx.ID_ANY, _("Ver letra..."))
        self.Bind(wx.EVT_MENU, lambda e: self._descargar_favoritos_sel(), m_dl)
        self.Bind(wx.EVT_MENU, lambda e: self._preview_favorito(), m_prev)
        self.Bind(wx.EVT_MENU, lambda e: self._ver_letra_favorito(), m_lyr)
        agregar_opciones_contextuales_artista_album(m, self, t)
        m_cp = m.Append(wx.ID_ANY, _("Copiar enlace de Deezer"))
        m_web = m.Append(wx.ID_ANY, _("Abrir en Deezer"))
        self.Bind(wx.EVT_MENU, lambda e: self._copiar_texto(t.get("link", ""), _("Enlace copiado.")), m_cp)
        self.Bind(wx.EVT_MENU, lambda e: webbrowser.open(t.get("link", "")), m_web)
        self.PopupMenu(m)
        m.Destroy()

    def _descargar_favoritos_sel(self):
        idxs = [i for i in self.lista_favoritos.obtener_indices_accion() if 0 <= i < len(self._mis_favoritos)]
        items = [self._mis_favoritos[i] for i in idxs]
        if items:
            n = download_manager.encolar_varios(items)
            notificar(_("Añadidas {0} canciones favoritas a la cola.").format(n), parent=self)

    def _descargar_todos_favoritos(self):
        if not self._mis_favoritos:
            speak(_("No hay favoritos cargados."), interrupt=True)
            return
        n = download_manager.encolar_varios(self._mis_favoritos)
        notificar(_("Añadidas {0} canciones favoritas a la cola.").format(n), parent=self)

    # ------------------------------------------------------------------ favoritos de Spotify
    def _conectar_spotify(self):
        if not spotify_service.tiene_credenciales():
            mostrar_info(
                self,
                _("Antes de conectar tu cuenta, introduce tu Client ID y Client Secret en Preferencias (Ctrl+,) → Spotify."),
                _("Credenciales de Spotify requeridas"),
            )
            return
        self.btn_sp_conectar.Disable()
        if hasattr(self, "btn_sp_pl_conectar"):
            self.btn_sp_pl_conectar.Disable()
        speak(_("Abriendo el navegador para autorizar tu cuenta de Spotify..."), interrupt=True)

        def _bg():
            try:
                res = spotify_service.conectar_usuario()
                llamar_en_ui(self._fin_conectar_spotify, res, None)
            except Exception as e:
                llamar_en_ui(self._fin_conectar_spotify, None, str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _fin_conectar_spotify(self, res, err):
        self.btn_sp_conectar.Enable()
        if hasattr(self, "btn_sp_pl_conectar"):
            self.btn_sp_pl_conectar.Enable()
        if err:
            mostrar_error(self, _("No se pudo conectar Spotify: {0}").format(err))
            return
        speak(_("Spotify conectado como {0}. Cargando biblioteca...").format(res.get("name", "")), interrupt=True)
        if self.book.GetSelection() == 5:
            self._cargar_spotify_playlists()
        else:
            self._cargar_spotify_favoritos()

    def _cargar_spotify_favoritos(self):
        if not spotify_service.tiene_credenciales():
            speak(_("Configura tu Client ID y Client Secret en Preferencias (Ctrl+,) → Spotify."), interrupt=True)
            return
        if not spotify_service.tiene_sesion():
            speak(_("Pulsa Conectar Spotify para autorizar la lectura de tus favoritos."), interrupt=True)
            return
        speak(_("Cargando favoritos de Spotify..."), interrupt=True)

        def _bg():
            try:
                res = spotify_service.obtener_mis_favoritos()
                llamar_en_ui(self._pintar_spotify_favoritos, res, None)
            except Exception as e:
                llamar_en_ui(self._pintar_spotify_favoritos, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar_spotify_favoritos(self, res, err):
        if err:
            mostrar_error(self, err)
            return
        self._mis_spotify_favoritos = res
        self.lista_spotify_favs.DeleteAllItems()
        for i, t in enumerate(res):
            self.lista_spotify_favs.InsertItem(i, t.get("title", ""))
            self.lista_spotify_favs.SetItem(i, 1, t.get("artist", ""))
            self.lista_spotify_favs.SetItem(i, 2, t.get("album", ""))
            self.lista_spotify_favs.SetItem(i, 3, t.get("extra", ""))
        if res:
            self.lista_spotify_favs.Select(0)
            self.lista_spotify_favs.Focus(0)
        speak(_("{0} favoritos de Spotify cargados.").format(len(res)), interrupt=False)

    def _spotify_fav_activo(self):
        idx = self.lista_spotify_favs.obtener_indice_activo()
        if 0 <= idx < len(self._mis_spotify_favoritos):
            return self._mis_spotify_favoritos[idx]
        return None

    def _preview_spotify_fav(self):
        t = self._spotify_fav_activo()
        if not t:
            return
        preview_player.cargar_preview_url(
            t.get("preview", ""),
            t.get("title", ""),
            t.get("artist", ""),
            track_id=f"sp:{t.get('id', '')}",
            resolver_url_cb=lambda item=t: spotify_service.obtener_url_preview(item),
        )

    def _menu_spotify_fav(self, event):
        t = self._spotify_fav_activo()
        if not t:
            return
        m = wx.Menu()
        m_dl = m.Append(wx.ID_ANY, _("Descargar seleccionada(s)"))
        m_prev = m.Append(wx.ID_ANY, _("Reproducir vista previa"))
        self.Bind(wx.EVT_MENU, lambda e: self._descargar_spotify_favs_sel(), m_dl)
        self.Bind(wx.EVT_MENU, lambda e: self._preview_spotify_fav(), m_prev)
        agregar_opciones_contextuales_artista_album(m, self, t)
        m_cp = m.Append(wx.ID_ANY, _("Copiar enlace de Spotify"))
        m_web = m.Append(wx.ID_ANY, _("Abrir en Spotify"))
        self.Bind(wx.EVT_MENU, lambda e: self._copiar_texto(t.get("link", ""), _("Enlace copiado.")), m_cp)
        self.Bind(wx.EVT_MENU, lambda e: webbrowser.open(t.get("link", "")), m_web)
        self.PopupMenu(m)
        m.Destroy()

    def _descargar_spotify_favs_sel(self):
        idxs = [i for i in self.lista_spotify_favs.obtener_indices_accion() if 0 <= i < len(self._mis_spotify_favoritos)]
        items = [self._mis_spotify_favoritos[i] for i in idxs]
        if items:
            n = download_manager.encolar_varios(items)
            notificar(_("Añadidas {0} canciones de Spotify a la cola.").format(n), parent=self)

    def _descargar_todos_spotify_favs(self):
        if not self._mis_spotify_favoritos:
            speak(_("No hay favoritos de Spotify cargados."), interrupt=True)
            return
        n = download_manager.encolar_varios(self._mis_spotify_favoritos)
        notificar(_("Añadidas {0} canciones de Spotify a la cola.").format(n), parent=self)

    # ------------------------------------------------------------------ playlists de Spotify
    def _cargar_spotify_playlists(self):
        if not spotify_service.tiene_credenciales():
            speak(_("Para listar tus playlists privadas configura Spotify en Preferencias (Ctrl+,) o usa «Abrir enlace de playlist» para cualquier lista pública."), interrupt=True)
            return
        if not spotify_service.tiene_sesion():
            speak(_("Pulsa Conectar Spotify para autorizar la lectura de tus playlists."), interrupt=True)
            return
        speak(_("Cargando playlists de Spotify..."), interrupt=True)

        def _bg():
            try:
                res = spotify_service.obtener_mis_playlists()
                llamar_en_ui(self._pintar_spotify_playlists, res, None)
            except Exception as e:
                llamar_en_ui(self._pintar_spotify_playlists, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar_spotify_playlists(self, res, err):
        if err:
            mostrar_error(self, err)
            return
        self._mis_spotify_playlists = res
        self.lista_spotify_playlists.DeleteAllItems()
        for i, pl in enumerate(res):
            self.lista_spotify_playlists.InsertItem(i, pl.get("title", ""))
            self.lista_spotify_playlists.SetItem(i, 1, pl.get("artist", ""))
            self.lista_spotify_playlists.SetItem(i, 2, pl.get("extra", ""))
        if res:
            self.lista_spotify_playlists.Select(0)
            self.lista_spotify_playlists.Focus(0)
        speak(_("{0} playlists de Spotify cargadas.").format(len(res)), interrupt=False)

    def _spotify_playlist_activa(self):
        idx = self.lista_spotify_playlists.obtener_indice_activo()
        if 0 <= idx < len(self._mis_spotify_playlists):
            return self._mis_spotify_playlists[idx]
        return None

    def _activar_spotify_playlist(self):
        if self.lista_spotify_playlists.obtener_indices_marcados():
            self._descargar_spotify_playlists_sel()
        else:
            self._abrir_spotify_playlist_sel()

    def _abrir_spotify_playlist_sel(self):
        pl = self._spotify_playlist_activa()
        if not pl:
            speak(_("Selecciona una playlist de Spotify."), interrupt=True)
            return
        dlg = CollectionTracksDialog(self, pl)
        dlg.ShowModal()
        dlg.Destroy()

    def _descargar_spotify_playlists_sel(self):
        idxs = [i for i in self.lista_spotify_playlists.obtener_indices_accion() if 0 <= i < len(self._mis_spotify_playlists)]
        items = [self._mis_spotify_playlists[i] for i in idxs]
        if not items:
            speak(_("Selecciona al menos una playlist de Spotify."), interrupt=True)
            return
        n = download_manager.encolar_varios(items)
        notificar(_("Añadidas {0} playlists de Spotify a la cola de descargas.").format(n), parent=self)

    def _abrir_spotify_playlist_por_url(self):
        dlg = wx.TextEntryDialog(
            self,
            _("Pega el enlace de una playlist de Spotify (pública o tuya):"),
            _("Abrir playlist de Spotify por enlace"),
        )
        try:
            if dlg.ShowModal() != wx.ID_OK:
                return
            enlace = dlg.GetValue().strip()
        finally:
            dlg.Destroy()

        if not enlace:
            return
        if not spotify_service.es_enlace_spotify(enlace):
            mostrar_error(self, _("El texto introducido no parece un enlace de Spotify válido."))
            return
        item = {
            "type": "playlist",
            "source": "spotify",
            "id": "",
            "title": _("Playlist de Spotify"),
            "artist": "Spotify",
            "link": enlace,
        }
        cdlg = CollectionTracksDialog(self, item)
        cdlg.ShowModal()
        cdlg.Destroy()

    def _menu_spotify_playlist(self, event):
        pl = self._spotify_playlist_activa()
        if not pl:
            return
        m = wx.Menu()
        m_ver = m.Append(wx.ID_ANY, _("Ver canciones..."))
        m_dl = m.Append(wx.ID_ANY, _("Descargar playlist(s) seleccionada(s)"))
        m_cp = m.Append(wx.ID_ANY, _("Copiar enlace de Spotify"))
        m_web = m.Append(wx.ID_ANY, _("Abrir en Spotify"))
        self.Bind(wx.EVT_MENU, lambda e: self._abrir_spotify_playlist_sel(), m_ver)
        self.Bind(wx.EVT_MENU, lambda e: self._descargar_spotify_playlists_sel(), m_dl)
        self.Bind(wx.EVT_MENU, lambda e: self._copiar_texto(pl.get("link", ""), _("Enlace copiado.")), m_cp)
        self.Bind(wx.EVT_MENU, lambda e: webbrowser.open(pl.get("link", "")), m_web)
        self.PopupMenu(m)
        m.Destroy()

    # ------------------------------------------------------------------ cola de descargas
    def _actualizar_vista_cola(self):
        entradas = download_manager.listar_entradas()
        self._cola_cache = entradas

        sel_idx = self.lista_cola.obtener_indice_activo()
        self.lista_cola.Freeze()
        try:
            # Actualizar filas sin destruir toda la selección si coincide la longitud
            if self.lista_cola.GetItemCount() != len(entradas):
                self.lista_cola.DeleteAllItems()
                for i, e in enumerate(entradas):
                    self.lista_cola.InsertItem(i, e.title)
                    self.lista_cola.SetItem(i, 1, e.artist)
                    self.lista_cola.SetItem(i, 2, etiqueta_bitrate(e.bitrate))
                    self.lista_cola.SetItem(i, 3, e.status)
                    self.lista_cola.SetItem(i, 4, f"{e.progress}%")
            else:
                for i, e in enumerate(entradas):
                    self.lista_cola.SetItem(i, 0, e.title)
                    self.lista_cola.SetItem(i, 1, e.artist)
                    self.lista_cola.SetItem(i, 2, etiqueta_bitrate(e.bitrate))
                    self.lista_cola.SetItem(i, 3, e.status)
                    self.lista_cola.SetItem(i, 4, f"{e.progress}%")
            if 0 <= sel_idx < len(entradas):
                self.lista_cola.Select(sel_idx)
                self.lista_cola.Focus(sel_idx)
        finally:
            self.lista_cola.Thaw()

        self.btn_pausa_cola.SetLabel(_("&Reanudar cola") if download_manager.paused else _("&Pausar cola"))
        self._actualizar_barra_estado()

    def _entrada_cola_activa(self):
        idx = self.lista_cola.obtener_indice_activo()
        if 0 <= idx < len(self._cola_cache):
            return self._cola_cache[idx]
        return None

    def _cancelar_cola_sel(self):
        e = self._entrada_cola_activa()
        if e:
            download_manager.cancelar(e.job_id)

    def _reintentar_cola_sel(self):
        e = self._entrada_cola_activa()
        if e:
            download_manager.reintentar(e.job_id)

    def _limpiar_cola(self):
        n = download_manager.limpiar_finalizadas()
        speak(_("Limpiadas {0} tareas finalizadas.").format(n), interrupt=True)

    def _menu_cola(self, event):
        e = self._entrada_cola_activa()
        if not e:
            return
        m = wx.Menu()
        m_c = m.Append(wx.ID_ANY, _("Cancelar descarga"))
        m_r = m.Append(wx.ID_ANY, _("Reintentar descarga"))
        m_l = m.Append(wx.ID_ANY, _("Limpiar terminadas"))
        self.Bind(wx.EVT_MENU, lambda ev: self._cancelar_cola_sel(), m_c)
        self.Bind(wx.EVT_MENU, lambda ev: self._reintentar_cola_sel(), m_r)
        self.Bind(wx.EVT_MENU, lambda ev: self._limpiar_cola(), m_l)
        if e.error_msg:
            m_err = m.Append(wx.ID_ANY, _("Ver detalle del error..."))
            self.Bind(wx.EVT_MENU, lambda ev, msg=e.error_msg: mostrar_info(self, msg, _("Detalle de error")), m_err)
        self.PopupMenu(m)
        m.Destroy()

    # ------------------------------------------------------------------ utilidades y estado
    def _actualizar_estado_reproductor(self):
        txt = preview_player.estado_texto()
        self.lbl_repro.SetLabel(txt)
        self.SetStatusText(txt, 2)

    def _actualizar_menu_cuenta(self):
        menu = getattr(self, "_menu_cuenta", None)
        if not menu:
            return
        logged = bool(deezer_service.logged_in)
        if self._menu_cuenta_logged_in is logged:
            return
        self._menu_cuenta_logged_in = logged
        for item in list(menu.GetMenuItems()):
            menu.DestroyItem(item)
        if logged:
            menu.Append(self._id_menu_logout, _("&Cerrar sesión"))
        else:
            menu.Append(self._id_menu_arl, _("Iniciar sesión / Configurar cookie &ARL...\tCtrl+L"))
        menu.Append(self._id_menu_estado, _("&Ver estado de la cuenta"))

    def _actualizar_barra_estado(self):
        self._actualizar_menu_cuenta()
        u = deezer_service.resumen_cuenta()
        txt_cta = _("Cuenta: {0} ({1})").format(u["name"], u["quality"]) if u["logged_in"] else _("Cuenta: Sin sesión (Ctrl+L)")
        self.SetStatusText(txt_cta, 0)

        r = download_manager.resumen_estado()
        pausa = _(" [Pausada]") if download_manager.paused else ""
        txt_cola = _("Cola: {0} activas, {1} pendientes, {2} hechas{3}").format(
            r["activas"], r["pendientes"], r["completadas"], pausa
        )
        self.SetStatusText(txt_cola, 1)
        self.SetStatusText(preview_player.estado_texto(), 2)

    def _leer_estado_completo(self):
        self._actualizar_barra_estado()
        partes = [self.GetStatusBar().GetStatusText(i) for i in range(3)]
        speak(". ".join(p for p in partes if p), interrupt=True)

    def _enfocar_buscador(self):
        self.tree_nav.SelectItem(self._tree_items[0])
        self.book.ChangeSelection(0)
        self.txt_buscar.SetFocus()

    def _enfocar_principal_seccion(self):
        idx = self.book.GetSelection()
        if idx == 0:
            self.txt_buscar.SetFocus()
        elif idx == 1:
            self.txt_urls.SetFocus()
        elif idx == 2:
            self.lista_playlists.SetFocus()
        elif idx == 3:
            self.lista_favoritos.SetFocus()
        elif idx == 4:
            self.lista_spotify_favs.SetFocus()
        elif idx == 5:
            self.lista_spotify_playlists.SetFocus()
        else:
            self.lista_cola.SetFocus()

    def _enfocar_resultados(self):
        idx = self.book.GetSelection()
        if idx == 0:
            self.lista_busqueda.SetFocus()
        else:
            self._enfocar_principal_seccion()

    def _actualizar_seccion_actual(self):
        idx = self.book.GetSelection()
        if idx == 0:
            self._ejecutar_busqueda()
        elif idx == 2:
            self._cargar_playlists()
        elif idx == 3:
            self._cargar_favoritos()
        elif idx == 4:
            self._cargar_spotify_favoritos()
        elif idx == 5:
            self._cargar_spotify_playlists()
        elif idx == 6:
            self._actualizar_vista_cola()
            self._leer_estado_completo()
        else:
            speak(_("Vista actualizada."), interrupt=True)

    def _abrir_carpeta_descargas(self):
        ruta = config.get_deemix_settings().get("downloadLocation", "")
        if not ruta:
            return
        os.makedirs(ruta, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(ruta)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", ruta])
        else:
            subprocess.Popen(["xdg-open", ruta])

    def _copiar_texto(self, texto: str, aviso: str):
        if not texto:
            return
        if wx.TheClipboard.Open():
            try:
                wx.TheClipboard.SetData(wx.TextDataObject(texto))
                wx.TheClipboard.Flush()
            finally:
                wx.TheClipboard.Close()
        speak(aviso, interrupt=True)

    def _on_preferencias(self, event):
        dlg = PreferencesDialog(self)
        if dlg.ShowModal() == wx.ID_OK:
            self.slider_vol_main.SetValue(int(config.get("player", "volume", 80)))
        dlg.Destroy()
        self._actualizar_barra_estado()

    def _on_acerca(self, event):
        mostrar_info(
            self,
            f"{APP_NAME} v{APP_VERSION}\n\n"
            + _("Cliente accesible de Deezer basado en Python, wxPython y deemix.\n"
                "Diseñado para control completo por teclado con NVDA, JAWS, Narrador y VoiceOver.\n\n"
                "Desarrollado por: José Manuel Fernández Cortés\n"
                "(C) 2026 José Manuel Fernández Cortés"),
            _("Acerca de DeemixAccess"),
        )

    def _on_cerrar(self, event):
        r = download_manager.resumen_estado()
        if (r["activas"] + r["pendientes"]) > 0:
            resp = confirmar(
                self,
                _("Hay descargas activas o pendientes en la cola. ¿Seguro que deseas salir?"),
                _("Salir de DeemixAccess"),
            )
            if resp != wx.ID_YES:
                event.Veto()
                return
        self._timer_repro.Stop()
        preview_player.cerrar()
        download_manager.detener()
        event.Skip()
