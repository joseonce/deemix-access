# -*- coding: utf-8 -*-
"""Diálogo de Preferencias accesible organizado con árbol de secciones y Simplebook."""

import threading
import webbrowser
import wx
from deezer import TrackFormats
from deemix.settings import OverwriteOption

from app.core.config_manager import config
from app.core.speech import llamar_en_ui, speak
from app.ui.accessible_controls import AccessibleBook, AccessibleSlider, AccessibleTextCtrl, habilitar_escape_cierre, mostrar_error
from app.ui.dialogs import LoginArlDialog


class PreferencesDialog(wx.Dialog):
    """Configuración accesible para calidad, carpetas/plantillas, etiquetas, cuenta y accesibilidad."""

    _CALIDADES = [
        (str(TrackFormats.FLAC), _("FLAC sin pérdida (1411 kbps, requiere cuenta HiFi)")),
        (str(TrackFormats.MP3_320), _("MP3 Alta calidad (320 kbps, requiere cuenta Premium/HiFi)")),
        (str(TrackFormats.MP3_128), _("MP3 Estándar (128 kbps)")),
    ]
    _SOBREESCRITURA = [
        (OverwriteOption.DONT_OVERWRITE, _("No sobrescribir archivos existentes")),
        (OverwriteOption.OVERWRITE, _("Sobrescribir archivo completo")),
        (OverwriteOption.ONLY_TAGS, _("Actualizar solo etiquetas ID3/FLAC")),
        (OverwriteOption.KEEP_BOTH, _("Conservar ambos archivos")),
    ]
    _PRESETS_PLANTILLA = [
        (_("Estándar (Artista - Título)"), "%artist% - %title%", "%tracknumber% - %title%", "%position% - %artist% - %title%"),
        (_("Numerado con artista (%tracknumber% - %artist% - %title%)"), "%artist% - %title%", "%tracknumber% - %artist% - %title%", "%position% - %artist% - %title%"),
        (_("Solo título en álbum (%title%)"), "%artist% - %title%", "%title%", "%position% - %title%"),
    ]

    def __init__(self, parent):
        super().__init__(parent, title=_("Preferencias de DeemixAccess"), size=(760, 560),
                         style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
                         name=_("Diálogo de preferencias"))
        self._deemix = config.get_deemix_settings()
        self._init_ui()
        self.CenterOnParent()
        habilitar_escape_cierre(self)

    def _init_ui(self):
        root = wx.BoxSizer(wx.VERTICAL)
        cont = wx.BoxSizer(wx.HORIZONTAL)

        self.tree_cfg = wx.TreeCtrl(
            self,
            style=wx.TR_HAS_BUTTONS | wx.TR_HIDE_ROOT | wx.TR_LINES_AT_ROOT | wx.TR_SINGLE | wx.TR_FULL_ROW_HIGHLIGHT,
            size=(220, -1), name=_("Secciones de preferencias")
        )
        self.tree_cfg.SetHelpText(_("Árbol de secciones de configuración. Usa flechas arriba y abajo para elegir sección y Tab para editar sus opciones."))
        self.book = AccessibleBook(self, name=_("Opciones de la sección"))

        secciones = [
            (_("Descargas y Calidad"), self._panel_descargas),
            (_("Carpetas y Plantillas"), self._panel_plantillas),
            (_("Etiquetas y Letras"), self._panel_etiquetas),
            (_("Accesibilidad y Audio"), self._panel_accesibilidad),
            (_("Cuenta y ARL"), self._panel_cuenta),
            (_("Spotify"), self._panel_spotify),
        ]

        raiz = self.tree_cfg.AddRoot("root")
        primer = None
        for idx, (titulo, constructor) in enumerate(secciones):
            panel = constructor(self.book)
            self.book.AddPage(panel, titulo)
            item = self.tree_cfg.AppendItem(raiz, titulo, data=idx)
            if primer is None:
                primer = item

        if primer:
            self.tree_cfg.SelectItem(primer)
        self.tree_cfg.Bind(wx.EVT_TREE_SEL_CHANGED, self._on_tree_sel)

        cont.Add(self.tree_cfg, 0, wx.EXPAND | wx.ALL, 6)
        cont.Add(self.book, 1, wx.EXPAND | wx.ALL, 6)
        root.Add(cont, 1, wx.EXPAND | wx.ALL, 4)

        btns = wx.BoxSizer(wx.HORIZONTAL)
        btns.AddStretchSpacer()
        self.btn_guardar = wx.Button(self, wx.ID_OK, _("&Guardar"))
        self.btn_guardar.SetHelpText(_("Guarda todas las preferencias de descargas, plantillas y accesibilidad."))
        self.btn_guardar.SetDefault()
        self.btn_guardar.Bind(wx.EVT_BUTTON, self._on_guardar)
        btns.Add(self.btn_guardar, 0, wx.ALL, 5)

        self.btn_cancelar = wx.Button(self, wx.ID_CANCEL, _("&Cancelar"))
        self.btn_cancelar.SetHelpText(_("Cierra las preferencias descartando los cambios no guardados."))
        btns.Add(self.btn_cancelar, 0, wx.ALL, 5)
        root.Add(btns, 0, wx.EXPAND | wx.ALL, 6)

        self.SetSizer(root)
        self.tree_cfg.SetFocus()

    def _on_tree_sel(self, event):
        if not self or self.IsBeingDeleted() or not getattr(self, "tree_cfg", None):
            return
        try:
            it = event.GetItem()
            if it.IsOk():
                idx = self.tree_cfg.GetItemData(it)
                if isinstance(idx, int) and 0 <= idx < self.book.GetPageCount():
                    self.book.ChangeSelection(idx)
        except RuntimeError:
            return

    # ------------------------------------------------------------------ paneles
    def _panel_descargas(self, parent) -> wx.Panel:
        p = wx.ScrolledWindow(parent)
        p.SetScrollRate(0, 10)
        s = wx.BoxSizer(wx.VERTICAL)

        s.Add(wx.StaticText(p, label=_("Carpeta de &descargas:")), 0, wx.ALL, 5)
        fila_dir = wx.BoxSizer(wx.HORIZONTAL)
        self.txt_dir = AccessibleTextCtrl(
            p, value=str(self._deemix.get("downloadLocation", "")),
            name=_("Carpeta de descargas"),
            ayuda_texto=_("Ruta del disco donde se guardarán las canciones, álbumes y carátulas descargadas.")
        )
        fila_dir.Add(self.txt_dir, 1, wx.RIGHT, 6)
        b_dir = wx.Button(p, label=_("&Examinar..."))
        b_dir.SetHelpText(_("Abre un selector de carpetas del sistema para elegir dónde guardar tu música."))
        b_dir.Bind(wx.EVT_BUTTON, self._on_elegir_carpeta)
        fila_dir.Add(b_dir, 0)
        s.Add(fila_dir, 0, wx.EXPAND | wx.ALL, 5)

        s.Add(wx.StaticText(p, label=_("Calidad de audio predeterminada:")), 0, wx.ALL, 5)
        self.ch_calidad = wx.Choice(p, choices=[etq for _k, etq in self._CALIDADES], name=_("Calidad de audio"))
        self.ch_calidad.SetHelpText(_("Formato y bitrate preferido al descargar. Si tu cuenta no tiene acceso a FLAC o 320 kbps, puedes activar la reducción automática abajo."))
        actual_q = str(self._deemix.get("maxBitrate", str(TrackFormats.MP3_320)))
        idx_q = next((i for i, (k, _e) in enumerate(self._CALIDADES) if k == actual_q), 1)
        self.ch_calidad.SetSelection(idx_q)
        s.Add(self.ch_calidad, 0, wx.EXPAND | wx.ALL, 5)

        self.cb_fallback_q = wx.CheckBox(p, label=_("Usar calidad inferior si no está disponible en la cuenta o pista"),
                                         name=_("Permitir calidad inferior automática"))
        self.cb_fallback_q.SetValue(bool(self._deemix.get("fallbackBitrate", True)))
        self.cb_fallback_q.SetHelpText(_("Si una canción no existe en FLAC o 320 kbps, descarga automáticamente en el mejor formato disponible."))
        s.Add(self.cb_fallback_q, 0, wx.ALL, 6)

        self.cb_fallback_search = wx.CheckBox(p, label=_("Buscar pista alternativa si la original no está disponible en tu país"),
                                              name=_("Buscar alternativa por región"))
        self.cb_fallback_search.SetValue(bool(self._deemix.get("fallbackSearch", True)))
        self.cb_fallback_search.SetHelpText(_("Intenta localizar la misma canción en otro lanzamiento si está bloqueada en tu región."))
        s.Add(self.cb_fallback_search, 0, wx.ALL, 6)

        s.Add(wx.StaticText(p, label=_("Si el archivo ya existe:")), 0, wx.ALL, 5)
        self.ch_overwrite = wx.Choice(p, choices=[etq for _k, etq in self._SOBREESCRITURA], name=_("Política de sobrescritura"))
        self.ch_overwrite.SetHelpText(_("Define qué hacer cuando ya existe una canción con el mismo nombre en la carpeta de destino."))
        actual_ov = self._deemix.get("overwriteFile", OverwriteOption.DONT_OVERWRITE)
        idx_ov = next((i for i, (k, _e) in enumerate(self._SOBREESCRITURA) if k == actual_ov), 0)
        self.ch_overwrite.SetSelection(idx_ov)
        s.Add(self.ch_overwrite, 0, wx.EXPAND | wx.ALL, 5)

        s.Add(wx.StaticText(p, label=_("Pistas simultáneas por descarga (concurrencia):")), 0, wx.ALL, 5)
        self.spin_conc = wx.SpinCtrl(p, min=1, max=6, initial=int(self._deemix.get("queueConcurrency", 3)),
                                     name=_("Concurrencia de pistas"))
        self.spin_conc.SetHelpText(_("Número de canciones que deemix descarga a la vez dentro de un mismo álbum o playlist."))
        s.Add(self.spin_conc, 0, wx.ALL, 5)

        p.SetSizer(s)
        return p

    def _on_elegir_carpeta(self, event):
        dlg = wx.DirDialog(self, _("Elige la carpeta donde guardar las descargas"), defaultPath=self.txt_dir.GetValue())
        if dlg.ShowModal() == wx.ID_OK:
            self.txt_dir.SetValue(dlg.GetPath())
        dlg.Destroy()

    def _panel_plantillas(self, parent) -> wx.Panel:
        p = wx.ScrolledWindow(parent)
        p.SetScrollRate(0, 10)
        s = wx.BoxSizer(wx.VERTICAL)

        s.Add(wx.StaticText(p, label=_("Modelo rápido de nombres:")), 0, wx.ALL, 5)
        self.ch_preset_tpl = wx.Choice(p, choices=[x[0] for x in self._PRESETS_PLANTILLA], name=_("Modelo rápido de plantilla"))
        self.ch_preset_tpl.SetHelpText(_("Rellena automáticamente los cuadros de plantilla con un esquema habitual."))
        self.ch_preset_tpl.Bind(wx.EVT_CHOICE, self._on_aplicar_preset_tpl)
        s.Add(self.ch_preset_tpl, 0, wx.EXPAND | wx.ALL, 5)

        self.cb_artist_dir = wx.CheckBox(p, label=_("Crear subcarpeta por artista"))
        self.cb_artist_dir.SetValue(bool(self._deemix.get("createArtistFolder", False)))
        self.cb_artist_dir.SetHelpText(_("Organiza los álbumes dentro de una carpeta con el nombre del artista."))
        s.Add(self.cb_artist_dir, 0, wx.ALL, 5)

        self.cb_album_dir = wx.CheckBox(p, label=_("Crear subcarpeta por álbum"))
        self.cb_album_dir.SetValue(bool(self._deemix.get("createAlbumFolder", True)))
        self.cb_album_dir.SetHelpText(_("Crea una carpeta propia para cada álbum descargado."))
        s.Add(self.cb_album_dir, 0, wx.ALL, 5)

        self.cb_playlist_dir = wx.CheckBox(p, label=_("Crear subcarpeta por playlist"))
        self.cb_playlist_dir.SetValue(bool(self._deemix.get("createPlaylistFolder", True)))
        self.cb_playlist_dir.SetHelpText(_("Guarda las pistas de cada playlist dentro de una carpeta con el nombre de la lista."))
        s.Add(self.cb_playlist_dir, 0, wx.ALL, 5)

        self.cb_cd_dir = wx.CheckBox(p, label=_("Crear subcarpeta por disco (CD1, CD2...) en álbumes multidisco"))
        self.cb_cd_dir.SetValue(bool(self._deemix.get("createCDFolder", True)))
        self.cb_cd_dir.SetHelpText(_("Separa en carpetas CD1, CD2... los álbumes que tienen más de un disco."))
        s.Add(self.cb_cd_dir, 0, wx.ALL, 5)

        self.cb_pad_tracks = wx.CheckBox(p, label=_("Completar números de pista con ceros (01, 02...)"))
        self.cb_pad_tracks.SetValue(bool(self._deemix.get("padTracks", True)))
        self.cb_pad_tracks.SetHelpText(_("Mantiene el orden alfabético correcto añadiendo ceros delante del número de pista."))
        s.Add(self.cb_pad_tracks, 0, wx.ALL, 5)

        s.Add(wx.StaticText(p, label=_("Variables disponibles: %title%, %artist%, %album%, %tracknumber%, %position%, %year%, %discnumber%")), 0, wx.ALL, 5)

        s.Add(wx.StaticText(p, label=_("Plantilla de pista suelta:")), 0, wx.ALL, 4)
        self.txt_tpl_track = AccessibleTextCtrl(p, value=str(self._deemix.get("tracknameTemplate", "%artist% - %title%")),
                                                  name=_("Plantilla de pista suelta"),
                                                  ayuda_texto=_("Nombre de archivo al descargar una canción individual."))
        s.Add(self.txt_tpl_track, 0, wx.EXPAND | wx.ALL, 4)

        s.Add(wx.StaticText(p, label=_("Plantilla de pista dentro de álbum:")), 0, wx.ALL, 4)
        self.txt_tpl_album_track = AccessibleTextCtrl(p, value=str(self._deemix.get("albumTracknameTemplate", "%tracknumber% - %title%")),
                                                        name=_("Plantilla de pista de álbum"),
                                                        ayuda_texto=_("Nombre de archivo de cada canción dentro de un álbum."))
        s.Add(self.txt_tpl_album_track, 0, wx.EXPAND | wx.ALL, 4)

        s.Add(wx.StaticText(p, label=_("Plantilla de carpeta de álbum:")), 0, wx.ALL, 4)
        self.txt_tpl_album_dir = AccessibleTextCtrl(p, value=str(self._deemix.get("albumNameTemplate", "%artist% - %album%")),
                                                      name=_("Plantilla de carpeta de álbum"),
                                                      ayuda_texto=_("Nombre de la carpeta creada para cada álbum."))
        s.Add(self.txt_tpl_album_dir, 0, wx.EXPAND | wx.ALL, 4)

        s.Add(wx.StaticText(p, label=_("Plantilla de pista en playlist:")), 0, wx.ALL, 4)
        self.txt_tpl_pl_track = AccessibleTextCtrl(p, value=str(self._deemix.get("playlistTracknameTemplate", "%position% - %artist% - %title%")),
                                                     name=_("Plantilla de pista en playlist"),
                                                     ayuda_texto=_("Nombre de archivo de cada pista dentro de una playlist."))
        s.Add(self.txt_tpl_pl_track, 0, wx.EXPAND | wx.ALL, 4)

        p.SetSizer(s)
        return p

    def _on_aplicar_preset_tpl(self, event):
        idx = self.ch_preset_tpl.GetSelection()
        if 0 <= idx < len(self._PRESETS_PLANTILLA):
            _n, t_single, t_alb, t_pl = self._PRESETS_PLANTILLA[idx]
            self.txt_tpl_track.SetValue(t_single)
            self.txt_tpl_album_track.SetValue(t_alb)
            self.txt_tpl_pl_track.SetValue(t_pl)
            speak(_("Modelo aplicado a las plantillas."), interrupt=True)

    def _panel_etiquetas(self, parent) -> wx.Panel:
        p = wx.ScrolledWindow(parent)
        p.SetScrollRate(0, 10)
        s = wx.BoxSizer(wx.VERTICAL)
        tags = self._deemix.get("tags", {})

        self.cb_embed_cover = wx.CheckBox(p, label=_("Incrustar carátula en los archivos MP3 / FLAC"))
        self.cb_embed_cover.SetValue(bool(tags.get("cover", True)))
        self.cb_embed_cover.SetHelpText(_("Guarda la imagen de portada dentro de las etiquetas de cada archivo de audio."))
        s.Add(self.cb_embed_cover, 0, wx.ALL, 6)

        self.cb_save_cover = wx.CheckBox(p, label=_("Guardar archivo de carátula local (cover.jpg) en la carpeta"))
        self.cb_save_cover.SetValue(bool(self._deemix.get("saveArtwork", True)))
        self.cb_save_cover.SetHelpText(_("Descarga además un archivo cover.jpg independiente en la carpeta del álbum."))
        s.Add(self.cb_save_cover, 0, wx.ALL, 6)

        self.cb_synced_lyrics = wx.CheckBox(p, label=_("Guardar archivos de letras sincronizadas (.lrc)"))
        self.cb_synced_lyrics.SetValue(bool(self._deemix.get("syncedLyrics", True)))
        self.cb_synced_lyrics.SetHelpText(_("Crea un archivo .lrc junto a cada canción cuando Deezer dispone de letra sincronizada."))
        s.Add(self.cb_synced_lyrics, 0, wx.ALL, 6)

        self.cb_tag_lyrics = wx.CheckBox(p, label=_("Incrustar letra dentro de las etiquetas del archivo"))
        self.cb_tag_lyrics.SetValue(bool(tags.get("lyrics", False)))
        self.cb_tag_lyrics.SetHelpText(_("Añade la letra de la canción en los metadatos internos USLT/LYRICS del archivo."))
        s.Add(self.cb_tag_lyrics, 0, wx.ALL, 6)

        self.cb_m3u8 = wx.CheckBox(p, label=_("Generar archivo de lista de reproducción (.m3u8)"))
        self.cb_m3u8.SetValue(bool(self._deemix.get("createM3U8File", False)))
        self.cb_m3u8.SetHelpText(_("Crea una lista .m3u8 reproducible automáticamente en Foobar2000, VLC o Winamp."))
        s.Add(self.cb_m3u8, 0, wx.ALL, 6)

        self.cb_replaygain = wx.CheckBox(p, label=_("Incluir etiqueta ReplayGain (nivelación de volumen)"))
        self.cb_replaygain.SetValue(bool(tags.get("replayGain", False)))
        self.cb_replaygain.SetHelpText(_("Guarda el valor ReplayGain de Deezer en los metadatos para igualar el volumen entre pistas."))
        s.Add(self.cb_replaygain, 0, wx.ALL, 6)

        p.SetSizer(s)
        return p

    def _panel_accesibilidad(self, parent) -> wx.Panel:
        p = wx.ScrolledWindow(parent)
        p.SetScrollRate(0, 10)
        s = wx.BoxSizer(wx.VERTICAL)

        self.cb_speech = wx.CheckBox(p, label=_("Habilitar anuncios hablados con el lector de pantalla"))
        self.cb_speech.SetValue(bool(config.get("accessibility", "speech_announcements", True)))
        self.cb_speech.SetHelpText(_("Permite que la aplicación verbalice progreso de descargas, vistas previas y avisos."))
        s.Add(self.cb_speech, 0, wx.ALL, 6)

        self.cb_braille = wx.CheckBox(p, label=_("Enviar anuncios también a la línea braille"))
        self.cb_braille.SetValue(bool(config.get("accessibility", "braille_announcements", True)))
        self.cb_braille.SetHelpText(_("Muestra los mensajes hablados también en la pantalla braille conectada."))
        s.Add(self.cb_braille, 0, wx.ALL, 6)

        s.Add(wx.StaticText(p, label=_("Anuncios hablados de progreso durante las descargas:")), 0, wx.ALL, 5)
        self._prog_opts = [(25, _("Cada 25% (inicio, 25%, 50%, 75% y final)")),
                           (50, _("Cada 50% (inicio, 50% y final)")),
                           (0, _("Solo inicio, final y errores")),
                           (-1, _("Silencioso (sin avisos de descarga)"))]
        self.ch_prog = wx.Choice(p, choices=[e for _v, e in self._prog_opts], name=_("Frecuencia de anuncios de descarga"))
        self.ch_prog.SetHelpText(_("Elige con qué frecuencia se anuncia por voz el avance de las descargas."))
        act_p = int(config.get("accessibility", "progress_step", 25))
        idx_p = next((i for i, (v, _e) in enumerate(self._prog_opts) if v == act_p), 0)
        self.ch_prog.SetSelection(idx_p)
        s.Add(self.ch_prog, 0, wx.EXPAND | wx.ALL, 5)

        s.Add(wx.StaticText(p, label=_("Volumen del reproductor de vistas previas (%):")), 0, wx.ALL, 5)
        self.slider_vol = AccessibleSlider(
            p, value=int(config.get("player", "volume", 80)), minValue=0, maxValue=100,
            name=_("Volumen de vistas previas"), unidad="%",
            ayuda_texto=_("Ajusta el volumen de reproducción de las vistas previas de 30 segundos.")
        )
        s.Add(self.slider_vol, 0, wx.EXPAND | wx.ALL, 5)

        self.cb_col_row = wx.CheckBox(p, label=_("Al navegar columnas en listas, decir número de fila"))
        self.cb_col_row.SetValue(bool(config.get("accessibility", "colnav_row_num", True)))
        self.cb_col_row.SetHelpText(_("Incluye «Fila X» al moverte con flechas izquierda y derecha por las columnas de una lista."))
        s.Add(self.cb_col_row, 0, wx.ALL, 5)

        self.cb_col_hdr = wx.CheckBox(p, label=_("Al navegar columnas en listas, decir nombre de columna"))
        self.cb_col_hdr.SetValue(bool(config.get("accessibility", "colnav_col_header", True)))
        self.cb_col_hdr.SetHelpText(_("Incluye el encabezado de la columna (Título, Artista, Estado...) al navegar horizontalmente."))
        s.Add(self.cb_col_hdr, 0, wx.ALL, 5)

        p.SetSizer(s)
        return p

    def _panel_cuenta(self, parent) -> wx.Panel:
        p = wx.Panel(parent)
        s = wx.BoxSizer(wx.VERTICAL)
        s.Add(wx.StaticText(p, label=_(
            "Tu sesión de Deezer se autentica mediante tu cookie ARL personal.\n"
            "Puedes actualizarla o comprobar la calidad disponible de tu cuenta desde aquí."
        )), 0, wx.ALL, 10)

        b_arl = wx.Button(p, label=_("Configurar o comprobar cookie &ARL..."))
        b_arl.SetHelpText(_("Abre la ventana de inicio de sesión para pegar o verificar tu cookie ARL de Deezer."))
        b_arl.Bind(wx.EVT_BUTTON, lambda e: self._abrir_login())
        s.Add(b_arl, 0, wx.ALL, 10)
        p.SetSizer(s)
        return p

    def _abrir_login(self):
        dlg = LoginArlDialog(self)
        dlg.ShowModal()
        dlg.Destroy()

    def _panel_spotify(self, parent) -> wx.Panel:
        p = wx.ScrolledWindow(parent)
        p.SetScrollRate(0, 10)
        s = wx.BoxSizer(wx.VERTICAL)
        sp_cfg = config.get_spotify_settings()

        intro = wx.StaticText(p, label=_(
            "Para descargar enlaces de Spotify y ver tus favoritos, introduce tus credenciales de "
            "Spotify for Developers (consulta el Manual con F1 para ver los pasos exactos)."
        ))
        intro.Wrap(490)
        s.Add(intro, 0, wx.ALL, 8)

        s.Add(wx.StaticText(p, label=_("Spotify Client &ID:")), 0, wx.LEFT | wx.TOP, 8)
        self.txt_sp_id = AccessibleTextCtrl(
            p,
            value=sp_cfg.get("clientId", ""),
            name=_("Spotify Client ID"),
            ayuda_texto=_("Pega aquí el Client ID de tu aplicación en Spotify for Developers."),
        )
        s.Add(self.txt_sp_id, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        s.Add(wx.StaticText(p, label=_("Spotify Client &Secret:")), 0, wx.LEFT | wx.TOP, 4)
        self.txt_sp_secret = AccessibleTextCtrl(
            p,
            value=sp_cfg.get("clientSecret", ""),
            name=_("Spotify Client Secret"),
            ayuda_texto=_("Pega aquí el Client Secret de tu aplicación en Spotify for Developers."),
        )
        s.Add(self.txt_sp_secret, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        s.Add(wx.StaticText(p, label=_("Redirect &URI (debe coincidir con Spotify for Developers):")), 0, wx.LEFT | wx.TOP, 4)
        self.txt_sp_redirect = AccessibleTextCtrl(
            p,
            value=sp_cfg.get("redirectUri", "http://127.0.0.1:8888/callback"),
            name=_("Redirect URI de Spotify"),
            ayuda_texto=_("Dirección de retorno configurada en tu app de Spotify for Developers (por defecto http://127.0.0.1:8888/callback; no uses localhost)."),
        )
        s.Add(self.txt_sp_redirect, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        self.cb_sp_fallback = wx.CheckBox(
            p,
            label=_("Buscar por artista y título si la pista no coincide por código ISRC"),
        )
        self.cb_sp_fallback.SetValue(bool(sp_cfg.get("fallbackSearch", True)))
        self.cb_sp_fallback.SetHelpText(_("Si una canción de Spotify no aparece en Deezer por su código ISRC, intenta localizarla buscando por artista, título y álbum."))
        s.Add(self.cb_sp_fallback, 0, wx.ALL, 6)

        fila_btn1 = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_sp_probar = wx.Button(p, label=_("&Comprobar credenciales"))
        self.btn_sp_probar.SetHelpText(_("Verifica con la API de Spotify si el Client ID y el Client Secret introducidos son válidos."))
        self.btn_sp_probar.Bind(wx.EVT_BUTTON, self._on_probar_spotify)
        fila_btn1.Add(self.btn_sp_probar, 0, wx.RIGHT, 8)

        self.btn_sp_web = wx.Button(p, label=_("Abrir Spotify for &Developers..."))
        self.btn_sp_web.SetHelpText(_("Abre en el navegador el panel de Spotify for Developers para crear o consultar tu aplicación."))
        self.btn_sp_web.Bind(wx.EVT_BUTTON, lambda e: webbrowser.open("https://developer.spotify.com/dashboard"))
        fila_btn1.Add(self.btn_sp_web, 0)
        s.Add(fila_btn1, 0, wx.ALL, 6)

        fila_btn2 = wx.BoxSizer(wx.HORIZONTAL)
        self.btn_sp_oauth = wx.Button(p, label=_("C&onectar cuenta de Spotify (favoritos)..."))
        self.btn_sp_oauth.SetHelpText(_("Abre tu navegador para autorizar a DeemixAccess a leer tus canciones favoritas de Spotify."))
        self.btn_sp_oauth.Bind(wx.EVT_BUTTON, self._on_conectar_spotify)
        fila_btn2.Add(self.btn_sp_oauth, 0, wx.RIGHT, 8)

        self.btn_sp_logout = wx.Button(p, label=_("&Desconectar cuenta"))
        self.btn_sp_logout.SetHelpText(_("Cierra la sesión OAuth guardada de Spotify."))
        self.btn_sp_logout.Bind(wx.EVT_BUTTON, self._on_desconectar_spotify)
        fila_btn2.Add(self.btn_sp_logout, 0)
        s.Add(fila_btn2, 0, wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)

        from app.services.spotify_service import spotify_service
        tiene_claves = bool(sp_cfg.get("clientId") and sp_cfg.get("clientSecret"))
        if spotify_service.tiene_sesion():
            estado_txt = _("Estado actual: credenciales configuradas y cuenta de Spotify conectada.")
        elif tiene_claves:
            estado_txt = _("Estado actual: credenciales guardadas (pulsa «Conectar cuenta» si quieres ver tus favoritos).")
        else:
            estado_txt = _("Estado actual: sin credenciales configuradas.")
        self.lbl_sp_estado = wx.StaticText(p, label=estado_txt)
        s.Add(self.lbl_sp_estado, 0, wx.ALL, 8)

        p.SetSizer(s)
        return p

    def _on_conectar_spotify(self, event):
        cid = self.txt_sp_id.GetValue().strip()
        csec = self.txt_sp_secret.GetValue().strip()
        ruri = self.txt_sp_redirect.GetValue().strip() or "http://127.0.0.1:8888/callback"
        if not cid or not csec:
            mostrar_error(self, _("Introduce primero el Client ID y el Client Secret de Spotify."))
            return
        config.update_spotify_settings(cid, csec, self.cb_sp_fallback.GetValue(), ruri)
        self.btn_sp_oauth.Disable()
        speak(_("Abriendo el navegador para autorizar tu cuenta de Spotify..."), interrupt=True)

        def _bg():
            from app.services.spotify_service import spotify_service
            try:
                res = spotify_service.conectar_usuario(cid, csec, ruri)
                llamar_en_ui(self._fin_conectar_spotify, res, None)
            except Exception as e:
                llamar_en_ui(self._fin_conectar_spotify, None, str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _fin_conectar_spotify(self, res, err):
        self.btn_sp_oauth.Enable()
        if err:
            msg = _("No se pudo conectar Spotify: {0}").format(err)
            self.lbl_sp_estado.SetLabel(msg)
            mostrar_error(self, msg)
        else:
            msg = _("Cuenta de Spotify conectada como {0}.").format(res.get("name", ""))
            self.lbl_sp_estado.SetLabel(msg)
            speak(msg, interrupt=True)

    def _on_desconectar_spotify(self, event):
        from app.services.spotify_service import spotify_service
        spotify_service.cerrar_sesion()
        msg = _("Sesión de usuario de Spotify desconectada.")
        self.lbl_sp_estado.SetLabel(msg)
        speak(msg, interrupt=True)

    def _on_probar_spotify(self, event):
        cid = self.txt_sp_id.GetValue().strip()
        csec = self.txt_sp_secret.GetValue().strip()
        if not cid or not csec:
            mostrar_error(self, _("Introduce primero tanto el Client ID como el Client Secret de Spotify."))
            return
        self.btn_sp_probar.Disable()
        speak(_("Comprobando credenciales en Spotify..."), interrupt=True)

        def _bg():
            try:
                import spotipy
                from spotipy.oauth2 import SpotifyClientCredentials

                sp = spotipy.Spotify(
                    client_credentials_manager=SpotifyClientCredentials(
                        client_id=cid,
                        client_secret=csec,
                    )
                )
                sp.user_playlists("spotify", limit=1)
                llamar_en_ui(self._fin_prueba_spotify, True, "")
            except Exception as e:
                llamar_en_ui(self._fin_prueba_spotify, False, str(e))

        threading.Thread(target=_bg, daemon=True).start()

    def _fin_prueba_spotify(self, ok: bool, err: str):
        self.btn_sp_probar.Enable()
        if ok:
            msg = _("Conexión con Spotify correcta. Credenciales válidas.")
            self.lbl_sp_estado.SetLabel(msg)
            speak(msg, interrupt=True)
        else:
            msg = _("Error comprobando Spotify: {0}").format(err)
            self.lbl_sp_estado.SetLabel(msg)
            mostrar_error(self, msg)

    def _on_guardar(self, event):
        config.update_deemix_settings({
            "downloadLocation": self.txt_dir.GetValue().strip() or self._deemix.get("downloadLocation", ""),
            "maxBitrate": self._CALIDADES[max(0, self.ch_calidad.GetSelection())][0],
            "fallbackBitrate": self.cb_fallback_q.GetValue(),
            "fallbackSearch": self.cb_fallback_search.GetValue(),
            "overwriteFile": self._SOBREESCRITURA[max(0, self.ch_overwrite.GetSelection())][0],
            "queueConcurrency": int(self.spin_conc.GetValue()),
            "createArtistFolder": self.cb_artist_dir.GetValue(),
            "createAlbumFolder": self.cb_album_dir.GetValue(),
            "createPlaylistFolder": self.cb_playlist_dir.GetValue(),
            "createCDFolder": self.cb_cd_dir.GetValue(),
            "padTracks": self.cb_pad_tracks.GetValue(),
            "tracknameTemplate": self.txt_tpl_track.GetValue().strip() or "%artist% - %title%",
            "albumTracknameTemplate": self.txt_tpl_album_track.GetValue().strip() or "%tracknumber% - %title%",
            "albumNameTemplate": self.txt_tpl_album_dir.GetValue().strip() or "%artist% - %album%",
            "playlistTracknameTemplate": self.txt_tpl_pl_track.GetValue().strip() or "%position% - %artist% - %title%",
            "saveArtwork": self.cb_save_cover.GetValue(),
            "syncedLyrics": self.cb_synced_lyrics.GetValue(),
            "createM3U8File": self.cb_m3u8.GetValue(),
            "tags": {
                "cover": self.cb_embed_cover.GetValue(),
                "lyrics": self.cb_tag_lyrics.GetValue(),
                "syncedLyrics": self.cb_synced_lyrics.GetValue(),
                "replayGain": self.cb_replaygain.GetValue(),
            },
        })
        config.set("accessibility", "speech_announcements", self.cb_speech.GetValue(), save_now=False)
        config.set("accessibility", "braille_announcements", self.cb_braille.GetValue(), save_now=False)
        config.set("accessibility", "progress_step", self._prog_opts[max(0, self.ch_prog.GetSelection())][0], save_now=False)
        config.set("accessibility", "colnav_row_num", self.cb_col_row.GetValue(), save_now=False)
        config.set("accessibility", "colnav_col_header", self.cb_col_hdr.GetValue(), save_now=False)
        config.set("player", "volume", int(self.slider_vol.GetValue()), save_now=True)
        config.update_spotify_settings(
            self.txt_sp_id.GetValue(),
            self.txt_sp_secret.GetValue(),
            self.cb_sp_fallback.GetValue(),
            self.txt_sp_redirect.GetValue(),
        )

        speak(_("Preferencias guardadas."), interrupt=True)
        self.EndModal(wx.ID_OK)
