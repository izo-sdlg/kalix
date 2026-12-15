"""
KALIX - Capa de ejecución headless para Antigravity CLI (agy).

Encapsula los detalles del sistema operativo (resolución del binario en Windows,
ocultamiento de consola con CREATE_NO_WINDOW, drenaje sin bloqueos de
stdout/stderr, lectura NDJSON en tiempo real y cancelación inmediata de
subprocesos).
"""

from dataclasses import dataclass
import errno
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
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
    """Resultado normalizado de una llamada a Antigravity CLI."""

    texto: str
    proveedor: str
    sesion_id: str | None = None
    duracion: float = 0.0
    modelo: str | None = None


_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_LIMITE_PROMPT_CMD_WINDOWS = 24000
_LIMITE_LINEA_CMD_WINDOWS = 28000

# Traducción breve y legible de step_type de agy stream-json para el HUD/Mimo.
_ETIQUETAS_PASOS_AGY = {
    "user_input": "Recibiendo orden",
    "agent_response": "Redactando respuesta",
    "write_file": "Creando archivo",
    "write_to_file": "Creando archivo",
    "edit_file": "Editando archivo",
    "replace_file_content": "Editando archivo",
    "multi_replace_file_content": "Editando archivo",
    "sed_file": "Editando archivo",
    "read_file": "Leyendo archivo",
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


def carpeta_workspace_defecto() -> str:
    """Carpeta aislada donde agy trabaja por defecto sin tocar el código de KALIX."""
    ruta = Path(data_path("kalix_workspace"))
    ruta.mkdir(parents=True, exist_ok=True)
    return str(ruta)


def carpeta_chat_cli_limpia() -> str:
    """Carpeta neutra fuera del proyecto para consultas de chat rápido con agy."""
    ruta = Path(tempfile.gettempdir()) / "kalix_agy_chat"
    ruta.mkdir(parents=True, exist_ok=True)
    return str(ruta)


def verificar_disponibilidad(ruta_agy: str = "") -> dict:
    """Diagnóstico rápido sin red de Antigravity CLI instalado."""
    cmd_agy = resolver_agy_cmd(ruta_agy)
    return {
        "agy_cli": {
            "disponible": cmd_agy is not None,
            "comando": cmd_agy or [],
            "ruta": cmd_agy[-1] if cmd_agy else "",
        },
    }


def _clasificar_error_cli(salida: str, proveedor: str, returncode: int | None = None) -> ErrorCLI:
    """Traduce stderr/stdout de un CLI fallido al tipo de error correspondiente."""
    texto = (salida or "").strip()
    lower = texto.lower()

    if returncode == 41 or any(p in lower for p in (
        "not logged in", "please login", "login required", "unauthenticated",
        "authentication", "auth required", "sign in", "401", "403",
        "permission denied", "invalid credentials", "no credentials",
        "re-authenticate", "reauthenticate", "set an auth method",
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


def _cerrar_flujos_proceso(proc):
    """Cierra los pipes estándar del subproceso para evitar fugas de descriptores."""
    if proc is None:
        return
    for nombre in ("stdin", "stdout", "stderr"):
        flujo = getattr(proc, nombre, None)
        if flujo is not None:
            try:
                flujo.close()
            except Exception:
                pass


def _error_lanzamiento_cli(exc: OSError, proveedor: str, nombre_cli: str) -> ErrorCLI:
    """Distingue un comando demasiado largo (WinError 206 / E2BIG) de un binario ausente."""
    if getattr(exc, "winerror", None) == 206 or getattr(exc, "errno", None) == errno.E2BIG:
        return ErrorCLI(
            f"El prompt es demasiado largo para lanzarlo por línea de comandos ({nombre_cli}): {exc}",
            proveedor,
        )
    return CLISinBinario(f"No pude lanzar {nombre_cli}: {exc}", proveedor)


def _matar_proceso(proc: subprocess.Popen):
    """Termina un subproceso y su árbol de hijos en Windows."""
    if proc is None:
        return
    try:
        if proc.poll() is not None:
            return
        es_real = isinstance(proc, subprocess.Popen) or getattr(proc, "_forzar_taskkill", False)
        if os.name == "nt" and es_real and getattr(proc, "pid", None):
            try:
                subprocess.run(
                    ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=_CREATE_NO_WINDOW,
                    timeout=3,
                )
            except Exception:
                pass
            if proc.poll() is not None:
                return
        proc.terminate()
        try:
            proc.wait(timeout=0.6)
            return
        except subprocess.TimeoutExpired:
            pass
        proc.kill()
    except Exception:
        pass


class CLIBrainRunner:
    """
    Ejecutor seguro y cancelable para Antigravity CLI (`agy_cli`).

    Mantiene el registro de procesos activos para que el usuario pueda abortar
    una consulta larga al instante (por ejemplo diciendo "cancela").
    """

    def __init__(self, agy_cmd=None, workspace_dir=None, popen_factory=None):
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

    def comando_agy(self) -> list[str] | None:
        if self._agy_cmd_override is not None:
            return list(self._agy_cmd_override) if self._agy_cmd_override else None
        return resolver_agy_cmd()

    def workspace_agy(self, cwd: str | None = None) -> str:
        base = cwd or self._workspace_dir or carpeta_workspace_defecto()
        Path(base).mkdir(parents=True, exist_ok=True)
        return str(base)

    # ==========================================================
    # 🤖 ANTIGRAVITY CLI (agy)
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
        if mode == "auto":
            # En agy >= 1.5, `--mode auto` puede degradarse a `request-review`
            # y bloquear ejecuciones headless al usar herramientas; saltar
            # permisos explícitamente mantiene el modo agente autónomo.
            args += ["--dangerously-skip-permissions"]
        elif mode in ("accept-edits", "plan"):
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

        prompt_tmp_dir = None
        if os.name == "nt" and (
            len(prompt_final) > _LIMITE_PROMPT_CMD_WINDOWS
            or len(subprocess.list2cmdline(args)) > _LIMITE_LINEA_CMD_WINDOWS
        ):
            prompt_tmp_dir = tempfile.mkdtemp(prefix="kalix_agy_prompt_")
            archivo_prompt = Path(prompt_tmp_dir) / "prompt.txt"
            archivo_prompt.write_text(prompt_final, encoding="utf-8")
            idx_p = args.index("-p")
            args[idx_p + 1] = (
                f"Lee íntegramente el archivo '{archivo_prompt}' usando tu herramienta "
                "de lectura de archivos y sigue todas las instrucciones y la petición "
                "del usuario que contiene."
            )
            args += ["--add-dir", prompt_tmp_dir]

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
            if prompt_tmp_dir:
                shutil.rmtree(prompt_tmp_dir, ignore_errors=True)
            raise _error_lanzamiento_cli(e, "agy_cli", "Antigravity CLI (agy)") from e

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
                        tool_name = upd.get("tool_name") or ""
                        if not tool_name and isinstance(upd.get("tool_info"), dict):
                            tool_name = upd["tool_info"].get("name") or ""
                        clave_paso = tool_name if step_type == "tool" and tool_name else step_type
                        state = upd.get("state") or ""
                        if clave_paso and clave_paso != "user_input" and state in ("ACTIVE", "RUNNING", ""):
                            _notificar(clave_paso, etiqueta_paso_agy(clave_paso))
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
            if (cancelado.is_set() or expirado.is_set()) and proc.poll() is None:
                _matar_proceso(proc)
            hilo_err.join(timeout=1.5)
            _cerrar_flujos_proceso(proc)
            self._desregistrar(proc)
            if prompt_tmp_dir:
                shutil.rmtree(prompt_tmp_dir, ignore_errors=True)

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
            if stderr_texto:
                raise ErrorCLI(
                    f"Antigravity CLI finalizó sin devolver texto ({stderr_texto[:240]}).",
                    "agy_cli",
                )
            raise ErrorCLI("Antigravity CLI finalizó sin devolver texto.", "agy_cli")

        return ResultadoCLI(
            texto=texto,
            proveedor="agy_cli",
            sesion_id=sesion_id,
            duracion=duracion,
            modelo=model,
        )
