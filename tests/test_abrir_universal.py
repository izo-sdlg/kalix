"""Pruebas del abridor universal ('abre ...') para carpetas, archivos, apps, rutas y URLs."""
from unittest.mock import Mock

import kalix_neural
from file_reader import FileReader
from tests import arnes


def _preparar_entorno(tmp_path, monkeypatch):
    escritorio = tmp_path / "Desktop"
    fichi = escritorio / "fichi"
    fichi.mkdir(parents=True)
    doc = escritorio / "Nikola_Tesla.docx"
    doc.write_bytes(b"PK\x03\x04")

    documentos = tmp_path / "Documents"
    uni = documentos / "Universidad"
    proyectos = uni / "ProyectoFinal"
    proyectos.mkdir(parents=True)
    contrato = documentos / "Contrato_2026.pdf"
    contrato.write_bytes(b"%PDF-1.4")

    imagenes = tmp_path / "Pictures"
    imagenes.mkdir(parents=True)

    lector = FileReader()
    lector.user_home = str(tmp_path)
    lector.search_dirs = [str(escritorio), str(documentos), str(imagenes)]

    n = arnes.nuevo_despachador()
    n.file_reader = lector
    n._responder = Mock()
    n.ui_nativa = Mock()
    n.ui_nativa.cerrar_ventana.return_value = "Cerrando 'fichi'."
    n.manos = Mock()
    n.manos.abrir_programa.side_effect = lambda nombre: f"No encontré '{nombre}' en el sistema."
    n.manos.abrir_url.side_effect = lambda url: f"Abriendo {url}"

    abiertos = []
    monkeypatch.setattr(kalix_neural.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False)
    return n, abiertos, {
        "escritorio": escritorio,
        "fichi": fichi,
        "doc": doc,
        "documentos": documentos,
        "uni": uni,
        "proyectos": proyectos,
        "contrato": contrato,
        "imagenes": imagenes,
    }


def test_abre_carpeta_en_escritorio_y_luego_cierrala(tmp_path, monkeypatch):
    n, abiertos, rutas = _preparar_entorno(tmp_path, monkeypatch)

    assert n._h_abrir_programa(
        "abre la carpeta fichi que está en mi escritorio",
        "abre la carpeta fichi que está en mi escritorio",
    ) is True
    assert abiertos[-1] == str(rutas["fichi"])
    n.manos.abrir_programa.assert_not_called()

    # Al decir "ciérralo" o "cierra la carpeta" cierra la ventana del Explorador.
    assert n._h_cerrar_programa("cierra la carpeta", "cierra la carpeta") is True
    n.ui_nativa.cerrar_ventana.assert_called_once_with("fichi")


def test_abre_carpeta_sin_decir_ubicacion_y_sin_decir_carpeta(tmp_path, monkeypatch):
    n, abiertos, rutas = _preparar_entorno(tmp_path, monkeypatch)

    assert n._h_abrir_programa("abre la carpeta fichi", "abre la carpeta fichi") is True
    assert abiertos[-1] == str(rutas["fichi"])

    assert n._h_abrir_programa(
        "abre fichi que está en mi escritorio",
        "abre fichi que está en mi escritorio",
    ) is True
    assert abiertos[-1] == str(rutas["fichi"])

    assert n._h_abrir_programa("abre fichi", "abre fichi") is True
    assert abiertos[-1] == str(rutas["fichi"])

    assert n._h_abrir_programa(
        "abre la carpeta proyecto final que está en la carpeta universidad",
        "abre la carpeta proyecto final que está en la carpeta universidad",
    ) is True
    assert abiertos[-1] == str(rutas["proyectos"])


def test_abre_carpetas_sistema_rutas_urls_y_archivos(tmp_path, monkeypatch):
    n, abiertos, rutas = _preparar_entorno(tmp_path, monkeypatch)

    assert n._h_abrir_programa("abre documentos", "abre documentos") is True
    assert abiertos[-1] == str(rutas["documentos"])

    assert n._h_abrir_programa("abre mi escritorio", "abre mi escritorio") is True
    assert abiertos[-1] == str(rutas["escritorio"])

    assert n._h_abrir_programa("abre mis fotos", "abre mis fotos") is True
    assert abiertos[-1] == str(rutas["imagenes"])

    # Ruta absoluta directa (carpeta y archivo)
    ruta_dir = str(rutas["fichi"])
    assert n._h_abrir_programa(f"abre {ruta_dir}", f"abre {ruta_dir.lower()}") is True
    assert abiertos[-1] == ruta_dir

    # Archivo por tipo sin decir la palabra "archivo"
    assert n._h_abrir_programa("abre el pdf contrato", "abre el pdf contrato") is True
    assert abiertos[-1] == str(rutas["contrato"])

    # Dominio web directo
    assert n._h_abrir_programa("abre github.com", "abre github.com") is True
    n.manos.abrir_url.assert_called_with("https://github.com")


