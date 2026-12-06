"""Spotify Connect con sesión persistente y transferencia del estado actual."""
import configparser
from pathlib import Path
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Event, Thread
from time import monotonic, sleep
from urllib.parse import parse_qs, urlsplit
import webbrowser

from PyQt6.QtCore import QObject, pyqtSignal
from requests.exceptions import RequestException
try:
    from spotipy import Spotify
    from spotipy.cache_handler import MemoryCacheHandler
    from spotipy.exceptions import SpotifyException, SpotifyOauthError
    from spotipy.oauth2 import SpotifyPKCE
    from .spotify_cache import CacheSpotify
except ImportError:
    Spotify = None


PUERTO = 8765
RETORNO = f"http://127.0.0.1:{PUERTO}/callback"
PERMISOS = "user-read-playback-state user-modify-playback-state"


class AvisoSpotify(Exception):
    """Mensaje que se puede mostrar en la isla."""


def autorizar(client_id, cancelar):
    estado = secrets.token_urlsafe(32)
    oauth = SpotifyPKCE(client_id=client_id, redirect_uri=RETORNO, state=estado,
                       scope=PERMISOS,
                       cache_handler=MemoryCacheHandler(), requests_timeout=8)
    respuesta = {}

    class Retorno(BaseHTTPRequestHandler):
        timeout = 2

        def log_message(self, *args):
            pass  # La URL de retorno contiene un código de un solo uso.

        def do_GET(self):
            url = urlsplit(self.path)
            campos = parse_qs(url.query)
            recibido = campos.get("state", [""])[0]
            if url.path != "/callback" or not secrets.compare_digest(recibido.encode(), estado.encode()):
                self.send_error(400)
                return
            respuesta["code"] = campos.get("code", [None])[0]
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write("Puedes cerrar esta pestaña y volver a Kalix.".encode())

    try:
        servidor = HTTPServer(("127.0.0.1", PUERTO), Retorno)
    except OSError as exc:
        raise AvisoSpotify(f"No se pudo abrir el puerto local {PUERTO}. Vuelve a intentarlo.") from exc
    with servidor:
        servidor.timeout = .25
        if not webbrowser.open(oauth.get_authorize_url()):
            raise AvisoSpotify("No se pudo abrir el navegador para conectar Spotify.")
        limite = monotonic() + 120
        while not respuesta and not cancelar.is_set() and monotonic() < limite:
            servidor.handle_request()
    if cancelar.is_set():
        raise AvisoSpotify("Conexión cancelada.")
    if not respuesta:
        raise AvisoSpotify("Se agotó el tiempo de autorización. Vuelve a conectar Spotify.")
    if not respuesta["code"]:
        raise AvisoSpotify("Spotify no autorizó el acceso.")
    oauth.get_access_token(code=respuesta["code"], check_cache=False)
    return oauth


