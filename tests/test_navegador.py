"""
Tests de la resolución del navegador predeterminado.

La parte que lee el registro de Windows no se prueba aquí: depende de qué
tenga instalado cada máquina y de qué haya elegido cada usuario. Lo que sí
se prueba es todo lo demás, que es donde están las decisiones — traducir un
ProgId a los tres nombres que hacen falta, y sustituir el alias en una frase.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from system_controller import (  # noqa: E402
    NAVEGADOR_DESCONOCIDO, SystemController, identificar_navegador)


class TestIdentificarNavegador:
    def test_reconoce_los_navegadores_habituales(self):
        assert identificar_navegador("ChromeHTML")["nombre"] == "Google Chrome"
        assert identificar_navegador("OperaStable")["nombre"] == "Opera"
        assert identificar_navegador("BraveHTML")["nombre"] == "Brave"

    def test_no_distingue_mayusculas(self):
        assert identificar_navegador("chromehtml") == identificar_navegador("ChromeHTML")

    def test_firefox_casa_pese_al_sufijo_de_instalacion(self):
        """Firefox registra FirefoxURL-308046B0AF4A39CB, distinto en cada equipo."""
        resultado = identificar_navegador("FirefoxURL-308046B0AF4A39CB")
        assert resultado["nombre"] == "Mozilla Firefox"

    def test_edge_separa_el_proceso_del_titulo(self):
        """
        El caso que justifica llevar los tres nombres por separado: el
        ejecutable es msedge.exe pero la ventana dice "Microsoft Edge",
        así que buscar la ventana por "msedge" no encontraría nada.
        """
        edge = identificar_navegador("MSEdgeHTM")
        assert edge["proceso"] == "msedge"
        assert edge["ventana"] == "edge"

    def test_un_navegador_desconocido_se_deduce_del_ejecutable(self):
        resultado = identificar_navegador(
            "ArcHTML", r"C:\Program Files\Arc\arc.exe")
        assert resultado["proceso"] == "arc"
        assert resultado["ventana"] == "arc"
        assert resultado["nombre"] == "Arc"

    def test_sin_progid_ni_ruta_devuelve_el_desconocido(self):
        assert identificar_navegador(None) == NAVEGADOR_DESCONOCIDO

    def test_conserva_la_ruta_que_le_pasan(self):
        ruta = r"C:\Users\x\AppData\Local\Programs\Opera\opera.exe"
        assert identificar_navegador("OperaStable", ruta)["ruta"] == ruta


class TestResolverAlias:
    @pytest.fixture
    def controlador(self):
        """Un SystemController que cree que el navegador es Opera."""
        controlador = SystemController()
        controlador._navegador = {"nombre": "Opera", "proceso": "opera",
                                  "ventana": "opera", "ruta": None}
        return controlador

    def test_sustituye_el_alias(self, controlador):
        assert controlador.resolver_alias_navegador("navegador") == "opera"

    def test_sustituye_dentro_de_una_frase(self, controlador):
        assert controlador.resolver_alias_navegador(
            "la ventana del navegador") == "la ventana del opera"

    def test_acepta_browser_en_ingles(self, controlador):
        assert controlador.resolver_alias_navegador("browser") == "opera"

    def test_no_toca_lo_que_no_es_el_alias(self, controlador):
        assert controlador.resolver_alias_navegador("spotify") == "spotify"

    def test_no_parte_palabras_que_lo_contienen(self, controlador):
        """
        Sin \\b, "navegadores" se convertiría en "operaes". El límite de
        palabra evita destrozar el resto de la frase.
        """
        assert controlador.resolver_alias_navegador("navegadores") == "navegadores"

    def test_sin_navegador_conocido_deja_la_frase_intacta(self):
        controlador = SystemController()
        controlador._navegador = dict(NAVEGADOR_DESCONOCIDO)
        assert controlador.resolver_alias_navegador("navegador") == "navegador"

    def test_texto_vacio_no_revienta(self, controlador):
        assert controlador.resolver_alias_navegador("") == ""
        assert controlador.resolver_alias_navegador(None) is None
