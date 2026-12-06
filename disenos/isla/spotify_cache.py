"""Sesión de Spotify cifrada para el usuario actual de Windows."""
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from spotipy.cache_handler import CacheHandler
from kalix_paths import data_path


class CacheSpotify(CacheHandler):
    def __init__(self, client_id, ruta=None):
        self.client_id = client_id
        self.ruta = Path(ruta or data_path(".spotify-session.dpapi"))
        self.token = None
        self.aviso = ""

    def get_cached_token(self):
        if self.token is not None:
            return self.token
        if not self.ruta.exists():
            return None
        try:
            import win32crypt
            contenido = win32crypt.CryptUnprotectData(
                self.ruta.read_bytes(), None, None, None, 1)[1]
            datos = json.loads(contenido)
            if datos["client_id"] == self.client_id and isinstance(datos["token"], dict):
                self.token = datos["token"]
        except Exception:
            self.aviso = "No se pudo recuperar la sesión guardada de Spotify. Vuelve a conectar la cuenta."
        return self.token

    def save_token_to_cache(self, token_info):
        self.token = token_info
        temporal = None
        try:
            import win32crypt
            datos = json.dumps({"client_id": self.client_id, "token": token_info}).encode("utf-8")
            cifrado = win32crypt.CryptProtectData(datos, "Kalix Spotify", None, None, None, 1)
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(dir=self.ruta.parent, delete=False) as archivo:
                temporal = Path(archivo.name)
                archivo.write(cifrado)
            os.replace(temporal, self.ruta)
            self.aviso = ""
        except Exception:
            self.aviso = "Spotify está conectado solo para esta sesión: no se pudo guardar el acceso protegido."
        finally:
            if temporal is not None:
                try:
                    temporal.unlink(missing_ok=True)
                except OSError:
                    pass  # El temporal contiene únicamente datos cifrados.

    def borrar(self):
        try:
            self.ruta.unlink(missing_ok=True)
        except OSError:
            self.aviso = "No se pudo borrar la sesión guardada. Vuelve a pulsar Desconectar."
            return False
        self.token = None
        self.aviso = ""
        return True