class SpotifyConnect(QObject):
    cambiado = pyqtSignal()
    terminado = pyqtSignal(object, object, str)

    def __init__(self, parent):
        super().__init__(parent)
        self.oauth = None
        self.ocupado = False
        self.dispositivos = []
        self.aviso = ""
        self.cancelar = Event()
        self.terminado.connect(self._recibir)
        ajustes = getattr(parent, "settings", None)
        client_id = ajustes.value("spotify/client_id", "", type=str) if ajustes is not None else ""
        if Spotify is not None and client_id:
            almacen = CacheSpotify(client_id)
            if almacen.get_cached_token():
                # Renovar solo al consultar, fuera del hilo de interfaz.
                self.oauth = SpotifyPKCE(client_id=client_id, redirect_uri=RETORNO,
                                         scope=PERMISOS, cache_handler=almacen, requests_timeout=8)
            self.aviso = almacen.aviso

    def consultar(self, *, client_id=None, destino=None):
        if self.ocupado or (self.oauth is None and not client_id):
            return
        if Spotify is None:
            self.aviso = "Falta Spotipy. Instala las dependencias de Kalix para conectar Spotify."
            self.cambiado.emit()
            return
        self.ocupado = True
        self.aviso = ("Autoriza el acceso en tu navegador…" if client_id else
                      "Transfiriendo la reproducción…" if destino else "Buscando dispositivos…")
        self.cambiado.emit()
        oauth = self.oauth
        self.cancelar = Event()
        cancelar = self.cancelar

        def ejecutar():
            nonlocal oauth
            dispositivos = []
            aviso = ""
            transferido = False
            try:
                if client_id:
                    oauth = autorizar(client_id, cancelar)
                token = oauth.validate_token(oauth.cache_handler.get_cached_token())
                if not token:
                    oauth = None
                    raise AvisoSpotify("Vuelve a conectar tu cuenta de Spotify.")
                cliente = Spotify(auth=token["access_token"], requests_timeout=8, retries=0, status_retries=0)
                if destino:
                    reproduccion = cliente.current_playback()
                    sonando = bool(reproduccion and reproduccion.get("is_playing") is True)
                    if cancelar.is_set():
                        raise AvisoSpotify("Transferencia cancelada.")
                    cliente.transfer_playback(destino, force_play=sonando)
                    transferido = True
                dispositivos = cliente.devices()["devices"]
                if transferido and not any(d.get("id") == destino and d.get("is_active") for d in dispositivos):
                    aviso = "Cambio solicitado. Actualiza la lista para comprobar el dispositivo activo."
                elif not dispositivos:
                    aviso = "No aparecen dispositivos. Abre Spotify en el equipo o teléfono y pulsa Actualizar."
            except AvisoSpotify as exc:
                aviso = str(exc)
            except SpotifyOauthError as exc:
                if exc.error in ("invalid_grant", "invalid_client", "unauthorized_client"):
                    oauth = None
                    aviso = "La autorización dejó de ser válida. Vuelve a conectar Spotify."
                else:
                    aviso = "Spotify no pudo renovar la sesión. Espera y pulsa Actualizar."
            except SpotifyException as exc:
                if exc.http_status == 401:
                    oauth = None
                aviso = {401: "La sesión caducó. Vuelve a conectar Spotify.",
                         403: "Spotify denegó el acceso. Revisa Premium y los usuarios autorizados de la aplicación.",
                         404: "El dispositivo ya no está disponible. Actualiza la lista.",
                         429: "Spotify ha limitado las consultas. Espera antes de actualizar."}.get(
                             exc.http_status, "Spotify no pudo completar la operación. Actualiza la lista.")
            except RequestException:
                aviso = "No se pudo contactar con Spotify. Comprueba la conexión."
            except Exception:
                aviso = "No se pudo completar la consulta a Spotify."
            if transferido and not dispositivos:
                aviso = "Spotify aceptó el cambio. " + aviso
            try:
                self.terminado.emit(oauth, dispositivos, aviso)
            except RuntimeError:
                pass  # La isla ya se cerró.

        Thread(target=ejecutar, name="Kalix-Spotify-Connect", daemon=True).start()

    def _recibir(self, oauth, dispositivos, aviso):
        if not self.cancelar.is_set():
            if oauth is not None:
                if not isinstance(oauth.cache_handler, CacheSpotify):
                    almacen = CacheSpotify(oauth.client_id)
                    almacen.save_token_to_cache(oauth.cache_handler.get_cached_token())
                    oauth.cache_handler = almacen
                if oauth.cache_handler.aviso:
                    aviso = " ".join(filter(None, (aviso, oauth.cache_handler.aviso)))
            elif self.oauth is not None and isinstance(self.oauth.cache_handler, CacheSpotify):
                self.oauth.cache_handler.borrar()
        self.oauth = None if self.cancelar.is_set() else oauth
        self.dispositivos = [] if self.cancelar.is_set() else dispositivos
        self.aviso = "Conexión cancelada." if self.cancelar.is_set() else aviso
        self.ocupado = False
        self.cambiado.emit()

    def desconectar(self):
        if not self.ocupado:
            if self.oauth is not None and isinstance(self.oauth.cache_handler, CacheSpotify):
                if not self.oauth.cache_handler.borrar():
                    self.aviso = self.oauth.cache_handler.aviso
                    self.cambiado.emit()
                    return
            self._recibir(None, [], "Cuenta desconectada de Kalix.")


def leer_client_id_guardado(ruta_ini=None):
    """Lee el Client ID guardado por las preferencias de la isla sin depender de Qt."""
    try:
        from kalix_paths import data_path
        ruta = Path(ruta_ini or data_path(".kalix-preview/preferencias-isla.ini"))
        if not ruta.is_file():
            return ""
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(ruta, encoding="utf-8")
        return parser.get("spotify", "client_id", fallback="").strip()
    except Exception:
        return ""


def obtener_oauth_guardado(client_id=None, ruta_ini=None, ruta_cache=None):
    """Construye un SpotifyPKCE con la sesión cifrada en disco si existe."""
    if Spotify is None:
        return None
    identificador = (client_id or leer_client_id_guardado(ruta_ini)).strip()
    if not identificador:
        return None
    almacen = CacheSpotify(identificador, ruta=ruta_cache)
    if not almacen.get_cached_token():
        return None
    return SpotifyPKCE(
        client_id=identificador,
        redirect_uri=RETORNO,
        scope=PERMISOS,
        cache_handler=almacen,
        requests_timeout=8,
    )


