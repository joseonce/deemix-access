# -*- coding: utf-8 -*-
"""Servicio de conexión, búsqueda y catálogo de Deezer mediante deezer-py."""

import logging
import re
import threading
from typing import Any, Dict, List, Optional

from deezer import Deezer, TrackFormats

log = logging.getLogger(__name__)


def formato_duracion(segundos: Any) -> str:
    try:
        total = max(0, int(segundos or 0))
    except (TypeError, ValueError):
        return "0:00"
    mins, secs = divmod(total, 60)
    hrs, mins = divmod(mins, 60)
    if hrs:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def bitrate_desde_clave(clave: str) -> int:
    mapa = {
        "FLAC": TrackFormats.FLAC,
        "MP3_320": TrackFormats.MP3_320,
        "MP3_128": TrackFormats.MP3_128,
        str(TrackFormats.FLAC): TrackFormats.FLAC,
        str(TrackFormats.MP3_320): TrackFormats.MP3_320,
        str(TrackFormats.MP3_128): TrackFormats.MP3_128,
    }
    return mapa.get(str(clave).upper(), TrackFormats.MP3_320)


def etiqueta_bitrate(bitrate: Any) -> str:
    b = str(bitrate)
    if b == str(TrackFormats.FLAC) or b.upper() == "FLAC":
        return "FLAC (1411 kbps)"
    if b == str(TrackFormats.MP3_128) or b.upper() == "MP3_128":
        return "MP3 128 kbps"
    return "MP3 320 kbps"


