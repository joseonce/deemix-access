# -*- coding: utf-8 -*-
"""Servicio completo de Spotify: OAuth, favoritos, playlists y descarga vía Deezer (con o sin credenciales)."""

import json
import logging
import re
import secrets
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import requests
from deezer.errors import DataException
from deemix.errors import AlbumNotOnDeezer, GenerationError, TrackNotOnDeezer
from deemix.itemgen import generateAlbumItem, generateTrackItem
from deemix.types.DownloadObjects import Collection

from app.core.config_manager import config
from app.services.deezer_service import deezer_service, formato_duracion

log = logging.getLogger(__name__)

_SPOTIFY_SCOPES_CACHE = "user-library-read playlist-read-private"
_SPOTIFY_SCOPES_AUTH = "user-library-read playlist-read-private playlist-read-collaborative"
_EMBED_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.8",
}
_DEFAULT_PLAYLIST_COVERS = {
    "small": "https://e-cdns-images.dzcdn.net/images/cover/d41d8cd98f00b204e9800998ecf8427e/56x56-000000-80-0-0.jpg",
    "medium": "https://e-cdns-images.dzcdn.net/images/cover/d41d8cd98f00b204e9800998ecf8427e/250x250-000000-80-0-0.jpg",
    "big": "https://e-cdns-images.dzcdn.net/images/cover/d41d8cd98f00b204e9800998ecf8427e/500x500-000000-80-0-0.jpg",
    "xl": "https://e-cdns-images.dzcdn.net/images/cover/d41d8cd98f00b204e9800998ecf8427e/1000x1000-000000-80-0-0.jpg",
    "thumb": "https://e-cdns-images.dzcdn.net/images/cover/d41d8cd98f00b204e9800998ecf8427e/75x75-000000-80-0-0.jpg",
}


def _normalizar_texto(texto: str) -> str:
    limpio = re.sub(r"\s+", " ", (texto or "").strip().lower())
    return re.sub(r"[^\w\s]", "", limpio)


def _limpiar_titulo_feat(titulo: str) -> str:
    return re.sub(r"\s*[\(\[]\s*(?:feat\.?|ft\.?|with)\b[^\)\]]*[\)\]]", "", titulo or "", flags=re.I).strip()


