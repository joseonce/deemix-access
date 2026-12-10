# DeemixAccess — Manual de Usuario

**Versión 1.0.1**

## 1. Introducción
DeemixAccess es un cliente accesible para descargar y explorar música desde Deezer usando el motor **deemix**, con controles nativos del sistema para lectores de pantalla (**NVDA**, **JAWS**, **Narrador** en Windows y **VoiceOver** en macOS).

## 2. Configurar tu cookie ARL
1. Pulsa **Ctrl+L** o entra en **Cuenta → Iniciar sesión / Configurar cookie ARL...**
2. Pega el valor de tu cookie `arl` (extraída de tu navegador en `https://www.deezer.com` mediante `F12` → Aplicación/Almacenamiento → Cookies → `arl`).
3. Pulsa **Comprobar ARL ahora** para confirmar tu usuario y calidad disponible, y luego **Guardar e iniciar sesión**.

## 3. Buscar y explorar contenido
- Pulsa **Alt+1** para moverte por las secciones: *Buscador*, *Descargar por enlace*, *Mis Playlists*, *Mis Favoritos* y *Cola de descargas*.
- En el **Buscador** (**Alt+2**), escribe tu búsqueda, selecciona el tipo (*Canciones*, *Álbumes*, *Artistas*, *Playlists*) y pulsa **Intro**.
- En las listas puedes:
  - Moverte arriba/abajo para cambiar de fila.
  - Pulsar **Flecha Izquierda / Derecha** o **Ctrl+1..9** para leer columna a columna.
  - Pulsar **Espacio** para seleccionar o deseleccionar elementos para descargar.
  - Pulsar **Intro** para abrir álbumes/playlists (canciones) o artistas (álbumes), o descargar la selección marcada (o la canción enfocada si no hay ninguna marcada).
  - Pulsar **Aplicaciones** o **Mayús+F10** para abrir el menú contextual (descargar, vista previa, letra, copiar o abrir enlace).

## 4. Descargar por enlace directo
En la sección **Descargar por enlace**, pega una o varias URLs de Deezer (canción, álbum, playlist o artista), elige opcionalmente una calidad puntual y pulsa **Añadir enlaces a la cola**.

## 5. Preferencias, calidades y plantillas (**Ctrl+,**)
- **Descargas y Calidad:** carpeta de salida, calidad (`FLAC`, `MP3 320`, `MP3 128`), reducción automática y política ante archivos existentes.
- **Carpetas y Plantillas:** subcarpetas de artista/álbum/playlist/disco y plantillas de nombre (`%artist%`, `%title%`, `%album%`, `%tracknumber%`, `%position%`).
- **Etiquetas y Letras:** carátula incrustada, `cover.jpg`, letras sincronizadas `.lrc`, `.m3u8` y ReplayGain.
- **Accesibilidad y Audio:** frecuencia de avisos hablados (cada 25%, 50%, solo inicio/fin o silencioso), braille, volumen de vista previa y formato de lectura por columnas.

## 6. Ayuda contextual (**Ctrl+H**)
En cualquier botón, casilla, desplegable, árbol o lista de toda la aplicación, pulsa **Ctrl+H** para escuchar una explicación detallada de qué hace ese control y sus atajos.
