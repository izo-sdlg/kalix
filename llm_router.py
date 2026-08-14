import os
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

    def __init__(self):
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
            self.client_gemini = genai.Client(api_key=self.gemini_key)
            modelo_chat = self.default_model if self.default_model.startswith("gemini") else "gemini-2.5-flash"
            self.chat_session = self.client_gemini.chats.create(model=modelo_chat)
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
    def _enriquecer_con_memoria(self, prompt):
        """Antepone al prompt los recuerdos relevantes del Hipocampo, si los hay."""
        try:
            recuerdos = self.memory.recall(prompt)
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
    def query_gemini(self, prompt: str, model: str = None) -> str:
        if not self.chat_session:
            return "[Error]: Clave de API de Gemini no configurada o sesión no iniciada."
        try:
            response = self.chat_session.send_message(self._enriquecer_con_memoria(prompt))
            return response.text
        except Exception as e:
            return f"[Error al consultar Gemini]: {str(e)}"

    def query_vision(self, prompt: str, image_path: str) -> str:
        """Envía una imagen de la pantalla a Gemini junto con la pregunta del usuario."""
        if not self.client_gemini:
            return "[Error]: API de Gemini no conectada."
        try:
            from PIL import Image
            img = Image.open(image_path)
            modelo_vision = self.default_model if self.default_model.startswith("gemini") else "gemini-2.5-flash"
            response = self.client_gemini.models.generate_content(
                model=modelo_vision,
                contents=[prompt, img]
            )
            return response.text
        except Exception as e:
            return f"[Error en procesamiento visual]: {str(e)}"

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
            return "[Error]: Falta la clave de OpenRouter. Configúrala en el Panel de Control."

        modelo = model or self.openrouter_model
        prompt_enriquecido = self._enriquecer_con_memoria(prompt)

        # Conservamos solo los últimos turnos para no inflar el costo por tokens.
        mensajes = list(self._historial_openrouter[-8:])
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

            if respuesta.status_code != 200:
                detalle = respuesta.text[:300]
                return f"[Error en OpenRouter]: HTTP {respuesta.status_code} - {detalle}"

            data = respuesta.json()
            opciones = data.get("choices") or []
            if not opciones:
                return "[Error en OpenRouter]: la respuesta no trajo ningún resultado."

            texto = opciones[0].get("message", {}).get("content", "").strip()

            # Guardamos el turno en el historial corto
            self._historial_openrouter.append({"role": "user", "content": prompt})
            self._historial_openrouter.append({"role": "assistant", "content": texto})

            return texto

        except requests.exceptions.RequestException as e:
            return f"[Error]: No pude conectar con OpenRouter. Detalle: {str(e)}"
        except Exception as e:
            return f"[Error en OpenRouter]: {str(e)}"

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
        try:
            modelo = model or self.ollama_model
            prompt_enriquecido = self._enriquecer_con_memoria(prompt)

            base_url = self.ollama_url.rstrip("/")
            payload = {"model": modelo, "prompt": prompt_enriquecido, "stream": False}

            res = requests.post(f"{base_url}/api/generate", json=payload, timeout=120)

            if res.status_code == 200:
                return res.json().get("response", "")

            return f"[Error en Ollama local]: HTTP {res.status_code} - Detalle: {res.text[:200]}"

        except requests.exceptions.RequestException as e:
            return f"[Error]: No se pudo conectar a Ollama. Detalle: {str(e)}"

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
    def generate(self, prompt: str, provider: str = None, model: str = None, con_respaldo: bool = True) -> str:
        """
        Punto de entrada único. Decide a qué cerebro enviar la petición.

        provider=None usa el proveedor configurado por el usuario.
        Si la respuesta del proveedor elegido es un error y con_respaldo=True,
        reintenta automáticamente con los demás proveedores disponibles, para
        que KALIX nunca se quede mudo por una clave vencida o un corte de red.
        """
        elegido = (provider or self.default_provider or "gemini").lower()

        respuesta = self._despachar(elegido, prompt, model)
        if not con_respaldo or not self._es_error(respuesta):
            return respuesta

        # --- Cadena de respaldo ---
        for alternativo in self.CADENA_RESPALDO:
            if alternativo == elegido or not self.proveedor_disponible(alternativo):
                continue
            print(f"[LLM ROUTER] 🔁 '{elegido}' falló. Reintentando con '{alternativo}'...")
            # El modelo pedido pertenece al proveedor original, no lo arrastramos.
            alterna = self._despachar(alternativo, prompt, None)
            if not self._es_error(alterna):
                return alterna

        return respuesta  # Todos fallaron: devolvemos el error original

    def _despachar(self, provider, prompt, model):
        p = provider.lower()
        if p == "gemini":
            return self.query_gemini(prompt, model)
        if p == "openrouter":
            return self.query_openrouter(prompt, model)
        if p == "ollama":
            return self.query_ollama(prompt, model)
        return f"Proveedor desconocido: {provider}"

    @staticmethod
    def _es_error(respuesta):
        """Los proveedores devuelven los fallos como texto '[Error...]' en vez de excepciones."""
        return not respuesta or respuesta.strip().startswith("[Error")
