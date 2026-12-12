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

    @staticmethod
    def _resolver_puerto(port, env_var, defecto):
        candidato = port if port not in (None, "") else os.getenv(env_var)
        if candidato is None or not str(candidato).strip():
            return defecto
        try:
            numero = int(str(candidato).strip())
            return numero if 1 <= numero <= 65535 else defecto
        except (TypeError, ValueError):
            return defecto

    def __init__(self, host=None, port=None):
        self.host = (host or os.getenv("RETROARCH_HOST") or "").strip() or "127.0.0.1"
        self.port = self._resolver_puerto(port, "RETROARCH_PORT", 55355)

    def _enviar_comando(self, comando, timeout=2.0, esperar_respuesta=True):
        """Envía un comando de texto por UDP. Solo GET_STATUS/VERSION/READ_CORE_MEMORY
        devuelven texto; los comandos de acción se envían sin bloquear esperando respuesta."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(timeout)
                sock.sendto(comando.encode("utf-8"), (self.host, self.port))
                if not esperar_respuesta:
                    return ""
                try:
                    respuesta, _ = sock.recvfrom(4096)
                    return respuesta.decode("utf-8", errors="ignore").strip()
                except socket.timeout:
                    return ""
        except Exception as e:
            raise ConnectionError(str(e))

    def _ejecutar(self, comando, mensaje_exito):
        try:
            self._enviar_comando(comando, esperar_respuesta=False)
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
