"""Pruebas para la búsqueda híbrida (API + respaldo local) en Spotify."""
from types import SimpleNamespace
from unittest.mock import Mock
import os
import re
import sys

import pytest

from disenos.isla import spotify_connect
from disenos.isla.spotify_cache import CacheSpotify
from system_controller import SystemController
from test_prioridad_alta_intenciones import intencion_de
from test_prioridad_media_nucleo import modulo, nucleo  # noqa: F401
from test_prioridad_media_acciones import clase_real


@pytest.mark.parametrize("entrada,esperada", [
    ("pon Bohemian Rhapsody en Spotify", "Bohemian Rhapsody"),
    ("reproduce Thriller en spotify", "Thriller"),
    ("busca Bohemian Rhapsody en spotify", "Bohemian Rhapsody"),
    ("búscame Daft Punk en spotify", "Daft Punk"),
    ("escucha Coldplay en spotify", "Coldplay"),
    ("ponme la canción Despacito en spotify", "Despacito"),
    ("pon una canción de Spotify llamada apaga las luces rgb", "apaga las luces rgb"),
    ("pon una canción de Queen en Spotify", "Queen"),
    ("pon Spotify NASA", "NASA"),
    ("busca en spotify La Bicicleta", "La Bicicleta"),
    ("pon en spotify canción de amor", "canción de amor"),
    ("pon la canción en spotify", "la canción"),
    ("pon a thousand years en spotify", "a thousand years"),
    ("pon spotify", ""),
    ("spotify", ""),
    ("busca en spotify", ""),
])
def test_limpiar_busqueda_spotify(modulo, entrada, esperada):
    assert modulo.limpiar_busqueda_spotify(entrada) == esperada


@pytest.mark.parametrize("frase,busqueda", [
    ("búscame Daft Punk en spotify", "Daft Punk"),
    ("ponme Bohemian Rhapsody en spotify", "Bohemian Rhapsody"),
    ("busca La Bicicleta en spotify", "La Bicicleta"),
    ("escucha Coldplay en spotify", "Coldplay"),
])
def test_handler_spotify_limpia_y_despacha(nucleo, frase, busqueda):
    assert intencion_de(nucleo, frase) == "spotify"
    assert nucleo.procesar_comando(frase) is True
    nucleo.manos.reproducir_en_spotify.assert_called_once_with(busqueda)


def test_handler_spotify_vacio_abre_programa(nucleo):
    assert nucleo.procesar_comando("pon spotify") is True
    nucleo.manos.abrir_programa.assert_called_once_with("spotify")
    nucleo.manos.reproducir_en_spotify.assert_not_called()


def _oauth_simulado():
    oauth = Mock()
    oauth.cache_handler = spotify_connect.MemoryCacheHandler({"access_token": "tok"})
    oauth.validate_token.return_value = {"access_token": "tok"}
    return oauth


def test_api_reproduce_pista_en_dispositivo_activo(monkeypatch):
    api = Mock()
    api.search.return_value = {
        "tracks": {
            "items": [{
                "uri": "spotify:track:123",
                "name": "Bohemian Rhapsody",
                "artists": [{"name": "Queen"}],
            }]
        }
    }
    api.devices.return_value = {
        "devices": [
            {"id": "movil", "type": "Smartphone", "is_active": False},
            {"id": "pc", "type": "Computer", "is_active": True},
        ]
    }
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))
    abrir = Mock(return_value=True)

    respuesta = spotify_connect.reproducir_busqueda(
        _oauth_simulado(), "Bohemian Rhapsody", abrir_spotify=abrir)

    assert respuesta == "Reproduciendo 'Bohemian Rhapsody' de Queen en Spotify."
    api.start_playback.assert_called_once_with(device_id="pc", uris=["spotify:track:123"])
    abrir.assert_not_called()


def test_api_cae_a_contexto_si_no_hay_pistas(monkeypatch):
    api = Mock()
    api.search.side_effect = [
        {"tracks": {"items": []}},
        {
            "artists": {"items": []},
            "albums": {"items": []},
            "playlists": {"items": [None, {"uri": "spotify:playlist:99", "name": "Lofi Beats"}]},
        },
    ]
    api.devices.return_value = {
        "devices": [
            {"id": "restringido", "type": "Speaker", "is_active": True, "is_restricted": True},
            {"id": "pc", "type": "Computer", "is_active": False},
        ]
    }
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))

    respuesta = spotify_connect.reproducir_busqueda(_oauth_simulado(), "lofi")

    assert respuesta == "Reproduciendo 'Lofi Beats' en Spotify."
    api.start_playback.assert_called_once_with(device_id="pc", context_uri="spotify:playlist:99")


def test_api_informa_cuando_no_hay_resultados(monkeypatch):
    api = Mock()
    api.search.side_effect = [
        {"tracks": {"items": []}},
        {"artists": {"items": []}, "albums": {"items": []}, "playlists": {"items": []}},
    ]
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))

    respuesta = spotify_connect.reproducir_busqueda(_oauth_simulado(), "zzzz_inexistente")

    assert respuesta == "No encontré 'zzzz_inexistente' en Spotify."
    api.start_playback.assert_not_called()


