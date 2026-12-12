"""Datos del espacio de trabajo. No importa Qt ni inicia voz, red o captura."""
from contextlib import closing, contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import uuid

from kalix_paths import data_path

LIMITE_TEXTO_CONTEXTO = 45_000


class EspacioStore:
    def __init__(self, ruta=None):
        self.ruta = str(ruta or data_path("kalix_espacio.db"))
        with self._conexion() as con:
            con.execute("CREATE TABLE IF NOT EXISTS registros ("
                        "id TEXT PRIMARY KEY, tipo TEXT NOT NULL, datos TEXT NOT NULL)")

    @contextmanager
    def _conexion(self):
        with closing(sqlite3.connect(self.ruta, timeout=10)) as con:
            with con:
                yield con

    def guardar(self, tipo, datos):
        if tipo not in ("encargo", "momento"):
            raise ValueError("Tipo de registro desconocido")
        registro = deepcopy(datos)
        registro.setdefault("id", uuid.uuid4().hex)
        registro.setdefault("fecha", datetime.now(timezone.utc).isoformat())
        registro["actualizado"] = datetime.now(timezone.utc).isoformat()
        with self._conexion() as con:
            con.execute("INSERT INTO registros VALUES (?, ?, ?) ON CONFLICT(id) "
                        "DO UPDATE SET datos=excluded.datos WHERE tipo=excluded.tipo",
                        (registro["id"], tipo, json.dumps(registro, ensure_ascii=False)))
        return registro

    def listar(self, tipo):
        with self._conexion() as con:
            filas = con.execute("SELECT datos FROM registros WHERE tipo=? ORDER BY rowid DESC",
                                (tipo,)).fetchall()
        return [json.loads(fila[0]) for fila in filas]

    def eliminar(self, tipo, identificador):
        with self._conexion() as con:
            con.execute("DELETE FROM registros WHERE tipo=? AND id=?", (tipo, identificador))


def leer_material(ruta, limite=45000):
    """Solo lee archivos elegidos expresamente; no busca por el ordenador."""
    archivo = Path(ruta)
    if not archivo.is_file():
        raise ValueError(f"No encuentro {archivo.name}. Vuelve a elegir el material.")
    if archivo.stat().st_size > 15 * 1024 * 1024:
        raise ValueError(f"{archivo.name} supera los 15 MB. Usa un fragmento más pequeño.")
    extension = archivo.suffix.lower()
    if extension in (".txt", ".md", ".csv"):
        crudo = archivo.read_bytes()
        texto = ""
        for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                texto = crudo.decode(codificacion)
                break
            except UnicodeDecodeError:
                continue
    elif extension == ".pdf":
        from PyPDF2 import PdfReader
        lector = PdfReader(str(archivo))
        partes = []
        total = 0
        for pagina in lector.pages:
            fragmento = pagina.extract_text() or ""
            partes.append(fragmento)
            total += len(fragmento)
            if total > limite:
                break
        texto = "\n".join(partes)
    elif extension == ".docx":
        from docx import Document
        doc = Document(str(archivo))
        partes = [p.text for p in doc.paragraphs if p.text and p.text.strip()]
        for tabla in doc.tables:
            for fila in tabla.rows:
                celdas = [c.text.strip() for c in fila.cells if c.text and c.text.strip()]
                if celdas:
                    partes.append(" | ".join(celdas))
        texto = "\n".join(partes)
    else:
        raise ValueError("Elige TXT, Markdown, CSV, PDF o DOCX.")
    if not texto.strip():
        raise ValueError(f"{archivo.name} no contiene texto extraíble. Puedes pegarlo en Aquí mismo.")
    if len(texto) > limite:
        raise ValueError(f"{archivo.name} supera los {limite:,} caracteres. Divide el material para incluirlo completo.")
    return texto


def validar_eventos(eventos):
    """Ensayo estático: verifica pares, tipos y tiempos, sin emitir entradas."""
    if not eventos:
        raise ValueError("La rutina está vacía.")
    teclas, botones = set(), set()
    duracion = 0.0
    for i, evento in enumerate(eventos, 1):
        try:
            retraso = float(evento["retraso"])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Paso {i}: falta un tiempo válido.")
        if not 0 <= retraso <= 3600:
            raise ValueError(f"Paso {i}: tiempo fuera de rango.")
        duracion += retraso
        tipo = evento.get("tipo")
        if tipo in ("teclado_press", "teclado_release"):
            tecla = evento.get("tecla")
            if not isinstance(tecla, str) or not tecla:
                raise ValueError(f"Paso {i}: falta la tecla.")
            if tipo == "teclado_press":
                teclas.add(tecla)
            elif tecla not in teclas:
                raise ValueError(f"Paso {i}: se suelta {tecla} sin haberla pulsado.")
            else:
                teclas.remove(tecla)
        elif tipo == "raton_click":
            boton = evento.get("boton")
            if boton not in ("left", "right", "middle") or not all(
                    isinstance(evento.get(k), (int, float)) for k in ("x", "y")):
                raise ValueError(f"Paso {i}: clic incompleto.")
            if not isinstance(evento.get("pressed"), bool):
                raise ValueError(f"Paso {i}: estado de botón inválido.")
            if evento["pressed"]:
                botones.add(boton)
            elif boton not in botones:
                raise ValueError(f"Paso {i}: se suelta un botón sin pulsarlo.")
            else:
                botones.remove(boton)
        else:
            raise ValueError(f"Paso {i}: tipo de evento desconocido.")
    if teclas or botones:
        raise ValueError("Quedan teclas o botones pulsados. Conserva también sus eventos de liberación.")
    return {"eventos": len(eventos), "duracion": duracion}
