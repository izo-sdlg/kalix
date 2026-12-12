import os
import re
import yt_dlp

# Códigos de escape ANSI (colores de terminal) que yt-dlp inyecta en sus
# mensajes de error. Si no se limpian, KALIX los lee en voz alta tal cual.
_ANSI_ESCAPE_RE = re.compile(r'\x1b\[[0-9;]*m')


class _LoggerSilencioso:
    """Logger vacío para yt-dlp: evita que imprima directo en la consola del
    sistema (aparte de la excepción que ya manejamos nosotros)."""

    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def _limpiar_mensaje_error(excepcion):
    texto = _ANSI_ESCAPE_RE.sub("", str(excepcion))
    texto = re.sub(r'^ERROR:\s*', '', texto.strip())
    return texto


class MediaDownloader:
    """
    Extractor Multimedia de KALIX.
    Descarga video/audio desde YouTube y otros sitios soportados por yt-dlp,
    apoyándose en el ffmpeg ya instalado en el sistema para el postprocesado.
    """

    def __init__(self, carpeta_descargas=None):
        home = os.path.expanduser("~")
        self.carpeta_descargas = carpeta_descargas or os.path.join(home, "Downloads", "KALIX")
        os.makedirs(self.carpeta_descargas, exist_ok=True)

    def set_carpeta_descargas(self, nueva_ruta):
        """Cambia dónde se guardan las próximas descargas (persistir la ruta
        en la configuración es responsabilidad del llamador)."""
        nueva_ruta = str(nueva_ruta or "").strip().strip('"')
        if not nueva_ruta:
            raise ValueError("La carpeta de descargas no puede estar vacía.")
        os.makedirs(nueva_ruta, exist_ok=True)
        self.carpeta_descargas = nueva_ruta

    def _opciones_base(self):
        return {
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "no_color": True,
            "logger": _LoggerSilencioso(),
        }

    def descargar_video(self, query_o_url, calidad="1080", on_progreso=None):
        """Descarga un video en mp4, hasta la calidad indicada (por altura en píxeles).
        on_progreso(porcentaje: int), si se pasa, se llama mientras avanza la descarga."""
        opciones = self._opciones_base()
        opciones.update({
            "outtmpl": os.path.join(self.carpeta_descargas, "%(title)s [%(id)s].%(ext)s"),
            "format": f"bestvideo[height<={calidad}]+bestaudio/best[height<={calidad}]",
            "merge_output_format": "mp4",
        })
        if on_progreso:
            opciones["progress_hooks"] = [self._crear_hook_progreso(on_progreso)]
        return self._ejecutar_descarga(query_o_url, opciones, tipo="video")

    def descargar_audio(self, query_o_url, on_progreso=None):
        """Descarga solo el audio y lo convierte a mp3 (192kbps) usando ffmpeg.
        on_progreso(porcentaje: int), si se pasa, se llama mientras avanza la descarga."""
        opciones = self._opciones_base()
        opciones.update({
            "outtmpl": os.path.join(self.carpeta_descargas, "%(title)s [%(id)s].%(ext)s"),
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
        if on_progreso:
            opciones["progress_hooks"] = [self._crear_hook_progreso(on_progreso)]
        return self._ejecutar_descarga(query_o_url, opciones, tipo="audio")

    def _crear_hook_progreso(self, on_progreso):
        """yt-dlp llama a este hook muchas veces por segundo durante la
        descarga; solo reenviamos cuando el porcentaje entero cambia, para no
        saturar la señal de Qt que actualiza la barrita en la GUI."""
        ultimo = {"pct": -1}

        def hook(d):
            estado = d.get("status")
            if estado == "downloading":
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                descargado = d.get("downloaded_bytes", 0)
                if total:
                    pct = max(0, min(100, int(descargado / total * 100)))
                    if pct != ultimo["pct"]:
                        ultimo["pct"] = pct
                        try:
                            on_progreso(pct)
                        except Exception:
                            pass
            elif estado == "finished" and ultimo["pct"] != 100:
                ultimo["pct"] = 100
                try:
                    on_progreso(100)
                except Exception:
                    pass

        return hook

    def _normalizar(self, texto):
        texto = str(texto).lower()
        for a, b in zip("áéíóúüñ", "aeiouun"):
            texto = texto.replace(a, b)
        return re.sub(r'[^\w\s]', ' ', texto)

    def _mejor_coincidencia(self, query, candidatos):
        """ytsearchN: te da el top-N de YouTube, pero el resultado #1 puede
        no tener nada que ver con lo que pediste (búsqueda anónima, frases
        poco comunes, etc). Entre los candidatos, elegimos el título con más
        palabras en común con la consulta; si ninguno se parece, nos quedamos
        con el primero (el comportamiento de siempre)."""
        query_palabras = set(self._normalizar(query).split())
        mejor = candidatos[0]
        mejor_score = 0
        for candidato in candidatos:
            titulo_palabras = set(self._normalizar(candidato.get("title", "")).split())
            score = len(query_palabras & titulo_palabras)
            if score > mejor_score:
                mejor_score = score
                mejor = candidato
        return mejor

    def _ejecutar_descarga(self, query_o_url, opciones, tipo):
        """Devuelve (éxito: bool, mensaje: str) -- el booleano le permite al
        llamador saber si cerrar el widget de progreso como éxito o error."""
        objetivo = str(query_o_url or "").strip()
        if not objetivo:
            return False, "No entendí qué quieres que descargue."
        es_busqueda = not objetivo.startswith(("http://", "https://"))

        try:
            with yt_dlp.YoutubeDL(opciones) as ydl:
                if es_busqueda:
                    # Pedimos varios candidatos (no solo el #1 literal) y
                    # elegimos el que mejor coincide con lo que se pidió.
                    resultado_busqueda = ydl.extract_info(f"ytsearch5:{objetivo}", download=False)
                    candidatos = [c for c in ((resultado_busqueda or {}).get("entries") or []) if c]
                    if not candidatos:
                        return False, f"No encontré resultados para '{objetivo}'."
                    elegido = self._mejor_coincidencia(objetivo, candidatos)
                    url_elegida = elegido.get("webpage_url") or elegido.get("url")
                    if not url_elegida:
                        return False, f"No encontré un enlace válido para '{objetivo}'."
                    info = ydl.extract_info(url_elegida, download=True)
                else:
                    info = ydl.extract_info(objetivo, download=True)

                if not info:
                    return False, f"No pude obtener información del {tipo} para '{objetivo}'."
                if "entries" in info:
                    entradas = [e for e in (info.get("entries") or []) if e]
                    if not entradas:
                        return False, f"No encontré resultados para '{objetivo}'."
                    info = entradas[0]
                titulo = info.get("title", "archivo")
            return True, f"Descarga de {tipo} completa: '{titulo}'. Guardado en {self.carpeta_descargas}."
        except Exception as e:
            detalle = _limpiar_mensaje_error(e)
            return False, f"No pude descargar el {tipo}: {detalle}"