class SpotifyService:
    """Gestiona autenticación OAuth de Spotify, favoritos, playlists y resolución a Deezer."""

    def __init__(self):
        self._lock = threading.RLock()

    @staticmethod
    def es_enlace_spotify(enlace: str) -> bool:
        tl = (enlace or "").strip().lower()
        return bool(
            "open.spotify.com" in tl
            or "link.tospotify.com" in tl
            or "spotify.link" in tl
            or "spoti.fi" in tl
            or tl.startswith("spotify:")
        )

    @classmethod
    def parsear_enlace(cls, enlace: str) -> Tuple[str, Optional[str], Optional[str]]:
        """Normaliza enlaces de Spotify (incluidos enlaces cortos) y extrae (url_limpia, tipo, id)."""
        link = (enlace or "").strip()
        if not link:
            return ("", None, None)

        low = link.lower()
        if any(host in low for host in ("link.tospotify.com", "spotify.link", "spoti.fi")):
            try:
                resp = requests.get(link, headers=_EMBED_HEADERS, allow_redirects=True, timeout=12)
                if resp.url:
                    link = resp.url
            except Exception as e:
                log.warning("No se pudo expandir enlace corto de Spotify %s: %s", link, e)

        if "?" in link:
            link = link.split("?", 1)[0]
        if "#" in link:
            link = link.split("#", 1)[0]
        link = link.rstrip("/")

        if "spotify" not in link.lower():
            return (link, None, None)

        for kind in ("playlist", "album", "track"):
            m = re.search(rf"[/:]{kind}[/:]([A-Za-z0-9]+)", link)
            if m:
                return (link, kind, m.group(1))

        return (link, None, None)

    @staticmethod
    def _crear_auth_manager(
        client_id: str = "",
        client_secret: str = "",
        redirect_uri: str = "",
        state: Optional[str] = None,
        scope: str = _SPOTIFY_SCOPES_CACHE,
    ):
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
            scope=scope,
            cache_handler=cache_handler,
            open_browser=False,
        )

    @staticmethod
    def probar_credenciales(client_id: str, client_secret: str) -> bool:
        """Verifica con Spotify si Client ID y Client Secret obtienen token válido."""
        import spotipy
        from spotipy.oauth2 import SpotifyClientCredentials

        cid = (client_id or "").strip()
        csec = (client_secret or "").strip()
        if not cid or not csec:
            raise RuntimeError(_("Introduce primero tanto el Client ID como el Client Secret de Spotify."))

        mgr = SpotifyClientCredentials(client_id=cid, client_secret=csec)
        token = mgr.get_access_token(as_dict=False)
        if not token:
            raise RuntimeError(_("Spotify no devolvió un token de acceso válido."))
        sp = spotipy.Spotify(auth=token)
        sp.search(q="Daft Punk", type="track", limit=1)
        return True

    def tiene_credenciales(self) -> bool:
        cfg = config.get_spotify_settings()
        return bool(cfg.get("clientId") and cfg.get("clientSecret"))

    def tiene_sesion(self) -> bool:
        if not self.tiene_credenciales():
            return False
        try:
            auth = self._crear_auth_manager(scope=_SPOTIFY_SCOPES_CACHE)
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
        auth = self._crear_auth_manager(
            client_id,
            client_secret,
            redirect_uri,
            state=state,
            scope=_SPOTIFY_SCOPES_AUTH,
        )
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
                        "<p>Ya puedes cerrar esta pestaña y volver a DeemixAccess para ver tus playlists y favoritos.</p></body></html>"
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

        auth = self._crear_auth_manager(scope=_SPOTIFY_SCOPES_CACHE)
        token_info = auth.get_cached_token()
        if not token_info:
            raise RuntimeError(_("Debes conectar primero tu cuenta de Spotify."))
        return spotipy.Spotify(auth_manager=auth)

    def _cliente_app(self):
        import spotipy
        from spotipy.cache_handler import CacheFileHandler
        from spotipy.oauth2 import SpotifyClientCredentials

        cfg = config.get_spotify_settings()
        cid = cfg.get("clientId", "").strip()
        csec = cfg.get("clientSecret", "").strip()
        if not cid or not csec:
            return None
        cache_file = config.get_spotify_config_file().parent / ".auth-cache"
        mgr = SpotifyClientCredentials(
            client_id=cid,
            client_secret=csec,
            cache_handler=CacheFileHandler(cache_path=str(cache_file)),
        )
        return spotipy.Spotify(client_credentials_manager=mgr)

    # ------------------------------------------------------------------ biblioteca usuario (OAuth)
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
                tr = (row.get("item") or row.get("track")) if isinstance(row, dict) else None
                if tr and tr.get("id"):
                    tracks.append(self._map_track(tr))
            if not resp.get("next"):
                break
            offset += len(items)
        return tracks

    def obtener_mis_playlists(self, limite_max: int = 200) -> List[Dict[str, Any]]:
        """Obtiene las playlists (propias y guardadas) del usuario conectado en Spotify."""
        sp = self._cliente_usuario()
        playlists: List[Dict[str, Any]] = []
        offset = 0
        page_size = 50
        while len(playlists) < limite_max:
            resp = sp.current_user_playlists(limit=min(page_size, limite_max - len(playlists)), offset=offset) or {}
            items = resp.get("items") or []
            if not items:
                break
            for pl in items:
                if isinstance(pl, dict) and pl.get("id"):
                    playlists.append(self._map_playlist(pl))
            if not resp.get("next"):
                break
            offset += len(items)
        return playlists

    # ------------------------------------------------------------------ extracción pública sin API (embed)
    @staticmethod
    def _extraer_embed_entity(kind: str, item_id: str) -> Dict[str, Any]:
        """Obtiene los metadatos públicos de una playlist, álbum o pista desde Spotify Embed (sin API keys)."""
        url = f"https://open.spotify.com/embed/{kind}/{item_id}"
        resp = requests.get(url, headers=_EMBED_HEADERS, timeout=15)
        if resp.status_code == 404:
            raise RuntimeError(
                _("No se encontró el contenido en Spotify o la lista es privada.")
            )
        if resp.status_code != 200:
            raise RuntimeError(
                _("Spotify devolvió el código HTTP {0} al consultar la página pública.").format(resp.status_code)
            )
        m = re.search(r'<script\s+id="__NEXT_DATA__"\s+type="application/json">(.*?)</script>', resp.text, re.S)
        if not m:
            raise RuntimeError(_("No se pudieron leer los datos públicos de Spotify."))
        payload = json.loads(m.group(1))
        entity = (
            payload.get("props", {})
            .get("pageProps", {})
            .get("state", {})
            .get("data", {})
            .get("entity")
        )
        if not isinstance(entity, dict) or not entity:
            raise RuntimeError(_("La playlist o enlace de Spotify no es público o no contiene pistas visibles."))
        return entity

    @staticmethod
    def _extraer_cover_embed(entity: Dict[str, Any]) -> str:
        cover_art = entity.get("coverArt") or {}
        sources = cover_art.get("sources") or []
        if sources and isinstance(sources[0], dict):
            return (sources[0].get("url") or "").strip()
        return ""

    @staticmethod
    def _map_embed_track(row: Dict[str, Any], album_name: str = "", pos: int = 0) -> Optional[Dict[str, Any]]:
        if not isinstance(row, dict):
            return None
        title = (row.get("title") or row.get("name") or "").strip()
        if not title:
            return None
        uri = (row.get("uri") or "").strip()
        tid = ""
        m = re.search(r"spotify:track:([A-Za-z0-9]+)", uri)
        if m:
            tid = m.group(1)
        elif row.get("id"):
            tid = str(row["id"])

        artist = (row.get("subtitle") or "").strip()
        if not artist and isinstance(row.get("artists"), list):
            artist = ", ".join(a.get("name", "") for a in row["artists"] if isinstance(a, dict) and a.get("name"))
        # Spotify embed usa a veces '\xa0' (espacio no separable) en subtítulos
        artist = artist.replace("\xa0", " ").strip()
        dur_ms = int(row.get("duration") or row.get("durationMs") or 0)
        preview_obj = row.get("audioPreview") or {}
        preview_url = (preview_obj.get("url") or "").strip() if isinstance(preview_obj, dict) else ""
        ext_url = f"https://open.spotify.com/track/{tid}" if tid else ""
        mapped = {
            "type": "track",
            "source": "spotify",
            "id": tid,
            "title": title,
            "artist": artist,
            "album": album_name,
            "extra": formato_duracion(dur_ms // 1000),
            "explicit": _("Sí") if row.get("isExplicit") else _("No"),
            "isrc": "",
            "preview": preview_url,
            "link": ext_url,
        }
        if pos:
            mapped["position"] = pos
        return mapped

    # ------------------------------------------------------------------ obtención de playlists / álbumes / pistas
    def _obtener_playlist_via_api(self, sp, playlist_id: str, limite_max: int = 2000) -> Dict[str, Any]:
        pl = sp.playlist(playlist_id) or {}
        if not pl or not pl.get("id"):
            raise RuntimeError(_("Spotify no devolvió información de la playlist."))

        tracks: List[Dict[str, Any]] = []
        offset = 0
        page_size = 50
        while len(tracks) < limite_max:
            try:
                page = sp.playlist_items(
                    playlist_id,
                    limit=min(page_size, limite_max - len(tracks)),
                    offset=offset,
                    additional_types=("track",),
                ) or {}
            except Exception:
                # Respaldo si solo están presentes las pistas en el payload inicial de sp.playlist()
                if offset == 0:
                    page = pl.get("items") or pl.get("tracks") or {}
                else:
                    raise

            rows = page.get("items") or []
            if not rows:
                break
            for row in rows:
                if not isinstance(row, dict):
                    continue
                tr = row.get("item") or row.get("track")
                if not isinstance(tr, dict):
                    continue
                if tr.get("type") and tr.get("type") != "track":
                    continue
                if not (tr.get("name") or "").strip():
                    continue
                mapped = self._map_track(tr)
                mapped["position"] = len(tracks) + 1
                tracks.append(mapped)
                if len(tracks) >= limite_max:
                    break
            if not page.get("next"):
                break
            offset += len(rows)

        playlist_dict = self._map_playlist(pl, total_override=len(tracks))
        return {"playlist": playlist_dict, "tracks": tracks}

    def obtener_playlist_completa(self, playlist_id_or_url: str, limite_max: int = 2000) -> Dict[str, Any]:
        """Obtiene metadatos y canciones de una playlist de Spotify (OAuth -> App API -> Embed público)."""
        clean_url, kind, parsed_id = self.parsear_enlace(playlist_id_or_url)
        if kind == "playlist" and parsed_id:
            pid = parsed_id
        elif re.fullmatch(r"[A-Za-z0-9]{10,40}", (playlist_id_or_url or "").strip()):
            pid = playlist_id_or_url.strip()
        else:
            raise RuntimeError(_("El enlace introducido no corresponde a una playlist válida de Spotify."))

        api_errors: List[str] = []

        # 1) Intento con sesión OAuth del usuario (admite listas privadas y >100 pistas)
        if self.tiene_sesion():
            try:
                sp_user = self._cliente_usuario()
                res = self._obtener_playlist_via_api(sp_user, pid, limite_max=limite_max)
                if res["tracks"]:
                    res["via"] = "oauth"
                    return res
            except Exception as e:
                log.info("Lectura OAuth de playlist %s falló, probando respaldo: %s", pid, e)
                api_errors.append(str(e))

        # 2) Intento con credenciales de aplicación (Client Credentials)
        if self.tiene_credenciales():
            try:
                sp_app = self._cliente_app()
                if sp_app is not None:
                    res = self._obtener_playlist_via_api(sp_app, pid, limite_max=limite_max)
                    if res["tracks"]:
                        res["via"] = "client"
                        return res
            except Exception as e:
                log.info("Lectura ClientCredentials de playlist %s falló, probando embed público: %s", pid, e)
                api_errors.append(str(e))

        # 3) Respaldo público vía Spotify Embed (no requiere API keys ni Premium; admite listas editoriales)
        try:
            entity = self._extraer_embed_entity("playlist", pid)
            title = (entity.get("name") or entity.get("title") or _("Playlist de Spotify")).strip()
            owner = (entity.get("subtitle") or "Spotify").replace("\xa0", " ").strip()
            cover = self._extraer_cover_embed(entity)
            tracks: List[Dict[str, Any]] = []
            for idx, row in enumerate(entity.get("trackList") or [], 1):
                mapped = self._map_embed_track(row, pos=idx)
                if mapped:
                    tracks.append(mapped)
            if not tracks:
                raise RuntimeError(_("La playlist de Spotify no tiene pistas accesibles públicamente."))
            playlist_dict = {
                "type": "playlist",
                "source": "spotify",
                "id": pid,
                "title": title,
                "artist": owner,
                "album": _("Playlist de Spotify"),
                "extra": _("{0} pistas").format(len(tracks)),
                "explicit": "-",
                "preview": "",
                "cover": cover,
                "link": f"https://open.spotify.com/playlist/{pid}",
            }
            return {"playlist": playlist_dict, "tracks": tracks, "via": "embed"}
        except Exception as embed_err:
            if not self.tiene_sesion():
                raise RuntimeError(
                    _(
                        "No se pudo leer esta playlist de Spotify ({0}). "
                        "Si la lista es privada, conecta tu cuenta en Preferencias (Ctrl+,) → Spotify."
                    ).format(embed_err)
                )
            detalle = api_errors[0] if api_errors else str(embed_err)
            raise RuntimeError(_("No se pudo leer la playlist de Spotify: {0}").format(detalle))

    def obtener_album_completo(self, album_id_or_url: str) -> Dict[str, Any]:
        """Obtiene metadatos y pistas de un álbum de Spotify (OAuth -> App API -> Embed público)."""
        _url, kind, parsed_id = self.parsear_enlace(album_id_or_url)
        aid = parsed_id if (kind == "album" and parsed_id) else album_id_or_url.strip()
        if not aid:
            raise RuntimeError(_("Enlace de álbum de Spotify no válido."))

        for getter in (
            (lambda: self._cliente_usuario()) if self.tiene_sesion() else None,
            (lambda: self._cliente_app()) if self.tiene_credenciales() else None,
        ):
            if getter is None:
                continue
            try:
                sp = getter()
                if sp is None:
                    continue
                alb = sp.album(aid) or {}
                if alb.get("id"):
                    artists = ", ".join(a.get("name", "") for a in (alb.get("artists") or []) if a.get("name"))
                    upc = ((alb.get("external_ids") or {}).get("upc") or "").strip()
                    tracks = []
                    tr_page = alb.get("tracks") or {}
                    for idx, tr in enumerate(tr_page.get("items") or [], 1):
                        tr_copy = dict(tr)
                        tr_copy.setdefault("album", {"name": alb.get("name") or ""})
                        mapped = self._map_track(tr_copy)
                        mapped["position"] = idx
                        tracks.append(mapped)
                    images = alb.get("images") or []
                    cover = images[0].get("url", "") if images else ""
                    return {
                        "id": aid,
                        "title": alb.get("name") or "",
                        "artist": artists,
                        "upc": upc,
                        "cover": cover,
                        "link": f"https://open.spotify.com/album/{aid}",
                        "tracks": tracks,
                    }
            except Exception as e:
                log.info("Lectura API de álbum Spotify %s falló: %s", aid, e)

        entity = self._extraer_embed_entity("album", aid)
        title = (entity.get("name") or entity.get("title") or "").strip()
        artist = (entity.get("subtitle") or "").replace("\xa0", " ").strip()
        cover = self._extraer_cover_embed(entity)
        tracks = []
        for idx, row in enumerate(entity.get("trackList") or [], 1):
            mapped = self._map_embed_track(row, album_name=title, pos=idx)
            if mapped:
                if not mapped["artist"] and artist:
                    mapped["artist"] = artist
                tracks.append(mapped)
        return {
            "id": aid,
            "title": title,
            "artist": artist,
            "upc": "",
            "cover": cover,
            "link": f"https://open.spotify.com/album/{aid}",
            "tracks": tracks,
        }

    def obtener_pista_info(self, track_id_or_url: str) -> Dict[str, Any]:
        """Obtiene metadatos de una pista de Spotify (OAuth -> App API -> Embed público)."""
        _url, kind, parsed_id = self.parsear_enlace(track_id_or_url)
        tid = parsed_id if (kind == "track" and parsed_id) else track_id_or_url.strip()
        if not tid:
            raise RuntimeError(_("Enlace de canción de Spotify no válido."))

        for getter in (
            (lambda: self._cliente_usuario()) if self.tiene_sesion() else None,
            (lambda: self._cliente_app()) if self.tiene_credenciales() else None,
        ):
            if getter is None:
                continue
            try:
                sp = getter()
                if sp is None:
                    continue
                tr = sp.track(tid) or {}
                if tr.get("id"):
                    return self._map_track(tr)
            except Exception as e:
                log.info("Lectura API de pista Spotify %s falló: %s", tid, e)

        entity = self._extraer_embed_entity("track", tid)
        mapped = self._map_embed_track(entity)
        if not mapped:
            raise RuntimeError(_("No se pudo obtener la información de esta canción en Spotify."))
        mapped["id"] = mapped["id"] or tid
        mapped["link"] = f"https://open.spotify.com/track/{mapped['id']}"
        return mapped

    # ------------------------------------------------------------------ conversión a Deezer / deemix
    @staticmethod
    def resolver_pista_en_deezer(dz, track_info: Dict[str, Any], fallback_search: bool = True) -> Optional[Dict[str, Any]]:
        """Encuentra la pista equivalente en Deezer (por ISRC o por metadatos/búsqueda)."""
        isrc = (track_info.get("isrc") or "").strip()
        if isrc:
            try:
                t = dz.api.get_track_by_ISRC(isrc)
                if isinstance(t, dict) and t.get("id") and t.get("title"):
                    return t
            except (DataException, Exception):
                pass

        if not fallback_search and isrc:
            return None

        title = (track_info.get("title") or "").strip()
        artist = (track_info.get("artist") or "").strip()
        album = (track_info.get("album") or "").strip()
        if not title:
            return None

        first_artist = re.split(r"\s*(?:,|&|feat\.|ft\.)\s*", artist, maxsplit=1, flags=re.I)[0].strip() or artist
        clean_title = _limpiar_titulo_feat(title)

        intentos = [
            (artist, title, album),
            (first_artist, title, ""),
        ]
        if clean_title and clean_title != title:
            intentos.append((first_artist, clean_title, ""))

        seen = set()
        for art_q, tit_q, alb_q in intentos:
            key = (art_q.lower(), tit_q.lower(), alb_q.lower())
            if not art_q or not tit_q or key in seen:
                continue
            seen.add(key)
            try:
                tid = dz.api.get_track_id_from_metadata(art_q, tit_q, alb_q)
                if tid and str(tid) != "0":
                    t = dz.api.get_track(tid)
                    if isinstance(t, dict) and t.get("id"):
                        return t
            except Exception:
                pass

        # Último recurso: búsqueda libre verificando coincidencia razonable del título
        query = f"{first_artist} {clean_title or title}".strip()
        if query:
            try:
                res = dz.api.search_track(query, limit=5) or {}
                norm_target = _normalizar_texto(clean_title or title)
                norm_artist = _normalizar_texto(first_artist)
                for cand in res.get("data") or []:
                    cand_title = _normalizar_texto(cand.get("title", ""))
                    cand_artist = _normalizar_texto((cand.get("artist") or {}).get("name", ""))
                    if not cand_title:
                        continue
                    title_ok = (norm_target in cand_title) or (cand_title in norm_target)
                    artist_ok = (not norm_artist) or (norm_artist in cand_artist) or (cand_artist in norm_artist)
                    if title_ok and artist_ok and cand.get("id"):
                        return dz.api.get_track(cand["id"])
            except Exception:
                pass

        return None

    @staticmethod
    def _crear_placeholder_pista(track_info: Dict[str, Any], pos: int) -> Dict[str, Any]:
        return {
            "id": "0",
            "title": track_info.get("title") or _("Desconocido"),
            "duration": 0,
            "md5_origin": 0,
            "media_version": 0,
            "filesizes": {},
            "album": {
                "title": track_info.get("album") or "",
                "md5_image": "",
            },
            "artist": {
                "id": 0,
                "name": (track_info.get("artist") or _("Desconocido")).split(",")[0].strip(),
            },
            "position": pos,
        }

    @staticmethod
    def _construir_playlist_api(dz, pl_info: Dict[str, Any], num_tracks: int, explicit: bool) -> Dict[str, Any]:
        cover = (pl_info.get("cover") or "").strip()
        try:
            various_artist = dz.api.get_artist(5080)
        except Exception:
            various_artist = {"id": 5080, "name": "Various Artists", "type": "artist"}

        return {
            "checksum": pl_info.get("id", ""),
            "collaborative": False,
            "creation_date": "XXXX-00-00",
            "creator": {
                "id": pl_info.get("owner_id") or "spotify",
                "name": pl_info.get("artist") or "Spotify",
                "tracklist": "",
                "type": "user",
            },
            "description": pl_info.get("description") or "",
            "duration": 0,
            "fans": 0,
            "id": pl_info.get("id", ""),
            "is_loved_track": False,
            "link": pl_info.get("link", ""),
            "nb_tracks": num_tracks,
            "picture": cover or None,
            "picture_small": cover or _DEFAULT_PLAYLIST_COVERS["small"],
            "picture_medium": cover or _DEFAULT_PLAYLIST_COVERS["medium"],
            "picture_big": cover or _DEFAULT_PLAYLIST_COVERS["big"],
            "picture_xl": cover or _DEFAULT_PLAYLIST_COVERS["xl"],
            "picture_thumbnail": cover or _DEFAULT_PLAYLIST_COVERS["thumb"],
            "public": True,
            "share": pl_info.get("link", ""),
            "title": pl_info.get("title") or _("Playlist de Spotify"),
            "tracklist": "",
            "type": "playlist",
            "explicit": explicit,
            "various_artist": various_artist,
        }

    def generar_objeto_descarga(
        self,
        dz,
        link: str,
        bitrate: int,
        settings: dict,
        listener=None,
        is_canceled_cb: Optional[Callable[[], bool]] = None,
        on_status: Optional[Callable[[str, str, str, int], None]] = None,
    ):
        """Convierte cualquier enlace de Spotify (playlist, álbum o pista) en un DownloadObject de deemix."""
        _clean_url, kind, item_id = self.parsear_enlace(link)
        if not kind or not item_id:
            raise RuntimeError(_("Enlace de Spotify no reconocido (se admiten playlists, álbumes y canciones)."))

        sp_cfg = config.get_spotify_settings()
        fallback_search = bool(sp_cfg.get("fallbackSearch", True))

        if kind == "track":
            tr_info = self.obtener_pista_info(item_id)
            if on_status:
                on_status(tr_info.get("title", ""), tr_info.get("artist", ""), "track", 1)
            dz_track = self.resolver_pista_en_deezer(dz, tr_info, fallback_search=fallback_search)
            if not dz_track or not dz_track.get("id"):
                raise TrackNotOnDeezer(f"https://open.spotify.com/track/{item_id}")
            return generateTrackItem(dz, str(dz_track["id"]), bitrate)

        if kind == "album":
            alb_info = self.obtener_album_completo(item_id)
            if on_status:
                on_status(alb_info.get("title", ""), alb_info.get("artist", ""), "album", max(1, len(alb_info.get("tracks") or [])))
            upc = (alb_info.get("upc") or "").strip()
            if upc:
                try:
                    return generateAlbumItem(dz, f"upc:{upc}", bitrate)
                except GenerationError:
                    pass
            # Buscar álbum equivalente en Deezer por artista y título
            art_first = (alb_info.get("artist") or "").split(",")[0].strip()
            q = f"{art_first} {alb_info.get('title', '')}".strip()
            if q:
                try:
                    res = dz.api.search_album(q, limit=5) or {}
                    norm_t = _normalizar_texto(alb_info.get("title", ""))
                    for cand in res.get("data") or []:
                        cand_t = _normalizar_texto(cand.get("title", ""))
                        if cand.get("id") and (norm_t == cand_t or norm_t in cand_t or cand_t in norm_t):
                            return generateAlbumItem(dz, str(cand["id"]), bitrate)
                except Exception:
                    pass
            # Si no coincide el álbum completo en Deezer, descargar pista a pista como colección
            tracks = alb_info.get("tracks") or []
            if not tracks:
                raise AlbumNotOnDeezer(f"https://open.spotify.com/album/{item_id}")
            return self._convertir_pistas_a_coleccion(
                dz,
                {
                    "id": item_id,
                    "title": alb_info.get("title") or _("Álbum de Spotify"),
                    "artist": alb_info.get("artist") or "Spotify",
                    "cover": alb_info.get("cover") or "",
                    "link": alb_info.get("link") or f"https://open.spotify.com/album/{item_id}",
                },
                tracks,
                bitrate,
                settings,
                fallback_search=fallback_search,
                listener=listener,
                is_canceled_cb=is_canceled_cb,
            )

        # kind == "playlist"
        pl_res = self.obtener_playlist_completa(item_id)
        pl_info = pl_res["playlist"]
        tracks = pl_res["tracks"]
        if on_status:
            on_status(pl_info.get("title", ""), pl_info.get("artist", ""), "spotify_playlist", max(1, len(tracks)))

        return self._convertir_pistas_a_coleccion(
            dz,
            pl_info,
            tracks,
            bitrate,
            settings,
            fallback_search=fallback_search,
            listener=listener,
            is_canceled_cb=is_canceled_cb,
        )

    def _convertir_pistas_a_coleccion(
        self,
        dz,
        pl_info: Dict[str, Any],
        tracks: List[Dict[str, Any]],
        bitrate: int,
        settings: dict,
        fallback_search: bool = True,
        listener=None,
        is_canceled_cb: Optional[Callable[[], bool]] = None,
    ) -> Collection:
        total = len(tracks)
        if total == 0:
            raise RuntimeError(_("La lista de Spotify no contiene pistas para descargar."))

        explicit = any(t.get("explicit") == _("Sí") for t in tracks)
        playlist_api = self._construir_playlist_api(dz, pl_info, total, explicit)
        workers = max(1, min(6, int(settings.get("queueConcurrency", 3) or 3)))

        def _convertir_una(pos_idx: int, t_info: Dict[str, Any]) -> Dict[str, Any]:
            if is_canceled_cb and is_canceled_cb():
                return self._crear_placeholder_pista(t_info, pos_idx + 1)
            dz_t = self.resolver_pista_en_deezer(dz, t_info, fallback_search=fallback_search)
            if dz_t:
                dz_t = dict(dz_t)
                dz_t["position"] = pos_idx + 1
                return dz_t
            return self._crear_placeholder_pista(t_info, pos_idx + 1)

        collection_tracks: List[Optional[Dict[str, Any]]] = [None] * total
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [(idx, executor.submit(_convertir_una, idx, tr)) for idx, tr in enumerate(tracks)]
            for idx, fut in futures:
                if is_canceled_cb and is_canceled_cb():
                    break
                collection_tracks[idx] = fut.result()

        resolved_tracks = [t for t in collection_tracks if t is not None]
        dl_obj = Collection({
            "type": "spotify_playlist",
            "id": pl_info.get("id", ""),
            "bitrate": bitrate,
            "title": pl_info.get("title") or _("Playlist de Spotify"),
            "artist": pl_info.get("artist") or "Spotify",
            "cover": playlist_api["picture_thumbnail"],
            "explicit": explicit,
            "size": len(resolved_tracks),
            "collection": {
                "tracks": resolved_tracks,
                "playlistAPI": playlist_api,
            },
        })
        if is_canceled_cb and is_canceled_cb():
            dl_obj.isCanceled = True
        return dl_obj

    # ------------------------------------------------------------------ mapeadores y vista previa
    @staticmethod
    def _map_track(tr: Dict[str, Any]) -> Dict[str, Any]:
        tid = str(tr.get("id", ""))
        artists = ", ".join(a.get("name", "") for a in (tr.get("artists") or []) if isinstance(a, dict) and a.get("name"))
        album = (tr.get("album") or {}).get("name") or ""
        dur_ms = int(tr.get("duration_ms") or 0)
        isrc = ((tr.get("external_ids") or {}).get("isrc") or "").strip()
        ext_url = ((tr.get("external_urls") or {}).get("spotify") or "").strip() or (
            f"https://open.spotify.com/track/{tid}" if tid else ""
        )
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
    def _map_playlist(pl: Dict[str, Any], total_override: Optional[int] = None) -> Dict[str, Any]:
        pid = str(pl.get("id", ""))
        owner = pl.get("owner") or {}
        owner_name = owner.get("display_name") or owner.get("id") or "Spotify"
        tracks_meta = pl.get("items") if isinstance(pl.get("items"), dict) else pl.get("tracks")
        total = total_override
        if total is None and isinstance(tracks_meta, dict) and tracks_meta.get("total") is not None:
            total = int(tracks_meta["total"])
        images = pl.get("images") or []
        cover = images[0].get("url", "") if (images and isinstance(images[0], dict)) else ""
        ext_url = ((pl.get("external_urls") or {}).get("spotify") or "").strip() or f"https://open.spotify.com/playlist/{pid}"
        return {
            "type": "playlist",
            "source": "spotify",
            "id": pid,
            "title": pl.get("name") or _("Playlist sin título"),
            "artist": owner_name,
            "owner_id": str(owner.get("id") or ""),
            "description": (pl.get("description") or "").strip(),
            "album": _("Playlist de Spotify"),
            "extra": _("{0} pistas").format(total) if total is not None else _("Playlist"),
            "explicit": "-",
            "preview": "",
            "cover": cover,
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
        dz_t = SpotifyService.resolver_pista_en_deezer(deezer_service.dz, item, fallback_search=True)
        if dz_t:
            prev = (dz_t.get("preview") or "").strip()
            if prev:
                return prev
        return ""


spotify_service = SpotifyService()