def test_abre_apps_sigue_priorizando_programas(tmp_path, monkeypatch):
    n, abiertos, _rutas = _preparar_entorno(tmp_path, monkeypatch)
    n.manos.abrir_programa.side_effect = None
    n.manos.abrir_programa.return_value = "Abriendo Fotos."

    assert n._h_abrir_programa("abre fotos", "abre fotos") is True
    n.manos.abrir_programa.assert_called_once_with("fotos")
    assert abiertos == []

    n.manos.abrir_programa.reset_mock()
    n.manos.abrir_programa.return_value = "Aplicación 'word' ejecutada con éxito."
    assert n._h_abrir_programa("abre word", "abre word") is True
    n.manos.abrir_programa.assert_called_once_with("word")


def test_carpeta_inexistente_da_mensaje_claro(tmp_path, monkeypatch):
    n, _abiertos, _rutas = _preparar_entorno(tmp_path, monkeypatch)

    assert n._h_abrir_programa(
        "abre la carpeta fantasma que está en mi escritorio",
        "abre la carpeta fantasma que está en mi escritorio",
    ) is False
    mensaje = n._responder.call_args.args[0]
    assert "carpeta" in mensaje.lower()
    assert "fantasma" in mensaje.lower()
    assert "escritorio" in mensaje.lower()


def _preparar_entorno_fritchii(tmp_path, monkeypatch):
    escritorio = tmp_path / "Desktop"
    carpeta = escritorio / "Fritchii-v5.8.4"
    carpeta.mkdir(parents=True)
    exe = carpeta / "fritchii.exe"
    exe.write_bytes(b"MZ")
    (carpeta / "FRITCHII-ADDITIONAL-TERMS.txt").write_text("terms", encoding="utf-8")
    (carpeta / "lichii.exe").write_bytes(b"MZ")
    # Copia más profunda como en instalaciones reales (update-old/fritchii.exe)
    viejo = carpeta / "update-old"
    viejo.mkdir()
    (viejo / "fritchii.exe").write_bytes(b"MZ")

    documentos = tmp_path / "Documents"
    docs_kalix = documentos / "kalix" / "Fritchii-v5.8.4"
    docs_kalix.mkdir(parents=True)
    exe_docs = docs_kalix / "fritchii.exe"
    exe_docs.write_bytes(b"MZ")
    notas_es = documentos / "notas_en_español.txt"
    notas_es.write_text("hola", encoding="utf-8")

    lector = FileReader()
    lector.user_home = str(tmp_path)
    lector.search_dirs = [str(escritorio), str(documentos)]

    n = arnes.nuevo_despachador()
    n.file_reader = lector
    n._responder = Mock()
    n.ui_nativa = Mock()
    n.ui_nativa.cerrar_ventana.return_value = "Cerrando 'Fritchii-v5.8.4'."
    n.manos = Mock()
    n.manos.abrir_programa.side_effect = lambda nombre: f"No encontré '{nombre}' en el sistema."
    n.brain = Mock()
    n.brain.generate.return_value = "Respuesta IA"
    n.config = Mock()
    n.config.get.return_value = "agy_cli"
    n.terminal_signal = Mock()

    abiertos = []
    monkeypatch.setattr(
        kalix_neural.os,
        "startfile",
        lambda ruta, **kwargs: abiertos.append((ruta, kwargs.get("cwd"))),
        raising=False,
    )
    return n, abiertos, {
        "escritorio": escritorio,
        "carpeta": carpeta,
        "exe": exe,
        "docs_kalix": docs_kalix,
        "exe_docs": exe_docs,
        "notas_es": notas_es,
    }


def test_abrir_archivo_en_carpeta_recien_abierta_y_seguimiento_sin_verbo(tmp_path, monkeypatch):
    n, abiertos, rutas = _preparar_entorno_fritchii(tmp_path, monkeypatch)

    # 1) Abre la carpeta fritchii (en Escritorio)
    assert n._h_abrir_programa("abre la carpeta fritchii", "abre la carpeta fritchii") is True
    assert abiertos[-1][0] == str(rutas["carpeta"])
    n.brain.registrar_contexto_local.assert_called_with("carpeta", str(rutas["carpeta"]))

    # 2) Seguimiento exacto reportado por el usuario sin repetir 'abre'
    assert n._chat_con_ia("el archivo de esa carpeta llamado fritchii") is True
    assert abiertos[-1] == (str(rutas["exe"]), str(rutas["carpeta"]))
    n.brain.generate.assert_not_called()

    # 3) Variaciones naturales con 'abre' refiriéndose a la carpeta abierta
    frases_archivo = [
        "abre el archivo fritchii de esa carpeta",
        "abre el archivo de esa carpeta llamado fritchii",
        "abre el archivo fritchii que está en esa carpeta",
        "abre el archivo fritchii dentro de esa carpeta",
        "abre el archivo fritchii de ahí",
        "abre el archivo fritchii",
    ]
    for frase in frases_archivo:
        assert n._h_leer_o_abrir_archivo(frase, frase.lower()) is True, frase
        assert abiertos[-1][0] == str(rutas["exe"]), frase

    for frase in (
        "abre fritchii de esa carpeta",
        "abre fritchii dentro de esa carpeta",
        "abre fritchii ahí",
        "abre fritchii",
    ):
        assert n._h_abrir_programa(frase, frase.lower()) is True, frase
        assert abiertos[-1][0] == str(rutas["exe"]), frase

    # 4) Preguntas sobre el archivo de esa carpeta NO se secuestran localmente
    assert n._intentar_abrir_en_carpeta_reciente(
        "¿qué hace el archivo fritchii de esa carpeta?",
        "¿qué hace el archivo fritchii de esa carpeta?",
    ) is None


