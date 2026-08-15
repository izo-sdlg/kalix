"""
Tests del registro de intenciones (Paso 2).

A diferencia de test_intenciones.py, que fotografía lo que el
despachador hace hoy, estos comprueban lo que el registro *debe* hacer.
Es código nuevo, así que tiene especificación en vez de foto.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kalix_intenciones import Intencion, Registro, coincide_por_raices  # noqa: E402


def _intencion(id_="x", prioridad=100, **kwargs):
    kwargs.setdefault("frases", ["hola"])
    return Intencion(id=id_, prioridad=prioridad, handler=lambda *a: None, **kwargs)


# ---------------------------------------------------------------------
# Formas de coincidencia
# ---------------------------------------------------------------------

class TestModoContiene:
    def test_casa_si_la_frase_esta_en_cualquier_posicion(self):
        i = _intencion(frases=["sube el volumen"])
        assert i.casa("kalix sube el volumen por favor")

    def test_no_casa_si_no_esta(self):
        i = _intencion(frases=["sube el volumen"])
        assert not i.casa("baja el volumen")

    def test_basta_con_que_case_una_de_las_frases(self):
        i = _intencion(frases=["apaga el equipo", "apaga la computadora"])
        assert i.casa("apaga la computadora ya")


class TestModoEmpieza:
    def test_casa_solo_al_principio(self):
        i = _intencion(modo="empieza", frases=["traduce"])
        assert i.casa("traduce hola al inglés")
        assert not i.casa("por favor traduce hola")


class TestModoExacto:
    def test_exige_el_texto_completo(self):
        i = _intencion(modo="exacto", frases=["confirmar", "confirmo"])
        assert i.casa("confirmo")
        assert not i.casa("confirmo el envío del correo")

    def test_ignora_espacios_alrededor(self):
        i = _intencion(modo="exacto", frases=["cancelar"])
        assert i.casa("  cancelar  ")


class TestModoTodas:
    def test_exige_todas_las_raices(self):
        i = _intencion(modo="todas", frases=["agend", "macro"])
        assert i.casa("agenda una macro para las ocho")
        assert not i.casa("agenda una reunión")

    def test_la_raiz_casa_por_principio_de_palabra(self):
        assert coincide_por_raices("agendar la macro", ["agend", "macro"])
        assert not coincide_por_raices("desagendar la macro", ["agend"])


# ---------------------------------------------------------------------
# Modificadores
# ---------------------------------------------------------------------

class TestRequiereYExcluye:
    def test_requiere_exige_todas_las_piezas(self):
        """Reproduce condiciones del tipo 'renombra el archivo X a Y'."""
        i = _intencion(frases=["renombra el archivo"], requiere=[" a "])
        assert i.casa("renombra el archivo notas a apuntes")
        assert not i.casa("renombra el archivo notas")

    def test_excluye_descarta_aunque_la_frase_case(self):
        """Reproduce 'resume ...' pero solo si no habla de un archivo."""
        i = _intencion(modo="empieza", frases=["resume"], excluye=["archivo"])
        assert i.casa("resume la teoría de la relatividad")
        assert not i.casa("resume el archivo de apuntes")


class TestCondicionPersonalizada:
    def test_se_evalua_ademas_de_las_frases(self):
        i = _intencion(frases=["hola"], condicion=lambda t: "kalix" in t)
        assert i.casa("hola kalix")
        assert not i.casa("hola mundo")

    def test_puede_ir_sola_sin_frases(self):
        i = Intencion(id="regex", prioridad=1, handler=lambda *a: None,
                      condicion=lambda t: t.endswith("?"))
        assert i.casa("qué tal?")
        assert not i.casa("qué tal")


class TestSoloVoz:
    def test_no_casa_desde_texto_escrito(self):
        i = _intencion(frases=["deja de escuchar"], solo_voz=True)
        assert i.casa("deja de escuchar", origen="voz")
        assert not i.casa("deja de escuchar", origen="texto")


# ---------------------------------------------------------------------
# Validación al declarar
# ---------------------------------------------------------------------

class TestDeclaracion:
    def test_rechaza_un_modo_inexistente(self):
        with pytest.raises(ValueError, match="modo 'parecido' desconocido"):
            _intencion(modo="parecido")

    def test_rechaza_una_intencion_que_no_puede_dispararse(self):
        with pytest.raises(ValueError, match="no puede dispararse"):
            Intencion(id="muda", prioridad=1, handler=lambda *a: None)

    def test_rechaza_ids_duplicados(self):
        registro = Registro([_intencion("volumen")])
        with pytest.raises(ValueError, match="duplicada"):
            registro.registrar(_intencion("volumen", prioridad=999))


# ---------------------------------------------------------------------
# Resolución de conflictos
# ---------------------------------------------------------------------

class TestPrioridad:
    def test_gana_el_numero_mas_bajo_sin_importar_el_orden_de_alta(self):
        tardia = _intencion("especifica", prioridad=10, frases=["abre la carpeta"])
        generica = _intencion("generica", prioridad=90, frases=["abre"])
        registro = Registro([generica, tardia])  # se registra la genérica primero

        assert registro.resolver("abre la carpeta de descargas").id == "especifica"

    def test_devuelve_none_si_ninguna_casa(self):
        """El caso del chat con la IA: nadie la reclama."""
        registro = Registro([_intencion(frases=["sube el volumen"])])
        assert registro.resolver("cuéntame un chiste") is None

    def test_candidatas_las_lista_todas_ordenadas(self):
        registro = Registro([
            _intencion("generica", prioridad=90, frases=["abre"]),
            _intencion("especifica", prioridad=10, frases=["abre la carpeta"]),
        ])
        assert [i.id for i in registro.candidatas("abre la carpeta")] == [
            "especifica", "generica"]


class TestColisiones:
    def test_detecta_la_frase_que_dos_intenciones_reclaman(self):
        """
        Es el bug real del despachador: "desactiva el wifi" contiene
        "activa el wifi", así que ambas ramas la reclaman y ganaba la que
        estaba escrita más arriba.
        """
        registro = Registro([
            _intencion("activar_wifi", prioridad=10, frases=["activa el wifi"]),
            _intencion("desactivar_wifi", prioridad=20, frases=["desactiva el wifi"]),
        ])

        colisiones = registro.colisiones(["desactiva el wifi", "activa el wifi"])

        assert colisiones == [("desactiva el wifi", ["activar_wifi", "desactivar_wifi"])]

    def test_sin_colisiones_devuelve_lista_vacia(self):
        registro = Registro([
            _intencion("volumen", prioridad=10, frases=["sube el volumen"]),
            _intencion("brillo", prioridad=20, frases=["sube el brillo"]),
        ])
        assert registro.colisiones(["sube el volumen", "sube el brillo"]) == []
