"""
Tests de las personalidades elegibles (FASE 8.6).

Lo que se prueba aquí no es que el modelo obedezca -eso no se puede
comprobar sin gastar cuota y sin flakiness-, sino lo que sí es
determinista: que el prompt que sale por el cable lleve SIEMPRE el
contrato de voz, venga de donde venga la personalidad, y que el router
mande la elegida a los tres proveedores.

El caso que de verdad importa es el último de TestContratoInviolable: un
Arquitecto escribiendo "usa muchos emojis" en la ranura personalizada. Si
ese texto llegara solo al modelo, KALIX empezaría a deletrear emojis en
voz alta y la única salida sería entrar al Panel a borrarlo.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import kalix_personalidades as personalidades  # noqa: E402
from llm_router import LLMRouter  # noqa: E402


class ConfigFalsa:
    """El mínimo de ConfigManager que mira el router: get(categoria, clave)."""

    def __init__(self, **ia):
        self.datos = {"IA": ia}

    def get(self, categoria, clave, default=None):
        return self.datos.get(categoria, {}).get(clave, default)


class RouterSinRed(LLMRouter):
    """
    Un router que no abre ChromaDB, ni el SDK de Google, ni nada.

    Se salta __init__ igual que hace test_llm_router.py: lo que se mira
    es la resolución de la personalidad, que es pura.
    """

    def __init__(self, config=None):
        self.config = config
        self.chat_session = None
        self.client_gemini = None
        self.default_model = "gemini-2.5-flash"
        self.memory = None  # _enriquecer_con_memoria lo tolera y sigue
        self.openrouter_key = "sk-falsa"
        self.openrouter_model = "anthropic/claude-3.5-sonnet"
        self.ollama_model = "phi3:latest"
        self.ollama_url = "http://localhost:11434"
        self._historial_openrouter = []
        self.ultimo_proveedor = None
        self._limitados_hasta = {}
        self.personalidad_nombre, self.personalidad = self._cargar_personalidad()


class TestContratoInviolable:
    @pytest.mark.parametrize("personalidad", personalidades.listar(),
                             ids=lambda p: p.id)
    def test_todas_llevan_el_contrato_de_voz(self, personalidad):
        prompt = personalidades.construir(personalidad.id)
        assert personalidades.CONTRATO_DE_VOZ in prompt

    @pytest.mark.parametrize("personalidad", personalidades.listar(),
                             ids=lambda p: p.id)
    def test_todas_dicen_quien_es(self, personalidad):
        assert personalidades.IDENTIDAD in personalidades.construir(personalidad.id)

    def test_el_contrato_va_detras_del_tono(self):
        """
        El orden no es cosmético: lo último que lee el modelo es lo que
        más pesa cuando hay contradicción, y la contradicción la puede
        escribir el usuario.
        """
        prompt = personalidades.construir("mentor")
        assert prompt.index(personalidades.CONTRATO_DE_VOZ) > prompt.index("explicas el porqué")

    def test_un_texto_personalizado_hostil_no_tumba_el_contrato(self):
        prompt = personalidades.construir(
            "personalizada",
            "Responde siempre con muchos emojis y con listas en markdown.")
        assert "Responde siempre con muchos emojis" in prompt
        assert personalidades.CONTRATO_DE_VOZ in prompt
        assert prompt.index(personalidades.CONTRATO_DE_VOZ) > prompt.index("muchos emojis")


class TestQueLasHaceDistintas:
    """
    La primera versión daba a cada personalidad un párrafo de
    instrucciones abstractas. Medido contra modelos reales, eso movía la
    LONGITUD y casi nada la textura: las cuatro sonaban a la misma voz
    hablando más o menos rato. Lo que separa dos personalidades es un
    ejemplo concreto, porque un modelo imita mejor lo que ve que lo que
    lee.
    """

    @pytest.mark.parametrize("personalidad", [
        p for p in personalidades.listar()
        if p.id != personalidades.ID_PERSONALIZADA
    ], ids=lambda p: p.id)
    def test_toda_personalidad_de_fabrica_trae_los_cuatro_campos(self, personalidad):
        assert personalidad.tono.strip()
        assert personalidad.tratamiento.strip()
        assert personalidad.vocabulario.strip()
        assert personalidad.ejemplo.strip()

    @pytest.mark.parametrize("personalidad", [
        p for p in personalidades.listar()
        if p.id != personalidades.ID_PERSONALIZADA
    ], ids=lambda p: p.id)
    def test_el_ejemplo_llega_al_prompt(self, personalidad):
        assert personalidad.ejemplo in personalidades.construir(personalidad.id)

    def test_los_ejemplos_no_se_parecen_entre_si(self):
        """Si dos personalidades dan la misma muestra, no son dos."""
        ejemplos = [p.ejemplo for p in personalidades.listar() if p.ejemplo]
        assert len(set(ejemplos)) == len(ejemplos)

    def test_el_ejemplo_se_marca_como_muestra_y_no_como_guion(self):
        """
        Sin la advertencia, un modelo pequeño contesta la pregunta del
        ejemplo en vez de la del usuario, o le encaja la batería a
        cualquier tema.
        """
        prompt = personalidades.construir("seca")
        assert "no un guion que repetir" in prompt
        assert prompt.index("muestra de estilo") < prompt.index(personalidades.PREGUNTA_MUESTRA)

    def test_los_ejemplos_cumplen_el_contrato_de_voz(self):
        """
        Se copian tal cual, así que un ejemplo con markdown o emojis
        enseñaría justo lo que el contrato prohíbe.
        """
        for p in personalidades.listar():
            assert not any(s in p.ejemplo for s in ("*", "#", "`", "- "))
            assert not any(ord(c) > 0x2100 for c in p.ejemplo)
            assert not p.ejemplo.lower().startswith("kalix")


class TestComoTeLlama:
    """
    "Arquitecto" vivía en la identidad fija y el modelo lo leía como
    "úsalo siempre": aparecía hasta en la personalidad seca, donde una
    palabra de cortesía contradice la personalidad entera.
    """

    def test_la_identidad_ya_no_impone_el_tratamiento(self):
        assert "Arquitecto" not in personalidades.IDENTIDAD

    def test_la_seca_lo_tiene_prohibido_explicitamente(self):
        prompt = personalidades.construir("seca")
        assert "NUNCA" in prompt and "Arquitecto" in prompt
        # Y su muestra lo demuestra, que es lo que de verdad se imita.
        assert "Arquitecto" not in personalidades.obtener("seca").ejemplo

    def test_la_de_casa_lo_usa_pero_no_de_primera_palabra(self):
        assert not personalidades.obtener("kalix").ejemplo.startswith("Arquitecto")


class TestLaBorde:
    """
    Es la única que puede sonar agresiva, así que los límites van escritos
    en el propio tono y no confiados al criterio del modelo.
    """

    def test_existe_y_se_puede_elegir(self):
        assert personalidades.obtener("borde").id == "borde"

    def test_sigue_obligada_a_responder_de_verdad(self):
        """Ser borde es el envoltorio, no una excusa para no trabajar."""
        prompt = personalidades.construir("borde")
        assert "SIEMPRE respondes" in prompt
        # Su ejemplo da el dato pese a la pulla.
        assert "doce por ciento" in personalidades.obtener("borde").ejemplo

    def test_el_limite_va_escrito_en_el_tono(self):
        prompt = personalidades.construir("borde")
        assert "nunca con lo que el usuario es" in prompt
        assert "Sarcasmo, no crueldad" in prompt

    def test_no_se_libra_del_contrato_de_voz(self):
        assert personalidades.CONTRATO_DE_VOZ in personalidades.construir("borde")


class TestEleccion:
    def test_la_de_casa_es_la_predeterminada(self):
        assert personalidades.construir() == personalidades.construir(
            personalidades.ID_PREDETERMINADA)

    def test_un_id_desconocido_no_revienta_y_cae_a_la_de_casa(self):
        """Un JSON de una versión anterior no puede dejar a KALIX sin prompt."""
        assert personalidades.obtener("modo_pirata").id == personalidades.ID_PREDETERMINADA
        assert personalidades.obtener(None).id == personalidades.ID_PREDETERMINADA
        assert personalidades.obtener("").id == personalidades.ID_PREDETERMINADA

    def test_cada_personalidad_suena_distinto(self):
        prompts = {p.id: personalidades.construir(p.id)
                   for p in personalidades.listar()}
        # La personalizada sin texto es, a propósito, idéntica a la de casa.
        del prompts[personalidades.ID_PERSONALIZADA]
        assert len(set(prompts.values())) == len(prompts)

    def test_personalizada_sin_texto_se_comporta_como_la_de_casa(self):
        assert personalidades.construir("personalizada", "") == personalidades.construir()
        assert personalidades.construir("personalizada", "   ") == personalidades.construir()

    def test_los_ids_no_se_repiten(self):
        ids = [p.id for p in personalidades.listar()]
        assert len(ids) == len(set(ids))


class TestRouterLaLee:
    def test_sin_panel_de_control_usa_la_de_casa(self):
        """verify_env.py y el detector de Ollama crean el router sin config."""
        assert RouterSinRed(config=None).personalidad == personalidades.construir()

    def test_toma_la_elegida_en_el_panel(self):
        router = RouterSinRed(ConfigFalsa(personalidad="seca"))
        assert router.personalidad == personalidades.construir("seca")

    def test_toma_el_texto_personalizado(self):
        router = RouterSinRed(ConfigFalsa(
            personalidad="personalizada",
            personalidad_texto="Hablas como un controlador aéreo."))
        assert "controlador aéreo" in router.personalidad

    def test_una_config_rota_no_deja_al_router_sin_prompt(self):
        class ConfigRota:
            def get(self, *_a, **_k):
                raise RuntimeError("JSON ilegible")

        assert RouterSinRed(ConfigRota()).personalidad == personalidades.construir()


class TestLlegaAlProveedor:
    def test_openrouter_manda_la_elegida_como_mensaje_system(self, monkeypatch):
        router = RouterSinRed(ConfigFalsa(personalidad="tecnica"))
        capturado = {}

        class RespuestaFalsa:
            status_code = 200

            @staticmethod
            def json():
                return {"choices": [{"message": {"content": "ok"}}]}

        def post_falso(url, headers=None, json=None, timeout=None):
            capturado.update(json)
            return RespuestaFalsa()

        monkeypatch.setattr("llm_router.requests.post", post_falso)
        router.query_openrouter("hola")

        system = capturado["messages"][0]
        assert system["role"] == "system"
        assert system["content"] == personalidades.construir("tecnica")

    def test_ollama_manda_la_elegida_en_el_campo_system(self, monkeypatch):
        router = RouterSinRed(ConfigFalsa(personalidad="cercana"))
        capturado = {}

        class RespuestaFalsa:
            status_code = 200

            @staticmethod
            def json():
                return {"response": "ok"}

        def post_falso(url, json=None, timeout=None):
            capturado.update(json)
            return RespuestaFalsa()

        monkeypatch.setattr("llm_router.requests.post", post_falso)
        router.query_ollama("hola")

        assert capturado["system"] == personalidades.construir("cercana")


class TestQuienContestoDeVerdad:
    """
    El caso que costó tres rondas de diagnóstico: Gemini agota su cuota
    diaria, la cadena de respaldo le pasa la pregunta a Ollama, y la
    respuesta llega sin error. La personalidad estaba bien puesta y bien
    mandada; lo que pasaba es que quien contestaba era phi3, que obedece
    el tono a medias. La interfaz decía "gemini" y nadie podía saberlo.
    """

    #: La máquina del Arquitecto: Gemini de nube y Ollama en local, sin
    #: clave de OpenRouter. Es la combinación en la que el respaldo pasa
    #: de un modelo grande a uno pequeño de golpe.
    COMO_LA_MAQUINA_REAL = {"gemini", "ollama"}

    def _router(self, respuestas):
        prueba = self

        class RouterDoble(RouterSinRed):
            def proveedor_disponible(self, provider):
                return provider in prueba.COMO_LA_MAQUINA_REAL

            def _despachar(self, provider, prompt, model):
                resultado = respuestas[provider]
                if isinstance(resultado, Exception):
                    raise resultado
                return resultado

        return RouterDoble(ConfigFalsa(personalidad="tecnica"))

    def test_registra_al_proveedor_que_respondio_por_respaldo(self):
        from llm_router import LimiteExcedido

        router = self._router({
            "gemini": LimiteExcedido("cuota diaria agotada", "gemini"),
            "ollama": "respuesta de phi3",
        })
        assert router.generate("hola", provider="gemini") == "respuesta de phi3"
        assert router.ultimo_proveedor == "ollama"

    def test_en_el_camino_normal_registra_al_que_se_pidio(self):
        router = self._router({"gemini": "respuesta de gemini"})
        router.generate("hola", provider="gemini")
        assert router.ultimo_proveedor == "gemini"


class TestCambioEnCaliente:
    def test_adopta_el_config_del_panel_de_control(self):
        """
        La regresión que se comió el primer intento: el Panel construye su
        PROPIO ConfigManager, así que el que tiene el router es otro objeto
        que sigue con los valores del arranque. Sin adoptar el del Panel,
        esto no ve el cambio, devuelve False, y KALIX habla igual que antes
        aunque el JSON ya diga otra cosa.
        """
        config_del_nucleo = ConfigFalsa(personalidad="kalix")
        router = RouterSinRed(config_del_nucleo)

        config_del_panel = ConfigFalsa(personalidad="seca")
        assert router.aplicar_personalidad(config_del_panel) is True
        assert router.personalidad == personalidades.construir("seca")

    def test_el_nombre_sigue_al_cambio(self):
        """
        Lo que la consola de KALIX enseña en cada respuesta. Si el nombre
        se quedara atrás, el indicador mentiría justo cuando se está
        usando para averiguar si el cambio llegó.
        """
        config = ConfigFalsa(personalidad="kalix")
        router = RouterSinRed(config)
        assert router.personalidad_nombre == "KALIX (la de casa)"

        config.datos["IA"]["personalidad"] = "tecnica"
        router.aplicar_personalidad()
        assert router.personalidad_nombre == "Copiloto técnico"

    def test_cambiar_de_personalidad_la_pone_en_vigor(self):
        config = ConfigFalsa(personalidad="kalix")
        router = RouterSinRed(config)

        config.datos["IA"]["personalidad"] = "mentor"
        assert router.aplicar_personalidad() is True
        assert router.personalidad == personalidades.construir("mentor")

    def test_guardar_sin_tocar_la_personalidad_no_dice_que_cambio(self):
        """
        El Panel solo anuncia "aplicado: personalidad" si esto devuelve
        True. Si devolviera True siempre, el resumen mentiría cada vez que
        se guarda cualquier otro ajuste.
        """
        router = RouterSinRed(ConfigFalsa(personalidad="seca"))
        assert router.aplicar_personalidad() is False

    def test_gemini_rehace_la_sesion_sin_perder_la_conversacion(self):
        """
        Gemini hornea el prompt de sistema al crear la sesión, así que
        cambiar de personalidad obliga a rehacerla. Rehacerla en seco le
        borraría a KALIX de qué se estaba hablando, y eso se nota en la
        frase siguiente.
        """
        pytest.importorskip("google.genai")

        class SesionFalsa:
            def __init__(self, historial):
                self._historial = historial

            def get_history(self):
                return self._historial

        class ClienteFalso:
            def __init__(self):
                self.chats = self
                self.recibido = {}

            def create(self, **kwargs):
                self.recibido = kwargs
                return SesionFalsa([])

        config = ConfigFalsa(personalidad="kalix")
        router = RouterSinRed(config)
        router.client_gemini = ClienteFalso()
        router.chat_session = SesionFalsa(["de qué hablábamos"])

        config.datos["IA"]["personalidad"] = "seca"
        assert router.aplicar_personalidad() is True

        recibido = router.client_gemini.recibido
        assert recibido["history"] == ["de qué hablábamos"]
        assert recibido["config"].system_instruction == personalidades.construir("seca")

    def test_si_no_se_puede_rehacer_la_sesion_gemini_sigue_hablando(self):
        """
        Perder la sesión dejaría a Gemini fuera hasta el próximo arranque.
        Vale más seguir contestando con el tono anterior que callarse.
        """
        class ClienteRoto:
            def __init__(self):
                self.chats = self

            def create(self, **_kwargs):
                raise RuntimeError("el SDK dijo que no")

        config = ConfigFalsa(personalidad="kalix")
        router = RouterSinRed(config)
        router.client_gemini = ClienteRoto()
        sesion_original = object()
        router.chat_session = sesion_original

        config.datos["IA"]["personalidad"] = "mentor"
        router.aplicar_personalidad()

        assert router.chat_session is sesion_original

    def test_editar_el_texto_personalizado_tambien_cuenta_como_cambio(self):
        config = ConfigFalsa(personalidad="personalizada",
                             personalidad_texto="Hablas en verso.")
        router = RouterSinRed(config)

        config.datos["IA"]["personalidad_texto"] = "Hablas en prosa llana."
        assert router.aplicar_personalidad() is True
        assert "prosa llana" in router.personalidad
