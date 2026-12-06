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


class ErrorDeRed(Exception):
    pass


class EsperaAgotada(ErrorDeRed):
    pass


@pytest.fixture
def utilidad_modelos():
    consultar = Mock(return_value=SimpleNamespace(
        status_code=200, json=lambda: {"models": []},
    ))
    cargar_entorno = Mock()
    entorno = {
        "__name__": "_check_models_prueba",
        "os": SimpleNamespace(getenv=lambda nombre: "clave-ficticia-de-prueba"),
        "load_dotenv": cargar_entorno,
        "data_path": lambda nombre: nombre,
        "requests": SimpleNamespace(
            get=consultar,
            exceptions=SimpleNamespace(RequestException=ErrorDeRed,
                                       Timeout=EsperaAgotada),
        ),
    }
    arbol = ast.parse((RAIZ / "check_models.py").read_text(encoding="utf-8-sig"))
    # Las dependencias se inyectan: el código real se evalúa como un import,
    # sin cargar .env, sin blindaje de consola y sin paquete HTTP real.
    arbol.body = [n for n in arbol.body
                  if not isinstance(n, (ast.Import, ast.ImportFrom))]
    exec(compile(arbol, "check_models.py", "exec"), entorno)
    return entorno, consultar, cargar_entorno


def test_importar_utilidad_no_consulta_la_red_ni_carga_claves(utilidad_modelos):
    _, consultar, cargar_entorno = utilidad_modelos
    consultar.assert_not_called()
    cargar_entorno.assert_not_called()


@pytest.mark.parametrize("error,diagnostico", [
    (ErrorDeRed("https://example.invalid/?key=clave-ficticia-de-prueba"),
     "No pude consultar los modelos"),
    (EsperaAgotada("https://example.invalid/?key=clave-ficticia-de-prueba"),
     "La consulta tardó demasiado"),
])
def test_fallo_de_red_es_controlado_limitado_y_no_revela_la_clave(
        utilidad_modelos, capsys, error, diagnostico):
    entorno, consultar, _ = utilidad_modelos
    consultar.side_effect = error
    assert entorno["main"]() == 1
    salida = capsys.readouterr().out
    assert diagnostico in salida
    assert "clave-ficticia-de-prueba" not in salida
    assert "example.invalid" not in salida
    assert 0 < consultar.call_args.kwargs["timeout"] <= 30


def test_sin_clave_no_se_intenta_la_consulta(utilidad_modelos, capsys):
    entorno, consultar, _ = utilidad_modelos
    entorno["os"].getenv = lambda nombre: None
    assert entorno["main"]() == 1
    consultar.assert_not_called()
    assert "GEMINI_API_KEY" in capsys.readouterr().out


def test_error_http_y_json_invalido_tienen_diagnostico(utilidad_modelos, capsys):
    entorno, consultar, _ = utilidad_modelos
    consultar.return_value.status_code = 403
    assert entorno["main"]() == 1
    assert "Error al consultar: 403" in capsys.readouterr().out
    consultar.return_value.status_code = 200
    consultar.return_value.json = Mock(side_effect=ValueError("respuesta inválida"))
    assert entorno["main"]() == 1
    assert "respuesta que no pude interpretar" in capsys.readouterr().out


def test_consulta_exitosa_mantiene_filtro_de_modelos(utilidad_modelos, capsys):
    entorno, consultar, _ = utilidad_modelos
    consultar.return_value.json = lambda: {"models": [
        {"name": "models/generador-ficticio",
         "supportedGenerationMethods": ["generateContent"]},
        {"name": "models/embedding-ficticio",
         "supportedGenerationMethods": ["embedContent"]},
    ]}
    assert entorno["main"]() == 0
    salida = capsys.readouterr().out
    assert "generador-ficticio" in salida
    assert "embedding-ficticio" not in salida
    assert "clave-ficticia-de-prueba" not in salida
