# -*- coding: utf-8 -*-
"""Pruebas automatizadas para DeemixAccess (lógica, cola, UI y ayuda Ctrl+H)."""

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.core.i18n import inicializar_i18n
inicializar_i18n()


class DeemixAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import wx
        cls.app = wx.App.Get() or wx.App(False)
        if wx.HelpProvider.Get() is None:
            wx.HelpProvider.Set(wx.SimpleHelpProvider())

    def test_deezer_service_helpers(self):
        from deezer import TrackFormats
        from app.services.deezer_service import DeezerService, bitrate_desde_clave, etiqueta_bitrate, formato_duracion

        self.assertEqual(formato_duracion(195), "3:15")
        self.assertEqual(formato_duracion(3661), "1:01:01")
        self.assertEqual(bitrate_desde_clave("FLAC"), TrackFormats.FLAC)
        self.assertEqual(bitrate_desde_clave("MP3_320"), TrackFormats.MP3_320)
        self.assertEqual(bitrate_desde_clave("MP3_128"), TrackFormats.MP3_128)
        self.assertIn("FLAC", etiqueta_bitrate(TrackFormats.FLAC))

        urls = DeezerService.extraer_enlaces(
            "https://www.deezer.com/es/album/302127\nhttps://deezer.page.link/abc123\n"
            "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=123\n"
            "https://link.tospotify.com/xyz https://spotify.link/abc https://spoti.fi/def spotify:track:111 invalid"
        )
        self.assertEqual(urls, [
            "https://www.deezer.com/es/album/302127",
            "https://deezer.page.link/abc123",
            "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=123",
            "https://link.tospotify.com/xyz",
            "https://spotify.link/abc",
            "https://spoti.fi/def",
            "spotify:track:111",
        ])

    def test_download_manager_queue_lifecycle(self):
        from app.services.download_manager import DownloadManager

        with patch.object(DownloadManager, "_worker_loop", lambda self: None):
            mgr = DownloadManager()
            with patch("app.services.download_manager.speak"):
                e1 = mgr.encolar_enlace("https://www.deezer.com/track/3135556", title="Harder, Better, Faster, Stronger", artist="Daft Punk")
                self.assertEqual(len(mgr.listar_entradas()), 1)
                self.assertTrue(mgr.cancelar(e1.job_id))
                self.assertEqual(mgr.listar_entradas()[0].status, "Cancelada")
                self.assertTrue(mgr.reintentar(e1.job_id))
                self.assertEqual(mgr.listar_entradas()[0].status, "En cola")
                self.assertTrue(mgr.toggle_pausa())
                self.assertFalse(mgr.toggle_pausa())
                self.assertTrue(mgr.cancelar(e1.job_id))
                self.assertEqual(mgr.limpiar_finalizadas(), 1)
                self.assertEqual(len(mgr.listar_entradas()), 0)

    def test_ui_instantiation_and_ctrl_h_help(self):
        from app.ui.accessible_controls import describir_control_enfocado
        from app.ui.dialogs import CollectionTracksDialog, LoginArlDialog, LyricsDialog
        from app.ui.main_frame import MainFrame
        from app.ui.preferences_dialog import PreferencesDialog

        spoken = []
        with patch("app.ui.accessible_controls.speak", side_effect=lambda t, interrupt=False: spoken.append(t)), \
             patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"):
            frame = MainFrame()
            controles_main = [
                frame.tree_nav,
                frame.txt_buscar,
                frame.ch_tipo,
                frame.btn_buscar,
                frame.lista_busqueda,
                frame.txt_urls,
                frame.ch_url_calidad,
                frame.lista_playlists,
                frame.lista_favoritos,
                frame.lista_spotify_favs,
                frame.btn_sp_conectar,
                frame.lista_spotify_playlists,
                frame.btn_sp_pl_url,
                frame.btn_sp_pl_conectar,
                frame.lista_cola,
                frame.btn_pausa_cola,
                frame.btn_repro_play,
                frame.btn_repro_stop,
                frame.slider_vol_main,
            ]
            for ctrl in controles_main:
                describir_control_enfocado(ctrl)

            frame._timer_repro.Stop()
            frame.Destroy()

            login_dlg = LoginArlDialog(None)
            describir_control_enfocado(login_dlg.txt_arl)
            describir_control_enfocado(login_dlg.b_probar)
            describir_control_enfocado(login_dlg.b_ok)
            login_dlg.Destroy()

            prefs = PreferencesDialog(None)
            for ctrl in (prefs.tree_cfg, prefs.txt_dir, prefs.ch_calidad, prefs.cb_synced_lyrics, prefs.txt_sp_id, prefs.txt_sp_secret, prefs.txt_sp_redirect, prefs.cb_sp_fallback, prefs.btn_sp_probar, prefs.btn_sp_web, prefs.btn_sp_oauth, prefs.btn_sp_logout, prefs.btn_guardar, prefs.btn_cancelar):
                describir_control_enfocado(ctrl)
            prefs.Destroy()

            with patch.object(CollectionTracksDialog, "_cargar"):
                cdlg = CollectionTracksDialog(None, {"type": "album", "id": "1", "title": "Discovery", "artist": "Daft Punk", "link": "https://www.deezer.com/album/1"})
                describir_control_enfocado(cdlg.lista)
                cdlg.Destroy()

            from app.ui.dialogs import ArtistAlbumsDialog
            with patch.object(ArtistAlbumsDialog, "_cargar"):
                adlg = ArtistAlbumsDialog(None, {"type": "artist", "id": "27", "title": "Daft Punk", "link": "https://www.deezer.com/artist/27"})
                describir_control_enfocado(adlg.lista)
                adlg.Destroy()

            with patch.object(LyricsDialog, "_cargar"):
                ldlg = LyricsDialog(None, {"id": "1", "title": "Track", "artist": "Artist"})
                describir_control_enfocado(ldlg.cb_lrc)
                describir_control_enfocado(ldlg.txt)
                ldlg.Destroy()

        self.assertGreaterEqual(len(spoken), 25)
        for line in spoken:
            self.assertNotIn("Botón. Pulsa Espacio o Intro para activarlo.", line, msg=f"Fallback genérico encontrado: {line}")
            self.assertNotIn("Botón para ejecutar", line, msg=f"Falta SetHelpText explícito: {line}")

    def test_preview_player_backend_and_sequence(self):
        import tempfile
        import wx
        from app.services.preview_player import PreviewPlayer

        player = PreviewPlayer()
        frame = wx.Frame(None)
        try:
            player.bind_parent(frame)
            self.assertIsNotNone(player._ctrl)
            self.assertFalse(player._ctrl.IsShown())

            # Si se detiene antes de reproducir un temporal obsoleto, debe descartarse
            fd, tmp = tempfile.mkstemp(prefix="test_prev_seq_", suffix=".mp3")
            os.close(fd)
            tmp_path = Path(tmp)
            tmp_path.write_bytes(b"ID3")
            with patch("app.services.preview_player.speak"):
                player._load_seq = 5
                player.detener()
                player._reproducir_archivo_temporal(tmp_path, seq=5)
            self.assertFalse(tmp_path.exists())
        finally:
            player.cerrar()
            frame.Destroy()

    def test_account_menu_toggles_with_session(self):
        from app.services.deezer_service import deezer_service
        from app.ui.main_frame import MainFrame

        orig_logged = deezer_service.logged_in
        try:
            deezer_service.logged_in = False
            with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
                 patch("app.services.preview_player.preview_player.bind_parent"):
                frame = MainFrame()
                try:
                    labels_off = [it.GetItemLabelText() for it in frame._menu_cuenta.GetMenuItems()]
                    self.assertIn("Iniciar sesión / Configurar cookie ARL...", labels_off)
                    self.assertNotIn("Cerrar sesión", labels_off)
                    self.assertIn("Ver estado de la cuenta", labels_off)

                    deezer_service.logged_in = True
                    frame._actualizar_menu_cuenta()
                    labels_on = [it.GetItemLabelText() for it in frame._menu_cuenta.GetMenuItems()]
                    self.assertIn("Cerrar sesión", labels_on)
                    self.assertNotIn("Iniciar sesión / Configurar cookie ARL...", labels_on)
                    self.assertIn("Ver estado de la cuenta", labels_on)

                    deezer_service.logged_in = False
                    frame._actualizar_menu_cuenta()
                    labels_off2 = [it.GetItemLabelText() for it in frame._menu_cuenta.GetMenuItems()]
                    self.assertEqual(labels_off, labels_off2)
                finally:
                    frame._timer_repro.Stop()
                    frame.Destroy()
        finally:
            deezer_service.logged_in = orig_logged

    def test_space_selection_and_enter_activation(self):
        import wx
        from app.ui.dialogs import ArtistAlbumsDialog, CollectionTracksDialog
        from app.ui.main_frame import MainFrame

        with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"), \
             patch("app.ui.main_frame.speak"), \
             patch("app.ui.accessible_controls.speak"), \
             patch("app.ui.main_frame.notificar"):
            frame = MainFrame()
            try:
                tracks = [
                    {"type": "track", "id": "1", "title": "Song 1", "artist": "Art", "album": "Alb", "extra": "3:00", "explicit": "No", "link": "https://www.deezer.com/track/1"},
                    {"type": "track", "id": "2", "title": "Song 2", "artist": "Art", "album": "Alb", "extra": "3:10", "explicit": "No", "link": "https://www.deezer.com/track/2"},
                    {"type": "track", "id": "3", "title": "Song 3", "artist": "Art", "album": "Alb", "extra": "3:20", "explicit": "No", "link": "https://www.deezer.com/track/3"},
                ]
                frame._pintar_busqueda(tracks, None)
                self.assertTrue(frame.lista_busqueda._seleccionable)
                self.assertFalse(frame.lista_busqueda.HasCheckBoxes())

                # Sin marcas: Enter descarga la pista enfocada (fila 1)
                frame.lista_busqueda.Focus(1)
                frame.lista_busqueda.Select(1)
                with patch("app.ui.main_frame.download_manager.encolar_varios", return_value=1) as mock_enc:
                    frame._activar_resultado()
                    mock_enc.assert_called_once()
                    self.assertEqual([it["id"] for it in mock_enc.call_args[0][0]], ["2"])

                # Marcando con Espacio (alternar_marca) 0 y 2, enfocando 1:
                # 'Seleccionado, ' aparece al principio en las filas marcadas y nada en las no marcadas
                frame.lista_busqueda.alternar_marca(0)
                frame.lista_busqueda.alternar_marca(2)
                self.assertTrue(frame.lista_busqueda.GetItemText(0, 0).startswith("Seleccionado, "))
                self.assertEqual(frame.lista_busqueda.GetItemText(1, 0), "Song 2")
                self.assertTrue(frame.lista_busqueda.GetItemText(2, 0).startswith("Seleccionado, "))

                # Al desmarcar 0 vuelve al texto original sin estado extra
                frame.lista_busqueda.alternar_marca(0)
                self.assertEqual(frame.lista_busqueda.GetItemText(0, 0), "Song 1")
                frame.lista_busqueda.alternar_marca(0)

                frame.lista_busqueda.Focus(1)
                frame.lista_busqueda.Select(1)
                with patch("app.ui.main_frame.download_manager.encolar_varios", return_value=2) as mock_enc:
                    frame._activar_resultado()
                    mock_enc.assert_called_once()
                    self.assertEqual([it["id"] for it in mock_enc.call_args[0][0]], ["1", "3"])

                # Sobre un álbum sin marcas: Enter abre CollectionTracksDialog
                albums = [{"type": "album", "id": "10", "title": "Discovery", "artist": "Daft Punk", "album": "Album", "extra": "14 pistas", "explicit": "No", "link": "https://www.deezer.com/album/10"}]
                frame._pintar_busqueda(albums, None)
                with patch("app.ui.main_frame.CollectionTracksDialog") as mock_col_dlg:
                    mock_col_dlg.return_value.ShowModal.return_value = wx.ID_CLOSE
                    frame._activar_resultado()
                    mock_col_dlg.assert_called_once_with(frame, albums[0])

                # Sobre un artista sin marcas: Enter abre ArtistAlbumsDialog
                artists = [{"type": "artist", "id": "27", "title": "Daft Punk", "artist": "Artista", "album": "-", "extra": "5 álbumes", "explicit": "-", "link": "https://www.deezer.com/artist/27"}]
                frame._pintar_busqueda(artists, None)
                with patch("app.ui.main_frame.ArtistAlbumsDialog") as mock_art_dlg:
                    mock_art_dlg.return_value.ShowModal.return_value = wx.ID_CLOSE
                    frame._activar_resultado()
                    mock_art_dlg.assert_called_once_with(frame, artists[0])

                # Dentro de ArtistAlbumsDialog: Enter sin marcas abre canciones, con marcas descarga álbumes
                with patch.object(ArtistAlbumsDialog, "_cargar"), \
                     patch("app.ui.dialogs.speak"), \
                     patch("app.ui.dialogs.notificar"):
                    adlg = ArtistAlbumsDialog(frame, artists[0])
                    try:
                        adlg._pintar(albums, None)
                        with patch("app.ui.dialogs.CollectionTracksDialog") as mock_inner_col:
                            mock_inner_col.return_value.ShowModal.return_value = wx.ID_CLOSE
                            adlg._activar_album()
                            mock_inner_col.assert_called_once_with(adlg, albums[0])

                        adlg.lista.alternar_marca(0)
                        with patch("app.ui.dialogs.download_manager.encolar_varios", return_value=1) as mock_dl_alb:
                            adlg._activar_album()
                            mock_dl_alb.assert_called_once()
                            self.assertEqual([it["id"] for it in mock_dl_alb.call_args[0][0]], ["10"])
                    finally:
                        adlg.Destroy()
            finally:
                frame._timer_repro.Stop()
                frame.Destroy()

    def test_preferences_tree_keeps_focus_on_section_change(self):
        import wx
        from app.ui.preferences_dialog import PreferencesDialog

        prefs = PreferencesDialog(None)
        try:
            focus_lost = []
            child_focus = []
            prefs.tree_cfg.Bind(wx.EVT_KILL_FOCUS, lambda e: (focus_lost.append(True), e.Skip()))
            prefs.book.Bind(wx.EVT_CHILD_FOCUS, lambda e: (child_focus.append(e.GetWindow()), e.Skip()))
            prefs.Show()
            prefs.tree_cfg.SetFocus()
            wx.Yield()
            focus_lost.clear()
            child_focus.clear()

            root = prefs.tree_cfg.GetRootItem()
            item, cookie = prefs.tree_cfg.GetFirstChild(root)
            while item.IsOk():
                prefs.tree_cfg.SelectItem(item)
                wx.Yield()
                foc = wx.Window.FindFocus()
                if foc is not None:
                    self.assertIs(foc, prefs.tree_cfg)
                item, cookie = prefs.tree_cfg.GetNextChild(root, cookie)

            self.assertEqual(focus_lost, [])
            self.assertEqual(child_focus, [])
        finally:
            prefs.Destroy()

    def test_main_nav_tree_keeps_focus_on_section_change(self):
        import wx
        from app.ui.main_frame import MainFrame

        with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"):
            frame = MainFrame()
            try:
                focus_lost = []
                child_focus = []
                frame.tree_nav.Bind(wx.EVT_KILL_FOCUS, lambda e: (focus_lost.append(True), e.Skip()))
                frame.book.Bind(wx.EVT_CHILD_FOCUS, lambda e: (child_focus.append(e.GetWindow()), e.Skip()))
                frame.Show()
                frame.tree_nav.SetFocus()
                wx.Yield()
                focus_lost.clear()
                child_focus.clear()

                for it in frame._tree_items:
                    frame.tree_nav.SelectItem(it)
                    wx.Yield()
                    foc = wx.Window.FindFocus()
                    if foc is not None:
                        self.assertIs(foc, frame.tree_nav)

                self.assertEqual(focus_lost, [])
                self.assertEqual(child_focus, [])
            finally:
                frame._timer_repro.Stop()
                frame.Destroy()

    def test_playback_shortcuts_and_contextual_play(self):
        import wx
        from app.services.preview_player import PreviewPlayer
        from app.ui.main_frame import MainFrame

        with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"), \
             patch("app.ui.main_frame.speak"), \
             patch("app.services.preview_player.speak"):
            frame = MainFrame()
            try:
                mb = frame.GetMenuBar()
                arch_labels = [it.GetItemLabel() for it in mb.GetMenu(0).GetMenuItems() if not it.IsSeparator()]
                rep_labels = [it.GetItemLabel() for it in mb.GetMenu(4).GetMenuItems() if not it.IsSeparator()]
                self.assertTrue(any("Ctrl+," in lbl for lbl in arch_labels))
                self.assertTrue(any("Ctrl+R" in lbl for lbl in rep_labels))
                self.assertTrue(any("Ctrl+P" in lbl for lbl in rep_labels))
                self.assertTrue(any("Ctrl+D" in lbl for lbl in rep_labels))

                tracks = [
                    {"type": "track", "id": "101", "title": "Primera", "artist": "Art", "album": "Alb", "extra": "3:00", "explicit": "No", "preview": "https://ex/1.mp3", "link": "https://www.deezer.com/track/101"},
                    {"type": "track", "id": "102", "title": "Segunda", "artist": "Art", "album": "Alb", "extra": "3:10", "explicit": "No", "preview": "https://ex/2.mp3", "link": "https://www.deezer.com/track/102"},
                ]
                frame._pintar_busqueda(tracks, None)
                frame.lista_busqueda.Focus(1)
                frame.lista_busqueda.Select(1)

                with patch("app.ui.main_frame.preview_player.cargar_preview_url") as mock_load:
                    frame._reproducir_contextual()
                    mock_load.assert_called_once_with("https://ex/2.mp3", "Segunda", "Art", track_id="102")

                p = PreviewPlayer()
                self.assertFalse(p.pausar_o_reanudar())
            finally:
                frame._timer_repro.Stop()
                frame.Destroy()

    def test_platform_specific_paths_windows_and_macos(self):
        import tempfile
        from app.core import paths

        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fake_home = base / "home"
            fake_win_exe = base / "win_dist" / "DeemixAccess.exe"
            fake_win_exe.parent.mkdir(parents=True, exist_ok=True)
            fake_win_exe.write_bytes(b"")

            # Windows portable (frozen)
            with patch.object(paths.sys, "platform", "win32"), \
                 patch.object(paths.sys, "frozen", True, create=True), \
                 patch.object(paths.sys, "executable", str(fake_win_exe)), \
                 patch.object(paths.sys, "_MEIPASS", None, create=True):
                self.assertEqual(paths.get_root_dir(), fake_win_exe.parent.resolve())
                self.assertEqual(paths.get_config_dir(), fake_win_exe.parent.resolve() / "data" / "config")
                self.assertEqual(paths.get_logs_dir(), fake_win_exe.parent.resolve() / "data" / "logs")
                self.assertEqual(paths.get_default_downloads_dir(), fake_win_exe.parent.resolve() / "Descargas")

            # macOS .app bundle (Intel x86_64 y Apple Silicon arm64)
            fake_mac_exe = base / "mac_dist" / "DeemixAccess.app" / "Contents" / "MacOS" / "DeemixAccess"
            fake_mac_docs = base / "mac_dist" / "DeemixAccess.app" / "Contents" / "Resources" / "data" / "docs"
            fake_mac_exe.parent.mkdir(parents=True, exist_ok=True)
            fake_mac_docs.mkdir(parents=True, exist_ok=True)
            fake_mac_exe.write_bytes(b"")

            with patch.object(paths.sys, "platform", "darwin"), \
                 patch.object(paths.sys, "frozen", True, create=True), \
                 patch.object(paths.sys, "executable", str(fake_mac_exe)), \
                 patch.object(paths.sys, "_MEIPASS", None, create=True), \
                 patch.object(paths.Path, "home", return_value=fake_home):
                self.assertEqual(paths.get_root_dir(), (base / "mac_dist").resolve())
                self.assertEqual(paths.get_config_dir(), fake_home / "Library" / "Application Support" / "DeemixAccess" / "config")
                self.assertEqual(paths.get_logs_dir(), fake_home / "Library" / "Logs" / "DeemixAccess")
                self.assertEqual(paths.get_default_downloads_dir(), fake_home / "Music" / "DeemixAccess")
                self.assertEqual(paths.get_docs_dir(), fake_mac_docs.resolve())

    def test_updater_module_and_dialog(self):
        import json
        import tempfile
        from app.core.version import APP_VERSION
        from app.services import updater
        from app.services.update_transaction import UPDATE_SCRIPT
        from app.ui.accessible_controls import describir_control_enfocado

        self.assertEqual(updater.parse_version("1.0.0"), (1, 0, 0))
        self.assertEqual(updater.parse_version("v1.2.3"), (1, 2, 3))
        self.assertGreater(updater.parse_version("1.1.0"), updater.parse_version("1.0.0"))
        self.assertIn("joseonce/deemix-access", updater.CHECK_UPDATE_URL)

        vjson = ROOT / "version.json"
        self.assertTrue(vjson.is_file())
        data = json.loads(vjson.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], APP_VERSION)
        self.assertIn("joseonce/deemix-access", data["url"])
        self.assertTrue(data["changelog"])

        # Script transaccional conserva config, logs y Descargas
        self.assertIn("'/XD', 'config', 'logs', 'Descargas'", UPDATE_SCRIPT)
        self.assertIn("DEEMIX_UPDATE_READY", UPDATE_SCRIPT)

        # Confirmación de arranque --update-ready
        with tempfile.TemporaryDirectory() as tmp:
            ready_file = Path(tmp) / "ready_flag"
            with patch.dict(os.environ, {"DEEMIX_UPDATE_READY": str(ready_file)}):
                updater.confirm_update_ready()
            self.assertTrue(ready_file.is_file())
            self.assertEqual(ready_file.read_text(encoding="utf-8"), "ready")

        # Diálogo accesible + ayuda Ctrl+H
        spoken = []
        with patch("app.services.updater.speak"), \
             patch("app.ui.accessible_controls.speak", side_effect=lambda t, interrupt=False: spoken.append(t)):
            dlg = updater.AppUpdateDialog(None, {
                "version": "1.1.0",
                "date": "2026-12-10",
                "url": "https://example.com/DeemixAccess.zip",
                "changelog": ["v1.1.0: Mejora de prueba"],
            })
            try:
                describir_control_enfocado(dlg.txt_changelog)
                describir_control_enfocado(dlg.btn_update)
                describir_control_enfocado(dlg.btn_cancel)
            finally:
                dlg.Destroy()
        for line in spoken:
            self.assertNotIn("Botón para ejecutar", line)

    def test_spotify_config_file_and_plugin_loading(self):
        import json
        from app.core.config_manager import config
        from app.services.download_manager import DownloadManager

        sp_file = config.get_spotify_config_file()
        self.assertTrue(sp_file.is_file())
        sp_data = json.loads(sp_file.read_text(encoding="utf-8"))
        self.assertIn("clientId", sp_data)
        self.assertIn("clientSecret", sp_data)
        self.assertIn("fallbackSearch", sp_data)

        orig = config.get_spotify_settings()
        try:
            config.update_spotify_settings("test_id", "test_sec", False, "http://127.0.0.1:9999/cb")
            leido = config.get_spotify_settings()
            self.assertEqual(leido, {
                "clientId": "test_id",
                "clientSecret": "test_sec",
                "fallbackSearch": False,
                "redirectUri": "http://127.0.0.1:9999/cb",
            })
        finally:
            config.update_spotify_settings(
                orig["clientId"],
                orig["clientSecret"],
                orig["fallbackSearch"],
                orig.get("redirectUri", "http://127.0.0.1:8888/callback"),
            )

        plugins = DownloadManager._obtener_plugins()
        self.assertIn("spotify", plugins)

    def test_spotify_favorites_mapping_preview_and_ui(self):
        from app.services.spotify_service import SpotifyService
        from app.ui.main_frame import MainFrame

        raw = {
            "id": "sp123",
            "name": "Canción Spotify",
            "artists": [{"name": "Artista Uno"}],
            "album": {"name": "Álbum Test"},
            "duration_ms": 185000,
            "explicit": False,
            "external_ids": {"isrc": "ES1234567890"},
            "external_urls": {"spotify": "https://open.spotify.com/track/sp123"},
            "preview_url": None,
        }
        mapped = SpotifyService._map_track(raw)
        self.assertEqual(mapped["title"], "Canción Spotify")
        self.assertEqual(mapped["artist"], "Artista Uno")
        self.assertEqual(mapped["extra"], "3:05")
        self.assertEqual(mapped["link"], "https://open.spotify.com/track/sp123")

        with patch("app.services.spotify_service.deezer_service.dz.api.get_track_by_ISRC", return_value={"preview": "https://dz/prev.mp3"}):
            self.assertEqual(SpotifyService.obtener_url_preview(mapped), "https://dz/prev.mp3")

        with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"), \
             patch("app.ui.main_frame.speak"), \
             patch("app.ui.accessible_controls.speak"), \
             patch("app.ui.main_frame.notificar"):
            frame = MainFrame()
            try:
                frame._pintar_spotify_favoritos([mapped], None)
                self.assertEqual(frame.lista_spotify_favs.GetItemCount(), 1)
                frame.tree_nav.SelectItem(frame._tree_items[4])
                frame.book.ChangeSelection(4)

                with patch("app.ui.main_frame.download_manager.encolar_varios", return_value=1) as mock_dl:
                    frame._descargar_spotify_favs_sel()
                    mock_dl.assert_called_once()
                    self.assertEqual(mock_dl.call_args[0][0][0]["link"], "https://open.spotify.com/track/sp123")

                with patch("app.ui.main_frame.preview_player.cargar_preview_url") as mock_prev:
                    frame._reproducir_contextual()
                    mock_prev.assert_called_once()
                    self.assertEqual(mock_prev.call_args[1]["track_id"], "sp:sp123")
            finally:
                frame._timer_repro.Stop()
                frame.Destroy()

    def test_about_dialog_contains_credits(self):
        from app.ui.main_frame import MainFrame

        with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"):
            frame = MainFrame()
            try:
                with patch("app.ui.main_frame.mostrar_info") as mock_info:
                    frame._on_acerca(None)
                    mock_info.assert_called_once()
                    msg = mock_info.call_args[0][1]
                    self.assertIn("José Manuel Fernández Cortés", msg)
            finally:
                frame._timer_repro.Stop()
                frame.Destroy()

    def test_context_menu_artist_and_album_tracks(self):
        import wx
        from app.services.deezer_service import DeezerService
        from app.ui.dialogs import abrir_coleccion_contextual, agregar_opciones_contextuales_artista_album

        mapped = DeezerService._map_track({
            "id": 999,
            "title": "Test Track",
            "duration": 200,
            "artist": {"id": 27, "name": "Daft Punk"},
            "album": {"id": 302127, "title": "Discovery"},
        })
        self.assertEqual(mapped["artist_id"], "27")
        self.assertEqual(mapped["album_id"], "302127")

        frame = wx.Frame(None)
        try:
            menu = wx.Menu()
            agregar_opciones_contextuales_artista_album(menu, frame, mapped)
            labels = [it.GetItemLabelText() for it in menu.GetMenuItems()]
            self.assertIn("Ver canciones del álbum...", labels)
            self.assertIn("Ver canciones del artista...", labels)
            self.assertIn("Ver álbumes del artista...", labels)
            menu.Destroy()

            with patch("app.ui.dialogs.CollectionTracksDialog") as mock_col:
                mock_col.return_value.ShowModal.return_value = wx.ID_CLOSE
                abrir_coleccion_contextual(frame, mapped, "album_tracks")
                self.assertEqual(mock_col.call_args[0][1]["type"], "album")
                self.assertEqual(mock_col.call_args[0][1]["id"], "302127")

                abrir_coleccion_contextual(frame, mapped, "artist_tracks")
                self.assertEqual(mock_col.call_args[0][1]["type"], "artist")
                self.assertEqual(mock_col.call_args[0][1]["id"], "27")

            with patch("app.ui.dialogs.ArtistAlbumsDialog") as mock_art:
                mock_art.return_value.ShowModal.return_value = wx.ID_CLOSE
                abrir_coleccion_contextual(frame, mapped, "artist_albums")
                self.assertEqual(mock_art.call_args[0][1]["type"], "artist")
                self.assertEqual(mock_art.call_args[0][1]["id"], "27")
        finally:
            frame.Destroy()

    def test_spotify_playlists_embed_api_conversion_and_ui(self):
        import json
        import wx
        from unittest.mock import MagicMock
        from deemix.types.DownloadObjects import Collection
        from app.services.spotify_service import SpotifyService
        from app.ui.main_frame import MainFrame

        svc = SpotifyService()
        self.assertEqual(
            svc.parsear_enlace("https://open.spotify.com/intl-es/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc"),
            ("https://open.spotify.com/intl-es/playlist/37i9dQZF1DXcBWIGoYBM5M", "playlist", "37i9dQZF1DXcBWIGoYBM5M"),
        )
        self.assertEqual(
            svc.parsear_enlace("spotify:playlist:1234567890abcdef"),
            ("spotify:playlist:1234567890abcdef", "playlist", "1234567890abcdef"),
        )

        # 1) Playlist pública vía embed (sin credenciales ni OAuth)
        fake_embed = {
            "props": {
                "pageProps": {
                    "state": {
                        "data": {
                            "entity": {
                                "type": "playlist",
                                "name": "Lista Pública",
                                "subtitle": "Spotify",
                                "coverArt": {"sources": [{"url": "https://img/cover.jpg"}]},
                                "trackList": [
                                    {
                                        "uri": "spotify:track:AAA111",
                                        "title": "One More Time",
                                        "subtitle": "Daft Punk",
                                        "duration": 320000,
                                        "isExplicit": False,
                                        "audioPreview": {"url": "https://p.scdn.co/prev1.mp3"},
                                    },
                                    {
                                        "uri": "spotify:track:BBB222",
                                        "title": "Pista Inexistente",
                                        "subtitle": "Nadie",
                                        "duration": 180000,
                                        "isExplicit": True,
                                    },
                                ],
                            }
                        }
                    }
                }
            }
        }
        fake_resp = MagicMock(status_code=200, text=f'<html><script id="__NEXT_DATA__" type="application/json">{json.dumps(fake_embed)}</script></html>')
        with patch.object(svc, "tiene_sesion", return_value=False), \
             patch.object(svc, "tiene_credenciales", return_value=False), \
             patch("app.services.spotify_service.requests.get", return_value=fake_resp):
            res = svc.obtener_playlist_completa("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
            self.assertEqual(res["via"], "embed")
            self.assertEqual(res["playlist"]["title"], "Lista Pública")
            self.assertEqual(len(res["tracks"]), 2)
            self.assertEqual(res["tracks"][0]["title"], "One More Time")
            self.assertEqual(res["tracks"][0]["preview"], "https://p.scdn.co/prev1.mp3")

            # Conversión a Collection de deemix
            fake_dz = MagicMock()
            fake_dz.api.get_artist.return_value = {"id": 5080, "name": "Various Artists"}
            fake_dz.api.get_track_id_from_metadata.side_effect = lambda art, tit, alb: "3135553" if "One More Time" in tit else "0"
            fake_dz.api.get_track.return_value = {
                "id": 3135553,
                "title": "One More Time",
                "artist": {"id": 27, "name": "Daft Punk"},
                "album": {"id": 302127, "title": "Discovery"},
            }
            fake_dz.api.search_track.return_value = {"data": []}
            dl_obj = svc.generar_objeto_descarga(
                fake_dz,
                "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
                3,
                {"queueConcurrency": 2},
            )
            self.assertIsInstance(dl_obj, Collection)
            self.assertEqual(dl_obj.type, "spotify_playlist")
            self.assertEqual(dl_obj.size, 2)
            self.assertEqual(dl_obj.collection["tracks"][0]["id"], 3135553)
            self.assertEqual(dl_obj.collection["tracks"][1]["id"], "0")

        # 2) API OAuth con esquema 2026 ('item') y heredado ('track')
        fake_sp = MagicMock()
        fake_sp.playlist.return_value = {
            "id": "PL1234567890",
            "name": "Mi Lista Privada",
            "owner": {"id": "u1", "display_name": "Pepe"},
            "items": {"total": 2},
            "images": [{"url": "https://img/p.jpg"}],
            "external_urls": {"spotify": "https://open.spotify.com/playlist/PL1234567890"},
        }
        fake_sp.playlist_items.return_value = {
            "items": [
                {"item": {"id": "t1", "type": "track", "name": "Tema Nuevo", "artists": [{"name": "Art 1"}], "album": {"name": "Alb 1"}, "duration_ms": 200000}},
                {"track": {"id": "t2", "type": "track", "name": "Tema Viejo", "artists": [{"name": "Art 2"}], "album": {"name": "Alb 2"}, "duration_ms": 210000}},
            ],
            "next": None,
        }
        with patch.object(svc, "tiene_sesion", return_value=True), \
             patch.object(svc, "_cliente_usuario", return_value=fake_sp):
            res_api = svc.obtener_playlist_completa("https://open.spotify.com/playlist/PL1234567890")
            self.assertEqual(res_api["via"], "oauth")
            self.assertEqual([t["title"] for t in res_api["tracks"]], ["Tema Nuevo", "Tema Viejo"])

        # 3) Sección UI 'Playlists de Spotify'
        with patch("app.ui.main_frame.MainFrame._auto_login_inicial"), \
             patch("app.services.preview_player.preview_player.bind_parent"), \
             patch("app.ui.main_frame.speak"), \
             patch("app.ui.accessible_controls.speak"), \
             patch("app.ui.main_frame.notificar"):
            frame = MainFrame()
            try:
                pl_item = {
                    "type": "playlist",
                    "source": "spotify",
                    "id": "PL1234567890",
                    "title": "Mi Lista Privada",
                    "artist": "Pepe",
                    "extra": "2 pistas",
                    "link": "https://open.spotify.com/playlist/PL1234567890",
                }
                frame._pintar_spotify_playlists([pl_item], None)
                self.assertEqual(frame.lista_spotify_playlists.GetItemCount(), 1)
                with patch("app.ui.main_frame.CollectionTracksDialog") as mock_col:
                    mock_col.return_value.ShowModal.return_value = wx.ID_CLOSE
                    frame._activar_spotify_playlist()
                    mock_col.assert_called_once_with(frame, pl_item)

                frame.lista_spotify_playlists.alternar_marca(0)
                with patch("app.ui.main_frame.download_manager.encolar_varios", return_value=1) as mock_dl:
                    frame._activar_spotify_playlist()
                    mock_dl.assert_called_once()
                    self.assertEqual(mock_dl.call_args[0][0][0]["link"], pl_item["link"])
            finally:
                frame._timer_repro.Stop()
                frame.Destroy()

    def test_updater_zip_version_guard_prevents_loop(self):
        import json
        import tempfile
        import zipfile
        from app.core.version import APP_VERSION
        from app.services import updater

        data = json.loads((ROOT / "version.json").read_text(encoding="utf-8"))
        self.assertIn(f"/releases/download/v{APP_VERSION}/DeemixAccess.zip", data["url"])
        self.assertNotIn("fallback_url", data)

        with tempfile.TemporaryDirectory() as tmp:
            def _make_zip(name: str, ver: str) -> str:
                zp = Path(tmp) / name
                with zipfile.ZipFile(zp, "w") as zf:
                    zf.writestr("DeemixAccess/DeemixAccess.exe", b"MZ")
                    zf.writestr("DeemixAccess/version.json", json.dumps({"version": ver}))
                return str(zp)

            ok_zip = _make_zip("ok.zip", "9.9.9")
            self.assertEqual(updater.validar_paquete_zip(ok_zip, "9.9.9"), "9.9.9")

            same_zip = _make_zip("same.zip", APP_VERSION)
            with self.assertRaises(RuntimeError):
                updater.validar_paquete_zip(same_zip, "9.9.9")

            old_zip = _make_zip("old.zip", "1.0.0")
            with self.assertRaises(RuntimeError):
                updater.validar_paquete_zip(old_zip, "9.9.9")


if __name__ == "__main__":
    unittest.main(verbosity=2)
