# -*- coding: utf-8 -*-
"""Servicio de cuenta y favoritos de Spotify mediante spotipy (OAuth PKCE/Authorization Code)."""

import logging
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

from app.core.config_manager import config
from app.services.deezer_service import deezer_service, formato_duracion

log = logging.getLogger(__name__)

_SPOTIFY_SCOPES = "user-library-read playlist-read-private"


class SpotifyService:
    """Gestiona la autenticación OAuth de usuario en Spotify y sus canciones favoritas."""

    def __init__(self):
        self._lock = threading.RLock()

    @staticmethod
    def _crear_auth_manager(client_id: str = "", client_secret: str = "", redirect_uri: str = "", state: Optional[str] = None):
        import spotipy
        from spotipy.cache_handler import CacheFileHandler
        from spotipy.oauth2 import SpotifyOAuth

        cfg = config.get_spotify_settings()
        cid = (client_id or cfg.get("clientId", "")).strip()
        csec = (client_secret or cfg.get("clientSecret", "")).strip()
        ruri = (redirect_uri or cfg.get("redirectUri") or "http://127.0.0.1:8888/callback").strip()
        if not cid or not csec:
            raise RuntimeError(_("Configura primero tu Client ID y Client Secret en Preferencias (Ctrl+,) → Spotify."))

        cache_handler = CacheFileHandler(cache_path=str(config.get_spotify_user_cache_file()))
        return SpotifyOAuth(
            client_id=cid,
            client_secret=csec,
            redirect_uri=ruri,
            state=state,
            scope=_SPOTIFY_SCOPES,
            cache_handler=cache_handler,
            open_browser=False,
        )

    def tiene_credenciales(self) -> bool:
        cfg = config.get_spotify_settings()
        return bool(cfg.get("clientId") and cfg.get("clientSecret"))

    def tiene_sesion(self) -> bool:
        if not self.tiene_credenciales():
            return False
        try:
            auth = self._crear_auth_manager()
            return bool(auth.get_cached_token())
        except Exception:
            return False

    def conectar_usuario(
        self,
        client_id: str = "",
        client_secret: str = "",
        redirect_uri: str = "",
        timeout_sec: int = 120,
    ) -> Dict[str, Any]:
        """Abre el navegador para autorizar la cuenta de Spotify y guarda el token local."""
        import spotipy

        state = secrets.token_urlsafe(16)
        auth = self._crear_auth_manager(client_id, client_secret, redirect_uri, state=state)
        parsed = urlparse(auth.redirect_uri)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 8888
        expected_path = parsed.path or "/callback"

        resultado = {"code": None, "error": None, "state": None}
        done_evt = threading.Event()

        class _CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                req_url = urlparse(self.path)
                if req_url.path != expected_path:
                    self.send_response(404)
                    self.end_headers()
                    return
                qs = parse_qs(req_url.query)
                resultado["state"] = (qs.get("state") or [None])[0]
                if "error" in qs:
                    resultado["error"] = (qs.get("error") or ["access_denied"])[0]
                    body = (
                        "<!DOCTYPE html><html lang='es'><meta charset='utf-8'>"
                        "<body><h1>Autorización cancelada</h1>"
                        "<p>Puedes cerrar esta pestaña y volver a DeemixAccess.</p></body></html>"
                    ).encode("utf-8")
                    self.send_response(400)
                else:
                    resultado["code"] = (qs.get("code") or [None])[0]
                    body = (
                        "<!DOCTYPE html><html lang='es'><meta charset='utf-8'>"
                        "<body><h1>¡Cuenta de Spotify conectada!</h1>"
                        "<p>Ya puedes cerrar esta pestaña y volver a DeemixAccess para ver tus favoritos.</p></body></html>"
                    ).encode("utf-8")
                    self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                done_evt.set()

            def log_message(self, format, *args):
                return

        HTTPServer.allow_reuse_address = True
        server = HTTPServer((host, port), _CallbackHandler)
        server.timeout = 0.5
        auth_url = auth.get_authorize_url(state=state)

        try:
            webbrowser.open(auth_url)
            deadline = time.monotonic() + max(15, int(timeout_sec))
            while not done_evt.is_set() and time.monotonic() < deadline:
                server.handle_request()
        finally:
            try:
                server.server_close()
            except Exception:
                pass

        if not done_evt.is_set():
            raise TimeoutError(_("Tiempo agotado esperando la autorización en el navegador."))
        if resultado["error"]:
            raise RuntimeError(_("Spotify rechazó la autorización: {0}").format(resultado["error"]))
        if resultado["state"] != state or not resultado["code"]:
            raise RuntimeError(_("Respuesta de autorización inválida desde Spotify."))

        token_info = auth.get_access_token(resultado["code"], as_dict=True, check_cache=False)
        if not token_info:
            raise RuntimeError(_("No se pudo obtener el token de acceso de Spotify."))

        sp = spotipy.Spotify(auth=token_info["access_token"])
        me = sp.current_user() or {}
        return {
            "ok": True,
            "name": me.get("display_name") or me.get("id") or _("Usuario Spotify"),
            "id": me.get("id") or "",
        }

    def cerrar_sesion(self):
        cache_file = config.get_spotify_user_cache_file()
        try:
            if cache_file.is_file():
                cache_file.unlink()
        except Exception as e:
            log.warning("No se pudo borrar caché de sesión de Spotify: %s", e)

    def _cliente_usuario(self):
        import spotipy

        auth = self._crear_auth_manager()
        token_info = auth.get_cached_token()
        if not token_info:
            raise RuntimeError(_("Debes conectar primero tu cuenta de Spotify para ver tus favoritos."))
        return spotipy.Spotify(auth_manager=auth)

    def obtener_mis_favoritos(self, limite_max: int = 500) -> List[Dict[str, Any]]:
        """Obtiene las canciones guardadas ('Me gusta') del usuario en Spotify."""
        sp = self._cliente_usuario()
        tracks: List[Dict[str, Any]] = []
        offset = 0
        page_size = 50
        while len(tracks) < limite_max:
            resp = sp.current_user_saved_tracks(limit=min(page_size, limite_max - len(tracks)), offset=offset) or {}
            items = resp.get("items") or []
            if not items:
                break
            for row in items:
                tr = row.get("track") if isinstance(row, dict) else None
                if tr and tr.get("id"):
                    tracks.append(self._map_track(tr))
            if not resp.get("next"):
                break
            offset += len(items)
        return tracks

    @staticmethod
    def _map_track(tr: Dict[str, Any]) -> Dict[str, Any]:
        tid = str(tr.get("id", ""))
        artists = ", ".join(a.get("name", "") for a in (tr.get("artists") or []) if a.get("name"))
        album = (tr.get("album") or {}).get("name") or ""
        dur_ms = int(tr.get("duration_ms") or 0)
        isrc = ((tr.get("external_ids") or {}).get("isrc") or "").strip()
        ext_url = ((tr.get("external_urls") or {}).get("spotify") or "").strip() or f"https://open.spotify.com/track/{tid}"
        return {
            "type": "track",
            "source": "spotify",
            "id": tid,
            "title": tr.get("name") or "",
            "artist": artists,
            "album": album,
            "extra": formato_duracion(dur_ms // 1000),
            "explicit": _("Sí") if tr.get("explicit") else _("No"),
            "isrc": isrc,
            "preview": (tr.get("preview_url") or "").strip(),
            "link": ext_url,
        }

    @staticmethod
    def obtener_url_preview(item: Dict[str, Any]) -> str:
        """Devuelve la vista previa de Spotify o busca la pista equivalente en Deezer."""
        url = (item.get("preview") or "").strip()
        if url:
            return url
        isrc = (item.get("isrc") or "").strip()
        if isrc:
            try:
                dz_t = deezer_service.dz.api.get_track_by_ISRC(isrc) or {}
                prev = (dz_t.get("preview") or "").strip()
                if prev:
                    return prev
            except Exception:
                pass
        artist = (item.get("artist") or "").split(",")[0].strip()
        title = (item.get("title") or "").strip()
        album = (item.get("album") or "").strip()
        if artist and title:
            try:
                tid = deezer_service.dz.api.get_track_id_from_metadata(artist, title, album)
                if tid and str(tid) != "0":
                    dz_t = deezer_service.dz.api.get_track(tid) or {}
                    prev = (dz_t.get("preview") or "").strip()
                    if prev:
                        return prev
            except Exception:
                pass
        return ""


spotify_service = SpotifyService()
