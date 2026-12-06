"""Ejercita la ventana integrada con datos temporales y motores inactivos."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch


def comprobar_isla(aplicacion, carpeta):
    from PyQt6 import sip
    from kalix_window import KalixWindow
    from disenos.isla.spotify import SpotifySession
    from disenos.isla.spotify_connect import Spotify
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager
    from winrt.windows.storage.streams import DataReader

    if not all((Spotify, GlobalSystemMediaTransportControlsSessionManager, DataReader)):
        raise RuntimeError("Faltan componentes de reproducción de Spotify")

    class VentanaDePrueba(KalixWindow):
        def _start_neural_engine(self):
            self.neural = SimpleNamespace(modo_silencio=True, gestos_activos=False)
            self.lector_nivel = None

        def _start_heartbeat(self):
            pass

        _start_network_scanner = _start_scheduler = _arrancar_atajo_de_emergencia = _start_heartbeat

    with TemporaryDirectory(dir=carpeta) as temporal, patch("kalix_paths.data_root", return_value=Path(temporal)), \
            patch.object(SpotifySession, "start", lambda self: None):
        from disenos.isla.spotify_cache import CacheSpotify
        cache = CacheSpotify("diagnostico")
        token = {"access_token": "token-de-prueba-local"}
        cache.save_token_to_cache(token)
        if cache.aviso or CacheSpotify("diagnostico").get_cached_token() != token:
            raise RuntimeError("No se pudo guardar y recuperar la sesión cifrada de Spotify")
        if b"token-de-prueba-local" in cache.ruta.read_bytes():
            raise RuntimeError("La sesión de Spotify no se cifró")
        cache.borrar()
        ventana = VentanaDePrueba(modo_isla=True)
        try:
            ventana.iniciar_isla(mostrar=True)
            isla = ventana.isla
            isla.motion = False
            isla.abrir("Contexto")
            ventana.espacio.contexto_texto.setPlainText("Prueba local de la isla")
            for nombre in ("Bandeja", "Portapapeles", "Confirmaciones", "Contexto"):
                isla.abrir(nombre)
                if isla.seccion != nombre or not isla.area.currentWidget().isVisible():
                    raise RuntimeError(f"No se abrió {nombre}")
            isla.expand(False)
            isla.expand(True)
            aplicacion.processEvents()
            if not ventana.espacio.contexto_texto.isVisible() or ventana.espacio.contexto_texto.toPlainText() != "Prueba local de la isla":
                raise RuntimeError("El borrador no se conservó al volver a la isla")
            isla.receive_activity("reposo", [], [], ("Listo", "Orden terminada"))
            isla.notice = ""
            if isla.estado_ojos() != 0:
                raise RuntimeError("Los ojos no recuperaron la mirada despierta tras una orden")
            from googleapiclient.errors import HttpError
            from httplib2 import Response
            from disenos.isla.bandeja_ui import mensaje_error_gmail
            error = HttpError(Response({"status": "403"}),
                              b'{"error":{"errors":[{"reason":"accessNotConfigured"}]}}')
            if "API de Gmail está desactivada" not in mensaje_error_gmail(error):
                raise RuntimeError("Bandeja no explica que falta habilitar la API")
        finally:
            ventana.espacio.cerrar()
            if ventana.isla is not None:
                ventana.isla.finalizar()
                sip.delete(ventana.isla)
            sip.delete(ventana)
