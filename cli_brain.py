"""
KALIX - Capa de ejecución headless para Gemini CLI y Antigravity CLI (agy).

Encapsula los detalles del sistema operativo (resolución de binarios en Windows,
ocultamiento de consola con CREATE_NO_WINDOW, paso seguro de prompts por stdin,
drenaje sin bloqueos de stdout/stderr, lectura NDJSON en tiempo real y
cancelación inmediata de subprocesos).
"""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

from kalix_paths import data_path


class ErrorCLI(Exception):
    """Error base al invocar un CLI externo de IA."""

    def __init__(self, mensaje, proveedor=None):
        super().__init__(mensaje)
        self.proveedor = proveedor


class CLISinBinario(ErrorCLI):
    """El ejecutable del CLI no está instalado o no se encontró en el PATH."""


class CLISinCredenciales(ErrorCLI):
    """El CLI no tiene sesión iniciada o rechazó la autenticación."""


class CLILimiteExcedido(ErrorCLI):
    """Cuota temporal o diaria agotada en la cuenta del CLI."""


class CLISinConexion(ErrorCLI):
    """No hubo conexión de red o no se pudo alcanzar el servicio remoto."""


class CLITimeout(ErrorCLI):
    """El subproceso superó el tiempo máximo permitido."""


class CLICancelado(ErrorCLI):
    """La ejecución fue cancelada explícitamente por el usuario."""


@dataclass
class ResultadoCLI:
    """Resultado normalizado de una llamada a Gemini CLI o Antigravity CLI."""

    texto: str
    proveedor: str
    sesion_id: str | None = None
    duracion: float = 0.0
    modelo: str | None = None


_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Traducción breve y legible de step_type de agy stream-json para el HUD/Mimo.
_ETIQUETAS_PASOS_AGY = {
    "user_input": "Recibiendo orden",
    "agent_response": "Redactando respuesta",
    "write_to_file": "Creando archivo",
    "replace_file_content": "Editando archivo",
    "multi_replace_file_content": "Editando archivo",
    "view_file": "Leyendo archivo",
    "list_dir": "Explorando carpeta",
    "find_by_name": "Buscando archivos",
    "grep_search": "Buscando en archivos",
    "run_command": "Ejecutando comando",
    "command_status": "Verificando comando",
    "search_web": "Buscando en internet",
    "read_url_content": "Leyendo página web",
    "open_browser_url": "Consultando navegador",
    "read_browser_page": "Leyendo página",
    "generate_image": "Generando imagen",
    "finish": "Finalizando tarea",
}


def etiqueta_paso_agy(step_type: str) -> str:
    """Convierte el identificador técnico de un paso de agy en texto corto."""
    if not step_type:
        return "Trabajando"
    clave = str(step_type).strip().lower()
    if clave in _ETIQUETAS_PASOS_AGY:
        return _ETIQUETAS_PASOS_AGY[clave]
    if "file" in clave or "write" in clave or "edit" in clave:
        return "Trabajando en archivos"
    if "command" in clave or "terminal" in clave:
        return "Ejecutando en terminal"
    if "web" in clave or "url" in clave or "browser" in clave:
        return "Consultando internet"
    return "Trabajando en la tarea"


def resolver_agy_cmd(ruta_config: str = "") -> list[str] | None:
    """Devuelve el comando base para invocar Antigravity CLI, o None."""
    candidatos = []
    if ruta_config and ruta_config.strip():
        candidatos.append(ruta_config.strip())
    encontrado = shutil.which("agy") or shutil.which("agy.exe")
    if encontrado:
        candidatos.append(encontrado)
    local_app = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Local"
    )
    candidatos.append(os.path.join(local_app, "agy", "bin", "agy.exe"))

    for ruta in candidatos:
        if ruta and os.path.isfile(ruta):
            return [ruta]
    return None


def resolver_gemini_cmd(ruta_config: str = "") -> list[str] | None:
    """
    Devuelve el comando base para invocar Gemini CLI, o None.

    En Windows, cuando existe el bundle JS instalado por npm junto a gemini.cmd,
    se prefiere invocar `[node.exe, gemini.js]` directamente en lugar del wrapper
    `.cmd`. Así se evitan el límite de 8 KB de cmd.exe, el escape de caracteres
    especiales y los procesos huérfanos al cancelar.
    """
    candidatos = []
    if ruta_config and ruta_config.strip():
        candidatos.append(ruta_config.strip())
    for nombre in ("gemini.cmd", "gemini"):
        encontrado = shutil.which(nombre)
        if encontrado:
            candidatos.append(encontrado)
    appdata = os.environ.get("APPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Roaming"
    )
    candidatos.append(os.path.join(appdata, "npm", "gemini.cmd"))

    for ruta in candidatos:
        if not ruta or not os.path.isfile(ruta):
            continue
        p = Path(ruta)
        if p.suffix.lower() in (".cmd", ".bat"):
            bundle = p.parent / "node_modules" / "@google" / "gemini-cli" / "bundle" / "gemini.js"
            node = _resolver_node(p.parent)
            if bundle.is_file() and node:
                return [node, str(bundle)]
        return [str(p)]
    return None


