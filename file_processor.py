import os
import re
import subprocess
import tempfile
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
            return (getattr(self.buscador, "ultimo_error", "")
                    or f"No encontré ningún archivo que coincida con '{query}'.")

        formato_destino = formato_destino.strip().lower().lstrip(".")
        if not formato_destino:
            return "No entendí a qué formato quieres convertirlo."
        if not re.fullmatch(r"[a-z0-9]+", formato_destino):
            return "El formato debe ser una extensión como mp3 o mp4. Usa un formato válido."

        ruta_origen = os.path.abspath(ruta_origen)
        carpeta = os.path.dirname(ruta_origen)
        nombre_base = os.path.splitext(os.path.basename(ruta_origen))[0]
        ruta_destino = os.path.join(carpeta, f"{nombre_base}.{formato_destino}")

        if os.path.normcase(ruta_destino) == os.path.normcase(ruta_origen):
            return "El archivo ya está en ese formato."
        if (os.path.normcase(os.path.realpath(ruta_destino))
                == os.path.normcase(os.path.realpath(ruta_origen))):
            return "El destino apunta al archivo original; no hice cambios."

        if os.path.lexists(ruta_destino):
            return self._destino_ocupado(ruta_destino)

        try:
            # La salida se genera en una carpeta privada. La publicación final
            # usa rename sin reemplazo en Windows, por lo que un homónimo
            # aparecido durante la conversión también se conserva intacto.
            with tempfile.TemporaryDirectory(prefix=".kalix_conversion_", dir=carpeta) as temporal:
                salida_temporal = os.path.join(temporal, os.path.basename(ruta_destino))
                try:
                    resultado = subprocess.run(
                        ["ffmpeg", "-n", "-i", ruta_origen, salida_temporal],
                        capture_output=True,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        timeout=300,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                except FileNotFoundError:
                    return "No encontré ffmpeg instalado en el sistema. Es necesario para convertir archivos."
                if resultado.returncode != 0:
                    return f"Error al convertir el archivo: {(resultado.stderr or '')[-300:]}"
                if not os.path.isfile(salida_temporal):
                    return "Error al convertir el archivo: ffmpeg no generó el archivo de salida."
                try:
                    os.rename(salida_temporal, ruta_destino)
                except FileExistsError:
                    return self._destino_ocupado(ruta_destino)
                return f"Archivo convertido con éxito a {os.path.basename(ruta_destino)}."
        except subprocess.TimeoutExpired:
            return "La conversión tardó demasiado y fue cancelada."
        except Exception as e:
            return f"Error al convertir el archivo: {e}"

    @staticmethod
    def _destino_ocupado(ruta):
        return (f"Ya existe '{os.path.basename(ruta)}' en la carpeta de destino. "
                "No sobrescribí nada; usa un nombre distinto antes de convertir.")
