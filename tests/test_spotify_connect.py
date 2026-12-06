"""Spotify Connect sin cuenta real ni dispositivos del usuario."""
from io import BytesIO
from threading import Event
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pytest
from PyQt6.QtTest import QTest

from test_interfaz import app, config_aislada, ventana  # noqa: F401
from disenos.isla import spotify_connect
from disenos.isla.spotify import SpotifySession


@pytest.mark.parametrize("denegar", [True, False])
def test_retorno_pkce_local_comprueba_estado_y_codigo(monkeypatch, denegar):
    peticiones = []
    almacenados = []

    class Servidor:
        def __init__(self, direccion, handler):
            assert direccion == ("127.0.0.1", spotify_connect.PUERTO)
            self.handler = handler

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def handle_request(self):
            handler = object.__new__(self.handler)
            handler.path = peticiones.pop(0)
            handler.wfile = BytesIO()
            handler.send_response = handler.send_error = handler.send_header = handler.end_headers = Mock()
            handler.do_GET()

    def navegador(url):
        datos = parse_qs(urlsplit(url).query)
        assert datos["code_challenge_method"] == ["S256"]
        assert datos["redirect_uri"] == [spotify_connect.RETORNO]
        assert set(datos["scope"][0].split()) == {"user-read-playback-state", "user-modify-playback-state"}
        resultado = "error=access_denied" if denegar else "code=simulado"
        peticiones.extend(["/callback?state=incorrecto&code=ignorar",
                           f"/callback?state={datos['state'][0]}&{resultado}"])
        return True

    monkeypatch.setattr(spotify_connect, "HTTPServer", Servidor)
    monkeypatch.setattr(spotify_connect.webbrowser, "open", navegador)
    monkeypatch.setattr(spotify_connect.SpotifyPKCE, "get_access_token",
                        lambda self, code, check_cache: almacenados.append(code))
    if denegar:
        with pytest.raises(spotify_connect.AvisoSpotify, match="no autorizó"):
            spotify_connect.autorizar("a" * 32, Event())
        assert not almacenados
    else:
        spotify_connect.autorizar("a" * 32, Event())
        assert almacenados == ["simulado"]
    assert not peticiones


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_dispositivos_desde_el_reproductor_y_plegado(app, ventana, monkeypatch):
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    oauth = Mock()
    oauth.client_id = "a" * 32
    oauth.cache_handler = spotify_connect.MemoryCacheHandler({"access_token": "prueba"})
    oauth.validate_token.return_value = {"access_token": "prueba"}
    autorizar = Mock(return_value=oauth)
    monkeypatch.setattr(spotify_connect, "autorizar", autorizar)
    dispositivos = [
        dict(id="pc", name="Equipo de estudio", is_active=True),
        dict(id="movil", name="Teléfono"),
        dict(id="altavoz", name="Altavoz compartido", is_restricted=True),
        dict(id=None, name="Dispositivo sin identificar"),
    ]
    api = Mock()
    api.current_playback.return_value = {"is_playing": False}
    api.devices.return_value = {"devices": dispositivos}
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.expand(True)
    isla.cards["Spotify"].click()
    isla.music_player.dispositivos.click()
    panel = isla.edicion.destinos
    assert panel.isVisible() and panel.lista.isHidden()
    panel.conectar.click()
    autorizar.assert_not_called()
    panel.client_id.setText("a" * 32)
    panel.conectar.click()

    def esperar():
        for _ in range(150):
            QTest.qWait(10)
            if not isla.spotify_connect.ocupado:
                return
        pytest.fail("Spotify Connect no entregó el resultado")

    esperar()
    assert panel.lista.count() == 4 and panel.lista.currentData() == "pc"
    assert not panel.transferir.isEnabled() and "Equipo de estudio" in panel.estado.text()
    assert not any(panel.lista.model().item(i).isEnabled() for i in (2, 3))
    api.transfer_playback.assert_not_called()
    panel.lista.setCurrentIndex(1)
    assert panel.transferir.isEnabled()
    lista = Event()
    def transferir(identificador, force_play):
        assert lista.wait(3)
        dispositivos[0]["is_active"] = False
        dispositivos[1]["is_active"] = True
    api.transfer_playback.side_effect = transferir
    panel.transferir.click()
    assert not panel.transferir.isEnabled()
    isla.expand(False)
    lista.set()
    esperar()
    assert not isla.opened
    isla.expand(True)
    assert panel.lista.currentData() == "movil" and "Teléfono" in panel.estado.text()
    api.transfer_playback.assert_called_once_with("movil", force_play=False)
    api.devices.return_value = {"devices": []}
    panel.actualizar.click()
    esperar()
    assert not panel.lista.count() and "No aparecen dispositivos" in panel.estado.text()
    api.devices.side_effect = spotify_connect.SpotifyException(401, -1, "caducado")
    panel.actualizar.click()
    esperar()
    assert panel.conectar.isVisible() and "caducó" in panel.estado.text()
    api.devices.side_effect = None
    panel.conectar.click()
    esperar()
    panel.desconectar.click()
    assert isla.spotify_connect.oauth is None and panel.lista.isHidden()


def esperar_conexion(conexion):
    for _ in range(150):
        QTest.qWait(10)
        if not conexion.ocupado:
            return
    pytest.fail("Spotify Connect no terminó")


@pytest.mark.parametrize("estado, reproducir", [({"is_playing": True}, True),
                                                ({"is_playing": False}, False), (None, False)])
