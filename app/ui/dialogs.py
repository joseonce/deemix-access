# -*- coding: utf-8 -*-
"""Diálogos accesibles: inicio con ARL, pistas de álbum/playlist y visor de letras."""

import threading
import webbrowser
import wx

from app.core.config_manager import config
from app.core.speech import llamar_en_ui, notificar, speak
from app.services.deezer_service import bitrate_desde_clave, deezer_service, etiqueta_bitrate
from app.services.download_manager import download_manager
from app.services.preview_player import preview_player
from app.services.spotify_service import spotify_service
from app.ui.accessible_controls import (
    AccessibleListCtrl,
    AccessibleTextCtrl,
    habilitar_escape_cierre,
    mostrar_error,
    mostrar_info,
    vincular_atajos_reproductor,
)


class LoginArlDialog(wx.Dialog):
    """Diálogo accesible para introducir, verificar y guardar la cookie ARL de Deezer."""

    def __init__(self, parent):
        super().__init__(parent, title=_("Iniciar sesión con cookie ARL de Deezer"),
                         size=(600, 390), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
                         name=_("Diálogo de inicio de sesión ARL"))
        self._init_ui()
        self.CenterOnParent()
        habilitar_escape_cierre(self)

    def _init_ui(self):
        s = wx.BoxSizer(wx.VERTICAL)
        instrucciones = wx.StaticText(self, label=_(
            "Pega aquí el valor de tu cookie «arl» de deezer.com.\n"
            "Cómo obtenerla: inicia sesión en deezer.com en tu navegador, pulsa F12 → "
            "Aplicación (o Almacenamiento en Firefox) → Cookies → https://www.deezer.com → copia «arl»."
        ))
        instrucciones.Wrap(560)
        s.Add(instrucciones, 0, wx.ALL, 10)

        s.Add(wx.StaticText(self, label=_("Cookie &ARL:")), 0, wx.LEFT | wx.TOP, 10)
        actual = config.get_arl()
        self.txt_arl = AccessibleTextCtrl(
            self, value=actual, style=wx.TE_MULTILINE, size=(-1, 80),
            name=_("Cookie ARL"),
            ayuda_texto=_("Pega aquí la cadena alfanumérica de tu cookie ARL de Deezer. Se guardará de forma protegida en tu equipo.")
        )
        s.Add(self.txt_arl, 0, wx.EXPAND | wx.ALL, 10)

        fila_aux = wx.BoxSizer(wx.HORIZONTAL)
        b_pegar = wx.Button(self, label=_("&Pegar desde portapapeles"))
        b_pegar.SetHelpText(_("Pega automáticamente en el cuadro de ARL el texto que tengas copiado en el portapapeles."))
        b_pegar.Bind(wx.EVT_BUTTON, self._on_pegar)
        fila_aux.Add(b_pegar, 0, wx.ALL, 4)

        self.b_probar = wx.Button(self, label=_("&Comprobar ARL ahora"))
        self.b_probar.SetHelpText(_("Conecta con Deezer usando la cookie introducida y muestra tu usuario y calidad máxima disponible."))
        self.b_probar.Bind(wx.EVT_BUTTON, self._on_probar)
        fila_aux.Add(self.b_probar, 0, wx.ALL, 4)
        s.Add(fila_aux, 0, wx.LEFT | wx.RIGHT, 6)

        self.lbl_estado = wx.StaticText(self, label=self._texto_estado_actual())
        s.Add(self.lbl_estado, 0, wx.ALL, 10)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        btns.AddStretchSpacer()
        self.b_ok = wx.Button(self, wx.ID_OK, _("&Guardar e iniciar sesión"))
        self.b_ok.SetHelpText(_("Guarda la cookie ARL e inicia sesión en Deezer al instante."))
        self.b_ok.SetDefault()
        self.b_ok.Bind(wx.EVT_BUTTON, self._on_guardar)
        btns.Add(self.b_ok, 0, wx.ALL, 5)

        b_cancel = wx.Button(self, wx.ID_CANCEL, _("&Cancelar"))
        b_cancel.SetHelpText(_("Cierra esta ventana sin cambiar la cookie guardada."))
        btns.Add(b_cancel, 0, wx.ALL, 5)
        s.Add(btns, 0, wx.EXPAND | wx.ALL, 6)

        self.SetSizer(s)
        self.txt_arl.SetFocus()

    def _texto_estado_actual(self) -> str:
        res = deezer_service.resumen_cuenta()
        if res["logged_in"]:
            return _("Estado actual: conectado como {0} ({1})").format(res["name"], res["quality"])
        return _("Estado actual: sin sesión iniciada.")

    def _on_pegar(self, event):
        if wx.TheClipboard.Open():
            try:
                if wx.TheClipboard.IsSupported(wx.DataFormat(wx.DF_TEXT)):
                    do = wx.TextDataObject()
                    wx.TheClipboard.GetData(do)
                    self.txt_arl.SetValue(do.GetText().strip())
                    speak(_("ARL pegada desde el portapapeles."), interrupt=True)
            finally:
                wx.TheClipboard.Close()

    def _on_probar(self, event):
        arl = self.txt_arl.GetValue().strip()
        if not arl:
            mostrar_error(self, _("Introduce primero una cookie ARL."))
            return
        self.b_probar.Disable()
        speak(_("Comprobando cookie ARL en Deezer..."), interrupt=True)

        def _bg():
            res = deezer_service.login_arl(arl)
            llamar_en_ui(self._fin_prueba, res)

        threading.Thread(target=_bg, daemon=True).start()

    def _fin_prueba(self, res: dict):
        self.b_probar.Enable()
        if res.get("ok"):
            u = res["user"]
            msg = _("Conexión correcta: {0} — Calidad: {1}").format(u["name"], u["quality"])
            self.lbl_estado.SetLabel(msg)
            speak(msg, interrupt=True)
        else:
            msg = _("Error de acceso: {0}").format(res.get("error", _("ARL inválida")))
            self.lbl_estado.SetLabel(msg)
            mostrar_error(self, msg)

    def _on_guardar(self, event):
        arl = self.txt_arl.GetValue().strip()
        if not arl:
            mostrar_error(self, _("El campo ARL no puede estar vacío."))
            return
        self.b_ok.Disable()
        speak(_("Guardando ARL e iniciando sesión..."), interrupt=True)

        def _bg():
            res = deezer_service.login_arl(arl)
            llamar_en_ui(self._fin_guardar, arl, res)

        threading.Thread(target=_bg, daemon=True).start()

    def _fin_guardar(self, arl: str, res: dict):
        self.b_ok.Enable()
        config.set_arl(arl)
        if res.get("ok"):
            u = res["user"]
            speak(_("Sesión iniciada como {0} ({1}).").format(u["name"], u["quality"]), interrupt=True)
            self.EndModal(wx.ID_OK)
        else:
            mostrar_error(self, _("Cookie guardada, pero no se pudo iniciar sesión: {0}").format(res.get("error", "")))


