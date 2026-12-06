import os
import json
import base64
import io
import threading
import re
import time

import requests
from dotenv import load_dotenv
from kalix_memory import MemoryBank  # <--- El Hipocampo
from kalix_paths import data_path

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
import kalix_personalidades

# Cargar las variables secretas del archivo .env
load_dotenv(data_path(".env"))

# El SDK de Google es opcional: si no está instalado (o falla su import),
# KALIX debe seguir arrancando y usar Ollama/OpenAI como cerebro.
try:
    from google import genai
    _GENAI_DISPONIBLE = True
except Exception:
    genai = None
    _GENAI_DISPONIBLE = False


class ErrorLLM(Exception):
    """
    Fallo de la capa LLM (FASE 8.2).

    Antes los proveedores devolvían los errores como texto que empezaba
    por "[Error", y el router decidía con startswith. Eso se rompe el día
    que un modelo empiece una respuesta legítima con esa palabra, y sobre
    todo impide distinguir por qué falló: sin clave, sin internet y cuota
    agotada piden reacciones distintas, y las tres se veían igual.
    """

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


class CuotaOpenAI(ErrorLLM):
    """OpenAI informa un límite de facturación; usar respaldo sin reintentar."""


class ErrorProveedor(ErrorLLM):
    """Cualquier otro fallo: respuesta rara, error interno del servicio."""


class CanceladoPorUsuario(ErrorLLM):
    """El usuario interrumpió la consulta en curso; no debe disparar respaldo."""


#: Quién es KALIX cuando contesta, si nadie ha elegido nada.
#:
#: Antes esto era EL prompt: un texto fijo aquí dentro. Ahora el texto lo
#: arma kalix_personalidades a partir de la personalidad elegida en el
#: Panel de Control, y cada router lleva la suya en `self.personalidad`.
#:
#: La constante se queda porque hay código y tests que la importan, y
#: porque sigue siendo la respuesta correcta a "¿qué se manda cuando no
#: hay configuración?": los tres proveedores necesitan un prompt de
#: sistema aunque el router se haya creado sin Panel, como hacen
#: verify_env.py y el detector de modelos de Ollama.
PERSONALIDAD = kalix_personalidades.construir()