def _elegir_dispositivo(dispositivos):
    """Elige el mejor dispositivo reproducible: primero el activo, luego un PC."""
    disponibles = [
        d for d in (dispositivos or [])
        if isinstance(d, dict) and d.get("id") and not d.get("is_restricted")
    ]
    if not disponibles:
        return None
    for dispositivo in disponibles:
        if dispositivo.get("is_active"):
            return dispositivo
    for dispositivo in disponibles:
        if (dispositivo.get("type") or "").lower() == "computer":
            return dispositivo
    return disponibles[0]


def _buscar_objetivo_spotify(cliente, busqueda):
    """Busca primero una canción y, si no hay coincidencias, artista/álbum/playlist."""
    resultado = cliente.search(q=busqueda, type="track", limit=1) or {}
    pistas = [p for p in (resultado.get("tracks") or {}).get("items") or [] if isinstance(p, dict)]
    if pistas:
        pista = pistas[0]
        uri = pista.get("uri")
        if uri:
            nombre = pista.get("name") or busqueda
            artistas = ", ".join(
                a.get("name") for a in (pista.get("artists") or [])
                if isinstance(a, dict) and a.get("name")
            )
            descripcion = f"'{nombre}' de {artistas}" if artistas else f"'{nombre}'"
            return {"uris": [uri]}, descripcion

    extra = cliente.search(q=busqueda, type="artist,album,playlist", limit=1) or {}
    for clave in ("artists", "albums", "playlists"):
        elementos = [e for e in (extra.get(clave) or {}).get("items") or [] if isinstance(e, dict)]
        if elementos and elementos[0].get("uri"):
            nombre = elementos[0].get("name") or busqueda
            return {"context_uri": elementos[0]["uri"]}, f"'{nombre}'"
    return None, None


def reproducir_busqueda(oauth, busqueda, *, abrir_spotify=None,
                        esperar_dispositivo=8.0, intervalo=1.0, dormir=sleep):
    """
    Busca y reproduce en Spotify mediante la API oficial.

    Devuelve un mensaje listo para el usuario si la API resolvió la petición
    (reproduciendo o confirmando que no hubo resultados), o None si conviene
    caer al control local de la aplicación de escritorio.
    """
    if Spotify is None or oauth is None:
        return None
    consulta = (busqueda or "").strip()
    if not consulta:
        return None

    try:
        token = oauth.validate_token(oauth.cache_handler.get_cached_token())
        if not token or not token.get("access_token"):
            return None
        cliente = Spotify(
            auth=token["access_token"],
            requests_timeout=8,
            retries=0,
            status_retries=0,
        )
        parametros, descripcion = _buscar_objetivo_spotify(cliente, consulta)
        if parametros is None:
            return f"No encontré '{consulta}' en Spotify."

        abrio_local = False

        def obtener_dispositivo(permitir_abrir=True, forzar_abrir=False):
            nonlocal abrio_local
            if not forzar_abrir:
                dispositivo = _elegir_dispositivo((cliente.devices() or {}).get("devices"))
                if dispositivo is not None:
                    return dispositivo["id"]
            if not permitir_abrir or abrio_local or not callable(abrir_spotify):
                return None
            abrio_local = True
            if not abrir_spotify():
                return None
            limite = monotonic() + max(0.0, float(esperar_dispositivo))
            while True:
                dormir(intervalo)
                dispositivo = _elegir_dispositivo((cliente.devices() or {}).get("devices"))
                if dispositivo is not None:
                    return dispositivo["id"]
                if monotonic() >= limite:
                    return None

        dispositivo_id = obtener_dispositivo(permitir_abrir=True)
        if not dispositivo_id:
            return None

        try:
            cliente.start_playback(device_id=dispositivo_id, **parametros)
        except SpotifyException as exc:
            if exc.http_status == 404 and not abrio_local and callable(abrir_spotify):
                dispositivo_id = obtener_dispositivo(permitir_abrir=True, forzar_abrir=True)
                if not dispositivo_id:
                    return None
                cliente.start_playback(device_id=dispositivo_id, **parametros)
            else:
                return None

        return f"Reproduciendo {descripcion} en Spotify."
    except (SpotifyException, SpotifyOauthError, RequestException, Exception):
        return None