class CollectionTracksDialog(wx.Dialog):
    """Muestra las canciones de un álbum, playlist o artista para escuchar o descargar."""

    def __init__(self, parent, item: dict):
        self.item = item
        titulo = _("{0} — {1}").format(item.get("title", ""), item.get("artist", ""))
        super().__init__(parent, title=titulo, size=(780, 520),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
                         name=_("Listado de canciones de la colección"))
        self.tracks = []
        self._init_ui()
        self.CenterOnParent()
        habilitar_escape_cierre(self)
        vincular_atajos_reproductor(self, on_play=self._reproducir_seleccion)
        self._cargar()

    def _init_ui(self):
        s = wx.BoxSizer(wx.VERTICAL)
        origen = "Spotify" if self.item.get("source") == "spotify" else "Deezer"
        self.lbl_info = wx.StaticText(self, label=_("Cargando pistas desde {0}...").format(origen))
        s.Add(self.lbl_info, 0, wx.ALL, 8)

        self.lista = AccessibleListCtrl(
            self, style=wx.LC_REPORT | wx.BORDER_SUNKEN,
            name=_("Pistas de la colección"),
            ayuda_texto=_("Lista de canciones. Flechas izquierda/derecha leen columna a columna, Espacio selecciona o deselecciona para descargar, Intro descarga la selección (o la pista enfocada) y Aplicaciones abre más opciones."),
            seleccionable=True,
            col_titulo=1,
        )
        self.lista.InsertColumn(0, _("#"), width=50)
        self.lista.InsertColumn(1, _("Título"), width=270)
        self.lista.InsertColumn(2, _("Artista"), width=180)
        self.lista.InsertColumn(3, _("Álbum"), width=180)
        self.lista.InsertColumn(4, _("Duración"), width=75)
        self.lista.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._descargar_seleccion())
        self.lista.Bind(wx.EVT_CONTEXT_MENU, self._on_menu_contextual)
        s.Add(self.lista, 1, wx.EXPAND | wx.ALL, 8)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_dl_all = wx.Button(self, label=_("Descargar &colección completa"))
        b_dl_all.SetHelpText(_("Añade a la cola de descargas el álbum, playlist o repertorio completo con la calidad configurada."))
        b_dl_all.Bind(wx.EVT_BUTTON, lambda e: self._descargar_coleccion())
        btns.Add(b_dl_all, 0, wx.ALL, 4)

        b_dl_sel = wx.Button(self, label=_("&Descargar seleccionada"))
        b_dl_sel.SetHelpText(_("Añade a la cola las pistas seleccionadas con Espacio (o la pista enfocada si no hay ninguna marcada)."))
        b_dl_sel.Bind(wx.EVT_BUTTON, lambda e: self._descargar_seleccion())
        btns.Add(b_dl_sel, 0, wx.ALL, 4)

        b_prev = wx.Button(self, label=_("&Vista previa"))
        b_prev.SetHelpText(_("Reproduce el adelanto de audio de 30 segundos de la pista enfocada."))
        b_prev.Bind(wx.EVT_BUTTON, lambda e: self._reproducir_seleccion())
        btns.Add(b_prev, 0, wx.ALL, 4)

        b_lyr = wx.Button(self, label=_("Ver &letra..."))
        b_lyr.SetHelpText(_("Consulta y muestra la letra (normal y sincronizada .lrc) de la pista seleccionada."))
        b_lyr.Bind(wx.EVT_BUTTON, lambda e: self._ver_letra())
        btns.Add(b_lyr, 0, wx.ALL, 4)

        btns.AddStretchSpacer()
        b_cerrar = wx.Button(self, wx.ID_CLOSE, _("&Cerrar"))
        b_cerrar.SetHelpText(_("Cierra esta lista de pistas y vuelve a la ventana principal."))
        b_cerrar.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        btns.Add(b_cerrar, 0, wx.ALL, 4)

        s.Add(btns, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(s)
        self.lista.SetFocus()

    def _cargar(self):
        def _bg():
            try:
                if self.item.get("source") == "spotify":
                    if self.item.get("tracks"):
                        pistas = list(self.item["tracks"])
                    else:
                        res = spotify_service.obtener_playlist_completa(self.item.get("link") or self.item.get("id", ""))
                        pl_meta = res.get("playlist") or {}
                        for k in ("id", "title", "artist", "link", "cover", "extra"):
                            if pl_meta.get(k):
                                self.item[k] = pl_meta[k]
                        pistas = res.get("tracks") or []
                else:
                    pistas = deezer_service.obtener_pistas_coleccion(self.item["type"], self.item["id"])
                llamar_en_ui(self._pintar, pistas, None)
            except Exception as e:
                llamar_en_ui(self._pintar, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar(self, pistas, err):
        if err:
            self.lbl_info.SetLabel(_("Error cargando pistas: {0}").format(err))
            mostrar_error(self, err)
            return
        if self.item.get("title"):
            self.SetTitle(_("{0} — {1}").format(self.item.get("title", ""), self.item.get("artist", "")))
        self.tracks = pistas
        self.lista.DeleteAllItems()
        for i, t in enumerate(pistas):
            self.lista.InsertItem(i, str(t.get("position", i + 1)))
            self.lista.SetItem(i, 1, t.get("title", ""))
            self.lista.SetItem(i, 2, t.get("artist", ""))
            self.lista.SetItem(i, 3, t.get("album", ""))
            self.lista.SetItem(i, 4, t.get("extra", ""))
        self.lbl_info.SetLabel(_("{0} pistas encontradas.").format(len(pistas)))
        if pistas:
            self.lista.Select(0)
            self.lista.Focus(0)
        speak(_("Cargadas {0} pistas.").format(len(pistas)), interrupt=False)

    def _indices_seleccionados(self):
        return [i for i in self.lista.obtener_indices_accion() if 0 <= i < len(self.tracks)]

    def _pista_activa(self):
        idx = self.lista.obtener_indice_activo()
        if 0 <= idx < len(self.tracks):
            return self.tracks[idx]
        return None

    def _reproducir_seleccion(self):
        t = self._pista_activa()
        if not t:
            return
        if t.get("source") == "spotify":
            preview_player.cargar_preview_url(
                t.get("preview", ""),
                t.get("title", ""),
                t.get("artist", ""),
                track_id=f"sp:{t.get('id', '')}",
                resolver_url_cb=lambda item=t: spotify_service.obtener_url_preview(item),
            )
        else:
            preview_player.cargar_preview_url(
                t.get("preview", ""),
                t.get("title", ""),
                t.get("artist", ""),
                track_id=t.get("id", ""),
            )

    def _descargar_seleccion(self):
        idxs = self._indices_seleccionados()
        if not idxs:
            speak(_("Selecciona al menos una pista."), interrupt=True)
            return
        items = [self.tracks[i] for i in idxs if 0 <= i < len(self.tracks)]
        n = download_manager.encolar_varios(items)
        notificar(_("Añadidas {0} pistas a la cola de descargas.").format(n), parent=self)

    def _descargar_coleccion(self):
        download_manager.encolar_enlace(
            self.item["link"],
            title=self.item.get("title", ""),
            artist=self.item.get("artist", ""),
            item_type=self.item.get("type", ""),
        )
        notificar(_("Colección añadida a la cola: {0}").format(self.item.get("title", "")), parent=self)

    def _ver_letra(self):
        t = self._pista_activa()
        if not t:
            return
        if t.get("source") == "spotify":
            speak(_("Buscando letra equivalente en Deezer..."), interrupt=True)

            def _bg():
                dz_t = deezer_service._buscar_pista_deezer_equivalente(t)
                llamar_en_ui(self._abrir_letra_resuelta, t, dz_t)

            threading.Thread(target=_bg, daemon=True).start()
            return
        dlg = LyricsDialog(self, t)
        dlg.ShowModal()
        dlg.Destroy()

    def _abrir_letra_resuelta(self, original: dict, dz_t):
        if not dz_t or not dz_t.get("id"):
            speak(_("No se encontró esta canción en Deezer para mostrar la letra."), interrupt=True)
            return
        mapped = {
            "id": str(dz_t["id"]),
            "title": original.get("title") or dz_t.get("title", ""),
            "artist": original.get("artist") or (dz_t.get("artist") or {}).get("name", ""),
        }
        dlg = LyricsDialog(self, mapped)
        dlg.ShowModal()
        dlg.Destroy()

    def _on_menu_contextual(self, event):
        t = self._pista_activa()
        if not t:
            return
        menu = wx.Menu()
        m_dl = menu.Append(wx.ID_ANY, _("Descargar pista(s) seleccionada(s)"))
        m_prev = menu.Append(wx.ID_ANY, _("Reproducir vista previa"))
        m_lyr = menu.Append(wx.ID_ANY, _("Ver letra..."))
        self.Bind(wx.EVT_MENU, lambda e: self._descargar_seleccion(), m_dl)
        self.Bind(wx.EVT_MENU, lambda e: self._reproducir_seleccion(), m_prev)
        self.Bind(wx.EVT_MENU, lambda e: self._ver_letra(), m_lyr)
        agregar_opciones_contextuales_artista_album(menu, self, t)
        lbl_web = _("Abrir en Spotify") if t.get("source") == "spotify" else _("Abrir en Deezer")
        m_web = menu.Append(wx.ID_ANY, lbl_web)
        self.Bind(wx.EVT_MENU, lambda e: webbrowser.open(t.get("link", "")), m_web)
        self.PopupMenu(menu)
        menu.Destroy()


def abrir_coleccion_contextual(parent, item: dict, modo: str):
    """Abre canciones del álbum, canciones del artista o álbumes del artista de un ítem."""
    if not item:
        return
    es_spotify = item.get("source") == "spotify"
    tipo = item.get("type", "")
    resuelto = None

    if modo == "album_tracks":
        if tipo == "album" and item.get("id") and not es_spotify:
            resuelto = item
        elif item.get("album_id"):
            aid = str(item["album_id"])
            resuelto = {
                "type": "album",
                "id": aid,
                "title": item.get("album", "") or item.get("title", ""),
                "artist": item.get("artist", ""),
                "link": f"https://www.deezer.com/album/{aid}",
            }
    elif modo in ("artist_tracks", "artist_albums"):
        if tipo == "artist" and item.get("id") and not es_spotify:
            resuelto = item
        elif item.get("artist_id"):
            arid = str(item["artist_id"])
            resuelto = {
                "type": "artist",
                "id": arid,
                "title": item.get("artist", ""),
                "artist": _("Artista"),
                "link": f"https://www.deezer.com/artist/{arid}",
            }

    def _mostrar(coleccion: dict):
        if not coleccion:
            speak(_("No se encontró ese álbum o artista en Deezer."), interrupt=True)
            return
        if modo == "artist_albums":
            dlg = ArtistAlbumsDialog(parent, coleccion)
        else:
            dlg = CollectionTracksDialog(parent, coleccion)
        dlg.ShowModal()
        dlg.Destroy()

    if resuelto is not None:
        _mostrar(resuelto)
        return

    objetivo = "album" if modo == "album_tracks" else "artist"
    speak(_("Consultando información en Deezer..."), interrupt=True)

    def _bg():
        try:
            col = deezer_service.resolver_coleccion_item(item, objetivo)
        except Exception:
            col = None
        llamar_en_ui(_mostrar, col)

    threading.Thread(target=_bg, daemon=True).start()


def agregar_opciones_contextuales_artista_album(menu: wx.Menu, window: wx.Window, item: dict):
    """Agrega al menú contextual opciones para listar canciones del álbum o del artista."""
    if not item:
        return
    tipo = item.get("type", "")
    if tipo == "track":
        m_alb = menu.Append(wx.ID_ANY, _("Ver canciones del álbum..."))
        m_art_t = menu.Append(wx.ID_ANY, _("Ver canciones del artista..."))
        m_art_a = menu.Append(wx.ID_ANY, _("Ver álbumes del artista..."))
        window.Bind(wx.EVT_MENU, lambda e, it=item: abrir_coleccion_contextual(window, it, "album_tracks"), m_alb)
        window.Bind(wx.EVT_MENU, lambda e, it=item: abrir_coleccion_contextual(window, it, "artist_tracks"), m_art_t)
        window.Bind(wx.EVT_MENU, lambda e, it=item: abrir_coleccion_contextual(window, it, "artist_albums"), m_art_a)
    elif tipo == "album":
        m_art_t = menu.Append(wx.ID_ANY, _("Ver canciones del artista..."))
        m_art_a = menu.Append(wx.ID_ANY, _("Ver álbumes del artista..."))
        window.Bind(wx.EVT_MENU, lambda e, it=item: abrir_coleccion_contextual(window, it, "artist_tracks"), m_art_t)
        window.Bind(wx.EVT_MENU, lambda e, it=item: abrir_coleccion_contextual(window, it, "artist_albums"), m_art_a)
    elif tipo == "artist":
        m_art_t = menu.Append(wx.ID_ANY, _("Ver canciones del artista..."))
        window.Bind(wx.EVT_MENU, lambda e, it=item: abrir_coleccion_contextual(window, it, "artist_tracks"), m_art_t)


class ArtistAlbumsDialog(wx.Dialog):
    """Muestra los álbumes de un artista para explorar sus pistas o descargarlos."""

    def __init__(self, parent, artist_item: dict):
        self.item = artist_item
        titulo = _("{0} — Álbumes").format(artist_item.get("title", ""))
        super().__init__(parent, title=titulo, size=(780, 520),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
                         name=_("Listado de álbumes del artista"))
        self.albums = []
        self._init_ui()
        self.CenterOnParent()
        habilitar_escape_cierre(self)
        vincular_atajos_reproductor(self)
        self._cargar()

    def _init_ui(self):
        s = wx.BoxSizer(wx.VERTICAL)
        self.lbl_info = wx.StaticText(self, label=_("Cargando álbumes del artista desde Deezer..."))
        s.Add(self.lbl_info, 0, wx.ALL, 8)

        self.lista = AccessibleListCtrl(
            self, style=wx.LC_REPORT | wx.BORDER_SUNKEN,
            name=_("Álbumes del artista"),
            ayuda_texto=_("Lista de álbumes del artista. Intro abre las canciones del álbum enfocado (o descarga los álbumes marcados con Espacio), Espacio selecciona o deselecciona álbumes y Aplicaciones abre más opciones."),
            seleccionable=True,
            col_titulo=0,
        )
        self.lista.InsertColumn(0, _("Título"), width=320)
        self.lista.InsertColumn(1, _("Tipo"), width=130)
        self.lista.InsertColumn(2, _("Fecha / Contenido"), width=160)
        self.lista.InsertColumn(3, _("Explícito"), width=80)
        self.lista.Bind(wx.EVT_LIST_ITEM_ACTIVATED, lambda e: self._activar_album())
        self.lista.Bind(wx.EVT_CONTEXT_MENU, self._on_menu_contextual)
        s.Add(self.lista, 1, wx.EXPAND | wx.ALL, 8)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_ver = wx.Button(self, label=_("Ver &canciones..."))
        b_ver.SetHelpText(_("Abre la lista de pistas del álbum enfocado para escuchar o descargar canciones sueltas."))
        b_ver.Bind(wx.EVT_BUTTON, lambda e: self._ver_canciones())
        btns.Add(b_ver, 0, wx.ALL, 4)

        b_dl_sel = wx.Button(self, label=_("&Descargar seleccionado(s)"))
        b_dl_sel.SetHelpText(_("Añade a la cola los álbumes seleccionados con Espacio (o el álbum enfocado si no hay ninguno marcado)."))
        b_dl_sel.Bind(wx.EVT_BUTTON, lambda e: self._descargar_seleccion())
        btns.Add(b_dl_sel, 0, wx.ALL, 4)

        b_dl_all = wx.Button(self, label=_("Descargar d&iscografía completa"))
        b_dl_all.SetHelpText(_("Añade a la cola toda la discografía del artista con la calidad configurada."))
        b_dl_all.Bind(wx.EVT_BUTTON, lambda e: self._descargar_discografia())
        btns.Add(b_dl_all, 0, wx.ALL, 4)

        btns.AddStretchSpacer()
        b_cerrar = wx.Button(self, wx.ID_CLOSE, _("&Cerrar"))
        b_cerrar.SetHelpText(_("Cierra la lista de álbumes y vuelve a la ventana anterior."))
        b_cerrar.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        btns.Add(b_cerrar, 0, wx.ALL, 4)

        s.Add(btns, 0, wx.EXPAND | wx.ALL, 6)
        self.SetSizer(s)
        self.lista.SetFocus()

    def _cargar(self):
        def _bg():
            try:
                albumes = deezer_service.obtener_albumes_artista(
                    self.item["id"],
                    artist_name=self.item.get("title", ""),
                )
                llamar_en_ui(self._pintar, albumes, None)
            except Exception as e:
                llamar_en_ui(self._pintar, [], str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _pintar(self, albumes, err):
        if err:
            self.lbl_info.SetLabel(_("Error cargando álbumes: {0}").format(err))
            mostrar_error(self, err)
            return
        self.albums = albumes
        self.lista.DeleteAllItems()
        for i, alb in enumerate(albumes):
            self.lista.InsertItem(i, alb.get("title", ""))
            self.lista.SetItem(i, 1, alb.get("album", ""))
            self.lista.SetItem(i, 2, alb.get("extra", ""))
            self.lista.SetItem(i, 3, alb.get("explicit", ""))
        self.lbl_info.SetLabel(_("{0} álbumes encontrados.").format(len(albumes)))
        if albumes:
            self.lista.Select(0)
            self.lista.Focus(0)
        speak(_("Cargados {0} álbumes.").format(len(albumes)), interrupt=False)

    def _album_activo(self):
        idx = self.lista.obtener_indice_activo()
        if 0 <= idx < len(self.albums):
            return self.albums[idx]
        return None

    def _activar_album(self):
        if self.lista.obtener_indices_marcados():
            self._descargar_seleccion()
        else:
            self._ver_canciones()

    def _ver_canciones(self):
        alb = self._album_activo()
        if not alb:
            return
        dlg = CollectionTracksDialog(self, alb)
        dlg.ShowModal()
        dlg.Destroy()

    def _descargar_seleccion(self):
        idxs = [i for i in self.lista.obtener_indices_accion() if 0 <= i < len(self.albums)]
        if not idxs:
            speak(_("Selecciona al menos un álbum."), interrupt=True)
            return
        items = [self.albums[i] for i in idxs]
        n = download_manager.encolar_varios(items)
        notificar(_("Añadidos {0} álbumes a la cola de descargas.").format(n), parent=self)

    def _descargar_discografia(self):
        download_manager.encolar_enlace(
            self.item["link"],
            title=self.item.get("title", ""),
            artist=_("Artista"),
            item_type="artist",
        )
        notificar(_("Discografía añadida a la cola: {0}").format(self.item.get("title", "")), parent=self)

    def _on_menu_contextual(self, event):
        alb = self._album_activo()
        if not alb:
            return
        menu = wx.Menu()
        m_ver = menu.Append(wx.ID_ANY, _("Ver canciones..."))
        m_dl = menu.Append(wx.ID_ANY, _("Descargar álbum(es) seleccionado(s)"))
        m_web = menu.Append(wx.ID_ANY, _("Abrir en Deezer"))
        self.Bind(wx.EVT_MENU, lambda e: self._ver_canciones(), m_ver)
        self.Bind(wx.EVT_MENU, lambda e: self._descargar_seleccion(), m_dl)
        self.Bind(wx.EVT_MENU, lambda e: webbrowser.open(alb.get("link", "")), m_web)
        self.PopupMenu(menu)
        menu.Destroy()


class LyricsDialog(wx.Dialog):
    """Visor accesible de letra normal y sincronizada (.lrc) de una canción."""

    def __init__(self, parent, track: dict):
        self.track = track
        super().__init__(parent, title=_("Letra: {0} - {1}").format(track.get("artist", ""), track.get("title", "")),
                         size=(600, 500), style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
                         name=_("Visor de letras"))
        self._data = {"plain": "", "lrc": ""}
        self._init_ui()
        self.CenterOnParent()
        habilitar_escape_cierre(self)
        vincular_atajos_reproductor(self)
        self._cargar()

    def _init_ui(self):
        s = wx.BoxSizer(wx.VERTICAL)
        self.cb_lrc = wx.CheckBox(self, label=_("Mostrar marcas de tiempo sincronizadas (.&lrc)"))
        self.cb_lrc.SetHelpText(_("Alterna entre la letra limpia para leer y el formato .lrc con marcas de tiempo para reproductores."))
        self.cb_lrc.Bind(wx.EVT_CHECKBOX, lambda e: self._refrescar_texto())
        s.Add(self.cb_lrc, 0, wx.ALL, 8)

        self.txt = AccessibleTextCtrl(
            self, value=_("Consultando letra en Deezer..."),
            style=wx.TE_MULTILINE | wx.TE_READONLY,
            name=_("Texto de la letra"),
            ayuda_texto=_("Cuadro de lectura con la letra de la canción. Usa las flechas para leer o Ctrl+A y Ctrl+C para copiar.")
        )
        s.Add(self.txt, 1, wx.EXPAND | wx.ALL, 8)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        b_copy = wx.Button(self, label=_("&Copiar letra"))
        b_copy.SetHelpText(_("Copia al portapapeles la letra mostrada actualmente."))
        b_copy.Bind(wx.EVT_BUTTON, self._on_copiar)
        btns.Add(b_copy, 0, wx.ALL, 5)
        btns.AddStretchSpacer()
        b_close = wx.Button(self, wx.ID_CLOSE, _("&Cerrar"))
        b_close.SetHelpText(_("Cierra el visor de letras."))
        b_close.Bind(wx.EVT_BUTTON, lambda e: self.EndModal(wx.ID_CLOSE))
        btns.Add(b_close, 0, wx.ALL, 5)
        s.Add(btns, 0, wx.EXPAND | wx.ALL, 4)

        self.SetSizer(s)
        self.txt.SetFocus()

    def _cargar(self):
        def _bg():
            try:
                res = deezer_service.obtener_letra(self.track["id"])
                llamar_en_ui(self._mostrar, res, None)
            except Exception as e:
                llamar_en_ui(self._mostrar, None, str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _mostrar(self, res, err):
        if err:
            self.txt.SetValue(_("No se pudo obtener la letra: {0}").format(err))
            return
        self._data = res or {}
        if not self._data.get("plain") and not self._data.get("lrc"):
            self.txt.SetValue(_("Esta canción no tiene letra registrada en Deezer."))
            return
        self._refrescar_texto()

    def _refrescar_texto(self):
        if self.cb_lrc.GetValue() and self._data.get("lrc"):
            texto = self._data["lrc"]
        else:
            texto = self._data.get("plain") or self._data.get("lrc") or ""
        if self._data.get("writers"):
            texto += f"\n\nCompositores: {self._data['writers']}"
        self.txt.SetValue(texto)

    def _on_copiar(self, event):
        val = self.txt.GetValue()
        if not val:
            return
        if wx.TheClipboard.Open():
            try:
                wx.TheClipboard.SetData(wx.TextDataObject(val))
                wx.TheClipboard.Flush()
            finally:
                wx.TheClipboard.Close()
        speak(_("Letra copiada al portapapeles."), interrupt=True)
