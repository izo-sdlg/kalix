import os
import json
import threading
import re
import tempfile
import time
from datetime import datetime

import requests
from dotenv import load_dotenv
from kalix_memory import MemoryBank
from kalix_paths import data_path

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
import kalix_personalidades

load_dotenv(data_path(".env"))


class ErrorLLM(Exception):
    """Fallo tipificado de la capa LLM (sin clave, sin red, cuota o proveedor)."""

    def __init__(self, mensaje, proveedor=None):
        super().__init__(mensaje)
        self.proveedor = proveedor

    def __str__(self):
        base = super().__str__()
        return f"[{self.proveedor}] {base}" if self.proveedor else base


class SinCredenciales(ErrorLLM):
    """Falta la clave o la sesión no arrancó. Reintentar no arregla nada."""


class SinConexion(ErrorLLM):
    """
    No se alcanzó el servidor.

    El fallo de un endpoint no demuestra que los demás estén inaccesibles;
    la cadena de respaldo puede intentar otro servicio.
    """


class LimiteExcedido(ErrorLLM):
    """Cuota agotada o demasiadas peticiones. Esto sí se puede reintentar."""

    def __init__(self, mensaje, proveedor=None, espera=None):
        super().__init__(mensaje, proveedor)
        self.espera = espera  # segundos sugeridos por el servidor, si los dio


class ErrorProveedor(ErrorLLM):
    """Cualquier otro fallo: respuesta rara, error interno del servicio."""


class CanceladoPorUsuario(ErrorLLM):
    """El usuario interrumpió la consulta en curso; no debe disparar respaldo."""


