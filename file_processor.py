import os
import subprocess
from file_reader import FileReader


class FileProcessor:
    """
    Procesador Multimedia de KALIX.
    Convierte archivos de audio/video entre formatos usando ffmpeg,
    reutilizando la búsqueda difusa de FileReader para localizar el archivo origen.
    """

    def __init__(self):
        self.buscador = FileReader()

    def convertir_archivo(self, query, formato_destino):
        """Busca el archivo por coincidencia difusa y lo convierte al formato pedido."""
        ruta_origen = self.buscador.find_file(query)
        if not ruta_origen:
            return f"No encontré ningún archivo que coincida con '{query}'."

        formato_destino = formato_destino.strip().lower().lstrip(".")
        if not formato_destino:
            return "No entendí a qué formato quieres convertirlo."

        carpeta = os.path.dirname(ruta_origen)
        nombre_base = os.path.splitext(os.path.basename(ruta_origen))[0]
        ruta_destino = os.path.join(carpeta, f"{nombre_base}.{formato_destino}")

        if os.path.abspath(ruta_destino) == os.path.abspath(ruta_origen):
            return "El archivo ya está en ese formato."

        try:
            resultado = subprocess.run(
                ["ffmpeg", "-y", "-i", ruta_origen, ruta_destino],
                capture_output=True, text=True, timeout=300
            )
            if resultado.returncode == 0 and os.path.exists(ruta_destino):
                return f"Archivo convertido con éxito a {os.path.basename(ruta_destino)}."
            return f"Error al convertir el archivo: {resultado.stderr[-300:]}"
        except FileNotFoundError:
            return "No encontré ffmpeg instalado en el sistema. Es necesario para convertir archivos."
        except subprocess.TimeoutExpired:
            return "La conversión tardó demasiado y fue cancelada."
        except Exception as e:
            return f"Error al convertir el archivo: {e}"
