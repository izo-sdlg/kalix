"""
KALIX - Agente de Desarrollo Autónomo
=====================================
Escribe, ejecuta, lee y modifica código Python con validación de sintaxis y respaldo.

Sobre la auto-edición (self edit)
--------------------------------
Que KALIX pueda reescribir sus propios módulos es la capacidad más potente
del sistema y también la más peligrosa: un error de sintaxis en
kalix_neural.py deja a KALIX incapaz de arrancar, y por tanto incapaz de
arreglarse a sí mismo. Es un callejón sin salida.

Por eso toda auto-edición pasa por cuatro barreras, en este orden:

    1. Compilación de sintaxis ANTES de tocar el disco, sin ejecutar código.
       Si el código no compila, no se escribe nada. El archivo original
       ni se abre en modo escritura.
    2. Copia de seguridad con marca de tiempo del archivo original.
    3. Escritura del código nuevo.
    4. Re-verificación tras escribir; si algo salió mal, restauración
       automática desde la copia.

Además hay archivos protegidos: los que KALIX necesita para arrancar y
poder repararse. Editarlos exige pasar permitir_criticos=True de forma
deliberada.
"""

import ast
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from kalix_paths import data_path, project_root

import kalix_console  # noqa: F401


class DevAgent:
    """Módulo de desarrollo autónomo con auto-edición protegida."""

    # Módulos sin los cuales KALIX no puede arrancar ni auto-repararse.
    # Romper cualquiera de estos es irrecuperable desde dentro del propio KALIX.
    ARCHIVOS_CRITICOS = {
        "kalix_console.py",   # blindaje de consola: sin él, todo print puede matar hilos
        "config_manager.py",  # sin configuración no arranca la GUI
        "dev_agent.py",       # el propio agente: si se rompe, no puede repararse
        "kalix_window.py",    # punto de entrada de la aplicación
    }

    MAX_BACKUPS_POR_ARCHIVO = 10

    def __init__(self, scripts_dir=None, backups_dir=None, timeout=15, python_executable=None):
        self.scripts_dir = os.path.abspath(data_path(scripts_dir or "kalix_scripts"))
        self.backups_dir = os.path.abspath(data_path(backups_dir or "kalix_backups"))
        self.timeout = int(timeout)
        if self.timeout <= 0:
            raise ValueError("El timeout de scripts debe ser mayor que cero.")
        self.python_executable = python_executable

        for carpeta in (self.scripts_dir, self.backups_dir):
            if not os.path.exists(carpeta):
                os.makedirs(carpeta)

    def actualizar_config(self, scripts_folder, timeout):
        """Aplica ajustes válidos sin reinstanciar el agente de desarrollo."""
        limite = int(timeout)
        if limite <= 0:
            raise ValueError("El timeout de scripts debe ser mayor que cero.")
        carpeta = os.path.abspath(data_path(scripts_folder or "kalix_scripts"))
        os.makedirs(carpeta, exist_ok=True)
        self.scripts_dir, self.timeout = carpeta, limite

    # ==========================================================
    # ✂️ EXTRACCIÓN Y EJECUCIÓN DE CÓDIGO GENERADO
    # ==========================================================
    def extract_code(self, response_text):
        """Aísla el bloque de código Python de la respuesta de la IA."""
        if not response_text:
            return None

        patron = r"```python\s*(.*?)\s*```"
        coincidencias = re.findall(patron, response_text, re.DOTALL | re.IGNORECASE)
        if coincidencias:
            return coincidencias[0].strip()

        # Respaldo: bloque de código sin especificar el lenguaje
        coincidencias_gen = re.findall(r"```(.*?)```", response_text, re.DOTALL)
        if coincidencias_gen:
            return coincidencias_gen[0].strip()

        return None

    def validar_sintaxis(self, codigo):
        """
        Comprueba que el código sea Python válido SIN ejecutarlo.

        compile() valida también el contexto de return/break/continue,
        sin ejecutar código ni escribir bytecode.
        """
        try:
            compile(codigo, "<script Kalix>", "exec")
            return True, "Sintaxis correcta."
        except SyntaxError as e:
            return False, f"Error de sintaxis en la línea {e.lineno}: {e.msg}"
        except Exception as e:
            return False, f"No pude validar el código: {e}"

    def save_script(self, code, filename="auto_script.py"):
        """Escribe código nuevo en la carpeta de scripts, validándolo antes."""
        valido, mensaje = self.validar_sintaxis(code)
        if not valido:
            return f"Error_Sintaxis: {mensaje}"

        try:
            filename = os.fspath(filename)
            if os.path.isabs(filename) or os.path.splitdrive(filename)[0]:
                return "Error_Ruta: El nombre del script debe ser relativo a la carpeta de scripts."
            raiz = os.path.realpath(self.scripts_dir)
            filepath = os.path.realpath(os.path.join(raiz, filename))
            if (os.path.normcase(os.path.commonpath([raiz, filepath])) != os.path.normcase(raiz)
                    or filepath == raiz):
                return "Error_Ruta: El script debe permanecer dentro de su carpeta."
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(code)
            return filepath
        except Exception as e:
            return f"Error_I/O: {str(e)}"

    def execute_script(self, filepath):
        """
        Ejecuta el script en un subproceso aislado.
        Devuelve (exito, salida_o_error).
        """
        if not filepath or filepath.startswith("Error"):
            return False, filepath or "No hay ningún script que ejecutar."

        try:
            interprete = self._python_para_scripts()
            if not interprete:
                return False, ("No encontré Python 3 externo para ejecutar scripts. "
                               "Configura KALIX_PYTHON con su ejecutable o instala Python 3.")
            filepath = os.path.abspath(filepath)
            resultado = subprocess.run(
                [*interprete, filepath],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,  # cortafuegos contra bucles infinitos
                cwd=os.path.dirname(filepath),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )

            if resultado.returncode == 0:
                return True, (resultado.stdout or "").strip()
            return False, (resultado.stderr or "").strip()

        except subprocess.TimeoutExpired:
            return False, f"TIMEOUT: El script tardó más de {self.timeout} segundos y fue detenido por seguridad."
        except Exception as e:
            return False, f"FATAL_ERROR: {str(e)}"

    def _python_para_scripts(self):
        """En frozen se necesita un intérprete real, nunca el ejecutable de Kalix."""
        if not getattr(sys, "frozen", False):
            return [sys.executable]
        carpeta_app = os.path.dirname(sys.executable)
        configurado = getattr(self, "python_executable", None) or os.getenv("KALIX_PYTHON")
        candidatos = []
        if configurado:
            candidatos.append([os.path.expanduser(str(configurado).strip('"'))])
        candidatos.extend([
            [os.path.join(carpeta_app, "python", "python.exe")],
            [os.path.join(carpeta_app, "venv", "Scripts", "python.exe")],
        ])
        lanzador = shutil.which("py")
        if lanzador:
            candidatos.append([lanzador, "-3"])
        for nombre in ("python", "python3"):
            ejecutable = shutil.which(nombre)
            if ejecutable:
                candidatos.append([ejecutable])
        vistos = set()
        for comando in candidatos:
            ruta = os.path.normcase(os.path.realpath(comando[0]))
            if (ruta in vistos or ruta == os.path.normcase(os.path.realpath(sys.executable))
                    or "windowsapps" in ruta.lower().split(os.sep)
                    or not os.path.isfile(comando[0])):
                continue
            vistos.add(ruta)
            try:
                prueba = subprocess.run(
                    [*comando, "-c", "import sys; print(sys.version_info.major)"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if prueba.returncode == 0 and prueba.stdout.strip() == "3":
                    return comando
            except (OSError, subprocess.TimeoutExpired):
                continue
        return None

    # ==========================================================
    # 📖 LECTURA DE CÓDIGO
    # ==========================================================
    @staticmethod
    def _ruta_contenida(raiz, filename):
        raiz_real = os.path.realpath(raiz)
        destino = os.path.realpath(os.path.join(raiz_real, filename))
        try:
            dentro = (os.path.normcase(os.path.commonpath([raiz_real, destino]))
                      == os.path.normcase(raiz_real))
        except ValueError:
            return None
        return destino if dentro and destino != raiz_real else None

    def _resolver_ruta(self, filename):
        """Busca el archivo en kalix_scripts/ o en la raíz del proyecto, sin salir de ellas."""
        nombre = os.fspath(filename) if filename is not None else ""
        if not nombre or os.path.isabs(nombre) or os.path.splitdrive(nombre)[0]:
            raise ValueError("La ruta debe ser relativa a la carpeta de scripts o al proyecto.")

        candidato_scripts = self._ruta_contenida(self.scripts_dir, nombre)
        if candidato_scripts is None:
            raise ValueError("La ruta no puede salir de la carpeta permitida.")
        if os.path.exists(candidato_scripts):
            return candidato_scripts

        candidato_raiz = self._ruta_contenida(str(project_root()), nombre)
        if candidato_raiz is None:
            raise ValueError("La ruta no puede salir del proyecto.")
        return candidato_raiz

    def read_script(self, filename):
        """Lee el contenido de un archivo Python del proyecto."""
        try:
            filepath = self._resolver_ruta(filename)
            if not os.path.exists(filepath):
                return f"Error: No pude encontrar el archivo '{filename}'."
            with open(filepath, "r", encoding="utf-8") as f:
                return f.read()
        except ValueError as e:
            return f"Error_Ruta: {e}"
        except Exception as e:
            return f"Error leyendo el archivo: {str(e)}"

    # Auto-edición protegida
    def es_critico(self, filename):
        """¿Este archivo es imprescindible para que KALIX arranque?"""
        return os.path.basename(filename).lower() in self.ARCHIVOS_CRITICOS

    def crear_backup(self, filepath, *, preservar=None):
        """Guarda una copia con marca de tiempo. Devuelve la ruta o None."""
        if not os.path.exists(filepath):
            return None

        nombre = os.path.basename(filepath)
        marca = datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            patron = re.compile(re.escape(nombre + "." + marca) + r"(?:_(\d+))?\.bak$")
            sufijos = [int(m.group(1) or 0) for copia in os.listdir(self.backups_dir)
                       if (m := patron.fullmatch(copia))]
            siguiente = max(sufijos) + 1 if sufijos else 0
            sufijo = f"_{siguiente}" if siguiente else ""
            destino = os.path.join(self.backups_dir, f"{nombre}.{marca}{sufijo}.bak")
            shutil.copy2(filepath, destino)
            protegidas = [destino] + ([preservar] if preservar else [])
            self._podar_backups(nombre, protegidas)
            return destino
        except Exception as e:
            print(f"[DEV AGENT] ⚠️ No pude crear la copia de seguridad: {e}")
            return None

    @staticmethod
    def _orden_backup(copia):
        coincidencia = re.search(r"\.(\d{8}_\d{6})(?:_(\d+))?\.bak$", copia)
        if coincidencia:
            return coincidencia.group(1), int(coincidencia.group(2) or 0), copia
        return "", 0, copia

    def _podar_backups(self, nombre_archivo, proteger=()):
        """Conserva solo las N copias más recientes de cada archivo."""
        try:
            copias = sorted(
                (f for f in os.listdir(self.backups_dir)
                 if f.startswith(nombre_archivo + ".") and f.endswith(".bak")),
                key=self._orden_backup)
            protegidas = {os.path.normcase(os.path.realpath(p)) for p in proteger}
            sobrantes = max(0, len(copias) - self.MAX_BACKUPS_POR_ARCHIVO)
            for obsoleta in copias:
                if not sobrantes:
                    break
                ruta = os.path.join(self.backups_dir, obsoleta)
                if os.path.normcase(os.path.realpath(ruta)) in protegidas:
                    continue
                os.remove(ruta)
                sobrantes -= 1
        except Exception:
            pass

    def self_edit(self, filename, nuevo_codigo, permitir_criticos=False):
        """
        Reescribe un archivo del propio KALIX de forma segura.
        Devuelve (exito, mensaje).
        """
        if not nuevo_codigo or not nuevo_codigo.strip():
            return False, "El código nuevo está vacío. No voy a borrar un archivo así."

        # --- Barrera 0: archivos críticos ---
        if self.es_critico(filename) and not permitir_criticos:
            return False, (
                f"'{filename}' es un archivo crítico para mi arranque. "
                "Si lo rompo, no puedo repararme a mí mismo. "
                "Edítalo tú manualmente o pídemelo de forma explícita."
            )

        # --- Barrera 1: validar sintaxis ANTES de tocar el disco ---
        valido, mensaje = self.validar_sintaxis(nuevo_codigo)
        if not valido:
            return False, f"No escribí nada: el código nuevo no compila. {mensaje}"

        try:
            filepath = self._resolver_ruta(filename)
        except ValueError as e:
            return False, f"Error_Ruta: {e}"
        existia = os.path.exists(filepath)

        # --- Barrera 2: copia de seguridad ---
        backup = self.crear_backup(filepath) if existia else None
        if existia and backup is None:
            return False, "No pude crear la copia de seguridad, así que no voy a arriesgarme a editar."

        # --- Barrera 3: escritura ---
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(nuevo_codigo)
        except Exception as e:
            if backup:
                if self._restaurar_desde(backup, filepath):
                    return False, f"Fallo al escribir ({e}). Restauré la versión anterior."
                return False, (f"Fallo al escribir ({e}) y también al restaurar. "
                               f"Recupera manualmente la copia '{backup}'.")
            return False, f"Fallo al escribir el archivo: {e}"

        # --- Barrera 4: re-verificación tras escribir ---
        try:
            with open(filepath, "r", encoding="utf-8") as f:
                escrito = f.read()
            valido_final, mensaje_final = self.validar_sintaxis(escrito)
        except Exception as e:
            valido_final, mensaje_final = False, str(e)

        if not valido_final:
            if backup:
                if self._restaurar_desde(backup, filepath):
                    return False, (
                        f"El archivo quedó corrupto tras escribirlo ({mensaje_final}). "
                        "Ya restauré la versión anterior."
                    )
                return False, (f"El archivo quedó corrupto ({mensaje_final}) y no pude restaurarlo. "
                               f"Recupera manualmente la copia '{backup}'.")
            return False, f"El archivo quedó corrupto y no había copia previa: {mensaje_final}"

        detalle = f" Copia de seguridad en {os.path.basename(backup)}." if backup else ""
        aviso = " Reinicia KALIX para que el cambio tenga efecto." if existia else ""
        return True, f"Archivo '{filename}' actualizado y verificado.{detalle}{aviso}"

    def _restaurar_desde(self, backup, destino):
        """Devuelve el archivo a su estado anterior."""
        try:
            shutil.copy2(backup, destino)
            return True
        except Exception as e:
            print(f"[DEV AGENT] ❌ No pude restaurar desde la copia: {e}")
            return False

    # ==========================================================
    # ⏪ GESTIÓN DE COPIAS DE SEGURIDAD
    # ==========================================================
    def listar_backups(self, filename=None):
        """Copias disponibles, de la más reciente a la más antigua."""
        try:
            copias = [f for f in os.listdir(self.backups_dir) if f.endswith(".bak")]
            if filename:
                copias = [f for f in copias if f.startswith(os.path.basename(filename) + ".")]
            return sorted(copias, key=self._orden_backup, reverse=True)
        except Exception:
            return []

    def restaurar_backup(self, filename, indice=0):
        """
        Restaura un archivo desde su copia. indice=0 es la más reciente.
        Es el 'deshacer' de la auto-edición.
        """
        copias = self.listar_backups(filename)
        if not copias:
            return False, f"No tengo ninguna copia de seguridad de '{filename}'."

        if not isinstance(indice, int) or indice < 0 or indice >= len(copias):
            return False, f"Solo tengo {len(copias)} copias de '{filename}'."

        origen = os.path.join(self.backups_dir, copias[indice])
        try:
            destino = self._resolver_ruta(filename)
        except ValueError as e:
            return False, f"Error_Ruta: {e}"

        # Antes de restaurar, respaldamos el estado actual: si la restauración
        # tampoco era lo que se quería, todavía se puede volver atrás.
        if os.path.exists(destino):
            if self.crear_backup(destino, preservar=origen) is None:
                return False, "No pude respaldar el estado actual; no restauré nada."

        if self._restaurar_desde(origen, destino):
            return True, f"'{filename}' restaurado desde {copias[indice]}. Reinicia KALIX para aplicarlo."
        return False, f"No pude restaurar '{filename}'."

    def resumen_backups(self):
        """Estado del sistema de copias, en formato legible."""
        copias = self.listar_backups()
        if not copias:
            return "No tengo copias de seguridad guardadas."

        archivos = {}
        for copia in copias:
            base = copia.split(".py.")[0] + ".py"
            archivos[base] = archivos.get(base, 0) + 1

        lineas = [f"Tengo {len(copias)} copias de seguridad:"]
        for archivo, cantidad in sorted(archivos.items()):
            palabra = "versiones" if cantidad != 1 else "versión"
            lineas.append(f"  • {archivo}: {cantidad} {palabra}")
        return "\n".join(lineas)

    # ==========================================================
    # 🔬 ANÁLISIS DE CÓDIGO
    # ==========================================================
    def analizar_archivo(self, filename):
        """
        Radiografía de un módulo: clases, funciones e imports.
        Sirve para que KALIX se oriente en su propio código antes de editarlo,
        sin tener que volcarle el archivo entero a la IA.
        """
        codigo = self.read_script(filename)
        if codigo.startswith("Error"):
            return codigo

        try:
            arbol = ast.parse(codigo)
        except SyntaxError as e:
            return f"'{filename}' tiene un error de sintaxis en la línea {e.lineno}: {e.msg}"

        clases, imports = [], []
        funciones = [
            nodo.name for nodo in arbol.body
            if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.ClassDef):
                metodos = [n.name for n in nodo.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
                clases.append(f"{nodo.name} ({len(metodos)} métodos)")
            elif isinstance(nodo, ast.Import):
                imports.extend(alias.name for alias in nodo.names)
            elif isinstance(nodo, ast.ImportFrom) and nodo.module:
                imports.append(nodo.module)

        lineas = [f"Análisis de '{filename}' ({len(codigo.splitlines())} líneas):"]
        if clases:
            lineas.append(f"  Clases: {', '.join(clases)}")
        if funciones:
            lineas.append(f"  Funciones: {', '.join(funciones)}")
        if imports:
            lineas.append(f"  Importa: {', '.join(sorted(set(imports))[:12])}")
        if not clases and not funciones:
            lineas.append("  (script suelto, sin clases ni funciones)")
        return "\n".join(lineas)