def test_api_abre_spotify_local_si_no_hay_dispositivos_y_espera(monkeypatch):
    api = Mock()
    api.search.return_value = {
        "tracks": {"items": [{"uri": "spotify:track:7", "name": "One More Time", "artists": [{"name": "Daft Punk"}]}]}
    }
    api.devices.side_effect = [
        {"devices": []},
        {"devices": []},
        {"devices": [{"id": "pc-nuevo", "type": "Computer", "is_active": False}]},
    ]
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))
    abrir = Mock(return_value=True)

    respuesta = spotify_connect.reproducir_busqueda(
        _oauth_simulado(),
        "One More Time",
        abrir_spotify=abrir,
        esperar_dispositivo=5.0,
        intervalo=0.0,
        dormir=lambda _: None,
    )

    assert respuesta == "Reproduciendo 'One More Time' de Daft Punk en Spotify."
    abrir.assert_called_once()
    api.start_playback.assert_called_once_with(device_id="pc-nuevo", uris=["spotify:track:7"])


@pytest.mark.parametrize("status", [401, 403])
def test_api_devuelve_none_ante_error_de_permisos_para_caer_a_local(monkeypatch, status):
    api = Mock()
    api.search.return_value = {
        "tracks": {"items": [{"uri": "spotify:track:1", "name": "Test", "artists": [{"name": "A"}]}]}
    }
    api.devices.return_value = {"devices": [{"id": "pc", "type": "Computer", "is_active": True}]}
    api.start_playback.side_effect = spotify_connect.SpotifyException(status, -1, "denegado")
    monkeypatch.setattr(spotify_connect, "Spotify", Mock(return_value=api))

    assert spotify_connect.reproducir_busqueda(_oauth_simulado(), "Test") is None


def test_leer_client_id_y_oauth_guardado(tmp_path):
    ini = tmp_path / "preferencias-isla.ini"
    ini.write_text("[spotify]\nclient_id=cid123\n", encoding="utf-8")
    assert spotify_connect.leer_client_id_guardado(ini) == "cid123"

    cache_ruta = tmp_path / "sesion.dpapi"
    CacheSpotify("cid123", ruta=cache_ruta).save_token_to_cache({"access_token": "tok"})
    oauth = spotify_connect.obtener_oauth_guardado(ruta_ini=ini, ruta_cache=cache_ruta)
    assert oauth is not None
    assert oauth.client_id == "cid123"
    assert oauth.cache_handler.get_cached_token()["access_token"] == "tok"


def test_system_controller_prefiere_api_y_no_toca_teclado(monkeypatch):
    teclado = SimpleNamespace(hotkey=Mock(), press=Mock(), write=Mock())
    clase = clase_real(
        "system_controller.py", "SystemController",
        os=os, re=re, pyautogui=teclado, time=SimpleNamespace(sleep=lambda _: None),
    )
    controlador = clase()
    controlador.spotify_connect = SimpleNamespace(oauth=_oauth_simulado())
    monkeypatch.setattr(
        spotify_connect, "reproducir_busqueda",
        Mock(return_value="Reproduciendo 'Instant Crush' de Daft Punk en Spotify."),
    )
    startfile = Mock()
    monkeypatch.setattr(os, "startfile", startfile)

    respuesta = controlador.reproducir_en_spotify("Instant Crush")

    assert respuesta == "Reproduciendo 'Instant Crush' de Daft Punk en Spotify."
    teclado.hotkey.assert_not_called()
    startfile.assert_not_called()


def test_system_controller_respaldo_local_usa_protocolo_y_menu_inicio(monkeypatch):
    teclado = SimpleNamespace(hotkey=Mock(), press=Mock(), write=Mock())
    clase = clase_real(
        "system_controller.py", "SystemController",
        os=os, re=re, pyautogui=teclado, time=SimpleNamespace(sleep=lambda _: None),
    )
    controlador = clase()
    controlador._reproducir_en_spotify_api = Mock(return_value=None)
    controlador._esperar_ventana = Mock(return_value=True)
    escrito = []
    monkeypatch.setitem(sys.modules, "pynput.keyboard", SimpleNamespace(
        Controller=lambda: SimpleNamespace(type=escrito.append)))

    # Si falla el protocolo spotify:, cae al acceso directo del Menú Inicio.
    llamadas = []
    def startfile_falso(destino):
        llamadas.append(destino)
        if destino == "spotify:":
            raise OSError("sin protocolo")

    monkeypatch.setattr(os, "startfile", startfile_falso)
    controlador._buscar_en_menu_inicio = Mock(return_value=r"C:\Spotify.lnk")

    respuesta = controlador.reproducir_en_spotify("Clocks")

    assert respuesta == "Buscando y reproduciendo 'Clocks' en Spotify."
    assert llamadas == ["spotify:", r"C:\Spotify.lnk"]
    assert escrito == ["Clocks"]
    controlador._esperar_ventana.assert_called_once_with("spotify", segundos=15, proceso="spotify.exe")
    teclado.hotkey.assert_called_once_with("ctrl", "k")
    teclado.press.assert_called_once_with("enter")


def test_esperar_ventana_reconoce_spotify_por_proceso_aunque_cambie_titulo(monkeypatch):
    monkeypatch.setattr(SystemController, "_proceso_ventana_activa", staticmethod(lambda: "spotify.exe"))
    monkeypatch.setattr(SystemController, "_traer_ventana_proceso_al_frente", staticmethod(lambda _: False))
    ventana_falsa = SimpleNamespace(title="Queen - Bohemian Rhapsody")
    monkeypatch.setitem(sys.modules, "pygetwindow", SimpleNamespace(getActiveWindow=lambda: ventana_falsa))
    monkeypatch.setattr("system_controller.time.sleep", lambda _: None)

    assert SystemController._esperar_ventana("spotify", segundos=1, intervalo=0.0, proceso="spotify.exe") is True
