"""No sobrescritura P1 con archivos temporales y ffmpeg simulado."""
import ast
import builtins
import os
import re
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest


RAIZ = Path(__file__).resolve().parent.parent


def clase_real(archivo, nombre, **entorno):
    arbol = ast.parse((RAIZ / archivo).read_text(encoding="utf-8-sig"))
    nodo = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
    exec(compile(ast.Module(body=[nodo], type_ignores=[]), archivo, "exec"), entorno)
    return entorno[nombre]


@pytest.fixture
def controlador():
    clase = clase_real("file_controller.py", "FileController", os=os)
    return clase.__new__(clase)


def test_crear_homonimo_conserva_bytes_y_ofrece_nombre_distinto(controlador, tmp_path, monkeypatch):
    destino = tmp_path / "notas.txt"
    original = b"CONTENIDO IMPORTANTE\x00\xff"
    destino.write_bytes(original)
    crear_carpeta = Mock()
    monkeypatch.setattr(os, "makedirs", crear_carpeta)
    respuesta = controlador.crear_archivo("notas.txt", "sustituto", str(tmp_path))
    assert "Ya existe 'notas.txt'" in respuesta and "nombre distinto" in respuesta
    assert destino.read_bytes() == original
    crear_carpeta.assert_not_called()


def test_crear_archivo_que_aparece_antes_de_abrir_no_lo_trunca(controlador, tmp_path, monkeypatch):
    destino = tmp_path / "notas.txt"
    abrir = builtins.open

    def abrir_con_carrera(archivo, modo="r", *args, **kwargs):
        if os.fspath(archivo) == str(destino) and modo in ("x", "w"):
            destino.write_bytes(b"CREADO POR OTRA OPERACION")
        return abrir(archivo, modo, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", abrir_con_carrera)
    respuesta = controlador.crear_archivo("notas", "reemplazo", str(tmp_path))
    assert "Ya existe" in respuesta and "nombre distinto" in respuesta
    assert destino.read_bytes() == b"CREADO POR OTRA OPERACION"


def test_creacion_nueva_conserva_extension_y_texto(controlador, tmp_path):
    literal = "Canción de María\nniñez y árbol"
    respuesta = controlador.crear_archivo("nueva", literal, str(tmp_path))
    assert respuesta.startswith("Archivo 'nueva.txt' creado")
    assert (tmp_path / "nueva.txt").read_text(encoding="utf-8") == literal


@pytest.fixture
def archivos(tmp_path, controlador):
    origen_dir, destino_dir = tmp_path / "origen", tmp_path / "destino"
    origen_dir.mkdir()
    destino_dir.mkdir()
    origen = origen_dir / "notas.txt"
    origen.write_bytes(b"ORIGINAL")
    controlador.buscador = SimpleNamespace(find_file=lambda consulta: str(origen))
    return controlador, origen, destino_dir


def test_mover_homonimo_conserva_ambos_archivos(archivos, monkeypatch):
    controlador, origen, destino_dir = archivos
    destino = destino_dir / origen.name
    destino.write_bytes(b"OTRO IMPORTANTE")
    renombrar = Mock()
    monkeypatch.setattr(os, "rename", renombrar)
    respuesta = controlador.mover_archivo("notas.txt", str(destino_dir))
    assert "Ya existe" in respuesta and "nombre distinto" in respuesta
    assert origen.read_bytes() == b"ORIGINAL"
    assert destino.read_bytes() == b"OTRO IMPORTANTE"
    renombrar.assert_not_called()


@pytest.mark.skipif(os.name != "nt", reason="Comprueba el contrato atómico de rename en Windows")
@pytest.mark.parametrize("renombrar", [False, True])
def test_movimiento_o_renombrado_con_carrera_conserva_homonimo(archivos, monkeypatch, renombrar):
    controlador, origen, destino_dir = archivos
    destino = origen.parent / "nuevo.txt" if renombrar else destino_dir / origen.name
    mover_real = os.rename

    def mover_con_carrera(desde, hacia):
        assert os.fspath(hacia) == str(destino)
        destino.write_bytes(b"HOMONIMO CONCURRENTE")
        return mover_real(desde, hacia)
    monkeypatch.setattr(os, "rename", mover_con_carrera)
    respuesta = (controlador.renombrar_archivo("notas", "nuevo") if renombrar
                 else controlador.mover_archivo("notas", str(destino_dir)))
    assert "Ya existe" in respuesta and "nombre distinto" in respuesta
    assert origen.read_bytes() == b"ORIGINAL"
    assert destino.read_bytes() == b"HOMONIMO CONCURRENTE"


@pytest.mark.parametrize("renombrar", [False, True])
def test_misma_ruta_no_muta_el_original(archivos, monkeypatch, renombrar):
    controlador, origen, _ = archivos
    mover = Mock()
    monkeypatch.setattr(os, "rename", mover)
    respuesta = (controlador.renombrar_archivo("notas", origen.name) if renombrar
                 else controlador.mover_archivo("notas", str(origen.parent)))
    assert "mismo archivo" in respuesta and "no hice cambios" in respuesta
    assert origen.read_bytes() == b"ORIGINAL"
    mover.assert_not_called()


def test_renombrar_homonimo_conserva_ambos_archivos(archivos):
    controlador, origen, _ = archivos
    destino = origen.parent / "nuevo.txt"
    destino.write_bytes(b"OTRO")
    respuesta = controlador.renombrar_archivo("notas", "nuevo")
    assert "Ya existe" in respuesta
    assert origen.read_bytes() == b"ORIGINAL" and destino.read_bytes() == b"OTRO"


@pytest.mark.parametrize("renombrar", [False, True])
def test_movimiento_nuevo_completa_sin_perder_contenido(archivos, renombrar):
    controlador, origen, destino_dir = archivos
    destino = origen.parent / "nuevo.txt" if renombrar else destino_dir / origen.name
    respuesta = (controlador.renombrar_archivo("notas", "nuevo") if renombrar
                 else controlador.mover_archivo("notas", str(destino_dir)))
    assert respuesta.startswith("Archivo renombrado" if renombrar else "Archivo movido")
    assert not origen.exists() and destino.read_bytes() == b"ORIGINAL"


@pytest.fixture
def conversion(tmp_path):
    ejecutar = Mock()
    proceso = SimpleNamespace(run=ejecutar, TimeoutExpired=subprocess.TimeoutExpired)
    clase = clase_real("file_processor.py", "FileProcessor", os=os, re=re,
                      subprocess=proceso, tempfile=tempfile)
    procesador = clase.__new__(clase)
    origen = tmp_path / "audio.wav"
    origen.write_bytes(b"AUDIO ORIGINAL")
    procesador.buscador = SimpleNamespace(find_file=lambda consulta: str(origen))
    return procesador, origen, ejecutar


def test_conversion_homonima_no_llama_ffmpeg(conversion):
    procesador, origen, ejecutar = conversion
    destino = origen.with_suffix(".mp3")
    destino.write_bytes(b"MP3 EXISTENTE")
    respuesta = procesador.convertir_archivo("audio", "mp3")
    assert "Ya existe 'audio.mp3'" in respuesta and "nombre distinto" in respuesta
    assert origen.read_bytes() == b"AUDIO ORIGINAL" and destino.read_bytes() == b"MP3 EXISTENTE"
    ejecutar.assert_not_called()


def ffmpeg_ficticio(comando, **opciones):
    assert "-n" in comando and "-y" not in comando
    assert comando[0] == "ffmpeg" and opciones["timeout"] == 300
    salida = Path(comando[-1])
    assert not salida.exists()
    salida.write_bytes(b"AUDIO CONVERTIDO")
    return SimpleNamespace(returncode=0, stderr="")


def test_conversion_nueva_publica_salida_y_limpia_temporal(conversion):
    procesador, origen, ejecutar = conversion
    ejecutar.side_effect = ffmpeg_ficticio
    respuesta = procesador.convertir_archivo("audio", ".MP3")
    assert respuesta.startswith("Archivo convertido con éxito a audio.mp3")
    assert origen.read_bytes() == b"AUDIO ORIGINAL"
    assert origen.with_suffix(".mp3").read_bytes() == b"AUDIO CONVERTIDO"
    assert not list(origen.parent.glob(".kalix_conversion_*"))


@pytest.mark.skipif(os.name != "nt", reason="Comprueba la publicación sin reemplazo en Windows")
@pytest.mark.parametrize("cuando", ["conversion", "publicacion"])
def test_conversion_preserva_destino_aparecido_durante_trabajo(conversion, monkeypatch, cuando):
    procesador, origen, ejecutar = conversion
    destino = origen.with_suffix(".mp3")

    def convertir_con_carrera(comando, **opciones):
        resultado = ffmpeg_ficticio(comando, **opciones)
        if cuando == "conversion":
            destino.write_bytes(b"CREADO MIENTRAS CONVIERTE")
        return resultado
    ejecutar.side_effect = convertir_con_carrera
    if cuando == "publicacion":
        renombrar = os.rename

        def publicar_con_carrera(desde, hacia):
            destino.write_bytes(b"CREADO MIENTRAS CONVIERTE")
            return renombrar(desde, hacia)
        monkeypatch.setattr(os, "rename", publicar_con_carrera)
    respuesta = procesador.convertir_archivo("audio", "mp3")
    assert "Ya existe" in respuesta and "nombre distinto" in respuesta
    assert origen.read_bytes() == b"AUDIO ORIGINAL"
    assert destino.read_bytes() == b"CREADO MIENTRAS CONVIERTE"
    assert not list(origen.parent.glob(".kalix_conversion_*"))


def test_conversion_mismo_formato_conserva_original(conversion):
    procesador, origen, ejecutar = conversion
    assert procesador.convertir_archivo("audio", "WAV") == "El archivo ya está en ese formato."
    assert origen.read_bytes() == b"AUDIO ORIGINAL"
    ejecutar.assert_not_called()


@pytest.mark.parametrize("error", ["ffmpeg", "sin_salida", "timeout", "ausente"])
def test_conversion_fallida_no_publica_ni_deja_temporales(conversion, error):
    procesador, origen, ejecutar = conversion
    if error == "timeout":
        ejecutar.side_effect = subprocess.TimeoutExpired("ffmpeg", 300)
    elif error == "ausente":
        ejecutar.side_effect = FileNotFoundError("ffmpeg")
    else:
        def fallar(comando, **opciones):
            if error == "ffmpeg":
                Path(comando[-1]).write_bytes(b"PARCIAL")
            return SimpleNamespace(returncode=1 if error == "ffmpeg" else 0, stderr="Fallo de codec")
        ejecutar.side_effect = fallar
    respuesta = procesador.convertir_archivo("audio", "mp3")
    assert not respuesta.startswith("Archivo convertido")
    assert origen.read_bytes() == b"AUDIO ORIGINAL" and not origen.with_suffix(".mp3").exists()
    assert not list(origen.parent.glob(".kalix_conversion_*"))


def test_fallo_publicacion_no_se_confunde_con_ffmpeg_ausente(conversion, monkeypatch):
    procesador, origen, ejecutar = conversion
    ejecutar.side_effect = ffmpeg_ficticio
    monkeypatch.setattr(os, "rename", Mock(side_effect=FileNotFoundError("Salida temporal desaparecida")))
    respuesta = procesador.convertir_archivo("audio", "mp3")
    assert "Error al convertir" in respuesta and "Salida temporal desaparecida" in respuesta
    assert "No encontré ffmpeg" not in respuesta
    assert origen.read_bytes() == b"AUDIO ORIGINAL" and not origen.with_suffix(".mp3").exists()
    assert not list(origen.parent.glob(".kalix_conversion_*"))


def test_ambiguedad_y_carpeta_desconocida_se_conservan(controlador, conversion, tmp_path):
    procesador, _, ejecutar = conversion
    ambiguo = SimpleNamespace(find_file=lambda consulta: None, ultimo_error="Hay varios archivos: precisa la ruta")
    controlador.buscador = procesador.buscador = ambiguo
    assert controlador.mover_archivo("audio", str(tmp_path)) == ambiguo.ultimo_error
    assert controlador.renombrar_archivo("audio", "nuevo") == ambiguo.ultimo_error
    assert procesador.convertir_archivo("audio", "mp3") == ambiguo.ultimo_error
    assert "No reconocí" in controlador.crear_archivo("nuevo.txt", carpeta="carpeta desconocida")
    ejecutar.assert_not_called()


def test_conversion_no_admite_ruta_como_formato(conversion):
    procesador, origen, ejecutar = conversion
    assert "formato válido" in procesador.convertir_archivo("audio", "mp3/../../fuera")
    assert origen.read_bytes() == b"AUDIO ORIGINAL"
    ejecutar.assert_not_called()


@pytest.mark.parametrize("malo", ["../fuera.txt", r"..\fuera.txt", "sub/fuera.txt", "..", "C:\\fuera.txt"])
def test_file_controller_bloquea_path_traversal(controlador, tmp_path, malo):
    carpeta = tmp_path / "base"
    carpeta.mkdir()
    assert "no es válido" in controlador.crear_archivo(malo, "x", str(carpeta))
    origen = carpeta / "uno.txt"
    origen.write_text("ok", encoding="utf-8")
    controlador.buscador = SimpleNamespace(find_file=lambda q: str(origen))
    assert "no es válido" in controlador.renombrar_archivo("uno", malo)
    assert origen.exists()


def test_mover_entre_discos_usa_shutil_move_y_ffmpeg_usa_utf8(archivos, conversion, monkeypatch):
    import errno
    import shutil
    controlador, origen, destino_dir = archivos
    monkeypatch.setattr(os, "rename", Mock(side_effect=OSError(errno.EXDEV, "cross-device")))
    movidos = []
    move_real = shutil.move

    def move_rastreado(src, dst):
        movidos.append((src, dst))
        return move_real(src, dst)

    monkeypatch.setattr(shutil, "move", move_rastreado)
    resp = controlador.mover_archivo("notas", str(destino_dir))
    assert resp.startswith("Archivo movido")
    assert len(movidos) == 1
    assert (destino_dir / "notas.txt").read_bytes() == b"ORIGINAL"

    procesador, _, ejecutar = conversion
    ejecutar.side_effect = ffmpeg_ficticio
    procesador.convertir_archivo("audio", "mp3")
    kwargs = ejecutar.call_args.kwargs
    assert kwargs["encoding"] == "utf-8"
    assert kwargs["errors"] == "replace"
    assert "creationflags" in kwargs
