"""Contenido legítimo y fallos reales se distinguen sin cámara, archivos ni IA."""
import ast
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from kalix_lectura import (ERRORES_VISUALES, PREFIJOS_ERROR_ARCHIVO,
                          es_error_archivo, es_error_visual)
from student_mode import StudentMode


@pytest.mark.parametrize("contenido", [
    "Error experimental de medición: 0.2",
    "Error: explicación de un concepto",
    "No detecté errores en el cálculo; Error es el nombre de una clase.",
])
@pytest.mark.parametrize("fuente", ["archivo", "pantalla"])
def test_material_academico_admite_contenido_que_menciona_errores(contenido, fuente):
    estudiante = StudentMode(Mock(),
        file_reader=SimpleNamespace(extract_text=lambda _: contenido),
        vision_engine=SimpleNamespace(read_screen=lambda _: contenido))
    opciones = {"archivo": "notas.txt"} if fuente == "archivo" else {"desde_pantalla": True}

    assert estudiante.obtener_material(**opciones) == (True, contenido)
    assert estudiante.ultimo_material == contenido


@pytest.mark.parametrize("prefijo", PREFIJOS_ERROR_ARCHIVO)
def test_fallo_de_archivo_no_se_usa_como_material(prefijo):
    error = prefijo + " fallo simulado"
    estudiante = StudentMode(Mock(), file_reader=SimpleNamespace(extract_text=lambda _: error))
    assert estudiante.obtener_material(archivo="notas.txt") == (False, error)


@pytest.mark.parametrize("error", sorted(ERRORES_VISUALES))
def test_fallo_visual_no_se_usa_como_material(error):
    estudiante = StudentMode(Mock(), vision_engine=SimpleNamespace(read_screen=lambda _: error))
    assert estudiante.obtener_material(desde_pantalla=True)[0] is False


@pytest.mark.parametrize("nombre", ["_h_leer_o_abrir_archivo", "_h_lee_mi_pantalla"])
@pytest.mark.parametrize("fallo", [False, True])
def test_despachador_solo_resume_contenido_valido(nombre, fallo):
    arbol = ast.parse((RAIZ / "kalix_neural.py").read_text(encoding="utf-8-sig"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "NeuralThread")
    metodo = next(n for n in clase.body if isinstance(n, ast.FunctionDef) and n.name == nombre)
    entorno = dict(es_error_archivo=es_error_archivo, es_error_visual=es_error_visual,
                   normalizar_intencion=lambda texto: texto,
                   CanceladoPorUsuario=type("CanceladoPorUsuario", (Exception,), {}),
                   quitar_palabras=lambda texto, palabras: "notas.txt", COMANDOS_ARCHIVO=[])
    exec(compile(ast.Module(body=[metodo], type_ignores=[]), "kalix_neural.py", "exec"), entorno)
    contenido = "Este texto explica Error: medición y No detecté fallos."
    if fallo:
        contenido = "Error_Lectura: fallo simulado" if "archivo" in nombre else "Error: No pude ver la pantalla."
    generar = Mock(return_value="Resumen simulado")
    nucleo = SimpleNamespace(
        file_reader=SimpleNamespace(extract_text=lambda _: contenido),
        vision=SimpleNamespace(read_screen=lambda _: contenido),
        brain=SimpleNamespace(generate=generar), terminal_signal=Mock(), widget_signal=Mock(),
        _responder=Mock(), _pensando_con_ia=lambda *a, **kw: nullcontext(0),
        _parsear_objetivo_archivo=lambda t, texto_original=None: ("notas.txt", None, None),
        _resolver_ubicacion_busqueda=lambda carpeta: (None, None),
        _obtener_carpeta_reciente=lambda incluir_fallback_archivo=False: None,
        _resolver_pantalla_objetivo=lambda t: (1, "pantalla principal"),
        _es_error_tipo=lambda e, cls: isinstance(e, cls),
        _turno_vigente=lambda turno: True, _excusa_de_ia=lambda error: "Fallo simulado")

    entorno[nombre](nucleo, "lee archivo notas.txt", "lee archivo notas.txt")

    if fallo:
        generar.assert_not_called()
    else:
        generar.assert_called_once()
        assert contenido in generar.call_args.kwargs["prompt"]
        assert "Resumen simulado" in nucleo._responder.call_args.args[0]


@pytest.mark.parametrize("contenido,valido", [
    ("Error: definición. No detecté fallos en la medición.", True),
    ("Error: No pude ver la pantalla.", False),
])
def test_lector_continuo_aplica_el_mismo_protocolo(contenido, valido):
    arbol = ast.parse((RAIZ / "kalix_neural.py").read_text(encoding="utf-8-sig"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "NeuralThread")
    metodo = next(n for n in clase.body if isinstance(n, ast.FunctionDef) and n.name == "_lector_continuo_worker")
    entorno = dict(es_error_visual=es_error_visual)
    exec(compile(ast.Module(body=[metodo], type_ignores=[]), "kalix_neural.py", "exec"), entorno)
    nucleo = SimpleNamespace(lector_continuo_activo=True, running=True,
                             terminal_signal=Mock(), _responder=Mock())

    def leer(pantalla):
        nucleo.lector_continuo_activo = False
        return contenido

    nucleo.vision = SimpleNamespace(pantalla_cambio=lambda firma: (True, "firma"),
                                   read_screen=leer)
    entorno[metodo.name](nucleo, intervalo=0)
    assert nucleo._responder.call_count == int(valido)
    if valido:
        assert contenido in nucleo._responder.call_args.args[0]


@pytest.mark.parametrize("mensaje,esperado", [
    ("Error: no pude leer la pantalla: fallo de EasyOCR", True),
    ("Error: no pude leer la región: fallo de EasyOCR", True),
    ("Error: definición de error experimental.", False),
])
def test_errores_dinamicos_ocr_son_detectados(mensaje, esperado):
    assert es_error_visual(mensaje) is esperado