class LLMRouter:
    """Enrutador conversacional de KALIX (Antigravity CLI + Ollama local)."""

    # Proveedores soportados por el enrutador.
    CADENA_RESPALDO = ["agy_cli", "ollama"]

    # Modelo ligero y rápido por defecto para chat, resúmenes y visión en Antigravity.
    MODELO_AGY_RAPIDO_DEFECTO = "gemini-4-hydrogen-low"

    #: Los que siguen funcionando con el cable desenchufado.
    PROVEEDORES_LOCALES = frozenset({"ollama"})

    #: Tope de la espera antes de reintentar tras un límite de cuota.
    ESPERA_MAXIMA = 5

    #: Cuarentena tras comprobar que un límite de cuota no era pasajero (15 min).
    CUARENTENA_LIMITE = 15 * 60

    #: Ventana de memoria conversacional a corto plazo compartida entre chat y agente.
    MAX_HISTORIAL_MENSAJES = 20
    MAX_CHARS_HISTORIAL_PROMPT = 6000
    MAX_TAREAS_AGENTE_RECIENTES = 5
    NOMBRE_ARCHIVO_SESION = "kalix_memoria_sesion.json"

    def __init__(self, config=None):
        self.config = config

        # --- Ollama (local) ---
        self.ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "phi3:latest")

        # --- Antigravity CLI (principal) ---
        self.agy_fast_model = (
            self._ajuste("agy_fast_model", self.MODELO_AGY_RAPIDO_DEFECTO)
            or os.getenv("AGY_FAST_MODEL", self.MODELO_AGY_RAPIDO_DEFECTO)
        )
        self.agy_model = self._ajuste("agy_model", "") or os.getenv("AGY_MODEL", "")
        self.agy_effort = self._ajuste("agy_effort", "medium") or os.getenv("AGY_EFFORT", "medium")
        self.default_provider = str(self._ajuste("provider", "agy_cli") or "agy_cli").strip().lower()
        if self.default_provider not in self.CADENA_RESPALDO:
            self.default_provider = "agy_cli"
        self.default_model = (
            self.ollama_model if self.default_provider == "ollama"
            else (self.agy_fast_model or self.agy_model or self.MODELO_AGY_RAPIDO_DEFECTO)
        )
        self._cli_lock = threading.RLock()
        self.motivo_enrutamiento = ""

        from cli_brain import CLIBrainRunner
        workspace_agente = (
            config.get("Paths", "agent_workspace", "") if config is not None else ""
        ) or None
        self.cli_runner = CLIBrainRunner(workspace_dir=workspace_agente)

        self.personalidad_nombre, self.personalidad = self._cargar_personalidad()
        print(f"[LLM ROUTER] 🎭 Personalidad: {self.personalidad_nombre}")

        # 🧠 Memoria a Largo Plazo (compartida por todos los proveedores)
        self.memory = MemoryBank()

        self.ultimo_proveedor = None
        self.ultimo_error_respaldo = ""
        self._limitados_hasta = {}

        self._historial_cli = []
        self._tareas_agente_recientes = []
        self._contexto_local = {}
        self.ultima_sesion_agy = None
        self._ruta_memoria_sesion = data_path(self.NOMBRE_ARCHIVO_SESION)
        self._cargar_memoria_sesion()

    def _ajuste(self, key, default):
        config = getattr(self, "config", None)
        value = config.get("IA", key, default) if config is not None else default
        return default if value is None else value

    # Personalidad
    def _cargar_personalidad(self):
        """
        Arma el prompt de sistema con lo que diga el Panel de Control.

        Devuelve (nombre, prompt). El nombre no es adorno: sin él, "¿qué
        personalidad tiene puesta ahora mismo el proceso que está
        hablando?" no se puede contestar mirando la pantalla, y esa es
        justo la pregunta que hay que poder responder cuando alguien dice
        que no nota el cambio. El texto del prompt no sirve para eso: son
        mil caracteres y no se lee de un vistazo.

        Sin Panel (tests, verify_env.py, el botón "Detectar" de Ollama) se
        usa la de casa. Cualquier fallo leyendo la configuración cae a lo
        mismo: quedarse sin prompt de sistema es peor que quedarse sin la
        personalidad elegida.
        """
        if self.config is None:
            elegida, texto = None, ""
        else:
            try:
                elegida = self.config.get("IA", "personalidad")
                texto = self.config.get("IA", "personalidad_texto") or ""
            except Exception as e:
                print(f"[LLM ROUTER] ⚠️ No pude leer la personalidad: {e}")
                elegida, texto = None, ""

        return (kalix_personalidades.obtener(elegida).nombre,
                kalix_personalidades.construir(elegida, texto))

    def aplicar_personalidad(self, config=None):
        """Relee la personalidad y la pone en vigor sin reiniciar KALIX."""
        if config is not None:
            self.config = config

        nombre, nueva = self._cargar_personalidad()
        if nueva == self.personalidad:
            return False

        self.personalidad_nombre, self.personalidad = nombre, nueva
        print(f"[LLM ROUTER] 🎭 Personalidad ahora: {nombre}")
        return True

    def proveedor_disponible(self, provider):
        """¿Este proveedor tiene lo mínimo para intentar una consulta?"""
        p = str(provider or "").lower()
        if p == "agy_cli":
            runner = getattr(self, "cli_runner", None)
            return runner is not None and runner.comando_agy() is not None
        if p == "ollama":
            return bool(getattr(self, "ollama_url", ""))
        return False

    def proveedores_activos(self):
        """Lista legible de qué cerebros están operativos (para diagnóstico en la GUI)."""
        return [p for p in self.CADENA_RESPALDO if self.proveedor_disponible(p)]

    def cancelar_activo(self):
        """Detiene de inmediato cualquier subproceso CLI en vuelo."""
        runner = getattr(self, "cli_runner", None)
        if runner is None:
            return 0
        return runner.cancelar_activos()

    # ==========================================================
    # 🧠 INYECCIÓN DE MEMORIA Y MEMORIA DE TRABAJO (común a todos)
    # ==========================================================
    def _cargar_memoria_sesion(self):
        """Recupera el historial reciente y las últimas tareas del agente tras reiniciar."""
        ruta = getattr(self, "_ruta_memoria_sesion", None)
        if not ruta or not self._ajuste("save_history", True):
            return
        if not os.path.isfile(ruta):
            return
        try:
            with open(ruta, "r", encoding="utf-8") as f:
                datos = json.load(f)
            if not isinstance(datos, dict):
                return
            historial = datos.get("historial_cli")
            if isinstance(historial, list):
                limpio = []
                for item in historial[-self.MAX_HISTORIAL_MENSAJES:]:
                    if (isinstance(item, dict)
                            and item.get("role") in ("user", "assistant")
                            and isinstance(item.get("content"), str)
                            and item["content"].strip()):
                        limpio.append({
                            "role": item["role"],
                            "content": item["content"][:4000],
                            "origen": str(item.get("origen") or "chat"),
                        })
                self._historial_cli = limpio
            tareas = datos.get("tareas_agente")
            if isinstance(tareas, list):
                limpias = []
                for tarea in tareas[-self.MAX_TAREAS_AGENTE_RECIENTES:]:
                    if isinstance(tarea, dict) and str(tarea.get("peticion") or "").strip():
                        limpias.append({
                            "fecha": str(tarea.get("fecha") or ""),
                            "timestamp": float(tarea.get("timestamp") or 0.0),
                            "peticion": str(tarea.get("peticion") or "")[:1000],
                            "respuesta": str(tarea.get("respuesta") or "")[:1500],
                            "cwd": str(tarea.get("cwd") or ""),
                            "archivos": [str(a) for a in (tarea.get("archivos") or []) if str(a).strip()][:8],
                            "sesion_id": tarea.get("sesion_id"),
                        })
                self._tareas_agente_recientes = limpias
        except Exception as e:
            print(f"[LLM ROUTER] ⚠️ No pude cargar la memoria de sesión: {e}")

    def _guardar_memoria_sesion(self):
        """Persiste en disco la memoria de trabajo reciente de forma atómica."""
        ruta = getattr(self, "_ruta_memoria_sesion", None)
        if not ruta or not self._ajuste("save_history", True):
            return
        payload = {
            "historial_cli": list(getattr(self, "_historial_cli", []))[-self.MAX_HISTORIAL_MENSAJES:],
            "tareas_agente": list(getattr(self, "_tareas_agente_recientes", []))[-self.MAX_TAREAS_AGENTE_RECIENTES:],
        }
        temporal = None
        try:
            directorio = os.path.dirname(os.path.abspath(ruta))
            os.makedirs(directorio, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                delete=False,
                dir=directorio,
                prefix=os.path.basename(ruta) + ".",
                suffix=".tmp",
            ) as f:
                temporal = f.name
                json.dump(payload, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporal, ruta)
        except Exception as e:
            print(f"[LLM ROUTER] ⚠️ No pude guardar la memoria de sesión: {e}")
            if temporal and os.path.exists(temporal):
                try:
                    os.remove(temporal)
                except OSError:
                    pass

    @staticmethod
    def _resumen_asistente_agente(respuesta, archivos=None, cwd=None):
        texto = str(respuesta or "").strip()[:3000]
        rutas = [str(r).strip() for r in (archivos or ()) if str(r).strip()]
        extras = []
        if rutas:
            extras.append("Archivos: " + ", ".join(rutas[:5]))
        if cwd:
            extras.append(f"Carpeta: {str(cwd).strip()}")
        if extras:
            return f"{texto} [{' | '.join(extras)}]"[:4000]
        return texto

    def registrar_turno_corto(self, usuario, asistente, origen="chat",
                              cwd=None, archivos=None, sesion_id=None):
        """Registra un turno (chat o agente) en la memoria corta compartida."""
        if not self._ajuste("save_history", True):
            return
        u_txt = str(usuario or "").strip()
        a_txt = self._quitar_presentacion(str(asistente or "").strip())
        if not u_txt or not a_txt:
            return

        if origen == "agente":
            a_guardado = self._resumen_asistente_agente(a_txt, archivos=archivos, cwd=cwd)
        else:
            a_guardado = a_txt[:4000]

        def _aplicar():
            actual = list(getattr(self, "_historial_cli", []))
            actual.extend([
                {"role": "user", "content": u_txt[:4000], "origen": origen},
                {"role": "assistant", "content": a_guardado, "origen": origen},
            ])
            self._historial_cli = actual[-self.MAX_HISTORIAL_MENSAJES:]
            if origen == "agente":
                self._anexar_tarea_agente_en_memoria(
                    peticion=u_txt,
                    respuesta=a_txt,
                    cwd=cwd,
                    archivos=archivos,
                    sesion_id=sesion_id,
                )
            self._guardar_memoria_sesion()

        lock = getattr(self, "_cli_lock", None)
        if lock is not None:
            with lock:
                _aplicar()
        else:
            _aplicar()

    def _anexar_tarea_agente_en_memoria(self, peticion, respuesta, cwd=None,
                                        archivos=None, sesion_id=None):
        rutas = [str(r).strip() for r in (archivos or ()) if str(r).strip()][:8]
        tareas = list(getattr(self, "_tareas_agente_recientes", []))
        entrada = {
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "timestamp": time.time(),
            "peticion": str(peticion or "").strip()[:1000],
            "respuesta": str(respuesta or "").strip()[:1500],
            "cwd": str(cwd or "").strip(),
            "archivos": rutas,
            "sesion_id": sesion_id or getattr(self, "ultima_sesion_agy", None),
        }
        if tareas and tareas[-1].get("peticion") == entrada["peticion"] and (
            entrada["timestamp"] - float(tareas[-1].get("timestamp") or 0.0) < 30.0
        ):
            if not entrada["archivos"] and tareas[-1].get("archivos"):
                entrada["archivos"] = tareas[-1]["archivos"]
            if not entrada["cwd"] and tareas[-1].get("cwd"):
                entrada["cwd"] = tareas[-1]["cwd"]
            tareas[-1] = entrada
        else:
            tareas.append(entrada)
        self._tareas_agente_recientes = tareas[-self.MAX_TAREAS_AGENTE_RECIENTES:]

    def registrar_tarea_agente(self, peticion, respuesta, cwd=None,
                               archivos=None, sesion_id=None):
        """
        Registra o enriquece la última tarea ejecutada por el agente con su
        carpeta real y los archivos creados/modificados, sin duplicar turnos.
        """
        if not self._ajuste("save_history", True):
            return
        u_txt = str(peticion or "").strip()
        a_txt = self._quitar_presentacion(str(respuesta or "").strip())
        if not u_txt or not a_txt:
            return

        def _aplicar():
            actual = list(getattr(self, "_historial_cli", []))
            a_guardado = self._resumen_asistente_agente(a_txt, archivos=archivos, cwd=cwd)
            if (len(actual) >= 2
                    and actual[-2].get("role") == "user"
                    and actual[-2].get("origen") == "agente"
                    and actual[-2].get("content") == u_txt[:4000]
                    and actual[-1].get("role") == "assistant"):
                actual[-1] = {"role": "assistant", "content": a_guardado, "origen": "agente"}
                self._historial_cli = actual[-self.MAX_HISTORIAL_MENSAJES:]
            else:
                actual.extend([
                    {"role": "user", "content": u_txt[:4000], "origen": "agente"},
                    {"role": "assistant", "content": a_guardado, "origen": "agente"},
                ])
                self._historial_cli = actual[-self.MAX_HISTORIAL_MENSAJES:]

            self._anexar_tarea_agente_en_memoria(
                peticion=u_txt,
                respuesta=a_txt,
                cwd=cwd,
                archivos=archivos,
                sesion_id=sesion_id,
            )
            self._guardar_memoria_sesion()

        lock = getattr(self, "_cli_lock", None)
        if lock is not None:
            with lock:
                _aplicar()
        else:
            _aplicar()

    def ultimo_contexto_agente(self, max_edad_segundos=3600):
        """Devuelve la tarea más reciente del agente si aún está vigente, o None."""
        tareas = list(getattr(self, "_tareas_agente_recientes", []))
        if tareas:
            ultima = dict(tareas[-1])
            if max_edad_segundos is not None:
                ts = float(ultima.get("timestamp") or 0.0)
                if ts > 0 and (time.time() - ts) > max_edad_segundos:
                    return None
            return ultima

        # Respaldo tras reinicio limpio: consultar si ChromaDB tiene una tarea reciente del agente.
        memoria = getattr(self, "memory", None)
        recientes_fn = getattr(memoria, "recientes", None)
        if callable(recientes_fn) and self._ajuste("save_history", True):
            try:
                lista = recientes_fn(limite=1, origen="agente")
                if lista:
                    item = lista[0]
                    fecha_str = str(item.get("fecha") or "").strip()
                    ts = 0.0
                    if fecha_str:
                        try:
                            ts = datetime.strptime(fecha_str, "%Y-%m-%d %H:%M:%S").timestamp()
                        except ValueError:
                            ts = 0.0
                    if max_edad_segundos is not None and ts > 0 and (time.time() - ts) > max_edad_segundos:
                        return None
                    return {
                        "fecha": fecha_str,
                        "timestamp": ts,
                        "peticion": str(item.get("texto") or "")[:500],
                        "respuesta": "",
                        "cwd": str(item.get("cwd") or ""),
                        "archivos": list(item.get("archivos") or []),
                        "sesion_id": None,
                    }
            except Exception:
                pass
        return None

    def limpiar_historial_reciente(self):
        """Borra la memoria de corto plazo, las tareas recientes del agente y su caché en disco."""
        def _limpiar():
            self._historial_cli = []
            self._historial_openai = []
            self._tareas_agente_recientes = []
            self.ultima_sesion_agy = None
            ruta = getattr(self, "_ruta_memoria_sesion", None)
            if ruta and os.path.isfile(ruta):
                try:
                    os.remove(ruta)
                except OSError:
                    pass

        lock = getattr(self, "_cli_lock", None)
        if lock is not None:
            with lock:
                _limpiar()
        else:
            _limpiar()

    def _bloque_historial_reciente(self, max_mensajes=None, max_chars=None):
        """Formatea la conversación reciente (chat + agente) acotada en tamaño."""
        if not self._ajuste("save_history", True):
            return ""
        limite_msg = max_mensajes or self.MAX_HISTORIAL_MENSAJES
        limite_chars = max_chars or self.MAX_CHARS_HISTORIAL_PROMPT
        historial = list(getattr(self, "_historial_cli", [])[-limite_msg:])
        if not historial:
            return ""

        lineas_invertidas = []
        total_chars = 0
        for turno in reversed(historial):
            rol = "Usuario" if turno.get("role") == "user" else "Asistente"
            contenido = (turno.get("content") or "").strip()
            if not contenido:
                continue
            linea = f"{rol}: {contenido}"
            if lineas_invertidas and total_chars + len(linea) > limite_chars:
                break
            lineas_invertidas.append(linea)
            total_chars += len(linea)

        if not lineas_invertidas:
            return ""
        lineas_invertidas.reverse()
        return (
            "CONVERSACIÓN RECIENTE (solo contexto, no repitas el formato):\n"
            + "\n".join(lineas_invertidas)
        )

    def _bloque_contexto_agente(self, max_tareas=3):
        """Resume las últimas tareas del agente con sus carpetas y archivos reales."""
        if not self._ajuste("save_history", True):
            return ""
        tareas = list(getattr(self, "_tareas_agente_recientes", [])[-max_tareas:])
        if not tareas:
            return ""
        lineas = []
        for t in tareas:
            hora = str(t.get("fecha") or "")[11:16] or "reciente"
            partes = [f"[{hora}] Pedido: {t.get('peticion', '')}"]
            if t.get("cwd"):
                partes.append(f"Carpeta: {t['cwd']}")
            if t.get("archivos"):
                partes.append("Archivos: " + ", ".join(t["archivos"][:5]))
            if t.get("respuesta"):
                partes.append(f"Resultado: {str(t['respuesta'])[:300]}")
            lineas.append("- " + " | ".join(partes))
        return (
            "TRABAJO RECIENTE CON ARCHIVOS (referencia exacta de lo que ya creaste o editaste):\n"
            + "\n".join(lineas)
        )

    def registrar_contexto_local(self, tipo: str, ruta: str):
        """Recuerda la última carpeta o archivo local abierto por KALIX en esta sesión."""
        ruta_limpia = str(ruta or "").strip()
        if not ruta_limpia:
            return
        ctx = getattr(self, "_contexto_local", None)
        if not isinstance(ctx, dict):
            ctx = {}
            self._contexto_local = ctx
        if tipo == "carpeta":
            ctx["ultima_carpeta"] = ruta_limpia
        elif tipo == "archivo":
            ctx["ultimo_archivo"] = ruta_limpia
            padre = os.path.dirname(ruta_limpia)
            if padre and not ctx.get("ultima_carpeta"):
                ctx["ultima_carpeta"] = padre

    def limpiar_carpeta_local(self, ruta: str = None):
        """Limpia la referencia a la carpeta local cuando el usuario la cierra."""
        ctx = getattr(self, "_contexto_local", None)
        if not isinstance(ctx, dict):
            return
        if ruta is None or ctx.get("ultima_carpeta") == ruta:
            ctx.pop("ultima_carpeta", None)

    def _bloque_contexto_local(self) -> str:
        """Expone al modelo las rutas locales abiertas recientemente para resolver 'esa carpeta'."""
        ctx = getattr(self, "_contexto_local", None)
        if not isinstance(ctx, dict) or not ctx:
            return ""
        lineas = []
        carpeta = str(ctx.get("ultima_carpeta") or "").strip()
        if carpeta and os.path.isdir(carpeta):
            lineas.append(f"- Última carpeta abierta: {carpeta}")
        archivo = str(ctx.get("ultimo_archivo") or "").strip()
        if archivo and os.path.isfile(archivo):
            lineas.append(f"- Último archivo abierto: {archivo}")
        if not lineas:
            return ""
        return "CONTEXTO LOCAL RECIENTE DEL USUARIO:\n" + "\n".join(lineas)

    @staticmethod
    def _extraer_peticion_limpia_agente(prompt):
        """Separa la orden real del usuario de las instrucciones técnicas añadidas para agy."""
        texto = str(prompt or "").strip()
        marcador = "\n\nDirectorio de trabajo actual:"
        if marcador in texto:
            return texto.split(marcador, 1)[0].strip()
        return texto

    def _cuantos_recuerdos(self):
        """
        Cuántos recuerdos inyectar por consulta.

        0 desactiva la inyección de recuerdos; valores mayores se respetan
        desde el Panel de Control ("IA / memoria").
        """
        if getattr(self, "config", None) is None:
            return 2
        try:
            valor = self.config.get("IA", "memory_top_k")
            if valor is None or valor == "":
                return 2
            return max(0, int(valor))
        except (TypeError, ValueError):
            return 2

    def _recuerdos_largo_plazo(self, consulta):
        """Consulta el Hipocampo (ChromaDB) y devuelve el bloque de recuerdos o ''."""
        top_k = self._cuantos_recuerdos()
        if top_k <= 0 or not consulta or not str(consulta).strip():
            return ""
        memoria = getattr(self, "memory", None)
        if memoria is None:
            return ""
        try:
            return memoria.recall(str(consulta).strip(), top_k=top_k) or ""
        except Exception as e:
            print(f"[LLM ROUTER] ⚠️ Hipocampo no disponible: {e}")
            return ""

    def _enriquecer_con_memoria(self, prompt, consulta_memoria=None):
        """Antepone al prompt los recuerdos relevantes del Hipocampo, si los hay."""
        recuerdos = self._recuerdos_largo_plazo(consulta_memoria or prompt)
        if not recuerdos:
            return prompt

        return (
            "INFORMACIÓN DE TU MEMORIA A LARGO PLAZO:\n"
            f"{recuerdos}\n\n"
            "Responde a la siguiente petición humana teniendo en cuenta tus recuerdos "
            f"si son relevantes:\n{prompt}"
        )

    # ==========================================================
    # 👁️ VISIÓN Y PROVEEDOR PRINCIPAL: ANTIGRAVITY CLI (agy)
    # ==========================================================
    def query_vision(self, prompt: str, image_path: str) -> str:
        """
        Razonamiento visual con Antigravity (`agy_cli`): analiza la captura en
        velocidad rápida (`mode='plan'`, `effort='low'`, modelo ligero).
        """
        self.motivo_enrutamiento = "principal"
        self.ultimo_error_respaldo = ""
        ruta_abs = os.path.abspath(str(image_path))
        carpeta_img = os.path.dirname(ruta_abs) or None
        nombre_img = os.path.basename(ruta_abs)
        prompt_vision = (
            f"Lee la imagen local '{nombre_img}' (ruta completa: {ruta_abs}) "
            f"usando tu herramienta de lectura de archivos y responde a esta petición "
            f"del usuario en texto plano natural (sin Markdown, sin asteriscos y sin enlaces):\n"
            f"{prompt}"
        )
        modelo_defecto = getattr(self, "agy_fast_model", self.MODELO_AGY_RAPIDO_DEFECTO)
        modelo_rapido = self._ajuste("agy_fast_model", modelo_defecto) or self.MODELO_AGY_RAPIDO_DEFECTO
        respuesta = self.query_agy_cli(
            prompt=prompt_vision,
            model=modelo_rapido,
            cwd=carpeta_img,
            mode="plan",
            effort="low",
            timeout=60.0,
            incluir_memoria=False,
        )
        return self._quitar_presentacion(respuesta)

    @staticmethod
    def _traducir_error_cli(exc, proveedor):
        from cli_brain import (
            CLICancelado, CLILimiteExcedido, CLISinBinario,
            CLISinConexion, CLISinCredenciales, CLITimeout,
        )
        if isinstance(exc, CLICancelado):
            return CanceladoPorUsuario(str(exc), proveedor)
        if isinstance(exc, (CLISinBinario, CLISinCredenciales)):
            return SinCredenciales(str(exc), proveedor)
        if isinstance(exc, CLILimiteExcedido):
            return LimiteExcedido(str(exc), proveedor)
        if isinstance(exc, (CLISinConexion, CLITimeout)):
            return SinConexion(str(exc), proveedor)
        return ErrorProveedor(str(exc), proveedor)

    def query_agy_chat(self, prompt: str, model: str = None, timeout: float = 60.0) -> str:
        """
        Velocidad 1 (chat y preguntas rápidas) con Antigravity CLI:
        usa el modelo ligero/rápido (`agy_fast_model`), `mode='plan'` (sin editar
        archivos) y `effort='low'`, conservando historial corto conversacional
        compartido con el agente.
        """
        from cli_brain import carpeta_chat_cli_limpia

        guardar = self._ajuste("save_history", True)
        partes = []
        if guardar:
            bloque_historial = self._bloque_historial_reciente()
            if bloque_historial:
                partes.append(bloque_historial)
            bloque_agente = self._bloque_contexto_agente()
            if bloque_agente:
                partes.append(bloque_agente)
        bloque_local = self._bloque_contexto_local()
        if bloque_local:
            partes.append(bloque_local)

        partes.append(
            "MODO CHAT RÁPIDO: responde directamente en texto plano sin usar herramientas "
            "ni editar archivos."
        )
        partes.append(self._enriquecer_con_memoria(prompt))
        entrada = "\n\n".join(partes)

        modelo_rapido = (
            model
            if model is not None
            else (getattr(self, "agy_fast_model", "") or self.MODELO_AGY_RAPIDO_DEFECTO)
        )
        texto = self._quitar_presentacion(self.query_agy_cli(
            prompt=entrada,
            model=modelo_rapido,
            cwd=carpeta_chat_cli_limpia(),
            mode="plan",
            effort="low",
            timeout=timeout,
            incluir_memoria=False,
        ))
        if guardar:
            self.registrar_turno_corto(prompt, texto, origen="chat")
        return texto

    def query_agy_cli(
        self,
        prompt: str,
        model: str = None,
        cwd: str = None,
        add_dirs=None,
        mode: str = "auto",
        effort: str = None,
        timeout: float = 180.0,
        on_progreso=None,
        incluir_memoria: bool = True,
    ) -> str:
        """Vía agéntica por Antigravity CLI (`agy -p --output-format stream-json`)."""
        runner = getattr(self, "cli_runner", None)
        if runner is None:
            raise SinCredenciales("Runner CLI no inicializado.", "agy_cli")
        from cli_brain import ErrorCLI

        entrada = self._enriquecer_con_memoria(prompt) if incluir_memoria else prompt
        modelo = model if model is not None else getattr(self, "agy_model", "")
        esfuerzo = effort or getattr(self, "agy_effort", "medium") or "medium"
        try:
            res = runner.consultar_agy(
                prompt=entrada,
                system_prompt=self.personalidad,
                cwd=cwd,
                add_dirs=add_dirs,
                mode=mode,
                model=modelo or None,
                effort=esfuerzo,
                timeout=timeout,
                on_progreso=on_progreso,
            )
        except ErrorCLI as e:
            raise self._traducir_error_cli(e, "agy_cli") from e

        self.ultimo_proveedor = "agy_cli"
        self.ultima_sesion_agy = getattr(res, "sesion_id", None)
        return res.texto

    def ejecutar_tarea_agente(
        self,
        prompt: str,
        cwd: str = None,
        add_dirs=None,
        mode: str = "auto",
        effort: str = None,
        timeout: float = 180.0,
        on_progreso=None,
        peticion_usuario: str = None,
        incluir_historial: bool = True,
    ) -> str:
        """
        Velocidad 2 (tareas reales) con Antigravity CLI en modo agente (`mode='auto'`):
        programar, crear HTML/Word/scripts, editar archivos y ejecutar en workspace/Escritorio.

        Comparte el historial reciente y el registro de archivos creados/editados
        con el modo chat para que las correcciones posteriores ("corrige los fantasmas")
        conozcan exactamente qué se creó hace un momento y en qué archivo.
        """
        self.motivo_enrutamiento = "agente"
        consulta_limpia = (peticion_usuario or self._extraer_peticion_limpia_agente(prompt)).strip()

        partes = []
        if incluir_historial and self._ajuste("save_history", True):
            bloque_historial = self._bloque_historial_reciente()
            if bloque_historial:
                partes.append(bloque_historial)
            bloque_agente = self._bloque_contexto_agente()
            if bloque_agente:
                partes.append(bloque_agente)

        recuerdos = self._recuerdos_largo_plazo(consulta_limpia)
        if recuerdos:
            partes.append(f"INFORMACIÓN DE TU MEMORIA A LARGO PLAZO:\n{recuerdos}")

        partes.append(prompt)
        prompt_final = "\n\n".join(partes)

        respuesta = self.query_agy_cli(
            prompt=prompt_final,
            cwd=cwd,
            add_dirs=add_dirs,
            mode=mode,
            effort=effort,
            timeout=timeout,
            on_progreso=on_progreso,
            incluir_memoria=False,
        )
        limpia = self._quitar_presentacion(respuesta)
        if incluir_historial and consulta_limpia and limpia:
            self.registrar_turno_corto(
                consulta_limpia,
                limpia,
                origen="agente",
                cwd=cwd,
                sesion_id=getattr(self, "ultima_sesion_agy", None),
            )
        return limpia

    # ==========================================================
    # 🖥️ PROVEEDOR LOCAL: OLLAMA (sin internet)
    # ==========================================================
    def query_ollama(self, prompt: str, model: str = None) -> str:
        """Se conecta al hardware local (Ollama) inyectando la memoria a largo y corto plazo."""
        modelo = model or self.ollama_model
        partes = []
        bloque_historial = self._bloque_historial_reciente(max_mensajes=8, max_chars=2500)
        if bloque_historial:
            partes.append(bloque_historial)
        bloque_agente = self._bloque_contexto_agente(max_tareas=2)
        if bloque_agente:
            partes.append(bloque_agente)
        bloque_local = self._bloque_contexto_local()
        if bloque_local:
            partes.append(bloque_local)
        partes.append(self._enriquecer_con_memoria(prompt))
        prompt_enriquecido = "\n\n".join(partes)
        base_url = self.ollama_url.rstrip("/")

        try:
            res = requests.post(
                f"{base_url}/api/generate",
                json={"model": modelo, "prompt": prompt_enriquecido,
                      "system": self.personalidad, "stream": False},
                timeout=120,
            )
        except requests.exceptions.RequestException as e:
            # Ollama es local: esto no es "no hay internet", es "no está
            # levantado". Aun así el tratamiento es el mismo, saltar a otro.
            raise SinConexion(
                f"No se pudo conectar a Ollama en {base_url}. {e}", "ollama") from e

        if res.status_code != 200:
            raise ErrorProveedor(
                f"HTTP {res.status_code} - {res.text[:200]}", "ollama")

        try:
            contenido = res.json().get("response")
        except (ValueError, AttributeError, TypeError) as e:
            raise ErrorProveedor(f"Respuesta ilegible: {e}", "ollama") from e
        if not isinstance(contenido, str) or not contenido.strip():
            raise ErrorProveedor("La respuesta no trajo texto válido.", "ollama")
        return contenido

    def listar_modelos_ollama(self):
        """Devuelve los modelos descargados localmente en Ollama."""
        try:
            res = requests.get(f"{self.ollama_url.rstrip('/')}/api/tags", timeout=5)
            if res.status_code != 200:
                return []
            return sorted(m.get("name", "") for m in res.json().get("models", []) if m.get("name"))
        except Exception:
            return []

    # ==========================================================
    # 🚦 EL ENRUTADOR
    # ==========================================================
    def generate(self, prompt: str, provider: str = None, model: str = None,
                 con_respaldo: bool = True, tarea: str = None) -> str:
        """
        Punto de entrada único. Enruta entre Antigravity CLI (`agy_cli`) y
        Ollama local (`ollama`), con respaldo opcional y cuarentena ante límites.
        """
        elegido = str(provider or self.default_provider or "agy_cli").strip().lower()
        if elegido not in self.CADENA_RESPALDO:
            raise ErrorProveedor(f"Proveedor eliminado o desconocido: {elegido}", elegido)
        self.motivo_enrutamiento = "principal"
        self.ultimo_error_respaldo = ""

        orden = [elegido]
        if con_respaldo:
            orden += [p for p in self.CADENA_RESPALDO if p != elegido]

        ultimo_error = None
        limitados = []

        for candidato in orden:
            if not self.proveedor_disponible(candidato):
                continue

            if candidato in self.PROVEEDORES_LOCALES and limitados:
                rescate = self._reintentar_limitados(limitados, prompt, model, elegido)
                limitados = []
                if rescate is not None:
                    return rescate

            try:
                respuesta = self._despachar(
                    candidato, prompt, model if candidato == elegido else None)
                self.ultimo_proveedor = candidato
                return respuesta

            except CanceladoPorUsuario:
                raise

            except SinCredenciales as e:
                ultimo_error = e
                if candidato == elegido:
                    self.ultimo_error_respaldo = str(e)
                print(f"[LLM ROUTER] 🔑 '{candidato}' sin credenciales. Siguiente...")

            except SinConexion as e:
                ultimo_error = e
                if candidato == elegido:
                    self.ultimo_error_respaldo = str(e)
                if candidato not in self.PROVEEDORES_LOCALES:
                    print(f"[LLM ROUTER] 📡 No pude conectar con '{candidato}'. Siguiente...")
                else:
                    print(f"[LLM ROUTER] 🔌 '{candidato}' no está levantado.")

            except LimiteExcedido as e:
                ultimo_error = e
                if candidato == elegido:
                    self.ultimo_error_respaldo = str(e)
                if candidato not in self.PROVEEDORES_LOCALES:
                    limitados.append(e)
                print(f"[LLM ROUTER] ⏳ '{candidato}' con la cuota agotada. Siguiente...")

            except ErrorProveedor as e:
                ultimo_error = e
                if candidato == elegido:
                    self.ultimo_error_respaldo = str(e)
                print(f"[LLM ROUTER] ⚠️ '{candidato}' falló: {e}")

        if limitados:
            reintento = self._reintentar_limitados(limitados, prompt, model, elegido)
            if reintento is not None:
                return reintento

        if ultimo_error:
            raise ultimo_error

        raise SinCredenciales(
            f"Ninguno de estos proveedores está configurado: {', '.join(orden)}. "
            "Inicia sesión en Antigravity CLI (agy) o levanta Ollama."
        )

    def _reintentar_limitados(self, errores, prompt, model, proveedor_original=None):
        """
        Reintenta una vez a los que dieron límite. Devuelve texto o None.

        Los dos límites que existen piden lo contrario y desde fuera se ven
        igual, así que no se pueden distinguir mirando el error: la
        congestión pasajera del pozo compartido se arregla esperando unos
        segundos, y una cuota diaria agotada no se arregla esperando nunca.
        Ni la cabecera Retry-After ni el cuerpo del 429 llegan de forma
        fiable, así que averiguarlo cuesta un intento.

        De ahí la cuarentena: se paga ese intento UNA vez y, si tampoco
        entonces, se deja de molestar a ese proveedor un rato. Sin ella,
        con la cuota diaria agotada KALIX se quedaría callado unos segundos
        antes de CADA respuesta durante el resto del día, a cambio de nada.
        """
        limitados_hasta = getattr(self, "_limitados_hasta", None)
        if limitados_hasta is None:
            limitados_hasta = {}
            self._limitados_hasta = limitados_hasta

        for error in errores:
            proveedor = error.proveedor
            if not proveedor:
                continue
            if time.monotonic() < limitados_hasta.get(proveedor, 0):
                # Ya se comprobó hace poco que su límite no era pasajero.
                continue

            espera = max(0, min(error.espera if error.espera is not None else 3, self.ESPERA_MAXIMA))
            print(f"[LLM ROUTER] ⏳ Reintentando '{proveedor}' en {espera}s...")
            time.sleep(espera)
            try:
                modelo_reintento = model if proveedor == proveedor_original else None
                respuesta = self._despachar(proveedor, prompt, modelo_reintento)
                self.ultimo_proveedor = proveedor
                limitados_hasta.pop(proveedor, None)
                return respuesta
            except CanceladoPorUsuario:
                raise
            except ErrorLLM as e:
                limitados_hasta[proveedor] = (
                    time.monotonic() + self.CUARENTENA_LIMITE)
                print(f"[LLM ROUTER] ⏳ El reintento de '{proveedor}' tampoco "
                      f"funcionó: {e}")
        return None

    #: "KALIX:", "KALIX,", "Kalix -" al principio de una respuesta.
    #: La personalidad ya se lo pide, pero un modelo pequeño (Ollama con
    #: phi3) se salta las instrucciones a la primera de cambio, y esto se
    #: oye en alto. Es una red, no el arreglo: el arreglo es PERSONALIDAD.
    _SE_PRESENTA = re.compile(r'^\s*kalix\s*[:,\-–—]+\s*', re.IGNORECASE)

    @classmethod
    def _quitar_presentacion(cls, texto):
        """Quita el "KALIX:" con el que algunos modelos abren la respuesta."""
        if not texto:
            return texto
        anterior = None
        limpio = texto
        while limpio != anterior:  # "KALIX: KALIX, ..." también existe
            anterior = limpio
            limpio = cls._SE_PRESENTA.sub('', limpio, count=1)
        return limpio.lstrip()

    def _despachar(self, provider, prompt, model):
        p = str(provider or "").lower()
        if p == "agy_cli":
            respuesta = self.query_agy_chat(prompt, model)
        elif p == "ollama":
            respuesta = self.query_ollama(prompt, model)
        else:
            raise ErrorProveedor(f"Proveedor desconocido: {provider}", provider)
        return self._quitar_presentacion(respuesta)
