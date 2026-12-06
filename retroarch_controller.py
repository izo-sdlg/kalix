import os
import socket
from dotenv import load_dotenv
from kalix_paths import data_path

load_dotenv(data_path(".env"))


class RetroArchController:
    """
    Puente hacia RetroArch vía su interfaz de Comandos de Red (UDP).
    Requiere activar en RetroArch: Configuración -> Red -> Comandos de Red = ON.
    Puerto por defecto: 55355 (configurable con RETROARCH_HOST / RETROARCH_PORT en .env).
    """

    def __init__(self, host=None, port=None):
        self.host = host or os.getenv("RETROARCH_HOST", "127.0.0.1")
        self.port = int(port or os.getenv("RETROARCH_PORT", 55355))

    def _enviar_comando(self, comando, timeout=2.0):
        """Envía un comando de texto por UDP. Muchos comandos de RetroArch no
        responden nada (es normal); solo GET_STATUS/VERSION/READ_CORE_MEMORY
        devuelven texto."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(timeout)
        try:
            sock.sendto(comando.encode("utf-8"), (self.host, self.port))
            try:
                respuesta, _ = sock.recvfrom(4096)
                return respuesta.decode("utf-8", errors="ignore").strip()
            except socket.timeout:
                return ""
        except Exception as e:
            raise ConnectionError(str(e))
        finally:
            sock.close()

    def _ejecutar(self, comando, mensaje_exito):
        try:
            self._enviar_comando(comando)
            return mensaje_exito
        except ConnectionError as e:
            return f"No pude conectar con RetroArch: {e}. Verifica que esté abierto y que los Comandos de Red estén activados."

    def pausar(self):
        return self._ejecutar("PAUSE_TOGGLE", "Pausa alternada en RetroArch.")

    def reiniciar(self):
        return self._ejecutar("RESET", "Juego reiniciado en RetroArch.")

    def guardar_estado(self):
        return self._ejecutar("SAVE_STATE", "Estado guardado en RetroArch.")

    def cargar_estado(self):
        return self._ejecutar("LOAD_STATE", "Estado cargado en RetroArch.")

    def avance_rapido(self):
        return self._ejecutar("FAST_FORWARD", "Avance rápido alternado en RetroArch.")

    def obtener_estado(self):
        """Consulta qué núcleo/contenido está corriendo (GET_STATUS)."""
        try:
            respuesta = self._enviar_comando("GET_STATUS")
            if not respuesta:
                return "RetroArch no respondió. Verifica que esté abierto y los Comandos de Red activados."
            return respuesta
        except ConnectionError as e:
            return f"No pude conectar con RetroArch: {e}. Verifica que esté abierto y que los Comandos de Red estén activados."