class DeezerService:
    """Encapsula la sesión y consultas a Deezer de forma segura entre hilos."""

    def __init__(self):
        self._lock = threading.RLock()
        self.dz = Deezer()
        self.logged_in = False
        self.last_error = ""

    def login_arl(self, arl: str) -> Dict[str, Any]:
        arl = (arl or "").strip()
        if not arl:
            self.logged_in = False
            self.last_error = _("La cookie ARL está vacía.")
            return {"ok": False, "error": self.last_error}
        with self._lock:
            try:
                dz = Deezer()
                ok = dz.login_via_arl(arl)
                if not ok:
                    self.logged_in = False
                    self.last_error = _("Cookie ARL no válida o caducada.")
                    return {"ok": False, "error": self.last_error}
                self.dz = dz
                self.logged_in = True
                self.last_error = ""
                return {"ok": True, "user": self.resumen_cuenta()}
            except Exception as e:
                log.exception("Error iniciando sesión con ARL")
                self.logged_in = False
                self.last_error = str(e)
                return {"ok": False, "error": str(e)}

    def logout(self):
        with self._lock:
            self.dz = Deezer()
            self.logged_in = False
            self.last_error = ""

    def resumen_cuenta(self) -> Dict[str, Any]:
        with self._lock:
            u = getattr(self.dz, "current_user", None) or {}
            if not self.logged_in or not u:
                return {
                    "logged_in": False,
                    "name": _("Sin sesión"),
                    "quality": _("Solo vistas previas"),
                    "can_lossless": False,
                    "can_hq": False,
                    "country": "",
                }
            lossless = bool(u.get("can_stream_lossless"))
            hq = bool(u.get("can_stream_hq"))
            if lossless:
                calidad = "HiFi / FLAC (1411 kbps)"
            elif hq:
                calidad = "HQ / MP3 320 kbps"
            else:
                calidad = "Estándar / MP3 128 kbps"
            return {
                "logged_in": True,
                "id": u.get("id", ""),
                "name": u.get("name") or _("Usuario Deezer"),
                "quality": calidad,
                "can_lossless": lossless,
                "can_hq": hq,
                "country": u.get("country", ""),
                "loved_tracks": u.get("loved_tracks", ""),
            }

    def buscar(self, consulta: str, tipo: str = "track", limite: int = 40) -> List[Dict[str, Any]]:
        """Busca canciones, álbumes, artistas o playlists en Deezer."""
        q = (consulta or "").strip()
        if not q:
            return []
        api = self.dz.api
        if tipo == "album":
            resp = api.search_album(q, limit=limite)
            return [self._map_album(it) for it in resp.get("data", [])]
        if tipo == "artist":
            resp = api.search_artist(q, limit=limite)
            return [self._map_artist(it) for it in resp.get("data", [])]
        if tipo == "playlist":
            resp = api.search_playlist(q, limit=limite)
            return [self._map_playlist(it) for it in resp.get("data", [])]
        resp = api.search_track(q, limit=limite)
        return [self._map_track(it) for it in resp.get("data", [])]

    def obtener_pistas_coleccion(self, tipo: str, item_id: str) -> List[Dict[str, Any]]:
        """Obtiene las pistas de un álbum, playlist o las más escuchadas de un artista."""
        api = self.dz.api
        if tipo == "album":
            album = api.get_album(item_id)
            album_titulo = album.get("title", "")
            resp = api.get_album_tracks(item_id)
            out = []
            for idx, it in enumerate(resp.get("data", []), 1):
                if "album" not in it:
                    it["album"] = {"id": item_id, "title": album_titulo}
                d = self._map_track(it)
                d["position"] = idx
                out.append(d)
            return out
        if tipo == "playlist":
            resp = api.get_playlist_tracks(item_id)
            out = []
            for idx, it in enumerate(resp.get("data", []), 1):
                d = self._map_track(it)
                d["position"] = idx
                out.append(d)
            return out
        if tipo == "artist":
            resp = api.get_artist_top(item_id, limit=50)
            out = []
            for idx, it in enumerate(resp.get("data", []), 1):
                d = self._map_track(it)
                d["position"] = idx
                out.append(d)
            return out
        return []

    def obtener_albumes_artista(self, artist_id: str, artist_name: str = "") -> List[Dict[str, Any]]:
        resp = self.dz.api.get_artist_albums(artist_id, limit=100)
        out = []
        for it in resp.get("data", []):
            d = self._map_album(it)
            if not d["artist"] and artist_name:
                d["artist"] = artist_name
            if not d.get("artist_id") and artist_id:
                d["artist_id"] = str(artist_id)
            out.append(d)
        return out

    def obtener_mis_playlists(self) -> List[Dict[str, Any]]:
        if not self.logged_in:
            raise RuntimeError(_("Debes iniciar sesión con tu cookie ARL para ver tus playlists."))
        uid = self.dz.current_user.get("id")
        if not uid:
            return []
        resp = self.dz.api.get_user_playlists(uid, limit=100)
        return [self._map_playlist(it) for it in resp.get("data", [])]

    def obtener_mis_favoritos(self, limite: int = 100) -> List[Dict[str, Any]]:
        if not self.logged_in:
            raise RuntimeError(_("Debes iniciar sesión con tu cookie ARL para ver tus favoritos."))
        loved_id = self.dz.current_user.get("loved_tracks")
        if loved_id:
            resp = self.dz.api.get_playlist_tracks(loved_id, limit=limite)
            return [self._map_track(it) for it in resp.get("data", [])]
        uid = self.dz.current_user.get("id")
        if not uid:
            return []
        resp = self.dz.api.get_user_tracks(uid, limit=limite)
        return [self._map_track(it) for it in resp.get("data", [])]

    def obtener_letra(self, track_id: str) -> Dict[str, Any]:
        """Devuelve letra plana y sincronizada (.lrc) si existe para la canción."""
        data = self.dz.gw.get_track_lyrics(str(track_id)) or {}
        plain = (data.get("LYRICS_TEXT") or "").strip()
        synced_rows = data.get("LYRICS_SYNC_JSON") or []
        lrc_lines = []
        for row in synced_rows:
            ts = (row.get("lrc_timestamp") or "").strip()
            line = (row.get("line") or "").strip()
            if ts:
                lrc_lines.append(f"{ts} {line}".rstrip())
        lrc = "\n".join(lrc_lines).strip()
        if not plain and lrc_lines:
            plain = "\n".join((r.get("line") or "") for r in synced_rows).strip()
        return {
            "plain": plain,
            "lrc": lrc,
            "writers": (data.get("LYRICS_WRITERS") or "").strip(),
            "copyright": (data.get("LYRICS_COPYRIGHTS") or "").strip(),
        }

    def obtener_url_preview(self, item: Dict[str, Any]) -> str:
        url = (item.get("preview") or "").strip()
        if url:
            return url
        if item.get("type") == "track" and item.get("id"):
            try:
                t = self.dz.api.get_track(item["id"])
                return (t.get("preview") or "").strip()
            except Exception:
                pass
        return ""

    def resolver_coleccion_item(self, item: Dict[str, Any], objetivo: str) -> Optional[Dict[str, Any]]:
        """Resuelve el álbum o artista de un ítem (pista de Deezer/Spotify o álbum) para listar su contenido."""
        if not item:
            return None
        tipo = item.get("type", "")
        es_spotify = item.get("source") == "spotify"

        if objetivo == "album":
            if tipo == "album" and item.get("id") and not es_spotify:
                return item
            alb_id = str(item.get("album_id") or "").strip()
            if alb_id:
                return {
                    "type": "album",
                    "id": alb_id,
                    "title": item.get("album", "") or item.get("title", ""),
                    "artist": item.get("artist", ""),
                    "link": f"https://www.deezer.com/album/{alb_id}",
                }
            dz_track = self._buscar_pista_deezer_equivalente(item)
            if dz_track:
                alb = dz_track.get("album") or {}
                if alb.get("id"):
                    return self._map_album({**alb, "artist": dz_track.get("artist") or {}})
            if es_spotify:
                q = f"{(item.get('artist') or '').split(',')[0].strip()} {item.get('album') or ''}".strip()
                if q:
                    res = self.dz.api.search_album(q, limit=1) or {}
                    data = res.get("data") or []
                    if data:
                        return self._map_album(data[0])
            return None

        if objetivo == "artist":
            if tipo == "artist" and item.get("id") and not es_spotify:
                return item
            art_id = str(item.get("artist_id") or "").strip()
            if art_id:
                return {
                    "type": "artist",
                    "id": art_id,
                    "title": item.get("artist", ""),
                    "artist": _("Artista"),
                    "link": f"https://www.deezer.com/artist/{art_id}",
                }
            if not es_spotify and item.get("id"):
                try:
                    raw = self.dz.api.get_album(item["id"]) if tipo == "album" else self.dz.api.get_track(item["id"])
                    art = (raw or {}).get("artist") or {}
                    if art.get("id"):
                        return self._map_artist(art)
                except Exception:
                    pass
            dz_track = self._buscar_pista_deezer_equivalente(item)
            if dz_track and (dz_track.get("artist") or {}).get("id"):
                return self._map_artist(dz_track["artist"])
            art_name = (item.get("artist") or "").split(",")[0].strip()
            if art_name:
                res = self.dz.api.search_artist(art_name, limit=1) or {}
                data = res.get("data") or []
                if data:
                    return self._map_artist(data[0])
            return None

        return None

    def _buscar_pista_deezer_equivalente(self, item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if item.get("source") != "spotify" and item.get("type") == "track" and item.get("id"):
            try:
                return self.dz.api.get_track(item["id"])
            except Exception:
                return None
        isrc = (item.get("isrc") or "").strip()
        if isrc:
            try:
                t = self.dz.api.get_track_by_ISRC(isrc)
                if t and t.get("id"):
                    return t
            except Exception:
                pass
        artist = (item.get("artist") or "").split(",")[0].strip()
        title = (item.get("title") or "").strip()
        album = (item.get("album") or "").strip()
        if artist and title:
            try:
                tid = self.dz.api.get_track_id_from_metadata(artist, title, album)
                if tid and str(tid) != "0":
                    return self.dz.api.get_track(tid)
            except Exception:
                pass
        return None

    @staticmethod
    def extraer_enlaces(texto: str) -> List[str]:
        """Extrae enlaces válidos de Deezer o Spotify (uno por línea o separados por espacios)."""
        enlaces = []
        for token in re.split(r"[\s,;]+", texto or ""):
            t = token.strip()
            tl = t.lower()
            if not t:
                continue
            if (
                "deezer.com" in tl
                or "deezer.page.link" in tl
                or "open.spotify.com" in tl
                or "link.tospotify.com" in tl
                or "spotify.link" in tl
                or "spoti.fi" in tl
                or tl.startswith("spotify:")
            ):
                enlaces.append(t)
        return enlaces

    @staticmethod
    def _map_track(it: Dict[str, Any]) -> Dict[str, Any]:
        tid = str(it.get("id", ""))
        art_obj = it.get("artist") or {}
        alb_obj = it.get("album") or {}
        artist = art_obj.get("name") or ""
        album = alb_obj.get("title") or ""
        dur = formato_duracion(it.get("duration"))
        expl = bool(it.get("explicit_lyrics"))
        link = it.get("link") or f"https://www.deezer.com/track/{tid}"
        return {
            "type": "track",
            "id": tid,
            "title": it.get("title") or "",
            "artist": artist,
            "artist_id": str(art_obj.get("id") or ""),
            "album": album,
            "album_id": str(alb_obj.get("id") or ""),
            "extra": dur,
            "explicit": _("Sí") if expl else _("No"),
            "preview": it.get("preview") or "",
            "link": link,
        }

    @staticmethod
    def _map_album(it: Dict[str, Any]) -> Dict[str, Any]:
        aid = str(it.get("id", ""))
        art_obj = it.get("artist") or {}
        artist = art_obj.get("name") or ""
        nb = it.get("nb_tracks")
        rel = (it.get("release_date") or "").strip()
        if nb is not None:
            extra = _("{0} pistas").format(nb)
        elif rel:
            extra = rel
        else:
            extra = _("Álbum")
        expl = bool(it.get("explicit_lyrics"))
        link = it.get("link") or f"https://www.deezer.com/album/{aid}"
        return {
            "type": "album",
            "id": aid,
            "title": it.get("title") or "",
            "artist": artist,
            "artist_id": str(art_obj.get("id") or ""),
            "album": it.get("record_type", "").capitalize() or _("Álbum"),
            "extra": extra,
            "release_date": rel,
            "explicit": _("Sí") if expl else _("No"),
            "preview": "",
            "link": link,
        }

    @staticmethod
    def _map_artist(it: Dict[str, Any]) -> Dict[str, Any]:
        arid = str(it.get("id", ""))
        nb_alb = it.get("nb_album")
        nb_fan = it.get("nb_fan")
        partes = []
        if nb_alb is not None:
            partes.append(_("{0} álbumes").format(nb_alb))
        if nb_fan is not None:
            partes.append(_("{0} fans").format(nb_fan))
        link = it.get("link") or f"https://www.deezer.com/artist/{arid}"
        return {
            "type": "artist",
            "id": arid,
            "title": it.get("name") or "",
            "artist": _("Artista"),
            "album": "-",
            "extra": ", ".join(partes) if partes else "-",
            "explicit": "-",
            "preview": "",
            "link": link,
        }

    @staticmethod
    def _map_playlist(it: Dict[str, Any]) -> Dict[str, Any]:
        pid = str(it.get("id", ""))
        user = (it.get("user") or {}).get("name") or _("Comunidad")
        nb = it.get("nb_tracks")
        extra = _("{0} pistas").format(nb) if nb is not None else _("Playlist")
        link = it.get("link") or f"https://www.deezer.com/playlist/{pid}"
        return {
            "type": "playlist",
            "id": pid,
            "title": it.get("title") or "",
            "artist": user,
            "album": _("Playlist"),
            "extra": extra,
            "explicit": "-",
            "preview": "",
            "link": link,
        }


deezer_service = DeezerService()