def _resolver_node(directorio_npm: Path) -> str | None:
    local_node = directorio_npm / "node.exe"
    if local_node.is_file():
        return str(local_node)
    return shutil.which("node") or shutil.which("node.exe")


def carpeta_workspace_defecto() -> str:
    """Carpeta aislada donde agy trabaja por defecto sin tocar el código de KALIX."""
    ruta = Path(data_path("kalix_workspace"))
    ruta.mkdir(parents=True, exist_ok=True)
    return str(ruta)


def verificar_disponibilidad(ruta_gemini: str = "", ruta_agy: str = "") -> dict:
    """Diagnóstico rápido sin red de los binarios CLI instalados."""
    cmd_gemini = resolver_gemini_cmd(ruta_gemini)
    cmd_agy = resolver_agy_cmd(ruta_agy)
    return {
        "gemini_cli": {
            "disponible": cmd_gemini is not None,
            "comando": cmd_gemini or [],
            "ruta": cmd_gemini[-1] if cmd_gemini else "",
        },
        "agy_cli": {
            "disponible": cmd_agy is not None,
            "comando": cmd_agy or [],
            "ruta": cmd_agy[-1] if cmd_agy else "",
        },
    }


def _extraer_objeto_json(texto: str):
    """
    Extrae el objeto JSON principal de una salida que puede incluir líneas de
    aviso antes o después del bloque JSON.
    """
    if not texto:
        return None
    limpio = texto.strip()
    try:
        dato = json.loads(limpio)
        if isinstance(dato, dict):
            return dato
    except ValueError:
        pass

    # Buscar el primer '{' balanceado que parsee como dict válido.
    decoder = json.JSONDecoder()
    idx = limpio.find("{")
    while idx != -1:
        try:
            dato, _ = decoder.raw_decode(limpio, idx)
            if isinstance(dato, dict):
                return dato
        except ValueError:
            pass
        idx = limpio.find("{", idx + 1)
    return None


def _clasificar_error_cli(salida: str, proveedor: str, returncode: int | None = None) -> ErrorCLI:
    """Traduce stderr/stdout de un CLI fallido al tipo de error correspondiente."""
    texto = (salida or "").strip()
    lower = texto.lower()

    if any(p in lower for p in (
        "not logged in", "please login", "login required", "unauthenticated",
        "authentication", "auth required", "sign in", "401", "403",
        "permission denied", "invalid credentials", "no credentials",
        "re-authenticate", "reauthenticate",
    )):
        return CLISinCredenciales(
            texto[:300] or f"Inicia sesión en {proveedor} desde tu terminal.",
            proveedor,
        )

    if any(p in lower for p in (
        "429", "quota", "rate limit", "resource_exhausted",
        "resource exhausted", "too many requests", "capacity", "limit exceeded",
    )):
        return CLILimiteExcedido(
            texto[:300] or f"Cuota temporal alcanzada en {proveedor}.",
            proveedor,
        )

    if any(p in lower for p in (
        "enotfound", "econnrefused", "econnreset", "etimedout", "getaddrinfo",
        "network", "offline", "unreachable", "fetch failed", "connection",
        "dns", "socket hang up",
    )):
        return CLISinConexion(
            texto[:300] or f"No hubo conexión de red con {proveedor}.",
            proveedor,
        )

    detalle = texto[:300] if texto else f"El proceso terminó con código {returncode}."
    return ErrorCLI(detalle, proveedor)


