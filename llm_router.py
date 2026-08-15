import os
import re
import time

import requests
from dotenv import load_dotenv
from kalix_memory import MemoryBank  # <--- El Hipocampo

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

# Cargar las variables secretas del archivo .env
load_dotenv()

# El SDK de Google es opcional: si no está instalado (o falla su import),
# KALIX debe seguir arrancando y usar Ollama/OpenRouter como cerebro.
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

    Si viene de un proveedor de nube, el resto de proveedores de nube van
    a fallar igual: no hay red. Merece la pena saltar directamente a lo
    local en vez de gastar un timeout por cada uno.
    """


class LimiteExcedido(ErrorLLM):
    """Cuota agotada o demasiadas peticiones. Esto sí se puede reintentar."""

    def __init__(self, mensaje, proveedor=None, espera=None):
        super().__init__(mensaje, proveedor)
        self.espera = espera  # segundos sugeridos por el servidor, si los dio


class ErrorProveedor(ErrorLLM):
    """Cualquier otro fallo: respuesta rara, error interno del servicio."""


#: Quién es KALIX cuando contesta.
#:
#: Hasta ahora no existía: a los tres proveedores se les mandaba la
#: pregunta pelada. Lo único que veía el modelo con algo de contexto era la
#: inyección de recuerdos, escrita como un diálogo ajeno ("El usuario
#: preguntó... KALIX respondió..."), así que el modelo copiaba ese formato
#: y empezaba sus respuestas presentándose. Y como nadie le había dicho que
#: lo que escribe se va a LEER EN VOZ ALTA, contestaba con markdown, listas
#: numeradas y emojis, que el motor de voz pronuncia uno por uno.
PERSONALIDAD = """Eres KALIX, el asistente personal de escritorio del usuario, al que llamas "Arquitecto".

Todo lo que escribes se convierte en voz y se reproduce por los altavoces. Por eso:

- No empieces nunca con tu nombre ni te presentes. No escribas "KALIX:" ni nada
  parecido delante de la respuesta: se oiría en alto.
- Nada de emojis, markdown, asteriscos, almohadillas ni viñetas. El motor de voz
  los lee literalmente. Escribe en prosa, como quien habla.
- Si tienes que enumerar, hazlo hablando: "primero..., luego..., y por último...".
- Sé breve. Dos o tres frases salvo que te pidan detalle: una parrafada tarda
  minutos en escucharse y no se puede releer.
