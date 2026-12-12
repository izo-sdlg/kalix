"""Regresiones P3 sin importar controladores ni usar red, hardware o secretos."""
import ast
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


RAIZ = Path(__file__).resolve().parent.parent


def cargar_clase(archivo, nombre, **entorno):
    """Ejecuta la clase real con colaboradores simulados, sin imports de módulo."""
    arbol = ast.parse((RAIZ / archivo).read_text(encoding="utf-8-sig"))
    clase = next(n for n in arbol.body
                 if isinstance(n, ast.ClassDef) and n.name == nombre)
    exec(compile(ast.Module(body=[clase], type_ignores=[]), archivo, "exec"), entorno)
    return entorno[nombre]


@pytest.mark.parametrize("accion", [
    "minimizar_ventana", "maximizar_ventana", "restaurar_ventana",
])
def test_acciones_de_ventana_sin_pywin32_no_evaluan_simbolos_ausentes(accion):
    # No hay win32con ni win32gui en el entorno: antes se obtenía NameError.
    clase = cargar_clase("native_ui.py", "NativeUI", _WIN32_DISPONIBLE=False)
    controlador = clase()
    resultado = getattr(controlador, accion)("Bloc de notas")
    assert resultado == "El control de ventanas no está disponible (falta pywin32)."


def test_native_ui_normalizacion_error_y_mover_minimizada():
    llamadas = []

    def show_window(handle, cmd):
        llamadas.append(("show", handle, cmd))

    def get_rect(handle):
        llamadas.append(("rect", handle))
        return (100, 100, 900, 700)

    def move_window(handle, x, y, w, h, repaint):
        llamadas.append(("move", handle, x, y, w, h))

    clase = cargar_clase(
        "native_ui.py", "NativeUI", _WIN32_DISPONIBLE=True,
        win32gui=SimpleNamespace(
            IsIconic=lambda h: True,
            ShowWindow=show_window,
            GetWindowRect=get_rect,
            MoveWindow=move_window,
        ),
        win32con=SimpleNamespace(SW_MINIMIZE=6, SW_MAXIMIZE=3, SW_RESTORE=9),
    )
    ui = clase()
    assert ui._normalizar("Pingüino español") == "pinguino espanol"

    ui.buscar_ventana = lambda consulta: {
        "handle": 88, "titulo": "Notas", "rect": (-32000, -32000, -31840, -31972),
    }
    res = ui.mover_ventana("Notas", 10, 20)
    assert "movida" in res
    assert llamadas == [
        ("show", 88, 9),
        ("rect", 88),
        ("move", 88, 10, 20, 800, 600),
    ]

    clase_fallo = cargar_clase(
        "native_ui.py", "NativeUI", _WIN32_DISPONIBLE=True,
        win32gui=SimpleNamespace(ShowWindow=Mock(side_effect=RuntimeError("denegado"))),
        win32con=SimpleNamespace(SW_MINIMIZE=6, SW_MAXIMIZE=3, SW_RESTORE=9),
    )
    ui_fallo = clase_fallo()
    ui_fallo.buscar_ventana = lambda c: {"handle": 1, "titulo": "X"}
    msg = ui_fallo.minimizar_ventana("X")
    assert "No pude minimizar esa ventana:" in msg
    assert "minimizadr" not in msg


@pytest.mark.parametrize("accion,comando", [
    ("minimizar_ventana", 6),
    ("maximizar_ventana", 3),
    ("restaurar_ventana", 9),
])
def test_acciones_de_ventana_disponibles_conservan_su_comando(accion, comando):
    mostrar = Mock()
    clase = cargar_clase(
        "native_ui.py", "NativeUI", _WIN32_DISPONIBLE=True,
        win32gui=SimpleNamespace(ShowWindow=mostrar),
        win32con=SimpleNamespace(SW_MINIMIZE=6, SW_MAXIMIZE=3, SW_RESTORE=9),
    )
    controlador = clase()
    controlador.buscar_ventana = lambda consulta: {
        "handle": 77, "titulo": "Bloc de notas",
    }
    resultado = getattr(controlador, accion)("Bloc de notas")
    mostrar.assert_called_once_with(77, comando)
    assert resultado.startswith("Ventana 'Bloc de notas'")


@pytest.mark.parametrize("respuesta,esperada", [
    ("  x_1 = #42  ", "x_1 = #42"),
    ("```python\nresultado = a_b * 2  # escala\n```",
     "```python\nresultado = a_b * 2  # escala\n```"),
    ("## Ejemplo\nEl identificador es `a_b`.",
     "## Ejemplo\nEl identificador es `a_b`."),
])
def test_respuesta_academica_conserva_formulas_identificadores_y_codigo(
        respuesta, esperada):
    generar = Mock(return_value=respuesta)
    clase = cargar_clase("student_mode.py", "StudentMode")
    estudiante = clase(SimpleNamespace(generate=generar))
    resultado = estudiante.resolver_paso_a_paso("Calcular el valor de x_1")
    assert resultado == esperada
    assert "Calcular el valor de x_1" in generar.call_args.kwargs["prompt"]


def test_analisis_muestra_funciones_del_modulo_sin_confundir_metodos_o_anidadas():
    codigo = """import os
from pathlib import Path

class Contenedor:
    def metodo(self):
        pass
    async def metodo_async(self):
        pass

def principal():
    def auxiliar():
        pass

async def consultar():
    pass
"""
    clase = cargar_clase("dev_agent.py", "DevAgent", ast=ast)
    agente = clase.__new__(clase)  # no crea carpetas de scripts o backups
    agente.read_script = lambda archivo: codigo
    resultado = agente.analizar_archivo("modulo.py")
    assert "  Funciones: principal, consultar" in resultado
    assert "auxiliar" not in resultado
    assert "metodo" not in resultado
    assert "Contenedor (2 métodos)" in resultado
    assert "Importa: os, pathlib" in resultado