def _matar_proceso(proc: subprocess.Popen):
    """Termina un subproceso en curso de forma limpia y contundente en Windows."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
        proc.terminate()
        try:
            proc.wait(timeout=0.6)
            return
        except subprocess.TimeoutExpired:
            pass
        if os.name == "nt":
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=_CREATE_NO_WINDOW,
                    timeout=3,
                )
                return
            except Exception:
                pass
        proc.kill()
    except Exception:
        pass


def _construir_prompt_compuesto(prompt: str, system_prompt: str = "", historial=None) -> str:
    """
    Empaqueta personalidad, historial corto y pregunta actual en un único texto
    para CLIs stateless como `gemini -p`.
    """
    partes = []
    if system_prompt and system_prompt.strip():
        partes.append(
            "INSTRUCCIONES DE SISTEMA (sigue estas reglas estrictamente):\n"
            f"{system_prompt.strip()}"
        )

    if historial:
        lineas = []
        for turno in historial:
            rol = "Usuario" if turno.get("role") == "user" else "Asistente"
            contenido = (turno.get("content") or "").strip()
            if contenido:
                lineas.append(f"{rol}: {contenido}")
        if lineas:
            partes.append(
                "CONVERSACIÓN RECIENTE (solo contexto, no repitas el formato):\n"
                + "\n".join(lineas)
            )

    partes.append(f"PETICIÓN ACTUAL DEL USUARIO:\n{prompt.strip()}")
    return "\n\n---\n\n".join(partes)


class CLIBrainRunner:
    """
    Ejecutor seguro y cancelable para `gemini_cli` y `agy_cli`.

    Mantiene el registro de procesos activos para que el usuario pueda abortar
    una consulta larga al instante (por ejemplo diciendo "cancela").
    """

    def __init__(self, gemini_cmd=None, agy_cmd=None, workspace_dir=None, popen_factory=None):
        self._gemini_cmd_override = gemini_cmd
        self._agy_cmd_override = agy_cmd
        self._workspace_dir = workspace_dir
        self._popen = popen_factory or subprocess.Popen
        self._lock = threading.RLock()
        self._activos: dict[subprocess.Popen, threading.Event] = {}

    def _registrar(self, proc: subprocess.Popen) -> threading.Event:
        evento = threading.Event()
        with self._lock:
            self._activos[proc] = evento
        return evento

    def _desregistrar(self, proc: subprocess.Popen):
        with self._lock:
            self._activos.pop(proc, None)

    def cancelar_activos(self) -> int:
        """Detiene todos los subprocesos de CLI actualmente en vuelo."""
        with self._lock:
            pares = list(self._activos.items())
        for proc, evento in pares:
            evento.set()
            _matar_proceso(proc)
        return len(pares)

    @property
    def hay_activos(self) -> bool:
        with self._lock:
            return bool(self._activos)

    def comando_gemini(self) -> list[str] | None:
        if self._gemini_cmd_override is not None:
            return list(self._gemini_cmd_override) if self._gemini_cmd_override else None
        return resolver_gemini_cmd()

    def comando_agy(self) -> list[str] | None:
        if self._agy_cmd_override is not None:
            return list(self._agy_cmd_override) if self._agy_cmd_override else None
        return resolver_agy_cmd()

    def workspace_agy(self, cwd: str | None = None) -> str:
        base = cwd or self._workspace_dir or carpeta_workspace_defecto()
        Path(base).mkdir(parents=True, exist_ok=True)
        return str(base)

    # ==========================================================
    # ⚡ VÍA RÁPIDA: GEMINI CLI
    # ==========================================================
    def consultar_gemini(
        self,
        prompt: str,
        system_prompt: str = "",
        historial=None,
        image_path: str | None = None,
        model: str | None = None,
        cwd: str | None = None,
        timeout: float = 60.0,
    ) -> ResultadoCLI:
        """Ejecuta una consulta rápida (texto o visión) vía Gemini CLI."""
        base_cmd = self.comando_gemini()
        if not base_cmd:
            raise CLISinBinario(
                "Gemini CLI no está instalado. Instálalo con: npm.cmd install -g @google/gemini-cli",
                "gemini_cli",
            )

        entrada_stdin = _construir_prompt_compuesto(prompt, system_prompt, historial)
        args = list(base_cmd) + ["--skip-trust", "-o", "json"]
        if model and model.strip():
            args += ["-m", model.strip()]

        workdir = cwd if cwd is not None else self.workspace_agy()
        if image_path:
            ruta_img = Path(image_path).resolve()
            if not ruta_img.is_file():
                raise ErrorCLI(f"No encontré la imagen para analizar: {image_path}", "gemini_cli")
            # Usar el directorio de la imagen como cwd evita problemas con espacios
            # y backslashes al referenciar el archivo con @nombre.png.
            workdir = str(ruta_img.parent)
            args += [
                "-p",
                f"@{ruta_img.name} Analiza la imagen adjunta siguiendo la petición e instrucciones recibidas por entrada estándar.",
            ]
        else:
            # Un espacio en -p activa modo headless sin provocar error de argumento vacío
            # mientras el contenido real viaja íntegro por stdin.
            args += ["-p", " "]

        env = os.environ.copy()
        env["GEMINI_CLI_TRUST_WORKSPACE"] = "true"
        env["NO_COLOR"] = "1"
        env["TERM"] = "dumb"

        inicio = time.monotonic()
        try:
            proc = self._popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=workdir,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=_CREATE_NO_WINDOW,
            )
        except OSError as e:
            raise CLISinBinario(f"No pude lanzar Gemini CLI: {e}", "gemini_cli") from e

        cancelado = self._registrar(proc)
        try:
            stdout, stderr = proc.communicate(input=entrada_stdin, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            _matar_proceso(proc)
            try:
                proc.communicate(timeout=2)
            except Exception:
                pass
            if cancelado.is_set():
                raise CLICancelado("Consulta cancelada por el usuario.", "gemini_cli") from e
            raise CLITimeout(
                f"Gemini CLI superó el tiempo máximo ({int(timeout)}s).", "gemini_cli"
            ) from e
        finally:
            self._desregistrar(proc)

        if cancelado.is_set():
            raise CLICancelado("Consulta cancelada por el usuario.", "gemini_cli")

        duracion = time.monotonic() - inicio
        if proc.returncode != 0:
            raise _clasificar_error_cli(
                f"{stderr or ''}\n{stdout or ''}", "gemini_cli", proc.returncode
            )

        datos = _extraer_objeto_json(stdout)
        if datos is not None:
            if datos.get("error"):
                raise _clasificar_error_cli(str(datos["error"]), "gemini_cli", proc.returncode)
            texto = (datos.get("response") or "").strip()
            if not texto:
                raise ErrorCLI("Gemini CLI devolvió una respuesta vacía.", "gemini_cli")
            modelos = (datos.get("stats") or {}).get("models") or {}
            modelo_usado = next(iter(modelos.keys()), model) if isinstance(modelos, dict) else model
            return ResultadoCLI(
                texto=texto,
                proveedor="gemini_cli",
                sesion_id=datos.get("session_id"),
                duracion=duracion,
                modelo=modelo_usado,
            )

        texto_crudo = (stdout or "").strip()
        if not texto_crudo:
            raise ErrorCLI(
                (stderr or "").strip()[:300] or "Gemini CLI no devolvió texto válido.",
                "gemini_cli",
            )
        return ResultadoCLI(
            texto=texto_crudo,
            proveedor="gemini_cli",
            duracion=duracion,
            modelo=model,
        )

    # ==========================================================
    # 🤖 VÍA AGÉNTICA: ANTIGRAVITY CLI (agy)
    # ==========================================================
    def consultar_agy(
        self,
        prompt: str,
        system_prompt: str = "",
        cwd: str | None = None,
        add_dirs=None,
        mode: str = "auto",
        model: str | None = None,
        effort: str = "low",
        timeout: float = 180.0,
        conversation_id: str | None = None,
        json_schema: str | None = None,
        on_progreso=None,
    ) -> ResultadoCLI:
        """
        Ejecuta una tarea con Antigravity CLI en modo headless (`stream-json`).

        `on_progreso(step_type, etiqueta)` se invoca en vivo con cada evento para
        que la interfaz (Mimo, espectro, HUD, Isla) muestre qué está haciendo.
        """
        base_cmd = self.comando_agy()
        if not base_cmd:
            raise CLISinBinario(
                "Antigravity CLI (agy) no está instalado o no se encontró en el sistema.",
                "agy_cli",
            )

        workdir = self.workspace_agy(cwd)
        prompt_final = prompt.strip()
        if system_prompt and system_prompt.strip():
            prompt_final = (
                f"{system_prompt.strip()}\n\n"
                f"ORDEN DEL USUARIO:\n{prompt_final}"
            )

        args = list(base_cmd) + [
            "-p", prompt_final,
            "--output-format", "stream-json",
            "--disable-slash-commands",
        ]
        if mode in ("auto", "accept-edits", "plan"):
            args += ["--mode", mode]
        if effort in ("low", "medium", "high", "xhigh", "max"):
            args += ["--effort", effort]
        if model and model.strip():
            args += ["--model", model.strip()]
        if timeout and timeout > 0:
            args += ["--print-timeout", f"{max(5, int(timeout))}s"]
        if conversation_id and conversation_id.strip():
            args += ["--conversation", conversation_id.strip()]
        if json_schema and json_schema.strip():
            args += ["--json-schema", json_schema.strip()]
        for extra in (add_dirs or ()):
            if extra and os.path.isdir(extra):
                args += ["--add-dir", str(extra)]

        env = os.environ.copy()
        env["NO_COLOR"] = "1"

        inicio = time.monotonic()
        try:
            proc = self._popen(
                args,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=workdir,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=_CREATE_NO_WINDOW,
            )
        except OSError as e:
            raise CLISinBinario(f"No pude lanzar Antigravity CLI (agy): {e}", "agy_cli") from e

        cancelado = self._registrar(proc)
        stderr_chunks = []

        def _leer_stderr():
            try:
                if proc.stderr is not None:
                    stderr_chunks.append(proc.stderr.read())
            except Exception:
                pass

        hilo_err = threading.Thread(target=_leer_stderr, daemon=True)
        hilo_err.start()

        # Vigilante de timeout en caso de que agy no respete --print-timeout.
        expirado = threading.Event()
        temporizador = None
        if timeout and timeout > 0:
            def _al_expirar():
                expirado.set()
                _matar_proceso(proc)

            temporizador = threading.Timer(timeout + 5.0, _al_expirar)
            temporizador.daemon = True
            temporizador.start()

        sesion_id = conversation_id
        respuesta_final = ""
        estado_final = None
        deltas = []
        lineas_no_json = []

        ultimo_progreso = None

        def _notificar(tipo, texto):
            nonlocal ultimo_progreso
            if on_progreso is None or texto == ultimo_progreso:
                return
            ultimo_progreso = texto
            try:
                on_progreso(tipo, texto)
            except Exception:
                pass

        try:
            if proc.stdout is not None:
                for linea in proc.stdout:
                    if cancelado.is_set():
                        break
                    limpia = linea.strip()
                    if not limpia:
                        continue
                    try:
                        evento = json.loads(limpia)
                    except ValueError:
                        lineas_no_json.append(limpia)
                        continue

                    if not isinstance(evento, dict):
                        continue

                    tipo = evento.get("event")
                    if tipo == "init":
                        sesion_id = evento.get("conversation_id") or sesion_id
                        _notificar("init", "Preparando entorno")
                    elif tipo == "step_update":
                        upd = evento.get("step_update") or {}
                        sesion_id = upd.get("conversation_id") or sesion_id
                        step_type = upd.get("step_type") or ""
                        state = upd.get("state") or ""
                        if step_type and step_type != "user_input" and state in ("ACTIVE", "RUNNING", ""):
                            _notificar(step_type, etiqueta_paso_agy(step_type))
                        delta = upd.get("text_delta")
                        if isinstance(delta, str) and step_type == "agent_response":
                            deltas.append(delta)
                    elif tipo == "result":
                        res = evento.get("result") or {}
                        sesion_id = res.get("conversation_id") or sesion_id
                        estado_final = res.get("status")
                        resp = res.get("response")
                        if isinstance(resp, str) and resp.strip():
                            respuesta_final = resp.strip()
                        elif res.get("error"):
                            lineas_no_json.append(str(res.get("error")))

            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _matar_proceso(proc)
        finally:
            if temporizador is not None:
                temporizador.cancel()
            hilo_err.join(timeout=1.5)
            self._desregistrar(proc)

        if cancelado.is_set():
            raise CLICancelado("Tarea cancelada por el usuario.", "agy_cli")

        if expirado.is_set():
            raise CLITimeout(
                f"Antigravity CLI superó el tiempo máximo ({int(timeout)}s).", "agy_cli"
            )

        duracion = time.monotonic() - inicio
        stderr_texto = "".join(stderr_chunks).strip()

        if proc.returncode != 0 or (estado_final and str(estado_final).upper() != "SUCCESS"):
            detalle = "\n".join(p for p in (stderr_texto, "\n".join(lineas_no_json)) if p)
            raise _clasificar_error_cli(detalle, "agy_cli", proc.returncode)

        texto = respuesta_final or "".join(deltas).strip() or "\n".join(lineas_no_json).strip()
        if not texto:
            raise ErrorCLI("Antigravity CLI finalizó sin devolver texto.", "agy_cli")

        return ResultadoCLI(
            texto=texto,
            proveedor="agy_cli",
            sesion_id=sesion_id,
            duracion=duracion,
            modelo=model,
        )
