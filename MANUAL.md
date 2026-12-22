# DeemixAccess — Manual de Usuario

**Versión 1.0.3**

## 1. Introducción
DeemixAccess es un cliente accesible para descargar y explorar música desde Deezer usando el motor **deemix**, con controles nativos del sistema para lectores de pantalla (**NVDA**, **JAWS**, **Narrador** en Windows y **VoiceOver** en macOS).

## 2. Configurar tu cookie ARL
1. Pulsa **Ctrl+L** o entra en **Cuenta → Iniciar sesión / Configurar cookie ARL...**
2. Pega el valor de tu cookie `arl` (extraída de tu navegador en `https://www.deezer.com` mediante `F12` → Aplicación/Almacenamiento → Cookies → `arl`).
3. Pulsa **Comprobar ARL ahora** para confirmar tu usuario y calidad disponible, y luego **Guardar e iniciar sesión**.

## 3. Buscar y explorar contenido
- Pulsa **Alt+1** para moverte por las secciones: *Buscador*, *Descargar por enlace*, *Mis Playlists*, *Mis Favoritos*, *Favoritos de Spotify*, *Playlists de Spotify* y *Cola de descargas*.
- En el **Buscador** (**Alt+2**), escribe tu búsqueda, selecciona el tipo (*Canciones*, *Álbumes*, *Artistas*, *Playlists*) y pulsa **Intro**.
- En las listas puedes:
  - Moverte arriba/abajo para cambiar de fila.
  - Pulsar **Flecha Izquierda / Derecha** o **Ctrl+1..9** para leer columna a columna.
  - Pulsar **Espacio** para seleccionar o deseleccionar elementos para descargar.
  - Pulsar **Intro** para abrir álbumes/playlists (canciones) o artistas (álbumes), o descargar la selección marcada (o la canción enfocada si no hay ninguna marcada).
  - Pulsar **Aplicaciones** o **Mayús+F10** para abrir el menú contextual (descargar, vista previa, letra, copiar o abrir enlace).

## 4. Descargar por enlace directo y usar Spotify
En la sección **Descargar por enlace**, pega una o varias URLs de **Deezer** o **Spotify** (canción, álbum, playlist o artista, incluidos enlaces cortos `spotify.link` / `spoti.fi`), elige opcionalmente una calidad puntual y pulsa **Añadir enlaces a la cola**.

- **Playlists públicas de Spotify sin credenciales:** puedes descargar cualquier lista, álbum o canción pública de Spotify (hasta 100 pistas por lista) directamente desde **Descargar por enlace** o explorarla pista a pista desde **Playlists de Spotify → Abrir enlace de playlist...**, sin configurar claves ni tener cuenta Premium de Spotify.
- **Playlists privadas, listas largas (+100 pistas) y Favoritos de Spotify:** para listar tus propias playlists y canciones guardadas de Spotify, configura tus credenciales gratuitas de Spotify for Developers en **Preferencias (`Ctrl+,`) → Spotify** y pulsa **Conectar Spotify...**.

### Cómo obtener tus credenciales de Spotify for Developers (opcional, gratis)
Si deseas acceder también a tus **Favoritos de Spotify**, a tus **Playlists privadas de Spotify** o a listas de más de 100 pistas, crea tu aplicación gratuita en Spotify:
1. Entra en [Spotify for Developers](https://developer.spotify.com/dashboard) e inicia sesión con tu cuenta de Spotify (vale una cuenta gratuita).
2. Pulsa **Create app**.
3. Rellena el formulario:
   - **App name**: por ejemplo, `DeemixAccess`.
   - **App description**: por ejemplo, `Uso personal en DeemixAccess`.
   - **Redirect URI**: escribe exactamente `http://127.0.0.1:8888/callback` y pulsa **Add**. *(Importante: Spotify no admite `localhost`; debe ser `127.0.0.1` con puerto).*
   - Marca la casilla de aceptación de los términos (*Developer Terms of Service*) y pulsa **Save**.
4. Dentro de tu aplicación recién creada, abre **Settings** (arriba a la derecha):
   - Copia el **Client ID**.
   - Pulsa **View client secret** y copia el **Client Secret**.
5. En DeemixAccess, abre **Preferencias (`Ctrl+,`) → Spotify**:
   - Pega **Spotify Client ID** y **Spotify Client Secret**.
   - Comprueba que **Redirect URI** sea `http://127.0.0.1:8888/callback`.
   - Pulsa **Comprobar credenciales** para verificar la conexión y luego **Guardar**.

### Ver y descargar tus Favoritos y Playlists de Spotify
1. Con las credenciales guardadas, ve a la sección **Favoritos de Spotify** o **Playlists de Spotify** (desde el árbol principal con `Alt+1`) o entra en **Preferencias → Spotify**.
2. Pulsa **Conectar Spotify...**: se abrirá tu navegador para que aceptes el permiso de lectura de biblioteca y playlists.
3. Al aceptar, la ventana del navegador te indicará que ya puedes cerrarla y DeemixAccess cargará automáticamente tu biblioteca de Spotify.
4. En **Playlists de Spotify** puedes pulsar **Intro** para ver las canciones de una lista (y preescucharlas o descargar pistas sueltas), marcar varias con **Espacio** para descargarlas completas, o usar **Abrir enlace de playlist...** para explorar cualquier lista pública sin iniciar sesión en Spotify.

## 5. Preferencias, calidades y plantillas (**Ctrl+,**)
- **Descargas y Calidad:** carpeta de salida, calidad (`FLAC`, `MP3 320`, `MP3 128`), reducción automática y política ante archivos existentes.
- **Carpetas y Plantillas:** subcarpetas de artista/álbum/playlist/disco y plantillas de nombre (`%artist%`, `%title%`, `%album%`, `%tracknumber%`, `%position%`).
- **Etiquetas y Letras:** carátula incrustada, `cover.jpg`, letras sincronizadas `.lrc`, `.m3u8` y ReplayGain.
- **Accesibilidad y Audio:** frecuencia de avisos hablados (cada 25%, 50%, solo inicio/fin o silencioso), braille, volumen de vista previa y formato de lectura por columnas.
- **Spotify:** configuración de `Client ID`, `Client Secret`, `Redirect URI`, conexión de cuenta para favoritos y búsqueda alternativa por artista/título.

## 6. Ayuda contextual (**Ctrl+H**)
En cualquier botón, casilla, desplegable, árbol o lista de toda la aplicación, pulsa **Ctrl+H** para escuchar una explicación detallada de qué hace ese control y sus atajos.
