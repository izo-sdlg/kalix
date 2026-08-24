import os
import re
import time

import requests
from dotenv import load_dotenv
from kalix_memory import MemoryBank  # <--- El Hipocampo

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
import kalix_personalidades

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

        OpenRouter y Ollama no necesitan nada más: mandan el prompt de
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
        if self.default_model.startswith("gemini"):
            return self.default_model
        return "gemini-2.5-flash"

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
            modelo_vision = self._modelo_gemini()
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
        mensajes = [{"role": "system", "content": self.personalidad}]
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

    @staticmethod
    def _es_gratuito(modelo):
        """
        ¿Este modelo de OpenRouter cuesta cero?

        Se mira el PRECIO, no el sufijo ":free" del identificador. El
        sufijo es una convención de nombres: hoy acierta, pero el día que
        OpenRouter renombre algo, filtrar por texto deja fuera modelos
        gratis o -peor- cuela uno de pago en una lista que promete que no
        lo es. El precio es el dato que de verdad responde la pregunta.

        Los precios llegan como cadenas ("0", "0.0000002"). Si el campo
        falta o no es un número, se considera de pago: ante la duda, no
        se promete gratis.
        """
        precios = modelo.get("pricing") or {}
        try:
            return all(float(precios[concepto]) == 0
                       for concepto in ("prompt", "completion"))
        except (KeyError, TypeError, ValueError):
            return False

    @staticmethod
    def _responde_con_texto(modelo):
        """
        ¿Sirve como cerebro de KALIX, o produce otra cosa?

        Hace falta porque el precio no basta para distinguirlos: los
        modelos de música de Google (lyria) declaran prompt y completion a
        cero -se cobran por segundo de audio, no por token- y se colaban en
        la lista de gratuitos. Ofrecer un generador de música como cerebro
        es una trampa: se elige, y falla en la primera pregunta.

        Se exige que la salida sea SOLO texto. Un modelo que además emite
        audio o imágenes puede funcionar, pero el router no sabe qué hacer
        con eso y no es lo que se está eligiendo aquí.
        """
        arquitectura = modelo.get("architecture") or {}
        salidas = arquitectura.get("output_modalities")
        if not salidas:
            return True  # sin dato: no se descarta a ciegas
        return list(salidas) == ["text"]

    def listar_modelos_openrouter(self, solo_gratuitos=False):
        """
        Devuelve los IDs de modelos de OpenRouter (para el Panel de Control).

        No exige clave a propósito: el catálogo es público, y poder mirar
        qué modelos gratuitos hay ANTES de darse de alta es justo lo que
        se necesita para decidir si merece la pena hacerlo.
        """
        cabeceras = ({"Authorization": f"Bearer {self.openrouter_key}"}
                     if self.openrouter_key else {})
        try:
            res = requests.get(
                "https://openrouter.ai/api/v1/models",
                headers=cabeceras,
                timeout=15,
            )
            if res.status_code != 200:
                return []
            modelos = res.json().get("data", [])
        except Exception:
            return []

        if solo_gratuitos:
            modelos = [m for m in modelos
                       if self._es_gratuito(m) and self._responde_con_texto(m)]
        return sorted(m.get("id", "") for m in modelos if m.get("id"))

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
        limitados = []   # proveedores de nube que dieron límite en esta llamada

        for candidato in orden:
            if sin_red and candidato not in self.PROVEEDORES_LOCALES:
                # No hay internet: los demás de nube van a tardar un timeout
                # entero para decir lo mismo. Se salta directo a lo local.
                continue
            if not self.proveedor_disponible(candidato):
                continue

            # A punto de bajar de la nube a lo local con algún proveedor de
            # nube limitado. Ese salto es el más caro de toda la cadena: se
            # pasa de un modelo de decenas de miles de millones de
            # parámetros a uno de tres, que obedece la personalidad a medias
            # y se nota en cada frase. Y muchos límites duran segundos: los
            # modelos gratuitos de OpenRouter comparten pozo entre todos sus
            # usuarios y devuelven "temporarily rate-limited, retry shortly".
            # Vale más callar unos segundos que responder peor.
            if candidato in self.PROVEEDORES_LOCALES and limitados:
                rescate = self._reintentar_limitados(limitados, prompt, model)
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
            reintento = self._reintentar_limitados([ultimo_error], prompt, model)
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

    def _reintentar_limitados(self, errores, prompt, model):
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
                respuesta = self._despachar(proveedor, prompt, model)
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
        if p == "gemini":
            respuesta = self.query_gemini(prompt, model)
        elif p == "openrouter":
            respuesta = self.query_openrouter(prompt, model)
        elif p == "ollama":
            respuesta = self.query_ollama(prompt, model)
        else:
            raise ErrorProveedor(f"Proveedor desconocido: {provider}", provider)
        return self._quitar_presentacion(respuesta)