def test_abrir_archivo_dentro_de_carpeta_nombrada_sin_abrirla_antes(tmp_path, monkeypatch):
    n, abiertos, rutas = _preparar_entorno_fritchii(tmp_path, monkeypatch)

    for frase in (
        "abre el archivo fritchii dentro de la carpeta fritchii",
        "abre el archivo fritchii dentro de fritchii",
        "abre el archivo de la carpeta fritchii llamado fritchii",
        "abre el archivo fritchii de la carpeta fritchii que está en mi escritorio",
        "abre el archivo fritchii en fritchii",
        "abre el archivo fritchii",
    ):
        assert n._h_leer_o_abrir_archivo(frase, frase.lower()) is True, frase
        assert abiertos[-1][0] == str(rutas["exe"]), frase

    # Respaldo cuando "en <palabra>" forma parte del nombre del archivo y no de una carpeta
    assert n._h_leer_o_abrir_archivo(
        "abre el archivo notas en español",
        "abre el archivo notas en español",
    ) is True
    assert abiertos[-1][0] == str(rutas["notas_es"])


def test_ruta_absoluta_con_documents_y_kalix_no_se_corrompe(tmp_path, monkeypatch):
    n, abiertos, rutas = _preparar_entorno_fritchii(tmp_path, monkeypatch)
    dir_con_trampas = str(rutas["docs_kalix"])
    arch_con_trampas = str(rutas["exe_docs"])

    # Antes, "documents" y "kalix" dentro de la ruta se borraban y rompían la búsqueda
    frase_en_ruta = f"abre el archivo fritchii en {dir_con_trampas}"
    assert n._h_leer_o_abrir_archivo(frase_en_ruta, frase_en_ruta.lower()) is True
    assert abiertos[-1][0] == arch_con_trampas

    frase_directa = f"abre el archivo {arch_con_trampas}"
    assert n._h_leer_o_abrir_archivo(frase_directa, frase_directa.lower()) is True
    assert abiertos[-1][0] == arch_con_trampas


def test_file_reader_desambigua_profundidad_y_nombra_carpeta_padre(tmp_path):
    escritorio = tmp_path / "Desktop"
    a = escritorio / "CarpetaA"
    b = escritorio / "CarpetaB"
    sub = a / "backup"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    sub.mkdir(parents=True)

    (a / "unico.exe").write_bytes(b"MZ")
    (sub / "unico.exe").write_bytes(b"MZ")
    (a / "repetido.txt").write_text("1", encoding="utf-8")
    (b / "repetido.txt").write_text("2", encoding="utf-8")

    lector = FileReader()
    lector.user_home = str(tmp_path)
    lector.search_dirs = [str(escritorio)]

    # La copia más superficial (profundidad 1) gana a la copia profunda (profundidad 2)
    assert lector.find_file("unico") == str(a / "unico.exe")

    # Dos coincidencias a la misma profundidad siguen pidiendo aclaración con carpeta padre
    assert lector.find_file("repetido") is None
    assert "CarpetaA" in lector.ultimo_error
    assert "CarpetaB" in lector.ultimo_error


def test_llm_router_expone_contexto_local_reciente(tmp_path):
    from llm_router import LLMRouter

    carpeta = tmp_path / "Fritchii-v5.8.4"
    carpeta.mkdir()
    archivo = carpeta / "fritchii.exe"
    archivo.write_bytes(b"MZ")

    router = object.__new__(LLMRouter)
    router._contexto_local = {}

    router.registrar_contexto_local("carpeta", str(carpeta))
    bloque = router._bloque_contexto_local()
    assert str(carpeta) in bloque
    assert "Última carpeta abierta" in bloque

    router.registrar_contexto_local("archivo", str(archivo))
    bloque2 = router._bloque_contexto_local()
    assert str(archivo) in bloque2

    router.limpiar_carpeta_local(str(carpeta))
    bloque3 = router._bloque_contexto_local()
    assert "Última carpeta abierta" not in bloque3
