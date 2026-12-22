# DeemixAccess

Cliente accesible de Deezer para Windows y macOS basado en **Python**, **wxPython** y **deemix**, diseñado íntegramente para manejo por teclado y lectores de pantalla (**NVDA**, **JAWS**, **Narrador de Windows** y **VoiceOver**).

## Características principales

- **Inicio de sesión con cookie ARL** con almacenamiento protegido y verificación inmediata del plan/calidad máxima de la cuenta (`HiFi FLAC`, `MP3 320`, `MP3 128`).
- **Buscador accesible** por canciones, álbumes, artistas y playlists, con navegación columna a columna (`Flecha Izquierda`/`Derecha` y `Ctrl+1..9`).
- **Descarga directa por enlace** pegando una o varias URLs de Deezer (`deezer.com` / `deezer.page.link`) o Spotify (`open.spotify.com` / `spotify.link` / `spoti.fi`), incluidas playlists públicas sin necesidad de credenciales de Spotify.
- **Mis Playlists, Mis Favoritos, Favoritos de Spotify y Playlists de Spotify** para explorar y descargar tu propia biblioteca y listas públicas.
- **Cola de descargas accesible** con anuncios de progreso hablados, pausa/reanudación, cancelación y reintento.
- **Calidades y metadatos completos:** `FLAC (1411 kbps)`, `MP3 320 kbps`, `MP3 128 kbps`, carátulas incrustadas y locales, etiquetas ID3/FLAC y letras sincronizadas (`.lrc`).
- **Plantillas de carpetas y nombres** configurables con modelos rápidos.
- **Reproductor integrado de vistas previas (30 s)** y **visor de letras** normal y sincronizada.
- **Ayuda accesible:** `Ctrl+H` (ayuda contextual sobre cualquier botón, lista o cuadro), `F1` (Manual HTML) y `Ctrl+F1` (Atajos HTML).

## Ejecución desde código fuente

```bash
pip install -r requirements.txt
python main.py
```

## Compilar ejecutable portable

```bash
python build_exe.py
```