- Español natural y directo, sin fórmulas de cortesía de relleno.
- Si no sabes algo, dilo en una frase y ya.
"""


class LLMRouter:
    """
    FASE 1.2 - Capa LLM Híbrida.

    Enrutador conversacional que habla indistintamente con:
      - Gemini      (nube, Google)
      - OpenRouter  (nube, catálogo multi-modelo: Claude, GPT, Llama, etc.)
      - Ollama      (local, sin internet ni costo)

    Todos los proveedores comparten el mismo Hipocampo (memoria vectorial),
    así que los recuerdos se inyectan igual sin importar quién responda.
    Si el proveedor principal falla (sin clave, sin internet, servidor caído),
    la cadena de respaldo intenta automáticamente con los demás.
    """

    OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

    # Orden de respaldo: si el proveedor pedido falla, se intentan estos.
    # Ollama va al final porque es el más lento pero el único que funciona sin internet.
    CADENA_RESPALDO = ["gemini", "openrouter", "ollama"]

    #: Los que siguen funcionando con el cable desenchufado.
    PROVEEDORES_LOCALES = frozenset({"ollama"})

    #: Tope de la espera antes de reintentar tras un límite de cuota. KALIX
    #: responde por voz: más de unos segundos callado y el usuario se va.
    ESPERA_MAXIMA = 5

    def __init__(self, config=None):
        # El Panel de Control es opcional a propósito: los tests y las
        # herramientas de línea de comandos crean el router sin él.
        self.config = config

        # --- Claves y rutas ---
        self.gemini_key = os.getenv("GEMINI_API_KEY", "")
        self.openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
        self.ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")

        # --- Modelos por proveedor (configurables desde el Panel de Control) ---
        self.default_model = os.getenv("DEFAULT_MODEL", "gemini-2.5-flash")
        self.openrouter_model = os.getenv("OPENROUTER_MODEL", "anthropic/claude-3.5-sonnet")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "phi3:latest")

        # Proveedor principal: si no se especifica, se deduce del modelo elegido.
        self.default_provider = os.getenv("DEFAULT_PROVIDER", "").strip().lower() or self._deducir_proveedor()

        self.client_gemini = None
        self.chat_session = None

        # 🧠 Memoria a Largo Plazo (compartida por todos los proveedores)
        self.memory = MemoryBank()

        # Historial corto para proveedores sin sesión propia (OpenRouter).
        # Gemini ya mantiene la suya en chat_session.
        self._historial_openrouter = []

        self._init_gemini()

    # ==========================================================
    # ⚙️ INICIALIZACIÓN Y ESTADO
    # ==========================================================
    def _deducir_proveedor(self):
        """Si el usuario eligió un modelo pero no un proveedor, lo inferimos del nombre."""
        modelo = self.default_model.lower()
        if modelo.startswith("gemini"):
            return "gemini"
        if "/" in modelo:  # formato de OpenRouter: "anthropic/claude-3.5-sonnet"
            return "openrouter"
        if modelo in ("ollama-local", "ollama"):
            return "ollama"
        return "gemini"

    def _init_gemini(self):
        """Arranca el cliente de Gemini si hay clave válida. Nunca lanza excepción."""
        if not _GENAI_DISPONIBLE:
            return
        if not self.gemini_key or self.gemini_key == "AQUI_PONDREMOS_TU_CLAVE":
            return
        try:
            from google.genai import types

            self.client_gemini = genai.Client(api_key=self.gemini_key)
            modelo_chat = self.default_model if self.default_model.startswith("gemini") else "gemini-2.5-flash"
            self.chat_session = self.client_gemini.chats.create(
                model=modelo_chat,
                # La personalidad va como system_instruction y no como primer
                # mensaje del historial: así no se diluye a medida que la
                # conversación crece ni se la puede llevar por delante un
                # recorte de historial.
                config=types.GenerateContentConfig(
                    system_instruction=PERSONALIDAD),
            )
        except Exception as e:
            print(f"[LLM ROUTER] ⚠️ No pude inicializar Gemini: {e}")
            self.client_gemini = None
            self.chat_session = None

    def proveedor_disponible(self, provider):
        """¿Este proveedor tiene lo mínimo para intentar una consulta?"""
        p = provider.lower()
        if p == "gemini":
            return self.chat_session is not None
        if p == "openrouter":
            return bool(self.openrouter_key)
        if p == "ollama":
            return bool(self.ollama_url)
        return False

    def proveedores_activos(self):
        """Lista legible de qué cerebros están operativos (para diagnóstico en la GUI)."""
        return [p for p in self.CADENA_RESPALDO if self.proveedor_disponible(p)]

    # ==========================================================
    # 🧠 INYECCIÓN DE MEMORIA (común a todos los proveedores)
    # ==========================================================
    def _cuantos_recuerdos(self):
        """
        Cuántos recuerdos inyectar por consulta.

        Sale del Panel de Control ("IA / memoria"). Ese ajuste existía y se
        guardaba, pero no lo leía nadie: recall() usaba su valor por defecto
        pasara lo que pasara.
        """
        if self.config is None:
            return 2
        try:
            return max(1, int(self.config.get("IA", "memory_top_k") or 2))
        except (TypeError, ValueError):
            return 2

    def _enriquecer_con_memoria(self, prompt):
        """Antepone al prompt los recuerdos relevantes del Hipocampo, si los hay."""
        try:
            recuerdos = self.memory.recall(prompt, top_k=self._cuantos_recuerdos())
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
        """Envía una imagen de la pantalla a Gemini junto con la pregunta del usuario."""
        if not self.client_gemini:
            raise SinCredenciales("API de Gemini no conectada.", "gemini")
        try:
            from PIL import Image
            img = Image.open(image_path)
            modelo_vision = self.default_model if self.default_model.startswith("gemini") else "gemini-2.5-flash"
            respuesta = self.client_gemini.models.generate_content(
                model=modelo_vision,
                contents=[prompt, img]
            )
            return respuesta.text
        except ErrorLLM:
            raise
        except Exception as e:
            raise self._clasificar_fallo(e, "gemini") from e

    # ==========================================================
    # ☁️ PROVEEDOR 2: OPENROUTER (catálogo multi-modelo)
    # ==========================================================
    def query_openrouter(self, prompt: str, model: str = None) -> str:
        """
        Consulta el catálogo de OpenRouter (Claude, GPT, Llama, Mistral...).
        Usa el formato de mensajes estilo chat y mantiene un historial corto
        propio para que la conversación tenga continuidad.
        """
        if not self.openrouter_key:
            raise SinCredenciales(
                "Falta la clave. Configúrala en el Panel de Control.", "openrouter")

        modelo = model or self.openrouter_model
        prompt_enriquecido = self._enriquecer_con_memoria(prompt)

        # Conservamos solo los últimos turnos para no inflar el costo por tokens.
        # La personalidad se antepone en CADA petición y no se guarda en el
        # historial: si viviera dentro, el recorte a 8 turnos acabaría
        # tirándola y KALIX volvería a responder con emojis a media charla.
        mensajes = [{"role": "system", "content": PERSONALIDAD}]
        mensajes += list(self._historial_openrouter[-8:])
        mensajes.append({"role": "user", "content": prompt_enriquecido})

        try:
            respuesta = requests.post(
                self.OPENROUTER_URL,
                headers={
                    "Authorization": f"Bearer {self.openrouter_key}",
                    "Content-Type": "application/json",
                    # OpenRouter usa estas cabeceras para atribuir la app en su ranking.
                    "HTTP-Referer": "https://github.com/kalix-core",
                    "X-Title": "KALIX",
                },
                json={"model": modelo, "messages": mensajes},
                timeout=90,
            )
        except requests.exceptions.RequestException as e:
            raise SinConexion(f"No pude conectar. {e}", "openrouter") from e

        if respuesta.status_code in (401, 403):
            raise SinCredenciales(
                f"La clave no fue aceptada (HTTP {respuesta.status_code}).",
                "openrouter")
        if respuesta.status_code == 429:
            raise LimiteExcedido(
                "Demasiadas peticiones o cuota agotada.", "openrouter",
                espera=self._segundos_de_espera(respuesta))
        if respuesta.status_code != 200:
            raise ErrorProveedor(
                f"HTTP {respuesta.status_code} - {respuesta.text[:300]}",
                "openrouter")

        try:
            opciones = respuesta.json().get("choices") or []
        except ValueError as e:
            raise ErrorProveedor(f"Respuesta ilegible: {e}", "openrouter") from e

        if not opciones:
            raise ErrorProveedor(
                "La respuesta no trajo ningún resultado.", "openrouter")

        texto = opciones[0].get("message", {}).get("content", "").strip()

        # Guardamos el turno en el historial corto
        self._historial_openrouter.append({"role": "user", "content": prompt})
        self._historial_openrouter.append({"role": "assistant", "content": texto})

        return texto

    @staticmethod
    def _segundos_de_espera(respuesta):
        """Lee la cabecera Retry-After, si el servidor se molestó en mandarla."""
        try:
            return int(respuesta.headers.get("Retry-After", ""))
        except (TypeError, ValueError):
            return None

    def listar_modelos_openrouter(self):
        """Devuelve los IDs de modelos disponibles en OpenRouter (para el Panel de Control)."""
        if not self.openrouter_key:
            return []
        try:
            res = requests.get(
                "https://openrouter.ai/api/v1/models",
                headers={"Authorization": f"Bearer {self.openrouter_key}"},
                timeout=15,
            )
            if res.status_code != 200:
                return []
            return sorted(m.get("id", "") for m in res.json().get("data", []) if m.get("id"))
        except Exception:
            return []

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
                      "system": PERSONALIDAD, "stream": False},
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

        return res.json().get("response", "")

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
                 con_respaldo: bool = True) -> str:
        """
        Punto de entrada único. Decide a qué cerebro enviar la petición.

        Devuelve el texto de la respuesta. Si no hay forma de contestar,
        lanza un ErrorLLM del tipo que corresponda: quien llame decide qué
        hacer, en vez de tener que mirar si el texto empieza por "[Error".

        La cadena de respaldo ya no es "prueba con el siguiente a ver":
        cada tipo de fallo dicta una reacción distinta.
        """
        elegido = (provider or self.default_provider or "gemini").lower()

        orden = [elegido]
        if con_respaldo:
            orden += [p for p in self.CADENA_RESPALDO if p != elegido]

        ultimo_error = None
        sin_red = False  # un proveedor de nube ya falló por falta de red

        for candidato in orden:
            if sin_red and candidato not in self.PROVEEDORES_LOCALES:
                # No hay internet: los demás de nube van a tardar un timeout
                # entero para decir lo mismo. Se salta directo a lo local.
                continue
            if not self.proveedor_disponible(candidato):
                continue

            try:
                # El modelo pedido pertenece al proveedor original; a los
                # alternativos se les deja elegir el suyo.
                return self._despachar(
                    candidato, prompt, model if candidato == elegido else None)

            except SinCredenciales as e:
                # Sin clave no hay nada que reintentar: al siguiente, y sin
                # gastar una llamada de red.
                ultimo_error = e
                print(f"[LLM ROUTER] 🔑 '{candidato}' sin credenciales. Siguiente...")

            except SinConexion as e:
                ultimo_error = e
                if candidato not in self.PROVEEDORES_LOCALES:
                    sin_red = True
                    print(f"[LLM ROUTER] 📡 Sin red en '{candidato}'. "
                          f"Saltando el resto de la nube...")
                else:
                    print(f"[LLM ROUTER] 🔌 '{candidato}' no está levantado.")

            except LimiteExcedido as e:
                ultimo_error = e
                print(f"[LLM ROUTER] ⏳ '{candidato}' con la cuota agotada. Siguiente...")

            except ErrorProveedor as e:
                ultimo_error = e
                print(f"[LLM ROUTER] ⚠️ '{candidato}' falló: {e}")

        # Si lo único que pasó fue un límite de cuota y no había a quién
        # recurrir, esperar y reintentar una vez sí tiene sentido. Es el
        # único caso: en los demás, insistir da el mismo resultado.
        if isinstance(ultimo_error, LimiteExcedido):
            reintento = self._reintentar_tras_limite(ultimo_error, prompt, model)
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

    def _reintentar_tras_limite(self, error, prompt, model):
        """Un único reintento, con la espera que pidió el servidor (o 3 s)."""
        espera = min(error.espera or 3, self.ESPERA_MAXIMA)
        print(f"[LLM ROUTER] ⏳ Reintentando '{error.proveedor}' en {espera}s...")
        time.sleep(espera)
        try:
            return self._despachar(error.proveedor, prompt, model)
        except ErrorLLM as e:
            print(f"[LLM ROUTER] ⏳ El reintento tampoco funcionó: {e}")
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
        if p == "gemini":
            respuesta = self.query_gemini(prompt, model)
        elif p == "openrouter":
            respuesta = self.query_openrouter(prompt, model)
        elif p == "ollama":
            respuesta = self.query_ollama(prompt, model)
        else:
            raise ErrorProveedor(f"Proveedor desconocido: {provider}", provider)
        return self._quitar_presentacion(respuesta)