class LLMRouter:
    """
    FASE 1.2 - Capa LLM Híbrida.

    Enrutador conversacional que habla indistintamente con:
      - Gemini      (nube, Google)
      - OpenAI      (principal, GPT-6 Luna)
      - Ollama      (local, sin internet ni costo)

    Todos los proveedores comparten el mismo Hipocampo (memoria vectorial),
    así que los recuerdos se inyectan igual sin importar quién responda.
    Si el proveedor principal falla (sin clave, sin internet, servidor caído),
    la cadena de respaldo intenta automáticamente con los demás.
    """

    OPENAI_URL = "https://api.openai.com/v1/responses"

    # Proveedores soportados por el enrutador.
    CADENA_RESPALDO = ["gemini_cli", "agy_cli", "openai", "gemini", "ollama"]

    # Cadena usada cuando el cerebro principal son los CLIs de Google AI Pro:
    # nunca escala silenciosamente a APIs de pago.
    CADENA_CLI = ["gemini_cli", "agy_cli", "ollama"]

    # Cadena clásica de APIs (conservada por compatibilidad si se elige OpenAI/Gemini API).
    CADENA_API = ["openai", "gemini", "ollama"]

    #: Los que siguen funcionando con el cable desenchufado.
    PROVEEDORES_LOCALES = frozenset({"ollama"})

    #: Tope de la espera antes de reintentar tras un límite de cuota. KALIX
    #: responde por voz: más de unos segundos callado y el usuario se va.
    ESPERA_MAXIMA = 5

    #: Cuánto se deja en paz a un proveedor cuyo reintento tampoco
    #: funcionó. Ni tan corto que se pague la espera cada dos por tres
    #: con una cuota diaria agotada, ni tan largo que no se note cuando
    #: de verdad se recupera. Quince minutos.
    CUARENTENA_LIMITE = 15 * 60

    def __init__(self, config=None):
        # El Panel de Control es opcional a propósito: los tests y las
        # herramientas de línea de comandos crean el router sin él.
        self.config = config

        # --- Claves y rutas ---
        self.gemini_key = os.getenv("GEMINI_API_KEY", "")
        self.openai_key = os.getenv("OPENAI_API_KEY", "")
        self.ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")

        # --- Modelos por proveedor (configurables desde el Panel de Control) ---
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-6-luna")
        self.gemini_model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "phi3:latest")
        self.gemini_cli_model = self._ajuste("gemini_cli_model", "") or os.getenv("GEMINI_CLI_MODEL", "")
        self.agy_model = self._ajuste("agy_model", "") or os.getenv("AGY_MODEL", "")
        self.agy_effort = self._ajuste("agy_effort", "low") or os.getenv("AGY_EFFORT", "low")
        self.default_model = self.gemini_cli_model or self.openai_model
        self.default_provider = self._ajuste("provider", "gemini_cli")
        if self.default_provider not in self.CADENA_RESPALDO:
            self.default_provider = "gemini_cli"
        self._openai_lock = threading.RLock()
        self._cli_lock = threading.RLock()
        self.motivo_enrutamiento = ""
        self._openai_cuota_hasta = 0

        from cli_brain import CLIBrainRunner
        workspace_agente = (
            config.get("Paths", "agent_workspace", "") if config is not None else ""
        ) or None
        self.cli_runner = CLIBrainRunner(workspace_dir=workspace_agente)

        self.client_gemini = None
        self.chat_session = None

        # Quién es KALIX al contestar. Se resuelve ANTES de _init_gemini()
        # porque Gemini hornea el prompt de sistema al crear la sesión.
        self.personalidad_nombre, self.personalidad = self._cargar_personalidad()
        # Se anuncia al arrancar: es la única forma de saber, sin abrir
        # el Panel, con qué personalidad se lanzó ESTE proceso. Un JSON
        # cambiado después de arrancar no dice nada de lo que hay vivo.
        print(f"[LLM ROUTER] 🎭 Personalidad: {self.personalidad_nombre}")

        # 🧠 Memoria a Largo Plazo (compartida por todos los proveedores)
        self.memory = MemoryBank()

        #: Quién contestó de verdad la última vez. NO es lo mismo que el
        #: proveedor pedido: si Gemini agota la cuota, la cadena de
        #: respaldo entrega la respuesta a Ollama sin que nadie se entere.
        #: Sin esto, la interfaz nombra al que se pidió y el usuario juzga
        #: a un modelo por lo que escribió otro.
        self.ultimo_proveedor = None

        #: proveedor -> instante a partir del cual vuelve a merecer la
        #: pena reintentarle tras un límite. Ver _reintentar_limitados().
        self._limitados_hasta = {}

        # Historial corto para proveedores sin sesión propia (OpenAI y CLIs stateless).
        # Gemini API ya mantiene la suya en chat_session.
        self._historial_openai = []
        self._historial_cli = []

        self._init_gemini()

    # ==========================================================
    # ⚙️ INICIALIZACIÓN Y ESTADO
    # ==========================================================
    def _ajuste(self, key, default):
        config = getattr(self, "config", None)
        value = config.get("IA", key, default) if config is not None else default
        return default if value is None else value

    def _deducir_proveedor(self):
        return "openai"

    # ==========================================================
    # 🎭 PERSONALIDAD
    # ==========================================================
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
        """
        Relee la personalidad y la pone en vigor sin reiniciar KALIX.

        El `config` se recibe como argumento, igual que en
        VoiceEngine.aplicar_config(), y NO es un detalle opcional: el
        Panel de Control construye su propio ConfigManager, así que el
        que tiene el router es otro objeto distinto que sigue con los
        valores de cuando arrancó KALIX. Releyendo el de casa, esto no
        veía ningún cambio nunca y devolvía False: se guardaba la
        personalidad nueva en el JSON y KALIX seguía hablando igual hasta
        el siguiente arranque.

        OpenAI y Ollama no necesitan nada más: mandan el prompt de
        sistema en cada petición, así que con cambiar el atributo ya está.
        Gemini sí, porque el `system_instruction` se hornea al crear la
        sesión y no se puede tocar después: hay que rehacerla.

        Rehacerla cuesta el historial de la conversación, y eso se nota
        -KALIX deja de saber de qué se estaba hablando-, así que se
        intenta trasplantar. Si el SDK no deja, se pierde el hilo pero la
        personalidad entra: el orden de preferencia es ese, porque el
        usuario acaba de pedir el cambio y lo va a comprobar hablando.

        Devuelve True si la personalidad cambió de verdad.
        """
        if config is not None:
            self.config = config

        nombre, nueva = self._cargar_personalidad()
        if nueva == self.personalidad:
            return False

        self.personalidad_nombre, self.personalidad = nombre, nueva
        print(f"[LLM ROUTER] 🎭 Personalidad ahora: {nombre}")
        if self.chat_session is not None:
            self._rehacer_sesion_gemini()
        return True

    def _rehacer_sesion_gemini(self):
        """Recrea la sesión de Gemini con la personalidad actual, salvando el historial."""
        try:
            historial = list(self.chat_session.get_history())
        except Exception:
            historial = []

        try:
            from google.genai import types

            self.chat_session = self.client_gemini.chats.create(
                model=self._modelo_gemini(),
                config=types.GenerateContentConfig(
                    system_instruction=self.personalidad),
                history=historial,
            )
        except Exception as e:
            # Si ni siquiera se pudo recrear, se deja la sesión vieja: habla
            # con la personalidad anterior, pero habla. Perderla dejaría a
            # Gemini fuera de juego hasta el próximo arranque.
            print(f"[LLM ROUTER] ⚠️ No pude aplicar la personalidad en Gemini: {e}")

    def _modelo_gemini(self):
        """
        Con qué modelo se habla con Gemini.

        DEFAULT_MODEL puede apuntar a otro proveedor -el usuario eligió
        Ollama y ahí pone "phi3:latest"-, y aun así la cadena de
        respaldo puede acabar en Gemini. En ese caso hace falta un
        modelo de Gemini válido, no el nombre que había escrito.
        """
        return getattr(self, "gemini_model", "gemini-2.5-flash")

    def _init_gemini(self):
        """Arranca el cliente de Gemini si hay clave válida. Nunca lanza excepción."""
        if not _GENAI_DISPONIBLE:
            return
        if not self.gemini_key or self.gemini_key == "AQUI_PONDREMOS_TU_CLAVE":
            return
        try:
            from google.genai import types

            self.client_gemini = genai.Client(api_key=self.gemini_key)
            self.chat_session = self.client_gemini.chats.create(
                model=self._modelo_gemini(),
                # La personalidad va como system_instruction y no como primer
                # mensaje del historial: así no se diluye a medida que la
                # conversación crece ni se la puede llevar por delante un
                # recorte de historial.
                config=types.GenerateContentConfig(
                    system_instruction=self.personalidad),
            )
        except Exception as e:
            print(f"[LLM ROUTER] ⚠️ No pude inicializar Gemini: {e}")
            self.client_gemini = None
            self.chat_session = None

    def proveedor_disponible(self, provider):
        """¿Este proveedor tiene lo mínimo para intentar una consulta?"""
        p = provider.lower()
        if p == "gemini_cli":
            runner = getattr(self, "cli_runner", None)
            return runner is not None and runner.comando_gemini() is not None
        if p == "agy_cli":
            runner = getattr(self, "cli_runner", None)
            return runner is not None and runner.comando_agy() is not None
        if p == "gemini":
            return self.chat_session is not None
        if p == "openai":
            return bool(getattr(self, "openai_key", ""))
        if p == "ollama":
            return bool(self.ollama_url)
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
    # 🧠 INYECCIÓN DE MEMORIA (común a todos los proveedores)
    # ==========================================================
    def _cuantos_recuerdos(self):
        """
        Cuántos recuerdos inyectar por consulta.

        0 desactiva la inyección de recuerdos; valores mayores se respetan
        desde el Panel de Control ("IA / memoria").
        """
        if self.config is None:
            return 2
        try:
            valor = self.config.get("IA", "memory_top_k")
            if valor is None or valor == "":
                return 2
            return max(0, int(valor))
        except (TypeError, ValueError):
            return 2

    def _enriquecer_con_memoria(self, prompt):
        """Antepone al prompt los recuerdos relevantes del Hipocampo, si los hay."""
        top_k = self._cuantos_recuerdos()
        if top_k <= 0:
            return prompt
        try:
            recuerdos = self.memory.recall(prompt, top_k=top_k)
        except Exception as e:
            print(f"[LLM ROUTER] ⚠️ Hipocampo no disponible: {e}")
            return prompt

        if not recuerdos:
            return prompt

        return (
            "INFORMACIÓN DE TU MEMORIA A LARGO PLAZO:\n"
            f"{recuerdos}\n\n"
            "Responde a la siguiente petición humana teniendo en cuenta tus recuerdos "
            f"si son relevantes:\n{prompt}"
        )

    # ==========================================================
    # ☁️ PROVEEDOR 1: GEMINI
    # ==========================================================
    @staticmethod
    def _clasificar_fallo(excepcion, proveedor):
        """
        Traduce la excepción cruda de un SDK al tipo que nos importa.

        Los SDK no tienen una jerarquía común, así que se mira el texto.
        Es feo, pero está en un solo sitio y aislado: el resto del router
        ya razona con los tipos.
        """
        texto = str(excepcion).lower()

        if any(p in texto for p in ("429", "quota", "rate limit", "resource exhausted",
                                    "too many requests")):
            return LimiteExcedido(str(excepcion), proveedor)
        if any(p in texto for p in ("api key", "unauthorized", "401", "403",
                                    "permission denied", "invalid key")):
            return SinCredenciales(str(excepcion), proveedor)
        if any(p in texto for p in ("connection", "timeout", "timed out", "network",
                                    "unreachable", "getaddrinfo", "dns")):
            return SinConexion(str(excepcion), proveedor)
        return ErrorProveedor(str(excepcion), proveedor)

    def query_gemini(self, prompt: str, model: str = None) -> str:
        if not self.chat_session:
            raise SinCredenciales(
                "Clave de API no configurada o sesión no iniciada.", "gemini")
        try:
            respuesta = self.chat_session.send_message(
                self._enriquecer_con_memoria(prompt))
            return respuesta.text
        except Exception as e:
            raise self._clasificar_fallo(e, "gemini") from e

    def query_vision(self, prompt: str, image_path: str) -> str:
        """
        Razonamiento visual.

        Si el cerebro principal es un CLI de Google AI Pro (`gemini_cli` o
        `agy_cli`), usa `gemini_cli` con `@imagen` ($0 API). Si el usuario
        eligió explícitamente OpenAI/Gemini API, conserva la ruta clásica.
        """
        self.motivo_enrutamiento = "principal"
        proveedor = getattr(self, "default_provider", "gemini_cli")
        if proveedor in ("gemini_cli", "agy_cli"):
            try:
                return self._quitar_presentacion(
                    self.query_gemini_cli(prompt, image_path=image_path)
                )
            except CanceladoPorUsuario:
                raise
            except ErrorLLM:
                if self.proveedor_disponible("gemini"):
                    return self._quitar_presentacion(
                        self._query_vision_gemini(prompt, image_path)
                    )
                raise
        if proveedor == "openai":
            try:
                return self.query_openai(prompt, image_path=image_path)
            except ErrorLLM:
                pass
        return self._query_vision_gemini(prompt, image_path)

    # ==========================================================
    # 💻 PROVEEDORES CLI (Google AI Pro sin costo extra de API)
    # ==========================================================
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

    def query_gemini_cli(self, prompt: str, model: str = None, image_path: str = None) -> str:
        """Vía rápida por Gemini CLI (Google AI Pro, texto o visión)."""
        runner = getattr(self, "cli_runner", None)
        if runner is None:
            raise SinCredenciales("Runner CLI no inicializado.", "gemini_cli")
        from cli_brain import ErrorCLI

        lock = getattr(self, "_cli_lock", None)
        guardar = self._ajuste("save_history", True)
        historial_actual = list(getattr(self, "_historial_cli", [])[-8:]) if (guardar and not image_path) else []
        entrada = self._enriquecer_con_memoria(prompt)
        modelo = model if model is not None else getattr(self, "gemini_cli_model", "")

        try:
            res = runner.consultar_gemini(
                prompt=entrada,
                system_prompt=self.personalidad,
                historial=historial_actual,
                image_path=image_path,
                model=modelo or None,
            )
        except ErrorCLI as e:
            raise self._traducir_error_cli(e, "gemini_cli") from e

        texto = res.texto
        if guardar and not image_path:
            nuevo_historial = (historial_actual + [
                {"role": "user", "content": prompt[:4000]},
                {"role": "assistant", "content": texto[:4000]},
            ])[-8:]
            if lock is not None:
                with lock:
                    self._historial_cli = nuevo_historial
            else:
                self._historial_cli = nuevo_historial
        self.ultimo_proveedor = "gemini_cli"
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
        esfuerzo = effort or getattr(self, "agy_effort", "low") or "low"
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
    ) -> str:
        """
        Punto de entrada dedicado para tareas agénticas (programar, crear
        archivos/Word, ejecutar scripts) usando Antigravity CLI.
        """
        self.motivo_enrutamiento = "agente"
        respuesta = self.query_agy_cli(
            prompt=prompt,
            cwd=cwd,
            add_dirs=add_dirs,
            mode=mode,
            effort=effort,
            timeout=timeout,
            on_progreso=on_progreso,
        )
        return self._quitar_presentacion(respuesta)

    def _query_vision_gemini(self, prompt: str, image_path: str) -> str:
        if not self.client_gemini:
            raise SinCredenciales("API de Gemini no conectada.", "gemini")
        try:
            from PIL import Image
            img = Image.open(image_path)
            modelo_vision = self._modelo_gemini()
            respuesta = self.client_gemini.models.generate_content(
                model=modelo_vision,
                contents=[prompt, img]
            )
            self.ultimo_proveedor = "gemini"
            return respuesta.text
        except ErrorLLM:
            raise
        except Exception as e:
            raise self._clasificar_fallo(e, "gemini") from e

    # OpenAI directo. El gasto se gestiona en OpenAI Platform.
    def query_openai(self, prompt: str, model: str = None, image_path: str = None) -> str:
        if not self.openai_key:
            raise SinCredenciales("Configura OPENAI_API_KEY en Preferencias.", "openai")
        modelo = model or self.openai_model
        if modelo not in ("gpt-6-luna", "gpt-6.1-sol", "gpt-6-astra"):
            raise ErrorProveedor("Modelo no permitido; elige uno del panel.", "openai")
        if time.monotonic() < getattr(self, "_openai_cuota_hasta", 0):
            raise CuotaOpenAI("OpenAI informó falta de saldo o límite externo; responde el respaldo.", "openai")
        with self._openai_lock:
            entrada = self._enriquecer_con_memoria(prompt)
            historial = self._historial_openai[-8:] if self._ajuste("save_history", True) else []
            mensajes = list(historial) + [{"role": "user", "content": entrada}]
            # Un byte UTF-8 por token es una cota conservadora para texto.
            bytes_contexto = len((self.personalidad + json.dumps(mensajes, ensure_ascii=False)).encode("utf-8"))
            if bytes_contexto > 64000:
                raise ErrorProveedor("Contexto demasiado grande para esta consulta; divide el material.", "openai")
            if image_path:
                # Una imagen acotada; no se conserva en el historial.
                from PIL import Image
                with Image.open(image_path) as original:
                    imagen = original.convert("RGB")
                    imagen.thumbnail((1024, 1024))
                    buffer = io.BytesIO()
                    imagen.save(buffer, format="JPEG", quality=85)
                encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
                mensajes[-1] = {"role": "user", "content": [
                    {"type": "input_text", "text": entrada},
                    {"type": "input_image", "image_url": "data:image/jpeg;base64," + encoded, "detail": "high"}]}
            salida_max = 2048  # incluye razonamiento, según max_output_tokens de Responses
            try:
                res = requests.post(self.OPENAI_URL,
                    headers={"Authorization": f"Bearer {self.openai_key}", "Content-Type": "application/json"},
                    json={"model": modelo, "instructions": self.personalidad, "input": mensajes,
                          "reasoning": {"effort": "low"}, "max_output_tokens": salida_max,
                          "store": False, "service_tier": "default"}, timeout=90)
            except requests.exceptions.RequestException as e:
                # No se reintenta una llamada ambigua que pudo haberse cobrado.
                raise SinConexion("OpenAI no confirmó la respuesta; se usará el respaldo.", "openai") from e
            if res.status_code != 200:
                if res.status_code in (401, 403):
                    raise SinCredenciales("OpenAI rechazó la clave.", "openai")
                if res.status_code == 429:
                    try:
                        code = res.json().get("error", {}).get("code", "")
                    except (ValueError, AttributeError, TypeError):
                        code = ""
                    if code in {"insufficient_quota", "credit_balance_exhausted",
                                "organization_spend_limit_exceeded", "project_spend_limit_exceeded",
                                "organization_usage_limit_exceeded", "billing_hard_limit_reached"}:
                        self._openai_cuota_hasta = time.monotonic() + self.CUARENTENA_LIMITE
                        self.motivo_enrutamiento = "cuota de OpenAI"
                        raise CuotaOpenAI("OpenAI informó saldo agotado o límite externo; responde Gemini.", "openai")
                    raise ErrorProveedor("OpenAI limitado temporalmente; se usará el respaldo sin reintentar.", "openai")
                raise ErrorProveedor(f"OpenAI HTTP {res.status_code}.", "openai")
            try:
                data = res.json()
                texto = "\n".join(part["text"] for item in data.get("output", [])
                                  if item.get("type") == "message"
                                  for part in item.get("content", [])
                                  if part.get("type") == "output_text" and isinstance(part.get("text"), str)).strip()
                if not texto:
                    raise ValueError("sin texto de salida")
            except (ValueError, TypeError, AttributeError, KeyError) as e:
                raise ErrorProveedor("OpenAI devolvió una respuesta sin texto válido.", "openai") from e
            if self._ajuste("save_history", True):
                self._historial_openai = (historial + [{"role": "user", "content": prompt[:6000]},
                    {"role": "assistant", "content": texto[:6000]}])[-8:]
            self.ultimo_proveedor = "openai"
            return texto

    @staticmethod
    def _tarea_sencilla(prompt):
        # Lista deliberadamente estrecha. La longitud sola no mide dificultad.
        texto = prompt.strip().lower().strip("¡!¿?. ")
        return texto in {"hola", "buenos días", "buenas tardes", "buenas noches", "gracias", "muchas gracias", "adiós"}

    # ==========================================================
    # 🖥️ PROVEEDOR 3: OLLAMA (local, sin internet)
    # ==========================================================
    def query_ollama(self, prompt: str, model: str = None) -> str:
        """Se conecta al hardware local (Ollama) inyectando la memoria a largo plazo."""
        modelo = model or self.ollama_model
        prompt_enriquecido = self._enriquecer_con_memoria(prompt)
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
        Punto de entrada único. Decide a qué cerebro enviar la petición.

        Devuelve el texto de la respuesta. Si no hay forma de contestar,
        lanza un ErrorLLM del tipo que corresponda: quien llame decide qué
        hacer, en vez de tener que mirar si el texto empieza por "[Error".

        La cadena de respaldo ya no es "prueba con el siguiente a ver":
        cada tipo de fallo dicta una reacción distinta.
        """
        elegido = (provider or self.default_provider or "gemini_cli").lower()
        if elegido not in self.CADENA_RESPALDO:
            raise ErrorProveedor(f"Proveedor eliminado o desconocido: {elegido}", elegido)
        self.motivo_enrutamiento = "principal"
        if elegido == "openai" and time.monotonic() < getattr(self, "_openai_cuota_hasta", 0):
            elegido, model, con_respaldo = "gemini", None, True
            self.motivo_enrutamiento = "cuota de OpenAI"
        elif elegido == "openai" and self._ajuste("gemini_simple", True):
            sencilla = self._tarea_sencilla(prompt) or (
                tarea in {"simple", "traduccion", "reescritura", "formato", "resumen_breve"}
                and len(prompt) <= 6000)
            if sencilla:
                elegido, model = "gemini", None
                self.motivo_enrutamiento = "tarea sencilla"

        orden = [elegido]
        if con_respaldo:
            if elegido in ("gemini_cli", "agy_cli"):
                cadena = getattr(self, "CADENA_CLI", ["gemini_cli", "agy_cli", "ollama"])
            elif self.motivo_enrutamiento in ("cuota de OpenAI", "tarea sencilla"):
                cadena = ["gemini", "ollama"]
            else:
                cadena = getattr(self, "CADENA_API", ["openai", "gemini", "ollama"])
            orden += [p for p in cadena if p != elegido]

        ultimo_error = None
        limitados = []   # proveedores de nube que dieron límite en esta llamada

        for candidato in orden:
            if not self.proveedor_disponible(candidato):
                continue

            # A punto de bajar de la nube a lo local con algún proveedor de
            # nube limitado. Ese salto es el más caro de toda la cadena: se
            # pasa de un modelo de decenas de miles de millones de
            # parámetros a uno de tres, que obedece la personalidad a medias
            # y se nota en cada frase. Y muchos límites duran segundos: los
            # proveedores pueden devolver límites temporales de cuota.
            # Vale más callar unos segundos que responder peor.
            if candidato in self.PROVEEDORES_LOCALES and limitados:
                rescate = self._reintentar_limitados(limitados, prompt, model, elegido)
                limitados = []  # ya se intentó; no repetirlo con otro local
                if rescate is not None:
                    return rescate

            try:
                # El modelo pedido pertenece al proveedor original; a los
                # alternativos se les deja elegir el suyo.
                respuesta = self._despachar(
                    candidato, prompt, model if candidato == elegido else None)
                self.ultimo_proveedor = candidato
                return respuesta

            except CanceladoPorUsuario:
                # Si el usuario canceló la orden, nunca se intenta un respaldo.
                raise

            except CuotaOpenAI as e:
                ultimo_error = e
                for respaldo in ("gemini", "ollama"):
                    if respaldo not in orden:
                        orden.append(respaldo)
                print("[LLM ROUTER] Límite externo de OpenAI: responde el respaldo.")

            except SinCredenciales as e:
                # Sin clave no hay nada que reintentar: al siguiente, y sin
                # gastar una llamada de red.
                ultimo_error = e
                print(f"[LLM ROUTER] 🔑 '{candidato}' sin credenciales. Siguiente...")

            except SinConexion as e:
                ultimo_error = e
                if candidato not in self.PROVEEDORES_LOCALES:
                    print(f"[LLM ROUTER] 📡 No pude conectar con '{candidato}'. Siguiente...")
                else:
                    print(f"[LLM ROUTER] 🔌 '{candidato}' no está levantado.")

            except LimiteExcedido as e:
                ultimo_error = e
                if candidato not in self.PROVEEDORES_LOCALES:
                    limitados.append(e)
                print(f"[LLM ROUTER] ⏳ '{candidato}' con la cuota agotada. Siguiente...")

            except ErrorProveedor as e:
                ultimo_error = e
                print(f"[LLM ROUTER] ⚠️ '{candidato}' falló: {e}")

        # Si lo único que pasó fue un límite de cuota y no había a quién
        # recurrir, esperar y reintentar una vez sí tiene sentido. Es el
        # único caso: en los demás, insistir da el mismo resultado.
        if isinstance(ultimo_error, LimiteExcedido):
            reintento = self._reintentar_limitados([ultimo_error], prompt, model, elegido)
            if reintento is not None:
                return reintento

        if ultimo_error:
            raise ultimo_error

        # Ni siquiera se llegó a intentar: ninguno de los candidatos estaba
        # configurado. Se dice cuáles se miraron, que si no el usuario no
        # sabe si el problema es la clave, el proveedor elegido o Ollama.
        raise SinCredenciales(
            f"Ninguno de estos proveedores está configurado: {', '.join(orden)}. "
            f"Añade una clave en el Panel de Control o levanta Ollama.")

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
        for error in errores:
            proveedor = error.proveedor
            if time.monotonic() < self._limitados_hasta.get(proveedor, 0):
                # Ya se comprobó hace poco que su límite no era pasajero.
                continue

            espera = min(error.espera or 3, self.ESPERA_MAXIMA)
            print(f"[LLM ROUTER] ⏳ Reintentando '{proveedor}' en {espera}s...")
            time.sleep(espera)
            try:
                modelo_reintento = model if proveedor == proveedor_original else None
                respuesta = self._despachar(proveedor, prompt, modelo_reintento)
                self.ultimo_proveedor = proveedor
                self._limitados_hasta.pop(proveedor, None)
                return respuesta
            except ErrorLLM as e:
                self._limitados_hasta[proveedor] = (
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
        p = provider.lower()
        if p == "gemini_cli":
            respuesta = self.query_gemini_cli(prompt, model)
        elif p == "agy_cli":
            respuesta = self.query_agy_cli(prompt, model)
        elif p == "gemini":
            respuesta = self.query_gemini(prompt, model)
        elif p == "openai":
            respuesta = self.query_openai(prompt, model)
        elif p == "ollama":
            respuesta = self.query_ollama(prompt, model)
        else:
            raise ErrorProveedor(f"Proveedor desconocido: {provider}", provider)
        return self._quitar_presentacion(respuesta)