def test_transferencia_consulta_estado_actual(app, config_aislada, monkeypatch, estado, reproducir):
    from PyQt6.QtCore import QObject
    parent = QObject()
    conexion = spotify_connect.SpotifyConnect(parent)
    oauth = Mock()
    oauth.client_id = "prueba"
    oauth.cache_handler = spotify_connect.MemoryCacheHandler({"access_token": "prueba"})
    oauth.validate_token.return_value = {"access_token": "prueba"}
    conexion.oauth = oauth
    api = Mock()
    api.current_playback.return_value = estado
    api.devices.return_value = {"devices": [{"id": "movil", "is_active": True}]}
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))
    conexion.consultar(destino="movil")
    esperar_conexion(conexion)
    api.transfer_playback.assert_called_once_with("movil", force_play=reproducir)
    assert [c[0] for c in api.mock_calls] == ["current_playback", "transfer_playback", "devices"]


def test_sesion_cifrada_restaura_renueva_y_desconecta(app, config_aislada, tmp_path, monkeypatch):
    import time
    from PyQt6.QtCore import QObject, QSettings
    from disenos.isla.spotify_cache import CacheSpotify

    parent = QObject()
    parent.settings = QSettings(str(tmp_path / "spotify.ini"), QSettings.Format.IniFormat)
    parent.settings.setValue("spotify/client_id", "a" * 32)
    token = {"access_token": "acceso-de-prueba", "refresh_token": "renovacion-de-prueba",
             "scope": spotify_connect.PERMISOS, "expires_at": int(time.time()) - 10}
    almacen = CacheSpotify("a" * 32)
    almacen.save_token_to_cache(token)
    assert not almacen.aviso
    assert b"acceso-de-prueba" not in almacen.ruta.read_bytes()
    assert b"renovacion-de-prueba" not in almacen.ruta.read_bytes()
    assert CacheSpotify("otro-client-id").get_cached_token() is None
    autorizar = Mock(side_effect=AssertionError("No debe abrir OAuth"))
    monkeypatch.setattr(spotify_connect, "autorizar", autorizar)
    conexion = spotify_connect.SpotifyConnect(parent)
    assert conexion.oauth is not None
    respuesta = Mock()
    respuesta.json.return_value = {"access_token": "acceso-renovado", "expires_in": 3600,
                                  "scope": spotify_connect.PERMISOS}
    post = Mock(return_value=respuesta)
    monkeypatch.setattr(conexion.oauth._session, "post", post)
    api = Mock()
    api.devices.return_value = {"devices": []}
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))
    conexion.consultar()
    esperar_conexion(conexion)
    assert post.call_args.kwargs["data"]["refresh_token"] == "renovacion-de-prueba"
    restaurada = spotify_connect.SpotifyConnect(parent)
    guardado = restaurada.oauth.cache_handler.get_cached_token()
    assert guardado["access_token"] == "acceso-renovado"
    assert guardado["refresh_token"] == "renovacion-de-prueba"
    autorizar.assert_not_called()
    restaurada.desconectar()
    assert not almacen.ruta.exists()
    assert spotify_connect.SpotifyConnect(parent).oauth is None


def test_cancelar_autorizacion_no_guarda_sesion(app, config_aislada):
    from PyQt6.QtCore import QObject
    from disenos.isla.spotify_cache import CacheSpotify
    parent = QObject()
    conexion = spotify_connect.SpotifyConnect(parent)
    oauth = Mock()
    oauth.client_id = "prueba"
    oauth.cache_handler = spotify_connect.MemoryCacheHandler({"access_token": "prueba"})
    conexion.cancelar.set()
    conexion._recibir(oauth, [], "")
    assert conexion.oauth is None
    assert not CacheSpotify("prueba").ruta.exists()


def test_cache_corrupta_y_fallo_al_guardar_no_dejan_tokens_en_claro(tmp_path, monkeypatch):
    from disenos.isla.spotify_cache import CacheSpotify
    almacen = CacheSpotify("prueba", tmp_path / "sesion")
    almacen.ruta.write_bytes(b"corrupto")
    assert almacen.get_cached_token() is None
    assert "recuperar" in almacen.aviso
    monkeypatch.setattr("win32crypt.CryptProtectData", Mock(side_effect=OSError("fallo")))
    almacen.save_token_to_cache({"access_token": "secreto-de-prueba"})
    assert "solo para esta sesión" in almacen.aviso
    assert almacen.ruta.read_bytes() == b"corrupto"
    assert almacen.get_cached_token() == {"access_token": "secreto-de-prueba"}


@pytest.mark.parametrize("error, conservar", [("temporarily_unavailable", True), ("invalid_grant", False)])
def test_renovacion_transitoria_conserva_sesion_y_revocacion_la_borra(app, config_aislada, error, conservar):
    from PyQt6.QtCore import QObject
    from disenos.isla.spotify_cache import CacheSpotify
    parent = QObject()
    conexion = spotify_connect.SpotifyConnect(parent)
    oauth = Mock()
    oauth.cache_handler = CacheSpotify("prueba")
    oauth.cache_handler.save_token_to_cache({"access_token": "prueba"})
    oauth.validate_token.side_effect = spotify_connect.SpotifyOauthError("simulado", error=error)
    conexion.oauth = oauth
    conexion.consultar()
    esperar_conexion(conexion)
    assert (conexion.oauth is not None) == conservar
    assert oauth.cache_handler.ruta.exists() == conservar
