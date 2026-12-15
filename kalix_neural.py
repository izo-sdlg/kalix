import contextlib
import os
import re
import sys
import queue
import threading
import time
from dataclasses import dataclass, field
import pyautogui
from PyQt6.QtCore import QThread, pyqtSignal

from voice_engine import VoiceEngine
from llm_router import (CanceladoPorUsuario, LLMRouter,
                        LimiteExcedido, SinConexion, SinCredenciales)
from system_controller import SystemController
from dev_agent import DevAgent
from file_reader import FileReader
from vision_engine import VisionEngine
from google_agent import GoogleAgent
from iot_controller import IoTController
from datetime import datetime
from kalix_database import KalixDatabase
from macro_engine import MacroEngine
from rgb_controller import RGBController
from file_controller import FileController
from inventory_manager import InventoryManager
from media_downloader import MediaDownloader
from file_processor import FileProcessor
from autopilot_engine import AutopilotEngine
from retroarch_controller import RetroArchController
from config_manager import ConfigManager

from comms_manager import CommsManager
from student_mode import StudentMode
from kalix_lectura import es_error_archivo, es_error_visual
from task_simplifier import TaskSimplifier
from terminal_agent import TerminalAgent
from native_ui import NativeUI
from kalix_scan_ip import SecurityAuditor
from kalix_heart import SystemMonitor
from kalix_intenciones import (Intencion, Registro, coincide_por_raices,
                               normalizar as normalizar_intencion)

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

# texto_lower rompe las URLs (los IDs de YouTube son sensibles a mayúsculas),
# así que cuando el comando trae una URL la recuperamos del texto ORIGINAL.
_URL_RE = re.compile(r'https?://\S+')

# "manda un correo a juan diciendo que llego tarde"
# Vive aquí arriba porque la usan dos sitios: la condición de la intención
# (para decidir si le toca) y su manejador (para sacar los tres grupos).
PATRON_ENVIO = re.compile(
    r'(?:manda|envía|envia|escribe)\s+(?:un\s+)?(correo|email|whatsapp|mensaje)\s+a\s+(.+?)\s+'
    r'(?:diciendo|que diga|con el mensaje|diciéndole|diciendole)\s+(.+)'
)

# El mismo patrón contra el texto SIN pasar por lower(), para poder sacar el
# cuerpo del mensaje con sus mayúsculas y sus nombres propios intactos.
PATRON_ENVIO_ORIGINAL = re.compile(PATRON_ENVIO.pattern, re.IGNORECASE)

# El control de ventanas admite "de" y la contracción "del".
# El manejador recorta primero el prefijo más largo para conservar el objetivo.
COMANDOS_ARCHIVO = (
    "lee el archivo", "lee el documento",
    "resumen del archivo", "resume el archivo", "resume el documento",
    "abre el archivo", "abre el documento",
    "ábreme el archivo", "ábreme el documento",
    "abrir el archivo", "abrir el documento",
    "abre mi archivo", "abre mi documento",
    "analiza el archivo", "analiza el documento",
)

PREFIJOS_VENTANA = {
    "enfoca la ventana de": "enfocar_ventana",
    "cambia a la ventana de": "enfocar_ventana",
    "minimiza la ventana de": "minimizar_ventana",
    "maximiza la ventana de": "maximizar_ventana",
    "restaura la ventana de": "restaurar_ventana",
    "cierra la ventana de": "cerrar_ventana",
    "enfoca la ventana del": "enfocar_ventana",
    "cambia a la ventana del": "enfocar_ventana",
    "minimiza la ventana del": "minimizar_ventana",
    "maximiza la ventana del": "maximizar_ventana",
    "restaura la ventana del": "restaurar_ventana",
    "cierra la ventana del": "cerrar_ventana",
}

#: Frases que cortan lo que esté sonando o esperando. Se atienden fuera de
#: la cola: si entraran en ella, esperarían detrás del comando lento que
#: precisamente se quiere cortar.
#:
#: Se escriben con tilde y se comparan sin ella, así que "olvidalo" y
#: "cállate" valen igual que sus formas acentuadas. Las variantes duplicadas
#: que había aquí ya no hacen falta.
FRASES_CANCELAR = ("cancelar", "cancela", "olvídalo", "déjalo",
                   "para", "calla", "cállate", "silencio", "basta")

#: La misma lista, ya sin tildes, que es como se compara de verdad.
_CANCELAR_NORM = frozenset(normalizar_intencion(f) for f in FRASES_CANCELAR)

# La etiqueta con la que cada respuesta se identifica en la consola visual:
#   "[KALIX]: ...", "[KALIX (Gmail)]:\n...", ">>> [DOWNLOADER] ..."
#
# Es decoración de pantalla, no parte de la respuesta. Se quita antes de
# dictar porque el motor de voz no la ignora: la LEE. Ese era el motivo de
# que KALIX se presentara antes de cada frase -"KALIX: Michael Jackson
# fue..."- y de que dijera "sistema" o "downloader" sin venir a cuento.
_ETIQUETA_DE_CONSOLA = re.compile(r'^\s*(?:>+\s*)?(?:\[[^\]\n]{0,40}\])\s*:?\s*')


def partir_en_dos(texto, separador, desde_el_final=True):
    """
    Parte "X <separador> Y" y devuelve (X, Y), o (None, None) si no se puede.

    Los manejadores hacían `resto.rsplit(" a ", 1)` a pelo y desempaquetaban
    en dos variables. Cuando el usuario no decía el " a " -o el reconocedor
    se lo comía- eso lanzaba un ValueError que subía hasta procesar_comando
    y se contestaba con un "algo falló al ejecutar ese comando" que no dice
    nada. Devolviendo None se puede explicar qué faltó.
    """
    partes = (texto.rsplit(separador, 1) if desde_el_final
              else texto.split(separador, 1))
    if len(partes) != 2:
        return None, None
    izquierda, derecha = partes[0].strip(), partes[1].strip()
    if not izquierda or not derecha:
        return None, None
    return izquierda, derecha


def quitar_palabras(texto, palabras):
    """
    Quita del texto las palabras o frases indicadas, respetando los límites
    de palabra.

    Existe porque el `for basura in [...]: texto = texto.replace(basura, "")`
    repartido por los manejadores no borraba palabras: borraba SUBCADENAS.
    Los efectos eran silenciosos y absurdos:

        "abre la calculadora"        -> "calcudora"    (la "la" de calcuLAdora)
        "cierra el excel"            -> "exc"          (el "el" de excEL)
        "enciende la lámpara de la sala" -> "mpara de sa"

    Y como el nombre resultante no existe, KALIX contestaba que no
    encontraba el programa. Con \\b solo desaparecen las palabras sueltas.

    Las frases largas se procesan primero: "en spotify" tiene que
    consumirse entera antes de que "spotify" se lleve solo su mitad.
    """
    if not texto:
        return ""
    if not palabras:
        return texto.strip()

    patron = r'\b(?:' + '|'.join(
        re.escape(p.strip()) for p in sorted(palabras, key=len, reverse=True)
        if p.strip()) + r')\b'
    return re.sub(r'\s+', ' ', re.sub(patron, ' ', texto)).strip()


def limpiar_busqueda_spotify(texto):
    """Extrae la canción, artista o búsqueda real de una orden para Spotify."""
    if not texto:
        return ""
    limpio = texto.strip().strip("¿?¡!.,;:")
    limpio = re.sub(
        r'^(?:quiero\s+(?:escuchar|o[ií]r|poner)|'
        r'reproduc[a-zñáéíóú]*|reproduz[a-zñáéíóú]*|reprodus[a-zñáéíóú]*|'
        r'p[oó]nme|ponme|ponle|poner|pongas|ponga|pongo|pon|'
        r'escuchar|escucha|escucho|'
        r'b[uú]scame|b[uú]scale|buscar|busca|busco|'
        r'toca|play)\b\s*',
        '',
        limpio,
        flags=re.IGNORECASE,
    )
    limpio = re.sub(
        r'\b(?:en\s+spotify|de\s+spotify|por\s+spotify|desde\s+spotify|'
        r'con\s+spotify|spotify)\b',
        ' ',
        limpio,
        flags=re.IGNORECASE,
    )
    limpio = re.sub(r'\s+', ' ', limpio).strip(" ,.;:¿?¡!\"'")
    limpio = re.sub(
        r'^(?:(?:la|una|el|un)\s+)?(?:canci[oó]n|tema|pista|track)\s+'
        r'(?:llamad[ao]|titulad[ao])\s+(?=\S)',
        '',
        limpio,
        flags=re.IGNORECASE,
    )
    limpio = re.sub(
        r'^(?:la|una|el|un)\s+(?:canci[oó]n|tema|pista|track)\s+'
        r'(?:de\s+)?(?=\S)',
        '',
        limpio,
        flags=re.IGNORECASE,
    )
    limpio = re.sub(
        r'^(?:llamad[ao]|titulad[ao])\s+(?=\S)',
        '',
        limpio,
        flags=re.IGNORECASE,
    )
    return re.sub(r'\s+', ' ', limpio).strip(" ,.;:¿?¡!\"'")


def quitar_etiqueta_de_consola(texto):
    """
    Deja solo lo que hay que decir: fuera la etiqueta y las flechas.

    Solo toca el principio de la línea, y solo si lo que hay ahí es una
    etiqueta corta entre corchetes. Un texto que empiece por un corchete
    con contenido de verdad (más de 40 caracteres) se dicta entero.
    """
    limpio = _ETIQUETA_DE_CONSOLA.sub('', texto or '')
    return re.sub(r'^\s*>+\s*', '', limpio).strip()


class Estado:
    """Ciclo de vida de un comando, para que la GUI pueda mostrarlo."""

    ENCOLADO = "encolado"
    EJECUTANDO = "ejecutando"
    TERMINADO = "terminado"
    CANCELADO = "cancelado"
    FALLIDO = "fallido"


@dataclass
class Comando:
    """Una petición del usuario esperando su turno."""

    texto: str
    origen: str = "voz"
    identificador: str = field(default="")
    estado: str = Estado.ENCOLADO
    tarea_id: int | None = None
    resultado_pendiente: bool = False
    decision: tuple | None = None


class NeuralThread(QThread):
    _bloqueo_confirmacion = threading.RLock()
    _bloqueo_estado = threading.RLock()
    _hilo_centinela = None
    _hilo_lector_continuo = None
    terminal_signal = pyqtSignal(str)
    widget_signal = pyqtSignal(str, str, str, int)
    progress_signal = pyqtSignal(str, int)  # (título del widget, porcentaje 0-100)
    #: (identificador, texto, estado) para que la GUI refleje el estado de la orden.
    comando_signal = pyqtSignal(str, str, str)
    #: Un gesto reconocido, por su id de intención. Existe porque el bucle
    #: de gestos corre en su propio hilo y los manejadores tocan la interfaz:
    #: la señal es lo que devuelve la ejecución al hilo de Qt.
    gesto_signal = pyqtSignal(str, int)
    puntero_gestos_signal = pyqtSignal(object, int)
    estado_gestos_signal = pyqtSignal(str)
    #: (estado, detalle) -- estado de IA para animaciones: "inactivo" | "pensando" | "trabajando"
    ia_estado_signal = pyqtSignal(str, str)
    #: (porcentaje, detalle, categoria) -- -2 inactivo, -1 indeterminado, 0..100 porcentaje
    trabajo_progreso_signal = pyqtSignal(int, str, str)
    tarea_resultado_signal = pyqtSignal(int, bool, str)
    apagado_signal = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.config = ConfigManager()  # se crea primero: los demás módulos leen de él

        self.voice = VoiceEngine(config=self.config)
        self.voice.aviso_de_voz = self.terminal_signal.emit
        self.brain = LLMRouter(config=self.config)
        #: Qué cerebro de respaldo está contestando en lugar del que se
        #: pidió, o None si responde el titular. Ver _aviso_de_cerebro().
        self._cerebro_degradado = None
        self.manos = SystemController()

        self.dev_agent = DevAgent(
            scripts_dir=self.config.get("Paths", "scripts_folder") or "kalix_scripts",
            timeout=int(self.config.get("Automation", "script_timeout") or 15))
        self.file_reader = FileReader()
        self.vision = VisionEngine()
        self.google = GoogleAgent()
        self.iot = IoTController()
        self.db = KalixDatabase()
        self.motor_macros = MacroEngine()
        self.rgb = RGBController()
        self.file_controller = FileController()
        self.inventory = InventoryManager()
        carpeta_descargas_config = self.config.get("Paths", "download_folder") or None
        self.media_downloader = MediaDownloader(carpeta_descargas=carpeta_descargas_config)
        self.file_processor = FileProcessor()
        self.autopilot = AutopilotEngine(
            self.motor_macros,
            tope_seguridad=int(self.config.get("Automation", "autopilot_max_loops") or 100)
        )
        self.retroarch = RetroArchController()

        self.comms = CommsManager(google_agent=self.google)
        self.estudiante = StudentMode(
            brain=self.brain, file_reader=self.file_reader, vision_engine=self.vision
        )
        self.simplificador = TaskSimplifier(brain=self.brain, db=self.db)
        self.terminal = TerminalAgent(
            nivel_seguridad=self.config.get("System", "security_level") or "normal"
        )
        self.ui_nativa = NativeUI()
        self.auditor = SecurityAuditor()

        self.running = True
        self.modo_silencio = False
        self.centinela_activo = False
        self.lector_continuo_activo = False
        self._bloqueo_confirmacion = threading.RLock()
        self._bloqueo_estado = threading.RLock()
        self._hilo_centinela = None
        self._hilo_lector_continuo = None
        # Control por gestos: apagado por defecto y sin construir nada. El
        # bucle se monta la primera vez que se enciende, así que si nunca se
        # usa, MediaPipe ni se importa.
        self.gestos_activos = False
        self._sesion_gestos = 0
        self.bucle_gestos = None
        self.gesto_signal.connect(self._ejecutar_gesto)
        self.puntero_gestos_signal.connect(self._mover_puntero_gestos)
        self._puntero_gestos_activo = True
        self._resto_puntero_gestos = (0., 0.)

        # Cola de confirmación para acciones irreversibles (apagar, borrar,
        # enviar mensajes). Guarda una función a ejecutar solo si el usuario
        # confirma de viva voz. Ver _pedir_confirmacion() y _confirmar().
        self._confirmacion_pendiente = None

        self.ultima_intencion = None
        self.registro = self._construir_registro()

        # El motor de voz no sabe qué órdenes existen, y no tiene por qué:
        # aquí se le prestan las dos piezas que necesita para releer un
        # audio corto que no entendió. Ver _reconoce_orden().
        self.voice.comprobar_orden = self._reconoce_orden
        self.voice.hotwords_ordenes = self._vocabulario_de_ordenes()

        # Y por dónde avisar si el fusible anti-bucle salta. El motor de
        # voz no tiene consola; esta clase sí. Sin esto el cambio de
        # comportamiento ocurriría en silencio, que es exactamente el
        # error que hizo falta medir para encontrar la primera vez.
        self.voice.aviso_de_bucle = self.terminal_signal.emit

        # Cola de comandos: escuchar y ejecutar corren en hilos separados.
        self._cola = queue.Queue()
        self._comando_en_curso = None
        self._comandos_creados = 0

        # Turno actual. Sube cada vez que el usuario interrumpe o cancela.
        # Todo lo que la IA devuelva de un turno viejo se tira: no se puede
        # matar una petición HTTP a medias desde otro hilo, pero sí decidir
        # que su respuesta ya no le interesa a nadie.
        self._turno = 0

        # Qué turno está esperando a la IA, o None. Ver la propiedad
        # `pensando`, que es lo que lee el resto del código.
        self._pensando_turno = None

    # ============================================================
    # 🔁 SEGUNDA PASADA DEL RECONOCEDOR
    # ============================================================
    def _reconoce_orden(self, texto):
        """
        ¿KALIX entiende esta transcripción como una orden?

        Se la presta al motor de voz para que sepa si su primera lectura
        sirvió. Es de solo lectura y sin efectos: se llama desde el hilo del
        micrófono mientras el trabajador puede estar ejecutando otra cosa.

        No usa _es_corte() a propósito: aquel además mira si hay algo en
        marcha, y aquí la pregunta es otra -si la FRASE es reconocible-,
        no si en este instante habría algo que cortar.
        """
        if not texto or not texto.strip():
            return False

        minusculas = self._sin_nombre(texto).lower().strip()
        if self._es_apagado_de_emergencia(minusculas):
            return True
        if normalizar_intencion(minusculas).strip(" .,;:¿?¡!") in _CANCELAR_NORM:
            return True
        return self.registro.resolver(minusculas, origen="voz") is not None

    def _vocabulario_de_ordenes(self):
        """
        Las palabras con las que se relee un audio que no se entendió.

        Solo el conjunto cerrado y crítico: cortar, confirmar y apagar. Se
        saca de las mismas listas que usa el despachador, así que no puede
        desincronizarse al añadir una orden nueva.

        Corto a propósito, por dos motivos. Uno técnico: el prompt de
        Whisper tiene un tope de tokens y una lista larga lo satura. Y uno
        de fondo: sesgar hacia un vocabulario tiene precio, y solo compensa
        para las órdenes donde fallar duele -las que cortan a KALIX o
        confirman algo irreversible-. Por eso se filtran las de más de dos
        palabras: las largas ya se transcriben bien.
        """
        palabras = list(FRASES_CANCELAR) + list(self.FRASES_DE_APAGADO)
        for intencion in self.registro:
            if intencion.modo == "exacto":
                palabras += intencion.frases

        cortas = (p.strip() for p in palabras if len(p.split()) <= 2)
        return " ".join(dict.fromkeys(cortas))

    # Registro de intenciones
    def _construir_registro(self):
        """Tabla declarativa de intenciones ordenadas por prioridad."""
        registro = Registro([
            # --- Confirmación y cancelación (lo primero de todo) ---
            Intencion(
                id="confirmar_envio",
                prioridad=2293,
                handler=self._h_confirmar_envio,
                frases=["confirmar envío", "confirma el envío"],
                descripcion="Confirma el borrador de mensaje pendiente.",
            ),
            Intencion(
                id="confirmar_comando",
                prioridad=2297,
                handler=self._h_confirmar_comando,
                frases=["confirmar comando", "confirma el comando"],
                descripcion="Confirma el comando de terminal pendiente.",
            ),
            Intencion(
                id="confirmar",
                prioridad=2301,
                handler=self._h_confirmar,
                modo="exacto",
                frases=["confirmar", "confirmo", "sí confirmo",
                        "adelante", "sí, confirmo"],
                descripcion="Confirma la acción irreversible en espera.",
            ),
            Intencion(
                id="cancelar",
                prioridad=2310,
                handler=self._h_cancelar,
                modo="exacto",
                frases=["cancelar", "cancela", "olvídalo", "no, cancela",
                        "déjalo"],
                descripcion="Descarta la acción en espera.",
            ),

            # --- Energía y sesión ---
            Intencion(
                id="bloquea_la_pantalla",
                prioridad=2323,
                handler=self._h_bloquea_la_pantalla,
                frases=["bloquea la pantalla", "bloquea el equipo",
                        "bloquea la sesión", "bloquea la pc"],
                descripcion="Bloquea la sesión de Windows.",
            ),
            Intencion(
                id="cancela_el_apagado",
                prioridad=2327,
                handler=self._h_cancela_el_apagado,
                frases=["cancela el apagado", "cancela el reinicio", "no apagues"],
                descripcion="Anula un apagado o reinicio programado.",
            ),
            Intencion(
                id="apaga_el_equipo",
                prioridad=2331,
                handler=self._h_apaga_el_equipo,
                frases=["apaga el equipo", "apaga la computadora", "apaga la pc",
                        "apaga el ordenador"],
                # "apaga el equipo de música" es un aparato de la casa, no
                # este PC. Sin esta exclusión ganaba por prioridad y KALIX
                # se ofrecía a apagar el ordenador; la confirmación lo
                # salvaba, pero el usuario no entendía qué había pasado.
                excluye=["equipo de música", "equipo de musica",
                         "equipo de sonido"],
                descripcion="Apaga el equipo en 30 segundos. Pide confirmación.",
            ),
            Intencion(
                id="reinicia_el_equipo",
                prioridad=2338,
                handler=self._h_reinicia_el_equipo,
                frases=["reinicia el equipo", "reinicia la computadora",
                        "reinicia la pc", "reinicia el ordenador"],
                descripcion="Reinicia el equipo en 30 segundos. Pide confirmación.",
            ),
            Intencion(
                id="suspende_el_equipo",
                prioridad=2345,
                handler=self._h_suspende_el_equipo,
                frases=["suspende el equipo", "suspende la pc", "modo reposo",
                        "pon a dormir el equipo"],
                descripcion="Suspende el equipo.",
            ),
            Intencion(
                id="cierra_la_sesion",
                prioridad=2349,
                handler=self._h_cierra_la_sesion,
                frases=["cierra la sesión", "cerrar sesión de windows"],
                descripcion="Cierra la sesión de Windows. Pide confirmación.",
            ),
            Intencion(
                id="vacia_la_papelera",
                prioridad=2353,
                handler=self._h_vacia_la_papelera,
                frases=["vacía la papelera", "vaciar la papelera"],
                descripcion="Vacía la papelera de reciclaje. Pide confirmación.",
            ),

            # --- Estado del equipo ---
            Intencion(
                id="toma_una_captura",
                prioridad=2360,
                handler=self._h_toma_una_captura,
                frases=["toma una captura", "captura la pantalla",
                        "haz una captura", "screenshot"],
                descripcion="Guarda una captura de pantalla.",
            ),
            Intencion(
                id="cuanta_bateria",
                prioridad=2367,
                handler=self._h_cuanta_bateria,
                frases=["cuánta batería", "nivel de batería",
                        "cómo está la batería"],
                descripcion="Informa del nivel de batería.",
            ),

            # "activa el wifi" es subcadena de "des-activa el wifi", así que
            # sin este excluye la de encender se lleva también las de apagar.
            # Se resuelve por exclusión y no por prioridad a propósito: así
            # deja de depender de en qué orden estén declaradas las dos.
            Intencion(
                id="activa_el_wifi",
                prioridad=2371,
                handler=self._h_activa_el_wifi,
                frases=["activa el wifi", "enciende el wifi", "activa el wi-fi"],
                excluye=["desactiva"],
                descripcion="Enciende el adaptador WiFi.",
            ),
            Intencion(
                id="desactiva_el_wifi",
                prioridad=2375,
                handler=self._h_desactiva_el_wifi,
                frases=["desactiva el wifi", "apaga el wifi", "desactiva el wi-fi"],
                descripcion="Apaga el adaptador WiFi.",
            ),

            # --- Diagnóstico y seguridad ---
            Intencion(
                id="estado_del_sistema",
                prioridad=2380,
                handler=self._h_estado_del_sistema,
                frases=["estado del sistema", "cómo está el sistema",
                        "estado del núcleo", "signos vitales"],
                descripcion="Reporte de CPU, memoria y temperatura.",
            ),
            Intencion(
                id="escanea_mis_puertos",
                prioridad=2390,
                handler=self._h_escanea_mis_puertos,
                frases=["escanea mis puertos", "analiza mi seguridad",
                        "auditoría de seguridad",
                        "qué puertos tengo abiertos",
                        "escaneo de vulnerabilidades"],
                descripcion="Audita los puertos abiertos del equipo.",
            ),
            Intencion(
                id="que_hay_en_mi_red",
                prioridad=2400,
                handler=self._h_que_hay_en_mi_red,
                frases=["qué hay en mi red", "escanea la red",
                        "qué equipos hay conectados"],
                descripcion="Descubre los equipos de la red local.",
            ),

            # --- Terminal ---
            Intencion(
                id="ejecuta_en_la_terminal",
                prioridad=2410,
                handler=self._h_ejecuta_en_la_terminal,
                modo="empieza",
                frases=["ejecuta en la terminal", "ejecuta el comando",
                        "corre el comando", "en la consola ejecuta"],
                descripcion="Ejecuta un comando de consola con control de riesgo.",
            ),
            Intencion(
                id="historial_de_comandos",
                prioridad=2420,
                handler=self._h_historial_de_comandos,
                frases=["historial de comandos",
                        "qué comandos has ejecutado"],
                descripcion="Muestra los últimos comandos ejecutados.",
            ),

            # --- Ventanas y portapapeles ---
            Intencion(
                id="que_ventanas_tengo",
                prioridad=2430,
                handler=self._h_que_ventanas_tengo,
                frases=["qué ventanas tengo", "lista las ventanas",
                        "ventanas abiertas"],
                descripcion="Lista las ventanas abiertas.",
            ),
            Intencion(
                id="control_de_ventana",
                prioridad=2440,
                handler=self._h_control_de_ventana,
                modo="empieza",
                frases=list(PREFIJOS_VENTANA),
                descripcion="Enfoca, minimiza, maximiza, restaura o cierra una ventana.",
            ),
            Intencion(
                id="minimiza_todo",
                prioridad=2450,
                handler=self._h_minimiza_todo,
                frases=["minimiza todo", "muestra el escritorio",
                        "minimiza las ventanas"],
                descripcion="Minimiza todas las ventanas.",
            ),
            Intencion(
                id="divide_la_pantalla_con",
                prioridad=2460,
                handler=self._h_divide_la_pantalla_con,
                frases=["divide la pantalla con"],
                requiere=[" y "],
                descripcion="Coloca dos ventanas una a cada lado de la pantalla.",
            ),
            Intencion(
                id="que_hay_en_el_portapapeles",
                prioridad=2470,
                handler=self._h_que_hay_en_el_portapapeles,
                frases=["qué hay en el portapapeles",
                        "lee el portapapeles"],
                descripcion="Lee el contenido del portapapeles.",
            ),
            Intencion(
                id="copia_al_portapapeles",
                prioridad=2480,
                handler=self._h_copia_al_portapapeles,
                modo="empieza",
                frases=["copia al portapapeles"],
                descripcion="Copia un texto al portapapeles.",
            ),

            # --- Mensajería y Google ---
            Intencion(
                id="tengo_correos",
                prioridad=2490,
                handler=self._h_tengo_correos,
                frases=["tengo correos", "revisa mi correo",
                        "lee mis correos", "correos sin leer",
                        "revisa mi bandeja", "tengo algún correo"],
                descripcion="Resume la bandeja de entrada de Gmail.",
            ),
            Intencion(
                id="busca_en_mi_correo",
                prioridad=2500,
                handler=self._h_busca_en_mi_correo,
                modo="empieza",
                frases=["busca en mi correo", "busca correos de"],
                descripcion="Busca mensajes en Gmail.",
            ),
            Intencion(
                id="enviar_correo",
                prioridad=2510,
                handler=self._h_enviar_correo,
                condicion=lambda t: PATRON_ENVIO.match(t) is not None,
                descripcion="Prepara un correo o mensaje para revisión antes de enviarlo.",
            ),
            Intencion(
                id="estado_de_mensajeria",
                prioridad=2520,
                handler=self._h_estado_de_mensajeria,
                frases=["estado de mensajería", "qué canales tienes"],
                descripcion="Informa de qué canales de mensajería están conectados.",
            ),
            Intencion(
                id="conecta_mi_cuenta_de_google",
                prioridad=2530,
                handler=self._h_conecta_mi_cuenta_de_google,
                frases=["conecta mi cuenta de google", "autoriza google",
                        "conecta google", "vincula mi cuenta de google"],
                descripcion="Abre el consentimiento de Google para autorizar la cuenta.",
            ),
            Intencion(
                id="estado_de_google",
                prioridad=2540,
                handler=self._h_estado_de_google,
                frases=["estado de google", "estás conectado a google"],
                descripcion="Informa del estado de la conexión con Google.",
            ),

            # --- Modo estudiante ---
            Intencion(
                id="activa_el_modo_estudiante",
                prioridad=2550,
                handler=self._h_activa_el_modo_estudiante,
                frases=["activa el modo estudiante", "modo estudiante",
                        "activa modo estudiante", "desactiva el modo estudiante"],
                descripcion="Enciende o apaga la suite académica.",
            ),
            Intencion(
                id="parafrasea",
                prioridad=2560,
                handler=self._h_parafrasea,
                modo="empieza",
                frases=["parafrasea", "reescribe"],
                descripcion="Reescribe un texto con otras palabras.",
            ),
            Intencion(
                id="resume_texto",
                prioridad=2570,
                handler=self._h_resume_texto,
                modo="empieza",
                frases=["resume", "resúmeme"],
                excluye=["archivo", "documento"],  # "resume el archivo/documento X" es otra intención
                descripcion="Resume un texto o lo que hay en pantalla.",
            ),
            Intencion(
                id="explicame",
                prioridad=2580,
                handler=self._h_explicame,
                modo="empieza",
                frases=["explícame", "explica"],
                descripcion="Explica un tema, con nivel adaptable.",
            ),
            Intencion(
                id="genera_un_cuestionario",
                prioridad=2590,
                handler=self._h_genera_un_cuestionario,
                frases=["genera un cuestionario", "hazme preguntas",
                        "genera preguntas", "hazme un cuestionario"],
                descripcion="Genera preguntas de repaso desde la pantalla.",
            ),
            Intencion(
                id="resuelve_paso_a_paso",
                prioridad=2600,
                handler=self._h_resuelve_paso_a_paso,
                frases=["resuelve paso a paso", "resuélvelo paso a paso",
                        "resuelve este ejercicio"],
                descripcion="Resuelve un problema mostrando el razonamiento.",
            ),
            Intencion(
                id="traduce",
                prioridad=2610,
                handler=self._h_traduce,
                modo="empieza",
                frases=["traduce", "tradúceme"],
                descripcion="Traduce un texto o la pantalla a otro idioma.",
            ),
            Intencion(
                id="genera_una_cita",
                prioridad=2620,
                handler=self._h_genera_una_cita,
                frases=["genera una cita", "cita en apa",
                        "hazme una cita", "referencia bibliográfica"],
                descripcion="Genera una referencia bibliográfica.",
            ),

            # --- Simplificador de tareas ---
            Intencion(
                id="simplifica_la_tarea",
                prioridad=2630,
                handler=self._h_simplifica_la_tarea,
                frases=["simplifica la tarea", "ayúdame a organizar",
                        "divide la tarea", "por dónde empiezo",
                        "descompón la tarea"],
                descripcion="Descompone una tarea grande en pasos guiados.",
            ),
            # Las dos condiciones se exigen a la vez: que haya una guía en
            # curso Y que la frase sea de navegación. Con la guía activa pero
            # otra frase cualquiera, el original NO consumía el comando y lo
            # dejaba seguir; declararlo solo por estado se lo tragaría todo.
            Intencion(
                id="simplificador_en_curso",
                prioridad=2640,
                handler=self._h_simplificador_en_curso,
                condicion=lambda t: bool(self.simplificador.activa),
                frases=["siguiente paso", "siguiente", "ya lo hice",
                        "listo el paso", "paso anterior", "vuelve atrás",
                        "el anterior", "repite el paso",
                        "repíteme el paso", "cuál era el paso",
                        "cómo voy", "cuánto falta", "cancela la tarea",
                        "deja la tarea", "termina la guía"],
                descripcion="Navega por los pasos de la guía de tarea en curso.",
            ),

            # --- Lector continuo ---
            Intencion(
                id="lectura_continua",
                prioridad=2650,
                handler=self._h_lectura_continua,
                frases=["lectura continua", "lee la pantalla continuamente",
                        "activa el lector continuo", "modo lector"],
                descripcion="Enciende o apaga la lectura de pantalla en bucle.",
            ),
            Intencion(
                id="deten_el_lector",
                prioridad=2660,
                handler=self._h_deten_el_lector,
                frases=["detén el lector", "para de leer",
                        "desactiva el lector"],
                descripcion="Detiene el lector continuo.",
            ),

            # --- Auto-edición y código propio ---
            Intencion(
                id="analiza_tu_codigo",
                prioridad=2670,
                handler=self._h_analiza_tu_codigo,
                frases=["analiza tu código",
                        "analiza el archivo de código",
                        "analiza el modulo"],
                descripcion="Analiza un módulo del propio KALIX.",
            ),
            Intencion(
                id="tus_copias_de_seguridad",
                prioridad=2680,
                handler=self._h_tus_copias_de_seguridad,
                frases=["tus copias de seguridad", "backups de código",
                        "qué respaldos tienes"],
                descripcion="Lista las copias de seguridad del código.",
            ),
            Intencion(
                id="restaura_el_archivo",
                prioridad=2690,
                handler=self._h_restaura_el_archivo,
                modo="empieza",
                frases=["restaura el archivo"],
                descripcion="Restaura un módulo desde su copia. Pide confirmación.",
            ),

            # --- Memoria a largo plazo ---
            Intencion(
                id="que_recuerdas",
                prioridad=2700,
                handler=self._h_que_recuerdas,
                frases=["qué recuerdas", "estado de tu memoria",
                        "cuánto recuerdas"],
                descripcion="Resume el estado de la memoria a largo plazo.",
            ),
            Intencion(
                id="olvida_que",
                prioridad=2710,
                handler=self._h_olvida_que,
                modo="empieza",
                frases=["olvida que", "olvida lo de", "borra el recuerdo"],
                descripcion="Borra el recuerdo más parecido a lo indicado.",
            ),
            Intencion(
                id="borra_el_historial_de_conversaciones",
                prioridad=2720,
                handler=self._h_borra_el_historial_de_conversaciones,
                frases=["borra el historial de conversaciones",
                        "olvida nuestras conversaciones", "limpia el historial"],
                descripcion="Borra el historial de charla. Pide confirmación.",
            ),

            # --- Reloj y clima ---
            # Frases completas y no "hora" suelta: "ahora" la contiene dentro.
            Intencion(
                id="que_hora_es",
                prioridad=3010,
                handler=self._h_que_hora_es,
                frases=["qué hora es", "dime la hora", "sabes la hora",
                        "qué día es hoy", "qué fecha es",
                        "en qué fecha estamos"],
                descripcion="Dice la hora o la fecha del sistema.",
            ),
            Intencion(
                id="que_clima_hace",
                prioridad=3050,
                handler=self._h_que_clima_hace,
                frases=["qué clima hace", "cómo está el clima",
                        "reporte del clima", "dime el clima",
                        "el clima en"],
                descripcion="Consulta el tiempo, opcionalmente de una ciudad.",
            ),

            # --- Volumen, brillo e iluminación ---
            Intencion(
                id="sube_el_volumen",
                prioridad=3020,
                handler=self._h_sube_el_volumen,
                frases=["sube el volumen", "baja el volumen", "silencia el audio",
                        "silencia el volumen", "quita el silencio",
                        "activa el audio", "pon el volumen"],
                descripcion="Sube, baja, silencia o fija el volumen.",
            ),
            Intencion(
                id="sube_el_brillo",
                prioridad=3030,
                handler=self._h_sube_el_brillo,
                frases=["sube el brillo", "baja el brillo", "pon el brillo"],
                descripcion="Sube, baja o fija el brillo de la pantalla.",
            ),
            Intencion(
                id="luces_rgb",
                prioridad=3040,
                handler=self._h_luces_rgb,
                frases=["luces rgb", "luz rgb", "iluminación rgb",
                        "color rgb"],
                descripcion="Enciende, apaga o cambia el color de las luces RGB.",
            ),

            # --- Macros, piloto automático y emulación ---
            Intencion(
                id="ejecuta_la_macro",
                prioridad=3060,
                handler=self._h_ejecuta_la_macro,
                frases=["ejecuta la macro", "inicia la macro", "inicia la rutina"],
                descripcion="Ejecuta una macro guardada.",
            ),
            Intencion(
                id="activa_el_piloto_automatico",
                prioridad=3070,
                handler=self._h_activa_el_piloto_automatico,
                frases=["activa el piloto automático",
                        "inicia el piloto automático",
                        "inicia el piloto con la macro",
                        "activa el piloto con la macro"],
                descripcion="Repite una macro en bucle, con tope de seguridad.",
            ),
            Intencion(
                id="deten_el_piloto_automatico",
                prioridad=3080,
                handler=self._h_deten_el_piloto_automatico,
                frases=["detén el piloto automático", "detén el piloto",
                        "para el piloto automático", "para el piloto"],
                descripcion="Detiene el piloto automático.",
            ),
            Intencion(
                id="retroarch",
                prioridad=3090,
                handler=self._h_retroarch,
                frases=["retroarch"],
                descripcion="Controla RetroArch: pausa, reinicio, estados.",
            ),

            # --- Agendado de macros ---
            # Van antes que atajos, Spotify y YouTube a propósito: el nombre
            # de una macro puede contener "escritorio" o "spotify", y esos
            # bloques genéricos se la robarían.
            Intencion(
                id="agendar_macro",
                prioridad=3100,
                handler=self._h_agendar_macro,
                modo="todas",
                frases=["agend", "macro"],
                excluye=["ver", "elimina", "cancela", "tengo"],
                descripcion="Agenda una macro a una hora concreta.",
            ),
            Intencion(
                id="ver_macros",
                prioridad=3110,
                handler=self._h_ver_macros,
                condicion=lambda t: (
                    coincide_por_raices(normalizar_intencion(t), ["ver", "macro"])
                    or coincide_por_raices(normalizar_intencion(t), ["macro", "tengo"])
                    or coincide_por_raices(normalizar_intencion(t), ["mis", "macro"])
                    or coincide_por_raices(normalizar_intencion(t), ["que", "macro"])
                ),
                descripcion="Lista las macros agendadas.",
            ),
            Intencion(
                id="eliminar_macro",
                prioridad=3120,
                handler=self._h_eliminar_macro,
                condicion=lambda t: (coincide_por_raices(t, ["elimina", "macro"])
                                     or coincide_por_raices(t, ["cancela", "macro"])),
                descripcion="Borra una macro agendada por su ID.",
            ),

            # --- Modos de entorno ---
            Intencion(
                id="modo_trabajo",
                prioridad=3130,
                handler=self._h_modo_trabajo,
                frases=["modo trabajo", "modo concentración", "prepara el entorno"],
                descripcion="Cierra distracciones y prepara el entorno de trabajo.",
            ),
            Intencion(
                id="activa_el_centinela",
                prioridad=3140,
                handler=self._h_activa_el_centinela,
                frases=["activa el centinela", "modo centinela",
                        "vigila mi presencia"],
                descripcion="Vigila con la cámara y pausa la música si te vas.",
            ),

            # --- Control por gestos ---
            # El interruptor sí se dice en voz alta; los gestos llevan solo_gesto
            # para evitar disparos accidentales por texto.
            Intencion(
                id="activa_los_gestos",
                prioridad=3141,
                handler=self._h_activa_los_gestos,
                frases=["activa los gestos", "modo gestos",
                        "controlar con la mano", "desactiva los gestos"],
                descripcion="Enciende o apaga el control por gestos con la cámara.",
            ),
            Intencion(
                id="gesto_clic",
                prioridad=3142,
                handler=self._h_gesto_clic,
                solo_gesto=True,
                descripcion="Pellizco: clic en la posición actual del ratón.",
            ),
            Intencion(
                id="gesto_parar",
                prioridad=3143,
                handler=self._h_gesto_parar,
                solo_gesto=True,
                descripcion="Puño cerrado: apaga el control por gestos.",
            ),
            Intencion(
                id="gesto_colocar_ventana",
                prioridad=3144,
                handler=self._h_gesto_colocar_ventana,
                solo_gesto=True,
                descripcion="Victoria: manda la ventana activa a la otra pantalla.",
            ),
            Intencion(
                id="gesto_pestana_siguiente",
                prioridad=3145,
                handler=self._h_gesto_pestana_siguiente,
                solo_gesto=True,
                descripcion="Deslizar a la derecha: siguiente pestaña.",
            ),
            Intencion(
                id="gesto_pestana_anterior",
                prioridad=3146,
                handler=self._h_gesto_pestana_anterior,
                solo_gesto=True,
                descripcion="Deslizar a la izquierda: pestaña anterior.",
            ),

            # --- Visión y lectura de pantalla ---
            Intencion(
                id="mira_mi_pantalla",
                prioridad=3150,
                handler=self._h_mira_mi_pantalla,
                frases=[
                    "mira mi pantalla", "mira la pantalla",
                    "mira mi segunda pantalla", "mira la segunda pantalla",
                    "mira mi primera pantalla", "mira la primera pantalla",
                    "mira el segundo monitor", "mira mi segundo monitor",
                    "mira mi otra pantalla", "mira la otra pantalla",
                    "mira todas las pantallas", "mira ambas pantallas",
                    "qué hay en la pantalla", "qué hay en mi pantalla",
                    "qué hay en mi segunda pantalla", "qué hay en la segunda pantalla",
                    "qué hay en el segundo monitor",
                    "qué tengo en la pantalla", "qué tengo en mi pantalla",
                    "qué tengo en mi segunda pantalla", "qué tengo en la segunda pantalla",
                    "que ves",
                    "analiza mi pantalla", "analiza la pantalla",
                    "analiza mi segunda pantalla", "analiza la segunda pantalla",
                ],
                descripcion="Describe con visión IA lo que hay en la pantalla indicada.",
            ),
            Intencion(
                id="lee_mi_pantalla",
                prioridad=3160,
                handler=self._h_lee_mi_pantalla,
                frases=[
                    "lee mi pantalla", "lee la pantalla",
                    "lee mi segunda pantalla", "lee la segunda pantalla",
                    "lee el segundo monitor", "lee mi segundo monitor",
                    "lee mi otra pantalla", "lee la otra pantalla",
                    "qué dice la pantalla", "qué dice mi pantalla",
                    "qué dice mi segunda pantalla", "qué dice la segunda pantalla",
                    "extrae el texto",
                ],
                descripcion="Extrae el texto de la pantalla por OCR y lo resume.",
            ),

            # --- Calendario y Drive ---
            Intencion(
                id="que_tengo_pendiente",
                prioridad=3170,
                handler=self._h_que_tengo_pendiente,
                frases=["qué tengo pendiente", "mis eventos", "mi agenda",
                        "revisa mi agenda"],
                descripcion="Lista los próximos eventos de Google Calendar.",
            ),
            Intencion(
                id="busca_en_mi_drive",
                prioridad=3180,
                handler=self._h_busca_en_mi_drive,
                frases=["busca en mi drive", "busca en google drive"],
                descripcion="Busca archivos en Google Drive.",
            ),

            # --- Web ---
            Intencion(
                id="busca_en_internet",
                prioridad=3190,
                handler=self._h_busca_en_internet,
                frases=["busca en internet", "busca en google", "búscame"],
                excluye=["en spotify", "de spotify", "por spotify",
                         "en youtube", "de youtube", "por youtube"],
                descripcion="Busca en la web y abre los resultados.",
            ),
            Intencion(
                id="navega_a",
                prioridad=3200,
                handler=self._h_navega_a,
                modo="empieza",
                frases=["navega a", "abre la página"],
                descripcion="Abre una URL en el navegador.",
            ),

            # --- Memoria a largo plazo ---
            Intencion(
                id="recuerda_que",
                prioridad=3210,
                handler=self._h_recuerda_que,
                # El espacio final es deliberado: "recuerda que" sin nada
                # detrás no tiene dato que guardar.
                frases=["recuerda que ", "guarda que "],
                descripcion="Guarda un dato en la memoria permanente.",
            ),
            Intencion(
                id="te_acuerdas",
                prioridad=3220,
                handler=self._h_te_acuerdas,
                frases=["te acuerdas", "recuerdas", "cuál es mi", "quién soy"],
                descripcion="Consulta la memoria con el modelo local.",
            ),

            # --- Agente de desarrollo ---
            Intencion(
                id="programa_un",
                prioridad=3230,
                handler=self._h_programa_un,
                frases=["programa un", "desarrolla un", "crea un script",
                        "escribe código"],
                descripcion="Genera un script en Python y lo ejecuta aislado.",
            ),

            # --- Archivos ---
            Intencion(
                id="crea_un_archivo",
                prioridad=3240,
                handler=self._h_crea_un_archivo,
                modo="empieza",
                frases=["crea un archivo", "crea una nota", "crea el archivo"],
                excluye=[
                    "word", "docx", ".docx", "pdf", ".pdf",
                    "excel", "xlsx", ".xlsx", "powerpoint", "pptx", ".pptx",
                    "html", ".html", "python", ".py", "javascript", ".js",
                    "css", ".css", "json", ".json", "csv", ".csv",
                    "markdown", ".md", "diapositivas", "presentación", "presentacion",
                    "hoja de cálculo", "hoja de calculo", "página web", "pagina web",
                    "juego", "código", "codigo", "script", "programa",
                ],
                descripcion="Crea un archivo de texto, opcionalmente con contenido.",
            ),
            Intencion(
                id="elimina_el_archivo",
                prioridad=3250,
                handler=self._h_elimina_el_archivo,
                frases=["elimina el archivo", "borra el archivo"],
                descripcion="Envía un archivo a la papelera.",
            ),
            Intencion(
                id="renombra_el_archivo",
                prioridad=3260,
                handler=self._h_renombra_el_archivo,
                frases=["renombra el archivo"],
                requiere=[" a "],
                descripcion="Renombra un archivo.",
            ),
            Intencion(
                id="mueve_el_archivo",
                prioridad=3270,
                handler=self._h_mueve_el_archivo,
                frases=["mueve el archivo"],
                requiere=[" a "],
                descripcion="Mueve un archivo a otra carpeta.",
            ),

            # --- Inventario ---
            Intencion(
                id="agrega_al_inventario",
                prioridad=3280,
                handler=self._h_agrega_al_inventario,
                modo="empieza",
                frases=["agrega al inventario", "añade al inventario"],
                descripcion="Suma unidades de un artículo al inventario.",
            ),
            Intencion(
                id="quita_del_inventario",
                prioridad=3290,
                handler=self._h_quita_del_inventario,
                modo="empieza",
                frases=["quita del inventario", "elimina del inventario"],
                descripcion="Resta o elimina un artículo del inventario.",
            ),
            Intencion(
                id="cuanto_tengo_de",
                prioridad=3300,
                handler=self._h_cuanto_tengo_de,
                frases=["cuánto tengo de", "cuántos tengo de"],
                descripcion="Consulta cuántas unidades hay de un artículo.",
            ),
            Intencion(
                id="muestrame_el_inventario",
                prioridad=3310,
                handler=self._h_muestrame_el_inventario,
                frases=["muéstrame el inventario",
                        "qué hay en el inventario", "ver inventario"],
                descripcion="Lista el inventario completo.",
            ),
            Intencion(
                id="leer_o_abrir_archivo",
                prioridad=3320,
                handler=self._h_leer_o_abrir_archivo,
                frases=list(COMANDOS_ARCHIVO),
                descripcion="Abre un archivo, o lo lee y lo resume.",
            ),

            # --- Teclado ---
            # El espacio final importa: "escribe" a secas no trae nada que
            # teclear, y "escribe código" es del agente de desarrollo.
            Intencion(
                id="escribe",
                prioridad=3330,
                handler=self._h_escribe,
                frases=["escribe ", "redacta "],
                descripcion="Teclea un texto en la ventana activa.",
            ),
            Intencion(
                id="presiona",
                prioridad=3340,
                handler=self._h_presiona,
                frases=["presiona ", "pulsa "],
                descripcion="Pulsa una tecla o combinación.",
            ),

            # --- Casa inteligente ---
            Intencion(
                id="iot_dispositivo",
                prioridad=3350,
                handler=self._h_iot_dispositivo,
                modo="empieza",
                frases=["enciende", "prende", "apaga"],
                descripcion="Enciende o apaga un dispositivo de la casa.",
            ),
            Intencion(
                id="modo_cine",
                prioridad=3360,
                handler=self._h_modo_cine,
                frases=["modo cine", "modo película", "buenos días"],
                descripcion="Activa una escena de casa inteligente.",
            ),

            # --- Atajos y programas ---
            # Estos verbos van SIEMPRE antes que Spotify y YouTube: si no,
            # "abre spotify" se interpreta como una búsqueda dentro del
            # servicio, porque "spotify" es subcadena de la frase.
            Intencion(
                id="nueva_pestana",
                prioridad=3370,
                handler=self._h_nueva_pestana,
                frases=["nueva pestaña", "cerrar ventana", "cierra esta ventana",
                        "cerrar pestaña", "escritorio"],
                descripcion="Atajos de ventana y escritorio.",
            ),
            Intencion(
                id="cerrar_programa",
                prioridad=3380,
                handler=self._h_cerrar_programa,
                # "empieza" y no "contiene", como su gemela abrir_programa.
                #
                # Con "contiene", CUALQUIER frase con "cierra", "cerrar" o
                # "mata" dentro caía aquí -incluso dentro de otra palabra:
                # "en-cierra"-. Preguntarle "¿cómo cierra un negocio sus
                # cuentas?" no era una conversación, era un intento de matar
                # un proceso llamado "un negocio sus cuentas". Y como es la
                # penúltima intención de la tabla, se llevaba todo lo que
                # nadie hubiera reclamado antes.
                #
                # Ninguna frase del corpus cambia de destino: las cinco que
                # hay con "cierra" empiezan por ella.
                modo="empieza",
                frases=["cerrar", "cierra", "ciérrame", "ciérralo", "ciérrala",
                        "ciérramelo", "ciérramela", "cierro", "cierre",
                        "sierra", "sierro", "mata"],
                descripcion="Cierra un programa o el último archivo/programa abierto.",
            ),
            Intencion(
                id="abrir_programa",
                prioridad=3390,
                handler=self._h_abrir_programa,
                modo="empieza",
                frases=["abre", "abrir", "ábreme", "abro", "abra", "inicia", "iniciar"],
                descripcion="Abre un programa o una web conocida.",
            ),

            # --- Descargas ---
            Intencion(
                id="cambia_la_carpeta_de_descargas_a",
                prioridad=3400,
                handler=self._h_cambia_la_carpeta_de_descargas_a,
                modo="empieza",
                frases=["cambia la carpeta de descargas a",
                        "guarda las descargas en", "descarga las cosas en"],
                descripcion="Cambia la carpeta donde se guardan las descargas.",
            ),
            # 3385, no 3410: tiene que ganarle a abrir_programa (3390), que
            # empieza por "abre" y si no se la lleva, dejando esta inalcanzable.
            # Mismo patrón que navega_a con "abre la página": lo específico
            # antes que el verbo genérico.
            Intencion(
                id="abre_la_carpeta_de_descargas",
                prioridad=3385,
                handler=self._h_abre_la_carpeta_de_descargas,
                frases=["abre la carpeta de descargas",
                        "muéstrame la carpeta de descargas",
                        "abre mis descargas"],
                descripcion="Abre la carpeta de descargas en el explorador.",
            ),

            # --- Multimedia ---
            # Antes que Spotify/YouTube: esa sección captura cualquier frase
            # con "youtube", y "descarga el video de youtube X" caería ahí.
            Intencion(
                id="descarga_el_video",
                prioridad=3420,
                handler=self._h_descarga_el_video,
                frases=["descarga el video", "descarga un video", "descarga video"],
                descripcion="Descarga un vídeo con yt-dlp.",
            ),
            Intencion(
                id="descarga_el_audio",
                prioridad=3430,
                handler=self._h_descarga_el_audio,
                frases=["descarga el audio", "descarga la música",
                        "descarga mp3", "descarga la canción"],
                descripcion="Descarga solo el audio de un vídeo.",
            ),
            Intencion(
                id="convierte_el_archivo",
                prioridad=3440,
                handler=self._h_convierte_el_archivo,
                frases=["convierte el archivo"],
                requiere=[" a "],
                descripcion="Convierte un archivo multimedia a otro formato.",
            ),
            Intencion(
                id="spotify",
                prioridad=3450,
                handler=self._h_spotify,
                frases=["spotify"],
                excluye=["en youtube", "de youtube", "por youtube"],
                descripcion="Reproduce una búsqueda en Spotify.",
            ),
            Intencion(
                id="youtube",
                prioridad=3460,
                handler=self._h_youtube,
                frases=["youtube", "reproduce"],
                descripcion="Reproduce una búsqueda en YouTube.",
            ),
        ])
        prefijos_especiales = {
            "enviar_correo": ["manda", "envía"] + [
                f"escribe {articulo}{canal}"
                for articulo in ("", "un ")
                for canal in ("correo", "email", "whatsapp", "mensaje")],
            "agendar_macro": [f"{verbo} {articulo}macro"
                              for verbo in ("agenda", "agendar", "agéndame")
                              for articulo in ("", "la ", "una ")],
            "ver_macros": ["ver macros", "ver las macros", "ver mis macros",
                           "qué macros", "mis macros"],
            "eliminar_macro": [f"{verbo} {articulo}macro"
                               for verbo in ("elimina", "eliminar", "cancela", "cancelar")
                               for articulo in ("", "la ")],
            "luces_rgb": ["luces rgb", "luz rgb", "iluminación rgb", "color rgb"] + [
                f"{verbo} {objetivo}"
                for verbo in ("enciende", "apaga", "prende", "pon", "cambia")
                for objetivo in ("las luces rgb", "luces rgb", "la luz rgb", "luz rgb",
                                 "la iluminación rgb", "iluminación rgb", "el color rgb",
                                 "color rgb", "el color de las luces rgb")],
            "retroarch": ["retroarch", "estado de retroarch", "cómo está retroarch"] + [
                f"{verbo} {objetivo}"
                for verbo in ("pausa", "reanuda", "reinicia", "resetea")
                for objetivo in ("retroarch", "el retroarch", "el juego en retroarch",
                                 "el juego de retroarch")] + [
                f"{verbo} el estado {preposicion} retroarch"
                for verbo in ("guarda", "carga")
                for preposicion in ("de", "en")] + [
                "avance rápido en retroarch", "avance rápido de retroarch",
                "activa el avance rápido en retroarch", "activa el avance rápido de retroarch"],
            "spotify": [
                "spotify", "reproduce", "reproducir", "reproduzco", "reproduzca",
                "reprodúceme", "pon", "ponme", "poner", "ponga", "ponle", "pongo",
                "escucha", "escuchar", "escucho", "quiero escuchar", "quiero oír",
                "quiero poner", "busca", "búscame", "buscar", "busco", "toca", "play",
            ],
            "youtube": [
                "youtube", "reproduce", "reproducir", "reproduzco", "reproduzca",
                "reprodúceme", "pon", "ponme", "poner", "ponga", "busca", "búscame",
                "buscar", "busco", "escucha", "escuchar", "quiero ver", "quiero escuchar",
            ],
            "nueva_pestana": ["nueva pestaña", "cerrar ventana", "cierra esta ventana",
                              "cerrar pestaña", "escritorio"],
        }
        for intencion in registro:
            if not intencion.solo_gesto:
                intencion.prefijos_orden = prefijos_especiales.get(intencion.id, intencion.frases)
        return registro

    # ------------------------------------------------------------
    # Manejadores: confirmación y cancelación
    # ------------------------------------------------------------
    def _h_confirmar_envio(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.comms.confirmar_envio()}")

    def confirmaciones_para_isla(self):
        from kalix_confirmaciones import RevisionOrden
        revisiones = [self.comms.revision_pendiente(), self.terminal.revision_pendiente()]
        pendiente = self._confirmacion_pendiente
        if pendiente is not None:
            limite = int(self.config.get("Automation", "confirm_timeout") or 60)
            revisiones.append(RevisionOrden(pendiente["clave"], "accion", "Acción de Kalix",
                                            pendiente["descripcion"], pendiente["creado"] + limite))
        ahora = time.time()
        return tuple(revision for revision in revisiones if revision and ahora <= revision.vence)

    def decidir_desde_isla(self, revision, aceptar):
        verbo = "Confirmar" if aceptar else "Descartar"
        return self.encolar(f"{verbo} · {revision.titulo}", origen="isla", decision=(revision, aceptar))

    def _resolver_revision(self, revision, aceptar):
        # Se comprueba en el trabajador, una vez atendidas las órdenes previas.
        # Dos solicitudes idénticas siguen teniendo claves diferentes.
        if revision not in self.confirmaciones_para_isla():
            self._responder("[KALIX]: Esa solicitud caducó, cambió o ya fue atendida.")
            return False
        if revision.tipo == "terminal":
            if aceptar:
                self._h_confirmar_comando("", "", revision)
            else:
                self._responder(f"[KALIX]: {self.terminal.cancelar(revision)}")
        elif revision.tipo == "envio":
            resolver = self.comms.confirmar_envio if aceptar else self.comms.cancelar_envio
            self._responder(f"[KALIX]: {resolver(revision)}")
        elif aceptar:
            self._confirmar(revision)
        else:
            self._cancelar_confirmacion(revision)
        return True

    def _h_confirmar_comando(self, texto, texto_lower, esperada=None):
        self.terminal.actualizar_nivel_seguridad(
            self.config.get("System", "security_level") or "normal")
        self._responder(f"[KALIX]: {self.terminal.confirmar(esperada)}")

    def _h_confirmar(self, texto, texto_lower):
        if self.terminal.hay_pendiente():
            self._h_confirmar_comando(texto, texto_lower)
        elif self.comms.hay_borrador_pendiente():
            self._responder(f"[KALIX]: {self.comms.confirmar_envio()}")
        else:
            self._confirmar()

    def _h_cancelar(self, texto, texto_lower):
        pendientes = self._descartar_pendientes()
        self.cancelar_en_curso()
        self._responder("[KALIX]: Cancelado. No ejecuté las acciones pendientes." if pendientes
                        else "[KALIX]: No había nada pendiente que cancelar.")

    def _descartar_pendientes(self):
        """Desarma los tres gestores, también en el corte rápido y el freno."""
        descartados = []
        with self._bloqueo_confirmacion:
            if getattr(self, "_confirmacion_pendiente", None):
                self._confirmacion_pendiente = None
                descartados.append("la confirmación pendiente")
        terminal = getattr(self, "terminal", None)
        if terminal is not None and terminal.hay_pendiente():
            terminal.cancelar()
            descartados.append("el comando de terminal pendiente")
        comms = getattr(self, "comms", None)
        if comms is not None and comms.hay_borrador_pendiente():
            comms.cancelar_envio()
            descartados.append("el envío pendiente")
        return descartados

    # ------------------------------------------------------------
    # Manejadores: energía, sesión y estado del equipo
    # ------------------------------------------------------------
    def _h_bloquea_la_pantalla(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.manos.bloquear_pc()}")

    def _h_cancela_el_apagado(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.manos.cancelar_apagado()}")

    def _h_apaga_el_equipo(self, texto, texto_lower):
        self._pedir_confirmacion(
            "Voy a apagar el equipo en 30 segundos",
            lambda: self.manos.apagar_pc(30)
        )

    def _h_reinicia_el_equipo(self, texto, texto_lower):
        self._pedir_confirmacion(
            "Voy a reiniciar el equipo en 30 segundos",
            lambda: self.manos.reiniciar_pc(30)
        )

    def _h_suspende_el_equipo(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.manos.suspender_pc()}")

    def _h_cierra_la_sesion(self, texto, texto_lower):
        self._pedir_confirmacion(
            "Voy a cerrar tu sesión de Windows", self.manos.cerrar_sesion)

    def _h_vacia_la_papelera(self, texto, texto_lower):
        self._pedir_confirmacion(
            "Voy a vaciar la papelera de reciclaje de forma permanente",
            self.manos.vaciar_papelera
        )

    def _h_toma_una_captura(self, texto, texto_lower):
        carpeta = self.config.get("Paths", "screenshot_folder")
        mensaje, _ = self.manos.capturar_pantalla(carpeta)
        self._responder(f"[KALIX]: {mensaje}",
                        widget=("Captura", mensaje, "📸", 4000))

    def _h_cuanta_bateria(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.manos.estado_bateria()}")

    def _h_activa_el_wifi(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.manos.controlar_wifi(True)}")

    def _h_desactiva_el_wifi(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.manos.controlar_wifi(False)}")

    # ------------------------------------------------------------
    # Manejadores: diagnóstico y seguridad
    # ------------------------------------------------------------
    def _h_estado_del_sistema(self, texto, texto_lower):
        reporte = SystemMonitor.reporte_completo()
        self._responder(f"[KALIX]: {reporte}",
                        widget=("Núcleo", "Signos vitales leídos", "💓", 5000))

    def _h_escanea_mis_puertos(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SEGURIDAD] 🔐 Escaneando puertos locales...")
        self.widget_signal.emit("Seguridad", "Auditando exposición...", "🔐", 0)

        def auditar():
            datos = self.auditor.analizar_exposicion("127.0.0.1")
            reporte = self.auditor.reporte_legible("127.0.0.1", reporte=datos)
            resumen = self.auditor.resumen_hablado("127.0.0.1", reporte=datos)
            self._responder(
                f"[KALIX (Seguridad)]:\n{reporte}", resumen,
                widget=("Seguridad", "Auditoría completada", "✅", 5000),
                bloqueante=True)

        threading.Thread(target=auditar, daemon=True).start()

    def _h_que_hay_en_mi_red(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SEGURIDAD] 📡 Barriendo la red local...")

        def barrer():
            equipos = self.auditor.descubrir_equipos()
            if equipos:
                self._responder(
                    "[KALIX (Red)]: Equipos detectados:\n  " + "\n  ".join(equipos),
                    f"Encontré {len(equipos)} equipos conectados a tu red.",
                    bloqueante=True)
            else:
                self._responder("[KALIX]: No detecté otros equipos en tu red local.",
                                bloqueante=True)

        threading.Thread(target=barrer, daemon=True).start()

    # ------------------------------------------------------------
    # Manejadores: terminal
    # ------------------------------------------------------------
    def _h_ejecuta_en_la_terminal(self, texto, texto_lower):
        comando = texto  # el original: la consola distingue mayúsculas
        for basura in ["ejecuta en la terminal", "ejecuta el comando",
                       "corre el comando", "en la consola ejecuta"]:
            if texto_lower.startswith(basura):
                comando = texto[len(basura):].strip()
                break

        self.terminal.actualizar_nivel_seguridad(
            self.config.get("System", "security_level") or "normal")
        estado, mensaje = self.terminal.ejecutar(comando)

        icono = {"ok": "💻", "confirmar": "⚠️", "bloqueado": "🛑"}.get(estado, "💻")

        # La salida cruda de un comando no se dicta: puede ser enorme.
        dictado = ("Comando ejecutado. Te dejo la salida en la consola."
                   if estado == "ok" else mensaje)
        self._responder(f"[KALIX (Terminal)]:\n{mensaje}", dictado,
                        widget=("Terminal", f"{estado}: {comando[:40]}", icono, 5000))
        return estado == "ok"

    def _h_historial_de_comandos(self, texto, texto_lower):
        self.terminal_signal.emit(f"[KALIX]:\n{self.terminal.ver_historial()}")

    # ------------------------------------------------------------
    # Manejadores: ventanas y portapapeles
    # ------------------------------------------------------------
    def _h_que_ventanas_tengo(self, texto, texto_lower):
        resumen = self.ui_nativa.resumen_ventanas()
        cuantas = len(self.ui_nativa.listar_ventanas())
        self._responder(
            f"[KALIX]:\n{resumen}",
            f"Tienes {cuantas} ventanas abiertas. Te las listo en pantalla.")

    def _h_control_de_ventana(self, texto, texto_lower):
        for prefijo, nombre_metodo in sorted(
                PREFIJOS_VENTANA.items(), key=lambda par: len(par[0]), reverse=True):
            if texto_lower.startswith(prefijo):
                objetivo = texto_lower[len(prefijo):].strip()
                # "la ventana del navegador" -> el que tenga por defecto
                objetivo = self.manos.resolver_alias_navegador(objetivo)
                metodo = getattr(self.ui_nativa, nombre_metodo)
                self._responder(f"[KALIX]: {metodo(objetivo)}")
                return

    def _h_minimiza_todo(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.ui_nativa.minimizar_todo()}")

    def _h_divide_la_pantalla_con(self, texto, texto_lower):
        resto = texto_lower.split("divide la pantalla con", 1)[1]
        izquierda, derecha = partir_en_dos(resto, " y ", desde_el_final=False)
        if izquierda is None:
            self._responder(
                "[KALIX]: Dime las dos ventanas: divide la pantalla con "
                "chrome y spotify.")
            return
        # "divide la pantalla con el navegador y spotify"
        izquierda = self.manos.resolver_alias_navegador(izquierda)
        derecha = self.manos.resolver_alias_navegador(derecha)
        self._responder(
            f"[KALIX]: {self.ui_nativa.dividir_pantalla(izquierda, derecha)}")

    def _h_que_hay_en_el_portapapeles(self, texto, texto_lower):
        contenido = self.ui_nativa.leer_portapapeles()
        # Se escribe entero pero solo se dictan los primeros 300 caracteres:
        # el portapapeles puede traer una parrafada.
        self._responder(f"[KALIX (Portapapeles)]: {contenido}", contenido[:300])

    def _h_copia_al_portapapeles(self, texto, texto_lower):
        contenido = texto[len("copia al portapapeles"):].strip()
        self._responder(f"[KALIX]: {self.ui_nativa.escribir_portapapeles(contenido)}")

    # ------------------------------------------------------------
    # Manejadores: mensajería y Google
    # ------------------------------------------------------------
    def _h_tengo_correos(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] 📧 Consultando Gmail...")
        self.widget_signal.emit("Gmail", "Revisando bandeja...", "📧", 4000)
        resumen = self.comms.resumen_bandeja()
        self._responder(f"[KALIX (Gmail)]:\n{resumen}", resumen)

    def _h_busca_en_mi_correo(self, texto, texto_lower):
        consulta = texto_lower
        for basura in ["busca en mi correo", "busca correos de"]:
            if texto_lower.startswith(basura):
                consulta = texto_lower[len(basura):].strip()
                break
        resultado = self.comms.buscar_mensajes(consulta)
        self._responder(f"[KALIX (Gmail)]:\n{resultado}", resultado)

    def _h_enviar_correo(self, texto, texto_lower):
        coincidencia = PATRON_ENVIO.search(texto_lower)
        tipo = coincidencia.group(1)
        destino = coincidencia.group(2).strip()
        canal = "whatsapp" if tipo == "whatsapp" else "correo"

        # El cuerpo del mensaje se saca del texto ORIGINAL. El patrón se
        # busca sobre texto_lower porque es ahí donde casan las palabras
        # clave, pero coger de ahí también el mensaje significaba enviar el
        # correo entero en minúsculas, nombres propios incluidos.
        #
        # Se vuelve a buscar en vez de recortar por índices: texto_lower
        # viene además recortado y sin el nombre de KALIX delante, así que
        # las posiciones de una cadena no valen para la otra.
        en_original = PATRON_ENVIO_ORIGINAL.search(texto)
        mensaje = (en_original.group(3) if en_original
                   else coincidencia.group(3)).strip()

        _listo, revision = self.comms.preparar_envio(canal, destino, mensaje)
        self._responder(f"[KALIX (Mensajería)]:\n{revision}", revision)

    def _h_estado_de_mensajeria(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.comms.estado()}")

    def _h_conecta_mi_cuenta_de_google(self, texto, texto_lower):
        self._responder(
            ">>> [GOOGLE] 🔐 Abriendo la ventana de autorización...",
            "Abriendo el navegador para que autorices tu cuenta de Google.",
        )

        def autorizar():
            # En un hilo aparte: run_local_server() se queda esperando a
            # que el usuario complete el consentimiento en el navegador.
            exito, mensaje = self.google.reautorizar()
            self._responder(
                f"[KALIX (Google)]: {mensaje}",
                widget=("Google", "Cuenta conectada" if exito else "Sin autorizar",
                        "✅" if exito else "⚠️", 6000),
                bloqueante=True)

        threading.Thread(target=autorizar, daemon=True).start()

    def _h_estado_de_google(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.google.estado_conexion()}")

    # ------------------------------------------------------------
    # Manejadores: modo estudiante
    # ------------------------------------------------------------
    @staticmethod
    def _recortar_prefijo(texto, texto_lower, prefijos, por_defecto=None):
        """
        Quita del texto original el prefijo que lo disparó.

        Normaliza el texto y los prefijos para comparar tildes y mayúsculas,
        pero recorta sobre el original para conservar el contenido dictado.
        """
        limpio = normalizar_intencion(texto)
        for prefijo in sorted(prefijos, key=len, reverse=True):
            normal = normalizar_intencion(prefijo)
            if limpio.startswith(normal):
                for fin in range(1, len(texto) + 1):
                    if normalizar_intencion(texto[:fin]) == normal:
                        if fin == len(texto) or texto[fin].isspace() or texto[fin] in ',.:;¿?¡!':
                            return texto[fin:].strip()
                        # Una tilde descompuesta no termina la palabra: avanza
                        # hasta incluirla antes de comprobar el separador.
                        if normalizar_intencion(texto[:fin + 1]) == normal:
                            continue
                        break
        return texto if por_defecto is None else por_defecto

    def _sin_nombre(self, texto):
        # Las herramientas de medición consultan un núcleo creado con
        # __new__, sin configuración ni hardware. __dict__ evita acceder
        # a un atributo ausente de ese QObject todavía sin inicializar.
        config = self.__dict__.get("config")
        nombre = str((config.get("Voice", "wake_word") if config is not None else None)
                     or "kalix").strip()
        # También se aplica a entradas escritas; VoiceEngine ya recorta
        # la llamada oral una vez validado el anti-eco.
        from wake_word import separar_llamada_kalix
        llamada, resto = separar_llamada_kalix(texto.strip())
        if not llamada:
            resto = self._recortar_prefijo(texto.strip().lstrip("¿¡"), texto.lower(), [nombre])
        resto = resto.lstrip(" \t.,;:¿¡")
        for _ in range(3):
            nuevo = self._recortar_prefijo(resto, resto.lower(), [
                "por favor", "porfa", "oye", "hey", "ey",
                "me puedes", "me podrías", "puedes", "podrías",
                "quiero que", "te pido que", "necesito que",
                "hazme el favor de", "me haces el favor de",
            ])
            if nuevo == resto:
                break
            resto = nuevo.lstrip(" \t.,;:¿¡")
        return resto

    def _h_activa_el_modo_estudiante(self, texto, texto_lower):
        mensaje = (self.estudiante.desactivar() if "desactiva" in texto_lower
                   else self.estudiante.alternar())
        icono = "🎓" if self.estudiante.activo else "📴"
        self._responder(f"[KALIX]: {mensaje}",
                        widget=("Modo Estudiante", mensaje, icono, 6000))

    def _h_parafrasea(self, texto, texto_lower):
        contenido = self._recortar_prefijo(
            texto, texto_lower,
            ["parafrasea esto", "parafrasea", "reescribe esto", "reescribe"])
        desde_pantalla = not contenido or "la pantalla" in texto_lower
        self._trabajo_academico(
            "Parafraseando",
            lambda: self.estudiante.parafrasear(
                texto=None if desde_pantalla else contenido,
                desde_pantalla=desde_pantalla)
        )

    def _h_resume_texto(self, texto, texto_lower):
        contenido = self._recortar_prefijo(
            texto, texto_lower,
            ["resúmeme esto", "resumeme esto", "resume esto", "resúmeme",
             "resumeme", "resume"])
        desde_pantalla = not contenido or "la pantalla" in texto_lower
        self._trabajo_academico(
            "Resumiendo",
            lambda: self.estudiante.resumir(
                texto=None if desde_pantalla else contenido,
                desde_pantalla=desde_pantalla)
        )

    def _h_explicame(self, texto, texto_lower):
        tema = self._recortar_prefijo(
            texto, texto_lower, ["explícame", "explicame", "explica"])
        nivel = "niño" if any(
            f in texto_lower for f in
            ["como si fuera un niño", "como a un niño", "simple"]) else "medio"
        self._trabajo_academico(
            "Explicando", lambda: self.estudiante.explicar(tema, nivel))

    def _h_genera_un_cuestionario(self, texto, texto_lower):
        self._trabajo_academico(
            "Cuestionario",
            lambda: self.estudiante.generar_cuestionario(desde_pantalla=True)
        )

    def _h_resuelve_paso_a_paso(self, texto, texto_lower):
        problema = self._recortar_prefijo(texto, texto_lower,
            ["resuelve paso a paso", "resuélvelo paso a paso", "resuelve este ejercicio"])
        self._trabajo_academico(
            "Resolviendo",
            lambda: self.estudiante.resolver_paso_a_paso(problema))

    def _h_traduce(self, texto, texto_lower):
        resto = self._recortar_prefijo(
            texto, texto_lower, ["tradúceme", "traduce"])

        idioma = "inglés"
        coincidencia = re.search(
            r'\ba[l]?\s+(inglés|ingles|francés|frances|alemán|aleman|'
            r'portugués|portugues|italiano|japonés|japones)\b', texto_lower)
        if coincidencia:
            idioma = coincidencia.group(1)
            resto = re.sub(r'\ba[l]?\s+' + coincidencia.group(1) + r'\b', '',
                           resto, flags=re.IGNORECASE).strip()

        desde_pantalla = not resto
        self._trabajo_academico(
            "Traduciendo",
            lambda: self.estudiante.traducir(
                texto=None if desde_pantalla else resto, idioma=idioma,
                desde_pantalla=desde_pantalla)
        )

    def _h_genera_una_cita(self, texto, texto_lower):
        datos = self._recortar_prefijo(texto, texto_lower,
            ["genera una cita de", "genera una cita", "cita en apa de",
             "cita en apa", "hazme una cita de", "hazme una cita"])
        self._trabajo_academico(
            "Cita", lambda: self.estudiante.generar_cita(datos))

    # ------------------------------------------------------------
    # Manejadores: simplificación de tareas
    # ------------------------------------------------------------
    def _h_simplifica_la_tarea(self, texto, texto_lower):
        tarea = self._recortar_prefijo(texto, texto_lower, ["simplifica la tarea de", "simplifica la tarea",
                       "ayúdame a organizar", "ayudame a organizar",
                       "divide la tarea de", "divide la tarea",
                       "descompón la tarea de", "descompon la tarea de",
                       "por dónde empiezo con", "por donde empiezo con",
                       "por dónde empiezo", "por donde empiezo"])

        self.widget_signal.emit("Tareas", "Dividiendo en pasos...", "🧩", 0)

        def mostrar(resultado):
            exito, mensaje = resultado
            self.terminal_signal.emit(f"[KALIX (Tareas)]: {mensaje}")
            if exito:
                self.terminal_signal.emit(self.simplificador.ver_todos_los_pasos())
            self._responder(
                texto_voz=mensaje,
                widget=("Tareas", "Guía lista" if exito else "No pude dividirla",
                        "✅" if exito else "⚠️", 5000),
                bloqueante=True)

        self._trabajo_en_turno(lambda: self.simplificador.iniciar_guia(tarea), mostrar)

    def _h_simplificador_en_curso(self, texto, texto_lower):
        t = normalizar_intencion(texto_lower)
        if any(f in t for f in ("siguiente paso", "siguiente", "ya lo hice",
                                "listo el paso")):
            self._responder(f"[KALIX]: {self.simplificador.siguiente_paso()}")
        elif any(f in t for f in ("paso anterior", "vuelve atras",
                                  "el anterior")):
            self._responder(f"[KALIX]: {self.simplificador.paso_anterior()}")
        elif any(f in t for f in ("repite el paso", "repiteme el paso",
                                  "cual era el paso")):
            self._responder(f"[KALIX]: {self.simplificador.repetir_paso()}")
        elif any(f in t for f in ("como voy", "cuanto falta")):
            self._responder(f"[KALIX]: {self.simplificador.progreso()}")
        elif any(f in t for f in ("cancela la tarea", "deja la tarea",
                                  "termina la guia")):
            self.simplificador.finalizar()
            self._responder("[KALIX]: Guía de tarea cerrada.")

    # ------------------------------------------------------------
    # Manejadores: lector continuo
    # ------------------------------------------------------------
    def _h_lectura_continua(self, texto, texto_lower):
        with self._bloqueo_estado:
            if not self.lector_continuo_activo:
                self.lector_continuo_activo = True
                activado = True
                hilo = getattr(self, "_hilo_lector_continuo", None)
                if hilo is None or not hilo.is_alive():
                    self._hilo_lector_continuo = threading.Thread(
                        target=self._lector_continuo_worker, daemon=True)
                    self._hilo_lector_continuo.start()
            else:
                self.lector_continuo_activo = False
                activado = False

        if activado:
            self._responder(
                ">>> [LECTOR CONTINUO] 📖 Activado.",
                "Lector continuo activado. Te leeré la pantalla cada vez que cambie.",
                widget=("Lector Continuo", "Vigilando cambios en pantalla", "📖", 5000)
            )
        else:
            self._responder(">>> [LECTOR CONTINUO] ⏹️ Desactivado.",
                            "Lector continuo desactivado.")

    def _h_deten_el_lector(self, texto, texto_lower):
        with self._bloqueo_estado:
            self.lector_continuo_activo = False
        self._responder("[KALIX]: Lector continuo detenido.")

    def _finalizar_hilo_lector_continuo(self):
        with self._bloqueo_estado:
            if getattr(self, "_hilo_lector_continuo", None) is threading.current_thread():
                self._hilo_lector_continuo = None
            if self.lector_continuo_activo and self.running:
                self._hilo_lector_continuo = threading.Thread(
                    target=self._lector_continuo_worker, daemon=True)
                self._hilo_lector_continuo.start()

    # ------------------------------------------------------------
    # Manejadores: auto-edición y código propio
    # ------------------------------------------------------------
    def _h_analiza_tu_codigo(self, texto, texto_lower):
        objetivo = ""
        for basura in ("analiza el archivo de código", "analiza el archivo de codigo",
                       "analiza tu código", "analiza tu codigo",
                       "analiza el módulo", "analiza el modulo"):
            if basura in texto_lower:
                objetivo = texto_lower.split(basura, 1)[1].strip(" .,;:¿?¡!")
                break
        if not objetivo:
            normal = normalizar_intencion(texto_lower)
            for basura in ("analiza el archivo de codigo",
                           "analiza tu codigo",
                           "analiza el modulo"):
                if basura in normal:
                    objetivo = normal.split(basura, 1)[1].strip(" .,;:¿?¡!")
                    break

        if not objetivo:
            self._responder(
                "[KALIX]: Dime qué módulo quieres que analice, por ejemplo "
                "'analiza el módulo voice_engine'.")
            return

        if not objetivo.endswith(".py"):
            objetivo += ".py"
        self._responder(
            f"[KALIX (DevAgent)]:\n{self.dev_agent.analizar_archivo(objetivo)}",
            f"Analicé {objetivo}. Te dejo el desglose en la consola.")

    def _h_tus_copias_de_seguridad(self, texto, texto_lower):
        self.terminal_signal.emit(f"[KALIX]:\n{self.dev_agent.resumen_backups()}")

    def _h_restaura_el_archivo(self, texto, texto_lower):
        objetivo = texto_lower[len("restaura el archivo"):].strip()
        if not objetivo.endswith(".py"):
            objetivo += ".py"
        self._pedir_confirmacion(
            f"Voy a restaurar {objetivo} desde su última copia de seguridad",
            lambda: self.dev_agent.restaurar_backup(objetivo)[1]
        )

    # ------------------------------------------------------------
    # Manejadores: memoria a largo plazo
    # ------------------------------------------------------------
    def _h_que_recuerdas(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.brain.memory.estadisticas()}")

    def _h_olvida_que(self, texto, texto_lower):
        dato = texto_lower
        for basura in ["olvida que", "olvida lo de", "borra el recuerdo de",
                       "borra el recuerdo"]:
            if texto_lower.startswith(basura):
                dato = texto_lower[len(basura):].strip()
                break
        exito, mensaje = self.brain.memory.olvidar(dato)
        self._responder(f"[KALIX]: {mensaje}")

    def _limpiar_historial_completo(self):
        limpiar_corto = getattr(self.brain, "limpiar_historial_reciente", None)
        if callable(limpiar_corto):
            limpiar_corto()
        self._ultimo_contexto_agente = None
        return self.brain.memory.limpiar_conversaciones()[1]

    def _h_borra_el_historial_de_conversaciones(self, texto, texto_lower):
        self._pedir_confirmacion(
            "Voy a borrar todo el historial de conversaciones (los datos que "
            "me pediste guardar se conservan)",
            self._limpiar_historial_completo
        )

    # ------------------------------------------------------------
    # Manejadores: reloj y clima
    # ------------------------------------------------------------
    def _h_que_hora_es(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] 🕐 Consultando reloj del sistema...")
        self._responder(f"[KALIX]: {self.manos.obtener_hora_fecha()}")

    def _h_que_clima_hace(self, texto, texto_lower):
        self.terminal_signal.emit(
            ">>> [SISTEMA] 🌦️ Consultando servicio meteorológico...")
        ciudad = None
        if " en " in texto_lower:
            # rsplit y no split: "qué clima hace hoy en Osaka" tiene dos
            # " en " potenciales y la ciudad va siempre en el último.
            ciudad = texto_lower.rsplit(" en ", 1)[1].strip(" .,;:¿?¡!")
            # Coletillas que el usuario añade al final y que no son parte
            # del nombre de la ciudad.
            ciudad = re.sub(
                r'\s+(ahora|hoy|ahorita|en este momento|por favor)$', '',
                ciudad).strip()
        self._responder(f"[KALIX]: {self.manos.obtener_clima(ciudad or None)}")

    # ------------------------------------------------------------
    # Manejadores: volumen, brillo e iluminación
    # ------------------------------------------------------------
    def _h_sube_el_volumen(self, texto, texto_lower):
        numeros = re.findall(r'\d+', texto_lower)
        if "pon el volumen" in texto_lower and numeros:
            respuesta = self.manos.controlar_volumen("nivel", int(numeros[0]))
        elif "sube" in texto_lower:
            respuesta = self.manos.controlar_volumen("subir")
        elif "baja" in texto_lower:
            respuesta = self.manos.controlar_volumen("bajar")
        elif "silencia" in texto_lower:
            respuesta = self.manos.controlar_volumen("silenciar")
        else:
            respuesta = self.manos.controlar_volumen("activar")
        self._responder(f"[KALIX]: {respuesta}")

    def _h_sube_el_brillo(self, texto, texto_lower):
        numeros = re.findall(r'\d+', texto_lower)
        if "pon el brillo" in texto_lower and numeros:
            respuesta = self.manos.controlar_brillo("nivel", int(numeros[0]))
        elif "sube" in texto_lower:
            respuesta = self.manos.controlar_brillo("subir")
        else:
            respuesta = self.manos.controlar_brillo("bajar")
        self._responder(f"[KALIX]: {respuesta}")

    def _h_luces_rgb(self, texto, texto_lower):
        self.widget_signal.emit("RGB", "Ajustando iluminación...", "🎨", 4000)
        orden = normalizar_intencion(texto_lower).strip()
        if orden.startswith("apaga "):
            respuesta = self.rgb.apagar()
        elif orden.startswith(("enciende ", "prende ")):
            respuesta = self.rgb.encender()
        else:
            colores = sorted(self.rgb.COLORES.keys(), key=len, reverse=True)
            color_pedido = next(
                (color for color in colores if normalizar_intencion(color) in orden),
                None)
            respuesta = (self.rgb.set_color(color_pedido) if color_pedido
                         else "No entendí a qué color quieres cambiar las luces.")
        self._responder(f"[KALIX]: {respuesta}")

    # ------------------------------------------------------------
    # Manejadores: macros, piloto automático y emulación
    # ------------------------------------------------------------
    def _h_ejecuta_la_macro(self, texto, texto_lower):
        nombre_macro = quitar_palabras(
            texto_lower,
            ["ejecuta la macro", "inicia la macro", "inicia la rutina"])

        self.terminal_signal.emit(
            f">>> [SISTEMA] Buscando habilidad: '{nombre_macro}'...")
        exito, _ = self.motor_macros.ejecutar_macro(nombre_macro)

        if exito:
            respuesta = f"Ejecutando protocolo {nombre_macro}, Arquitecto."
        else:
            respuesta = (f"Lo siento, no tengo ninguna macro llamada "
                         f"{nombre_macro} en mi memoria.")
        self._responder(f"[KALIX]: {respuesta}")

    def _h_activa_el_piloto_automatico(self, texto, texto_lower):
        resto = quitar_palabras(
            texto_lower,
            ["activa el piloto automático con la macro",
             "activa el piloto automatico con la macro",
             "inicia el piloto automático con la macro",
             "inicia el piloto automatico con la macro",
             "inicia el piloto con la macro",
             "activa el piloto con la macro",
             "activa el piloto automático con",
             "activa el piloto automatico con",
             "inicia el piloto automático con",
             "inicia el piloto automatico con",
             "activa el piloto automático",
             "activa el piloto automatico",
             "inicia el piloto automático",
             "inicia el piloto automatico"])

        numeros = re.findall(r'\d+', resto)
        repeticiones = int(numeros[0]) if numeros else None
        nombre_macro = re.sub(r'\d+', '', resto).replace("veces", "").strip()

        self.widget_signal.emit(
            "Piloto Automático", f"Iniciando bucle: {nombre_macro}", "🎮", 5000)
        _, respuesta = self.autopilot.iniciar(nombre_macro, repeticiones=repeticiones)
        self._responder(f"[KALIX]: {respuesta}")

    def _h_deten_el_piloto_automatico(self, texto, texto_lower):
        respuesta = self.autopilot.detener()
        self.widget_signal.emit("Piloto Automático", "Detenido.", "🛑", 4000)
        self._responder(f"[KALIX]: {respuesta}")

    def _h_retroarch(self, texto, texto_lower):
        t = normalizar_intencion(texto_lower).strip()
        if re.match(r"^retroarch\b", t):
            t = t[len("retroarch"):].lstrip(" ,:;")
        if re.match(r"^(pausa|reanuda)\b", t):
            respuesta = self.retroarch.pausar()
        elif re.match(r"^(reinicia|resetea)\b", t):
            respuesta = self.retroarch.reiniciar()
        elif t.startswith("guarda el estado"):
            respuesta = self.retroarch.guardar_estado()
        elif t.startswith("carga el estado"):
            respuesta = self.retroarch.cargar_estado()
        elif t.startswith(("avance rapido", "activa el avance rapido")):
            respuesta = self.retroarch.avance_rapido()
        elif t.startswith(("estado de retroarch", "como esta retroarch")):
            respuesta = self.retroarch.obtener_estado()
        else:
            respuesta = ("No entendí qué acción de RetroArch quieres. Puedo "
                         "pausar, reiniciar, guardar/cargar estado o consultar "
                         "el estado.")
        self._responder(f"[KALIX]: {respuesta}")

    # ------------------------------------------------------------
    # Manejadores: agendado de macros
    # ------------------------------------------------------------
    def _h_agendar_macro(self, texto, texto_lower):
        try:
            coincidencia = re.search(
                r"ag[eé]nda\w*\s+(?:(?:la|una)\s+)?macro\s+(.+?)\s+para\s+las\s+(\d{1,2}:\d{2})\s*"
                r"(am|pm|a\.m\.|p\.m\.|de la tarde|de la noche|de la mañana|de la manana)?",
                texto, re.IGNORECASE)

            if not coincidencia:
                self._responder(
                    "[KALIX]: No entendí la hora. Dímelo por ejemplo: agenda "
                    "la macro mate para las 8:30 pm.")
                return

            nombre_macro = coincidencia.group(1).strip()
            hora_obj = datetime.strptime(coincidencia.group(2).strip(), "%H:%M")
            indicador = (coincidencia.group(3) or "").lower()

            if any(m in indicador for m in ("pm", "p.m.", "tarde", "noche")):
                if hora_obj.hour < 12:
                    hora_obj = hora_obj.replace(hour=hora_obj.hour + 12)
            elif any(m in indicador for m in ("am", "a.m.", "mañana")):
                if hora_obj.hour == 12:
                    hora_obj = hora_obj.replace(hour=0)

            hora_24 = hora_obj.strftime("%H:%M")
            self.db.agregar_tarea(f"Ejecutar macro {nombre_macro}",
                                  f"macro:{nombre_macro}", hora_24)
            self._responder(
                f"[KALIX]: Hecho, Arquitecto. La macro {nombre_macro} ha sido "
                f"enlazada a la línea temporal a las {hora_24}.")
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR SCHEDULER]: {str(e)}")

    def _h_ver_macros(self, texto, texto_lower):
        tareas = self.db.obtener_tareas_pendientes()
        if not tareas:
            self._responder(
                "[KALIX]: La línea temporal está despejada. No hay macros agendadas.")
            return

        lineas = "Tienes los siguientes eventos en el cronograma:\n"
        dictado = "Tienes las siguientes rutinas pendientes: "
        for t_id, _t_comando, t_desc, t_hora in tareas:
            lineas += f"  - [ID {t_id}] {t_desc} a las {t_hora}\n"
            dictado += (f"Macro {t_id}, "
                        f"{t_desc.replace('Ejecutar macro', '')} a las {t_hora}. ")

        self._responder(f"[KALIX]:\n{lineas}", dictado)

    def _h_eliminar_macro(self, texto, texto_lower):
        numeros = [int(s) for s in re.findall(r'\d+', texto)]
        if not numeros:
            self._responder(
                "[KALIX]: Por favor, indícame el ID numérico exacto de la "
                "macro que deseas cancelar.")
            return

        id_borrar = numeros[0]
        if self.db.eliminar_tarea(id_borrar):
            respuesta = (f"Evento {id_borrar} borrado de la línea temporal de "
                         f"forma permanente.")
        else:
            respuesta = f"No encontré ningún evento activo con el ID {id_borrar}."
        self._responder(f"[KALIX]: {respuesta}")

    # ------------------------------------------------------------
    # Manejadores: modos de entorno
    # ------------------------------------------------------------
    def _h_modo_trabajo(self, texto, texto_lower):
        self._responder(
            ">>> [SISTEMA] 🛡️ Iniciando Protocolo de Concentración...",
            "Activando modo trabajo. Preparando tu entorno.",
            widget=("Modo Trabajo", "Cerrando distracciones. Iniciando IDE.",
                    "💼", 7000))
        try:
            self.terminal_signal.emit(
                f">>> [SISTEMA] ✅ {self.manos.activar_modo_trabajo()}")
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR MODO TRABAJO]: {str(e)}")

    # Control por gestos
    def _h_activa_los_gestos(self, texto, texto_lower):
        """
        El interruptor. Viene apagado y hay que pedirlo a propósito.

        El interruptor enciende el seguimiento. Para ejecutar una acción
        hace falta además sostener una palma como llave y mostrar otra mano.
        """
        apagar = "desactiva" in texto_lower or "apaga" in texto_lower
        if self.gestos_activos or apagar:
            self._parar_gestos()
            self._responder(
                texto_voz="Control por gestos desactivado.",
                widget=("Gestos", "Ya no miro tus manos.", "🖐️", 4000))
            return

        try:
            self._arrancar_gestos()
        except Exception as e:
            self._responder(f">>> [ERROR GESTOS] No pude encenderlos: {e}",
                            "No pude encender el control por gestos.")
            return False
        self._responder(
            texto_voz="Gestos activados. Mantén una palma abierta como llave. Con la otra mano, usa el índice para mover el puntero, pellizca para hacer clic o desliza la palma abierta para cambiar de pestaña. Cierra el puño de esa mano para apagar los gestos.",
            widget=("Gestos", "Palma quieta = llave · Otra mano = acciones · Comandos de manos en el HUD",
                    "🖐️", 6000))

    def _arrancar_gestos(self):
        """Enciende un bucle propio de esta sesión de gestos."""
        from gestos_camara import BucleDeGestos
        from gestos_engine import InterpreteDeGestos
        if self.bucle_gestos is not None and getattr(self.bucle_gestos, "activo", False):
            if self.gestos_activos:
                return
            raise RuntimeError("El bucle de gestos todavía se está deteniendo.")
        self._sesion_gestos = getattr(self, "_sesion_gestos", 0) + 1
        sesion = self._sesion_gestos
        self._resto_puntero_gestos = (0., 0.)
        self._ultimo_gesto_ejecutado = None
        sensibilidad = self.config.get("Gestos", "sensibilidad_puntero") or 30
        # Cada activación tiene sus propios callbacks y su intérprete. Un
        # aviso Qt o fallo tardío del bucle anterior no pertenece a esta.
        self.bucle_gestos = BucleDeGestos(
            camara=self.vision.camara,
            al_emitir=lambda intencion: self.gesto_signal.emit(intencion, sesion),
            al_fallar=lambda error: self._fallo_de_gestos(error, sesion),
            al_estado=lambda estado: self._estado_de_gestos(estado, sesion),
            al_puntero=lambda delta, t, revision: self.puntero_gestos_signal.emit(
                (delta, t, revision), sesion),
            interprete=InterpreteDeGestos(
                exigir_candado=True,
                puntero_continuo=True,
                sensibilidad_puntero=max(.1, min(1., float(sensibilidad) / 100))),
            fps=15)
        try:
            self.bucle_gestos.arrancar()
            if self.bucle_gestos.error:
                raise RuntimeError(self.bucle_gestos.error)
            if sesion != self._sesion_gestos:
                raise RuntimeError("La activación de gestos fue cancelada.")
        except Exception:
            if sesion == self._sesion_gestos:
                self.gestos_activos = False
                self._sesion_gestos += 1
                self.estado_gestos_signal.emit("apagado")
            raise
        self.gestos_activos = True
        self.estado_gestos_signal.emit(self.bucle_gestos.interprete.diagnostico["estado"])

    def cambiar_sensibilidad_gestos(self, valor):
        self._resto_puntero_gestos = (0., 0.)
        if self.bucle_gestos is not None:
            self.bucle_gestos.cambiar_sensibilidad_puntero(float(valor) / 100)

    def vista_de_gestos(self, visible):
        bucle = getattr(self, "bucle_gestos", None)
        if bucle is None:
            return None
        vista = bucle.tomar_vista(visible and self.gestos_activos)
        if vista is not None:
            if time.perf_counter() - vista["t"] > .75:
                return None
            vista["ultima_accion"] = getattr(self, "_ultimo_gesto_ejecutado", None)
        return vista

    def _mover_puntero_gestos(self, muestra, sesion):
        """Movimiento breve en Qt; descarta muestras antiguas y sin permiso actual."""
        if (not self.gestos_activos or sesion != self._sesion_gestos
                or not getattr(self, "_puntero_gestos_activo", True)):
            return
        delta, t, revision = muestra
        bucle = self.bucle_gestos
        estado = bucle.interprete.diagnostico if bucle is not None else {}
        if (not estado.get("habilitado") or estado.get("puntero") is None
                or revision != bucle._revision_modo
                or not 0 <= time.perf_counter() - t <= .20):
            self._resto_puntero_gestos = (0., 0.)
            return
        from PyQt6.QtGui import QCursor, QGuiApplication
        from gestos_puntero import destino_en_pantallas
        pantallas = [(r.x(), r.y(), r.width(), r.height())
                     for p in QGuiApplication.screens() for r in (p.geometry(),)]
        if not pantallas:
            return
        pos = QCursor.pos()
        resto = getattr(self, "_resto_puntero_gestos", (0., 0.))
        x, y = destino_en_pantallas((pos.x() + resto[0], pos.y() + resto[1]), delta, pantallas)
        ix, iy = round(x), round(y)
        self._resto_puntero_gestos = (x - ix, y - iy)
        QCursor.setPos(ix, iy)

    def _estado_de_gestos(self, estado, sesion):
        if sesion == getattr(self, "_sesion_gestos", None):
            self.estado_gestos_signal.emit(estado)

    def _fallo_de_gestos(self, error, sesion=None):
        """Desarma la entrada si el bucle pierde la cámara tras activarse."""
        if sesion is not None and sesion != getattr(self, "_sesion_gestos", None):
            return
        self.gestos_activos = False
        self._sesion_gestos = getattr(self, "_sesion_gestos", 0) + 1
        self.estado_gestos_signal.emit("apagado")
        self.terminal_signal.emit(f">>> [ERROR GESTOS] Control desactivado: {error}")

    def _parar_gestos(self):
        """
        Apaga los gestos y suelta la cámara si no queda nadie mirando.

        Seguro de llamar aunque nunca se hayan encendido: lo usa también el
        freno de emergencia, que no puede permitirse comprobar estados.
        """
        self.gestos_activos = False
        self._sesion_gestos = getattr(self, "_sesion_gestos", 0) + 1
        self.estado_gestos_signal.emit("apagado")
        if self.bucle_gestos is not None:
            try:
                self.bucle_gestos.parar()
            except Exception:
                pass

    def _ejecutar_gesto(self, id_intencion, sesion=None):
        """
        Punto de entrada de un gesto, ya en el hilo de la interfaz.

        Llega por señal de Qt desde el hilo del bucle: tocar widgets desde
        aquel hilo revienta la aplicación.

        Un gesto NO trae texto, así que no se puede resolver por frase.
        Se busca por id, que es para lo que existe Registro.por_id().
        """
        if not self.gestos_activos:
            return
        if sesion is None or sesion != getattr(self, "_sesion_gestos", None):
            return
        if (self.bucle_gestos is not None
                and not self.bucle_gestos.interprete.diagnostico.get("habilitado", False)):
            # Una señal encolada antes de retirar la llave no conserva permiso.
            return
        intencion = self.registro.por_id(id_intencion)
        if intencion is None:
            self.terminal_signal.emit(
                f">>> [GESTOS] '{id_intencion}' no está registrada.")
            return
        self.ultima_intencion = intencion.id
        try:
            # Los manejadores reciben (texto, texto_lower) porque vienen del
            # camino de la voz. Un gesto no tiene texto: se le pasa su
            # propio id, que es lo más honesto que hay y sirve para el log.
            intencion.handler(id_intencion, id_intencion)
            nombres = {"gesto_clic": "Clic enviado", "gesto_parar": "Gestos apagados",
                       "gesto_colocar_ventana": "Atajo enviado: ventana al otro monitor",
                       "gesto_pestana_siguiente": "Atajo enviado: siguiente pestaña",
                       "gesto_pestana_anterior": "Atajo enviado: pestaña anterior"}
            self._ultimo_gesto_ejecutado = nombres.get(id_intencion, id_intencion)
        except Exception as e:
            self._ultimo_gesto_ejecutado = f"Falló: {id_intencion}"
            self._responder(f">>> [ERROR] El gesto '{intencion.id}' falló: {e}",
                            "Algo falló al ejecutar ese gesto.")

    def _h_gesto_clic(self, texto, texto_lower):
        pyautogui.click()
        self.terminal_signal.emit(">>> [GESTOS] 🤏 clic")

    def _h_gesto_parar(self, texto, texto_lower):
        """
        El puño apaga los gestos, y no cierra nada.

        Es el gesto con más acierto de los medidos (100%, confianza 0,83) y
        el más natural para frenar. Darle "cerrar pestaña" sería gastar el
        gesto más fiable en la acción que peor se recupera de un error.
        """
        self._parar_gestos()
        self._responder(
            texto_voz="Gestos apagados.",
            widget=("Gestos", "Puño cerrado: dejo de mirarte las manos.", "✊", 4000))

    def _h_gesto_colocar_ventana(self, texto, texto_lower):
        """
        Manda la ventana activa a la otra pantalla.

        Win+Shift+flecha es lo que ya hace Windows: en este equipo la segunda
        pantalla vive en X negativa (de -1920 a 0).
        """
        pyautogui.hotkey("win", "shift", "left")
        self.terminal_signal.emit(">>> [GESTOS] ✌️ ventana a la otra pantalla")

    def _h_gesto_pestana_siguiente(self, texto, texto_lower):
        pyautogui.hotkey("ctrl", "tab")
        self.terminal_signal.emit(">>> [GESTOS] 👉 siguiente pestaña")

    def _h_gesto_pestana_anterior(self, texto, texto_lower):
        pyautogui.hotkey("ctrl", "shift", "tab")
        self.terminal_signal.emit(">>> [GESTOS] 👈 pestaña anterior")

    def _h_activa_el_centinela(self, texto, texto_lower):
        with self._bloqueo_estado:
            if not self.centinela_activo:
                self.centinela_activo = True
                activado = True
                hilo = getattr(self, "_hilo_centinela", None)
                if hilo is None or not hilo.is_alive():
                    self._hilo_centinela = threading.Thread(
                        target=self._sentinel_worker, daemon=True)
                    self._hilo_centinela.start()
            else:
                self.centinela_activo = False
                activado = False

        if activado:
            self._responder(
                texto_voz="Modo centinela activado. Vigilaré tu presencia.",
                widget=("Modo Centinela",
                        "Cámara activa. Pausaré la música si te vas.",
                        "🛡️", 5000))
        else:
            self._responder(
                texto_voz="Modo centinela desactivado.",
                widget=("Modo Centinela", "Vigilancia desactivada.", "🛑", 5000))

    # ------------------------------------------------------------
    # Manejadores: visión y lectura de pantalla
    # ------------------------------------------------------------
    @staticmethod
    def _resolver_pantalla_objetivo(texto_lower):
        """Identifica qué monitor pidió el usuario (0=todas, 1=principal, 2=segunda, 3=tercera)."""
        normal = normalizar_intencion(texto_lower)
        if any(p in normal for p in (
            "todas las pantallas", "ambas pantallas", "las dos pantallas",
            "todos los monitores", "ambos monitores",
        )):
            return 0, "todas las pantallas"
        if any(p in normal for p in (
            "segunda pantalla", "pantalla 2", "pantalla dos",
            "segundo monitor", "monitor 2", "monitor dos",
            "otra pantalla", "otro monitor",
        )):
            return 2, "la segunda pantalla"
        if any(p in normal for p in (
            "tercera pantalla", "pantalla 3", "pantalla tres",
            "tercer monitor", "monitor 3", "monitor tres",
        )):
            return 3, "la tercera pantalla"
        if any(p in normal for p in (
            "primera pantalla", "pantalla 1", "pantalla uno",
            "primer monitor", "monitor 1", "monitor uno",
            "pantalla principal",
        )):
            return 1, "la pantalla principal"
        return 1, "la pantalla principal"

    def _h_mira_mi_pantalla(self, texto, texto_lower):
        screen_idx, pantalla_nom = self._resolver_pantalla_objetivo(texto_lower)
        self._responder(
            f">>> [SISTEMA] 👁️ Activando Nervio Óptico en {pantalla_nom}...",
            "Enfocando mi visión.",
            widget=("Visión IA", f"Analizando {pantalla_nom}...", "👁️", 5000))
        try:
            ruta_imagen = self.vision.capture_screen(screen_idx)
            if ruta_imagen:
                # Con pocas palabras la frase es el disparador, no la pregunta.
                prompt = (texto if len(texto_lower.split()) > 4
                          else f"Describe de forma concisa qué estás viendo en {pantalla_nom}.")
                with self._pensando_con_ia(modo="pensando", detalle=f"Analizando {pantalla_nom}...") as turno:
                    respuesta = self.brain.query_vision(prompt=prompt,
                                                        image_path=ruta_imagen)
                self.vision.clean_vision()
                if not self._turno_vigente(turno):
                    return
                self._responder(f"[KALIX (Visión)]: {respuesta}")
            else:
                self._responder(f"[KALIX]: No pude capturar {pantalla_nom}.")
        except Exception as e:
            if self._es_error_tipo(e, CanceladoPorUsuario):
                return
            self.terminal_signal.emit(f">>> [ERROR VISIÓN]: {str(e)}")
            self._responder(texto_voz=self._excusa_de_ia(e))

    def _h_lee_mi_pantalla(self, texto, texto_lower):
        screen_idx, pantalla_nom = self._resolver_pantalla_objetivo(texto_lower)

        self.terminal_signal.emit(
            f">>> [SISTEMA] 📖 Activando Córtex Visual (OCR) en {pantalla_nom}...")
        self.widget_signal.emit(
            "Blind Reader", f"Extrayendo texto de {pantalla_nom}...", "📖", 5000)

        try:
            texto_extraido = self.vision.read_screen(screen_idx)
            if es_error_visual(texto_extraido):
                self._responder(
                    f">>> [OCR]: {texto_extraido}",
                    "No logré encontrar texto legible en la pantalla.")
                return

            self.terminal_signal.emit(
                ">>> [OCR] Texto extraído. Enviando a Antigravity para resumen "
                "contextual...")
            prompt = (
                "He extraído este texto de mi pantalla usando OCR. Resúmelo de "
                "forma conversacional y dímelo de manera natural. Si es código "
                f"o muy largo, dame solo el contexto general:\n\n{texto_extraido}")
            with self._pensando_con_ia(modo="pensando", detalle="Resumiendo texto...") as turno:
                respuesta = self.brain.generate(prompt=prompt)
            if not self._turno_vigente(turno):
                return
            self._responder(f"[KALIX (OCR)]: {respuesta}")
        except Exception as e:
            if self._es_error_tipo(e, CanceladoPorUsuario):
                return
            self.terminal_signal.emit(f">>> [ERROR OCR]: {str(e)}")
            self._responder(texto_voz=self._excusa_de_ia(e))

    # ------------------------------------------------------------
    # Manejadores: calendario, Drive y web
    # ------------------------------------------------------------
    def _h_que_tengo_pendiente(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] 📅 Consultando Google Calendar...")
        self.widget_signal.emit("Google Calendar", "Sincronizando eventos...",
                                "📅", 5000)
        self._responder(f"[KALIX (Calendar)]: {self.google.get_upcoming_events()}")

    def _h_busca_en_mi_drive(self, texto, texto_lower):
        consulta = quitar_palabras(
            texto_lower, ["busca en mi drive", "busca en google drive"])
        if not consulta:
            return
        self.widget_signal.emit("Google Drive", f"Buscando: {consulta}...",
                                "☁️", 5000)
        self._responder(f"[KALIX (Drive)]: {self.google.search_drive_files(consulta)}")

    def _h_busca_en_internet(self, texto, texto_lower):
        quiere_resumen, tema_limpio = self._separar_resumen_busqueda(texto, texto_lower)
        consulta = quitar_palabras(
            tema_limpio.lower(), ["busca en internet", "busca en google", "busca en mi navegador",
                                  "busca en el navegador", "búscame", "buscame", "por favor"])
        if not consulta:
            return
        self.widget_signal.emit("Búsqueda Web", f"Buscando: {consulta}...",
                                "🌐", 5000)
        aviso_web = self.manos.buscar_en_internet(consulta)
        if not quiere_resumen:
            self._responder(f"[KALIX]: {aviso_web}")
            return
        self._responder(
            f">>> [BÚSQUEDA] 🌐 {aviso_web}",
            f"Abriendo el navegador y preparando un resumen sobre {consulta}.",
            widget=("Resumen Web", f"Resumiendo: {consulta}...", "🌐", 0))
        self._resumir_busqueda_web(consulta)

    def _h_navega_a(self, texto, texto_lower):
        # Se recorta sobre el texto ORIGINAL: los IDs de una URL distinguen
        # mayúsculas y texto_lower las destruiría.
        url = self._recortar_prefijo(
            texto, texto_lower, ["navega a", "abre la página", "abre la pagina"])
        url_original = _URL_RE.search(texto)
        if url_original:
            url = url_original.group(0)
        self._responder(f"[KALIX]: {self.manos.abrir_url(url.strip())}")

    # ------------------------------------------------------------
    # Manejadores: memoria a largo plazo
    # ------------------------------------------------------------
    def _h_recuerda_que(self, texto, texto_lower):
        dato = self._recortar_prefijo(texto, texto_lower, ["recuerda que", "guarda que"])

        exito, motivo = self.brain.memory.remember(dato)
        if exito:
            self.widget_signal.emit("Hipocampo", "Recuerdo inyectado.", "🧠", 4000)
            self._responder(
                f">>> [HIPOCAMPO] ✅ Vector almacenado: '{dato}'",
                "Dato guardado en mi memoria permanente.")
        else:
            # Sin este else, un fallo del Hipocampo era indistinguible del
            # éxito: KALIX no decía nada y el usuario daba por guardado un
            # dato que no lo estaba.
            self._responder(f">>> [HIPOCAMPO] ❌ {motivo}",
                            "No pude guardar ese dato en mi memoria.")

    def _h_te_acuerdas(self, texto, texto_lower):
        cfg = getattr(self, "config", None)
        proveedor = ((cfg.get("IA", "provider") if cfg is not None else None) or "agy_cli").lower()
        if proveedor not in ("agy_cli", "ollama"):
            proveedor = "agy_cli"
        disponible = getattr(self.brain, "proveedor_disponible", None)
        if callable(disponible) and not disponible(proveedor):
            proveedor = "ollama"
        self.terminal_signal.emit(
            f">>> [SISTEMA] 🧠 Consultando memoria ({proveedor})...")
        try:
            con_respaldo = bool(
                cfg.get("IA", "auto_fallback") if cfg is not None else False
            )
            with self._pensando_con_ia(modo="pensando", detalle="Consultando memoria...") as turno:
                respuesta = self.brain.generate(
                    prompt=texto,
                    provider=proveedor,
                    con_respaldo=con_respaldo,
                )
            if not self._turno_vigente(turno):
                return
            self._responder(f"[KALIX]: {respuesta}")
        except Exception as e:
            if self._es_error_tipo(e, CanceladoPorUsuario):
                return
            self.terminal_signal.emit(f">>> [ERROR MEMORIA]: {str(e)}")
            self._responder(texto_voz=self._excusa_de_ia(e))

    # ------------------------------------------------------------
    # Manejadores: agente de desarrollo y tareas agénticas (agy CLI)
    # ------------------------------------------------------------
    @staticmethod
    def _es_error_tipo(error, clase):
        return isinstance(clase, type) and issubclass(clase, BaseException) and isinstance(error, clase)

    @staticmethod
    def _ruta_escritorio_real():
        """Devuelve la ruta real del Escritorio en Windows (contemplando OneDrive)."""
        perfil = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        candidatos = [
            os.path.join(perfil, "OneDrive", "Desktop"),
            os.path.join(perfil, "OneDrive", "Escritorio"),
            os.path.join(perfil, "Desktop"),
            os.path.join(perfil, "Escritorio"),
        ]
        for ruta in candidatos:
            if os.path.isdir(ruta):
                return ruta
        return os.path.join(perfil, "Desktop")

    @staticmethod
    def _separar_resumen_busqueda(texto, texto_lower):
        """Detecta si una orden de búsqueda pide además un resumen hablado."""
        patron = re.compile(
            r'\s+(?:y\s+)?(?:hazme\s+un\s+resumen(?:\s+del\s+tema)?|dame\s+un\s+resumen(?:\s+del\s+tema)?|'
            r'res[uú]melo|res[uú]meme(?:lo)?|resume\s+el\s+tema)\s*$',
            re.IGNORECASE,
        )
        m = patron.search(texto)
        if not m:
            return False, texto
        return True, texto[:m.start()].strip(" ,.;:")

    @staticmethod
    def _es_peticion_agente(texto_lower):
        """
        Decide cuándo enviar una orden en modo CLI directamente a Antigravity
        (`agy_cli`) en lugar de la vía conversacional rápida (`gemini_cli`).

        Antigravity se encarga de tareas con efectos reales en disco o código:
        crear/editar documentos (Word, Excel, PowerPoint, PDF), programar juegos,
        páginas web (HTML/CSS/JS), scripts, proyectos o ejecutar/guardar archivos.
        Preguntas puras o explicaciones ("qué es...", "explícame...") siguen
        yendo a Gemini CLI.
        """
        normal = normalizar_intencion(texto_lower).strip()
        if not normal:
            return False

        # Preguntas o explicaciones informativas puras van a Gemini CLI,
        # salvo que explícitamente pidan crear/guardar un archivo real.
        prefijos_pregunta = (
            "que es ", "quien es ", "quien fue ", "como funciona ", "como se ",
            "explicame ", "explica ", "dime ", "cual es ", "por que ",
            "cuando ", "donde ", "cuanto ", "traduce ",
        )
        pide_guardar = any(
            k in normal for k in (
                "guardalo", "guarda en", "en mi escritorio", "en el escritorio",
                "en un archivo", "en word", "en pdf", "en excel", "en html",
            )
        )
        if normal.startswith(prefijos_pregunta) and not pide_guardar:
            return False

        # Verbos inequívocos de programación / desarrollo: bastan por sí solos
        # cuando van seguidos de una orden concreta (ej. "programa el juego de snake").
        if re.search(
            r"\b(?:programa|programame|desarrolla|desarrollame|codifica|codificame)\b",
            normal,
        ):
            if not normal.startswith(("que ", "como ", "por que ", "explicame ")):
                return True

        verbos_accion = (
            "genera", "crea", "hazme", "haz ", "elabora", "arma ",
            "redacta y guarda", "escribe un", "escribe una", "construye",
            "edita", "modifica", "arregla", "corrige", "refactoriza",
            "depura", "convierte", "exporta", "guarda", "guardalo",
            "ejecuta", "corre ", "correrlo", "correlo",
        )
        if not any(v in normal for v in verbos_accion):
            return False

        objetivos = (
            # Documentos y oficina
            "documento word", "archivo word", "en word", ".docx", "docx",
            "archivo excel", "en excel", "hoja de calculo", ".xlsx", "xlsx",
            "presentacion", "powerpoint", ".pptx", "pptx", "diapositivas",
            "documento pdf", "archivo pdf", "en pdf", ".pdf",
            "documento", "archivo", "fichero", "carpeta", "informe en", "guion en",
            # Código, web, juegos y datos
            "html", ".html", "pagina web", "sitio web", "css", "javascript",
            "python", ".py", "script", "codigo", "programa", "aplicacion", "app ",
            "juego", "interfaz", "servidor", "api", "sql", "json", "csv",
            "markdown", ".md", "proyecto", "repositorio", "pruebas", "tests",
            # Ubicaciones en disco o petición de abrir/ejecutar lo creado
            "en mi escritorio", "en el escritorio", "en descargas",
            "en mis documentos", "en documentos", "en el workspace",
            "y correrlo", "y correlo", "y ejecutalo", "y abrelo",
        )
        return any(obj in normal for obj in objetivos)

    @staticmethod
    def _pide_abrir_resultado_agente(texto_lower):
        """Detecta si el usuario pidió abrir, correr, mostrar o jugar lo que cree el agente."""
        normal = normalizar_intencion(texto_lower)
        patrones = (
            r"\b(?:corre|correr|correrlo|correlo|correla)\b",
            r"\b(?:ejecuta|ejecutar|ejecutalo|ejecutarlo|ejecutala)\b",
            r"\b(?:abre|abrir|abrelo|abrirlo|abrela|abrirmelo)\b",
            r"\b(?:muestra|mostrar|muestramelo|muestralo|ensenamelo)\b",
            r"\b(?:juega|jugar|jugarlo|lanzalo|lanzar)\b",
            r"\ben\s+(?:el|mi)\s+navegador\b",
        )
        return any(re.search(p, normal) for p in patrones)

    @staticmethod
    def _snapshot_carpeta(directorio):
        """Foto rápida `{ruta_abs: mtime_ns}` de los archivos de primer nivel."""
        if not directorio or not os.path.isdir(directorio):
            return {}
        foto = {}
        try:
            for nombre in os.listdir(directorio):
                ruta = os.path.join(directorio, nombre)
                if os.path.isfile(ruta):
                    try:
                        foto[os.path.abspath(ruta)] = os.stat(ruta).st_mtime_ns
                    except OSError:
                        pass
        except OSError:
            pass
        return foto

    _EXTS_AUTOABRIR = frozenset({
        ".html", ".htm", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt",
        ".pdf", ".txt", ".md", ".png", ".jpg", ".jpeg", ".webp", ".svg",
        ".mp3", ".mp4", ".wav",
    })

    @classmethod
    def _archivos_creados_para_abrir(cls, directorio, snapshot_previo):
        """Devuelve archivos nuevos/modificados lanzables ordenados por prioridad."""
        actual = cls._snapshot_carpeta(directorio)
        nuevos = []
        for ruta, mtime in actual.items():
            nombre = os.path.basename(ruta)
            if nombre.startswith(("~$", ".")):
                continue
            ext = os.path.splitext(nombre)[1].lower()
            if ext not in cls._EXTS_AUTOABRIR:
                continue
            prev = snapshot_previo.get(ruta)
            if prev is None or mtime > prev:
                prioridad = 0 if ext in (".html", ".htm") else (
                    1 if ext in (".docx", ".pdf", ".xlsx", ".pptx") else 2
                )
                nuevos.append((prioridad, -mtime, ruta))
        nuevos.sort()
        return [ruta for _, _, ruta in nuevos]

    def _usa_cerebro_cli_agente(self):
        """¿Está disponible Antigravity CLI como cerebro de KALIX?"""
        disponible = getattr(self.brain, "proveedor_disponible", None)
        if not callable(disponible) or not disponible("agy_cli"):
            return False
        proveedor = (self.config.get("IA", "provider") or "agy_cli").lower()
        return proveedor != "ollama"

    def _resumir_busqueda_web(self, consulta):
        prompt = (
            f"Busca información actualizada en la web sobre: '{consulta}'. "
            "Haz un resumen claro, directo y natural de los puntos principales "
            "en un párrafo breve listo para ser leído en voz alta, sin Markdown ni listas."
        )
        try:
            proveedor = (self.config.get("IA", "provider") or "agy_cli").lower()
            if proveedor not in ("agy_cli", "ollama"):
                proveedor = "agy_cli"
            with self._pensando_con_ia(modo="pensando", detalle=f"Resumiendo {consulta[:32]}") as turno:
                respuesta = self.brain.generate(
                    prompt=prompt,
                    provider=proveedor,
                    con_respaldo=bool(self.config.get("IA", "auto_fallback")),
                )
            if not self._turno_vigente(turno):
                return False
            self._responder(
                f"[KALIX (Resumen Web)]: {respuesta}",
                widget=("Resumen Web", "Resumen listo.", "✅", 5000))
            return True
        except Exception as e:
            if self._es_error_tipo(e, CanceladoPorUsuario):
                return False
            self.terminal_signal.emit(f">>> [ERROR RESUMEN WEB]: {e}")
            self._responder(texto_voz=self._excusa_de_ia(e))
            return False

    @classmethod
    def _archivos_tocados_agente(cls, directorio, snapshot_previo):
        """Devuelve todos los archivos creados o modificados por el agente, más nuevos primero."""
        actual = cls._snapshot_carpeta(directorio)
        tocados = []
        for ruta, mtime in actual.items():
            nombre = os.path.basename(ruta)
            if nombre.startswith(("~$", ".")):
                continue
            prev = snapshot_previo.get(ruta)
            if prev is None or mtime > prev:
                tocados.append((-mtime, ruta))
        tocados.sort()
        return [ruta for _, ruta in tocados]

    def _obtener_contexto_agente_reciente(self, max_edad_segundos=3600):
        """Devuelve la última tarea reciente del agente (desde el router o caché local)."""
        obtener = getattr(getattr(self, "brain", None), "ultimo_contexto_agente", None)
        if callable(obtener):
            try:
                ctx = obtener(max_edad_segundos=max_edad_segundos)
                if isinstance(ctx, dict) and ctx.get("peticion"):
                    return ctx
            except Exception:
                pass
        local = getattr(self, "_ultimo_contexto_agente", None)
        if isinstance(local, dict) and local.get("peticion"):
            ts = float(local.get("timestamp") or 0.0)
            if max_edad_segundos is None or ts <= 0 or (time.time() - ts) <= max_edad_segundos:
                return dict(local)
        return None

    def _es_continuacion_agente(self, texto_lower):
        """
        Detecta correcciones, reportes de fallo o ajustes sobre la última tarea
        del agente aunque el usuario no repita palabras como 'html' o 'archivo'
        (p. ej. 'corrige los fantasmas, solo el rojo se mueve', 'arréglalo').
        """
        ctx = self._obtener_contexto_agente_reciente()
        if not ctx:
            return False

        normal = normalizar_intencion(texto_lower).strip(" .,;:¿?¡!")
        if not normal:
            return False

        prefijos_info = (
            "que es ", "quien ", "como funciona ", "explicame ", "explica ",
            "dime ", "cual es ", "por que ", "cuando ", "donde ", "cuanto ",
            "traduce ", "que hiciste", "que creaste", "que archivo",
            "como se llama", "te acuerdas", "recuerdas",
        )
        pide_accion = bool(re.search(
            r"\b(?:corrig\w*|arregl\w*|solucion\w*|repar\w*|modific\w*|edit\w*|"
            r"cambi\w*|agreg\w*|anad\w*|quit\w*|mejor\w*|ajust\w*|optimiz\w*|"
            r"actualiz\w*|revis\w*|ponle|ponme|pon\s+que|hazlo|hazla|hazle|"
            r"haz\s+que|subele|bajale|vuelve\s+a\s+(?:hacer|programar|generar|"
            r"crear|ejecutar|correr))\b",
            normal,
        ))
        if normal.startswith(prefijos_info) and not pide_accion:
            return False

        if pide_accion:
            return True

        reporta_fallo = bool(re.search(
            r"\b(?:tuvo\s+un\s+error|tiene\s+un\s+error|hay\s+un\s+error|"
            r"dio\s+(?:un\s+)?error|sale\s+(?:un\s+)?error|"
            r"tiene\s+un\s+bug|hay\s+un\s+bug|"
            r"no\s+funciona\w*|no\s+se\s+muev\w*|no\s+se\s+ve\w*|"
            r"no\s+carg\w*|no\s+respond\w*|no\s+and\w*|"
            r"se\s+queda\w*\s+quiet\w*|se\s+trab\w*|se\s+congel\w*|"
            r"se\s+romp\w*|esta\s+rot[oa]|salio\s+mal|falla\w*|"
            r"le\s+falta\w*|te\s+falto)\b",
            normal,
        ))
        if reporta_fallo:
            return True

        # Referencia explícita al archivo reciente con alguna queja/ajuste
        for ruta in ctx.get("archivos") or ():
            base = normalizar_intencion(os.path.splitext(os.path.basename(ruta))[0]).replace("_", " ").replace("-", " ")
            if base and len(base) >= 3 and base in normal:
                if any(k in normal for k in ("error", "bug", "mal", "falta", "solo ", "ahora ", "pon ", "haz ")):
                    return True
        return False

    def _menciona_archivo_reciente(self, texto_lower, ctx):
        if not ctx:
            return False
        normal = normalizar_intencion(texto_lower)
        for ruta in ctx.get("archivos") or ():
            nombre = normalizar_intencion(os.path.basename(ruta))
            base = normalizar_intencion(os.path.splitext(os.path.basename(ruta))[0]).replace("_", " ").replace("-", " ")
            if (nombre and nombre in normal) or (base and len(base) >= 3 and base in normal):
                return True
        return False

    def _intentar_cambiar_plataforma_musica(self, texto, texto_lower):
        """
        Resuelve seguimientos como 'ahora en spotify', 'ponla en spotify' o
        'ahora en youtube' reutilizando la última búsqueda musical reciente.
        """
        ultima = getattr(self, "_ultima_musica", None)
        if not isinstance(ultima, dict):
            return False
        consulta = str(ultima.get("consulta") or "").strip()
        ts = float(ultima.get("timestamp") or 0.0)
        if not consulta or (ts > 0 and (time.time() - ts) > 900.0):
            return False

        normal = normalizar_intencion(texto_lower).strip(" .,;:¿?¡!")
        plataforma = None
        if normal in (
            "en spotify", "ahora en spotify", "ponlo en spotify", "ponla en spotify",
            "ponmelo en spotify", "ponmela en spotify", "hazlo en spotify",
            "reproducelo en spotify", "reproducela en spotify", "mejor en spotify",
            "cambialo a spotify", "cambiala a spotify", "pasalo a spotify",
            "pon eso en spotify", "reproduce eso en spotify",
        ):
            plataforma = "spotify"
        elif normal in (
            "en youtube", "ahora en youtube", "ponlo en youtube", "ponla en youtube",
            "ponmelo en youtube", "ponmela en youtube", "hazlo en youtube",
            "reproducelo en youtube", "reproducela en youtube", "mejor en youtube",
            "cambialo a youtube", "cambiala a youtube", "pasalo a youtube",
            "pon eso en youtube", "reproduce eso en youtube",
        ):
            plataforma = "youtube"

        if not plataforma:
            return False

        self.ultima_intencion = plataforma
        if plataforma == "spotify":
            self._ultima_musica = {
                "consulta": consulta,
                "plataforma": "spotify",
                "timestamp": time.time(),
            }
            self.widget_signal.emit("Spotify", f"Buscando: {consulta}...", "🎵", 6000)
            respuesta = self.manos.reproducir_en_spotify(consulta)
        else:
            self._ultima_musica = {
                "consulta": consulta,
                "plataforma": "youtube",
                "timestamp": time.time(),
            }
            self.widget_signal.emit("YouTube", f"Reproduciendo: {consulta}", "▶️", 6000)
            respuesta = self.manos.reproducir_en_youtube(consulta)
        self._responder(f"[KALIX]: {respuesta}")
        self._registrar_turno_local(texto, [str(respuesta)])
        return True

    def _intentar_reabrir_archivo_reciente(self, texto_lower):
        """Abre de inmediato el último archivo del agente ante 'ábrelo', 'vuelve a abrirlo', etc."""
        normal = normalizar_intencion(texto_lower).strip(" .,;:¿?¡!")
        if normal not in (
            "abrelo", "abrela", "abremelo", "abremela", "abrelo de nuevo",
            "abrelo otra vez", "vuelve a abrirlo", "vuelvelo a abrir",
            "abre eso", "abre ese archivo", "abre el ultimo archivo",
        ):
            return False

        candidatos = []
        ctx = self._obtener_contexto_agente_reciente()
        if ctx:
            candidatos.extend(ctx.get("archivos") or [])
        ultimo = getattr(self, "_ultimo_abierto", None)
        if isinstance(ultimo, dict) and ultimo.get("tipo") == "archivo" and ultimo.get("ruta"):
            candidatos.append(ultimo["ruta"])

        for ruta in candidatos:
            if ruta and os.path.isfile(ruta):
                try:
                    os.startfile(ruta)
                    self._registrar_abierto("archivo", ruta=ruta)
                    self._responder(f"[KALIX]: Abriendo '{os.path.basename(ruta)}'.")
                    return True
                except Exception as e:
                    self._responder(
                        f"[KALIX]: No pude abrir '{os.path.basename(ruta)}': {e}",
                        "No pude abrir ese archivo.",
                    )
                    return False
        return False

    def _intentar_abrir_en_carpeta_reciente(self, texto, texto_lower):
        """
        Resuelve al instante seguimientos naturales sin repetir 'abre' justo tras abrir
        una carpeta, ej.: 'el archivo de esa carpeta llamado fritchii' o 'ahora el archivo notas'.

        Devuelve `True`/`False` si reclamó la frase, o `None` si debe seguir hacia la IA.
        """
        carpeta_reciente = self._obtener_carpeta_reciente(incluir_fallback_archivo=False)
        if not carpeta_reciente:
            return None
        if "?" in (texto or "") or "¿" in (texto or ""):
            return None

        normal = normalizar_intencion(texto_lower).strip(" .,;:¿?¡!")
        if not normal:
            return None

        prefijos_excluidos = (
            "que ", "como ", "cual ", "cuales ", "por que ", "donde ",
            "quien ", "cuanto ", "para que ", "explica", "dime ",
            "cuentame ", "de que ", "si ",
        )
        if normal.startswith(prefijos_excluidos):
            return None
        if re.search(
            r"\b(?:lee|leer|resume|resumen|analiza|elimina|borra|renombra|"
            r"mueve|crea|edita|modifica|copia|guarda)\b",
            normal,
        ):
            return None

        menciona_carpeta_actual = bool(self._PATRON_CARPETA_ACTUAL.search(normal))
        inicia_con_archivo = bool(
            re.match(
                r"^(?:ahora\s+)?(?:el|la|un|una)\s+"
                r"(?:archivo|documento|ejecutable|exe|pdf|word|excel|imagen|texto)\b",
                normal,
            )
        )
        menciona_llamado = bool(re.search(r"\b(?:llamado|llamada|que\s+se\s+llama)\b", normal))

        es_seguimiento_explicito = menciona_carpeta_actual and (inicia_con_archivo or menciona_llamado)
        es_seguimiento_inmediato = (
            getattr(self, "ultima_intencion", None) in ("abrir_programa", "leer_o_abrir_archivo")
            and bool(re.match(r"^(?:ahora\s+)?(?:el|la)\s+(?:archivo|documento|ejecutable)\s+", normal))
        )
        if not (es_seguimiento_explicito or es_seguimiento_inmediato):
            return None

        sin_ahora = re.sub(r"^\s*ahora\s+", "", (texto or "").strip(), flags=re.IGNORECASE)
        frase_simulada = f"abre {sin_ahora}"
        objetivo, carpeta, extensiones = self._parsear_objetivo_archivo(
            frase_simulada.lower(), texto_original=frase_simulada
        )
        if not objetivo and not extensiones:
            return None

        ubicacion_objetivo = carpeta if carpeta is not None else carpeta_reciente
        ok, msg = self._intentar_abrir_local(
            objetivo,
            ubicacion=ubicacion_objetivo,
            extensiones=extensiones,
            tipo_explicito="archivo",
        )
        if ok or msg:
            self._responder(f"[KALIX]: {msg}")
            return ok
        return False

    def _ejecutar_con_agente(self, texto, texto_lower, continuacion=False):
        """Ejecuta una tarea real en segundo plano usando Antigravity CLI (`agy`)."""
        normal = normalizar_intencion(texto_lower)
        en_escritorio = any(k in normal for k in ("escritorio", "desktop"))
        ctx_previo = self._obtener_contexto_agente_reciente()
        es_continuacion = bool(continuacion) or (
            ctx_previo is not None and (
                self._menciona_archivo_reciente(texto_lower, ctx_previo)
                or self._es_continuacion_agente(texto_lower)
            )
        )

        cwd = self._ruta_escritorio_real() if en_escritorio else None
        if not cwd and es_continuacion and ctx_previo:
            cwd_previo = ctx_previo.get("cwd") or ""
            if cwd_previo and os.path.isdir(cwd_previo):
                cwd = cwd_previo

        python_exe = sys.executable if not getattr(sys, "frozen", False) else "python"

        workdir_real = cwd
        if not workdir_real:
            runner = getattr(self.brain, "cli_runner", None)
            if runner is not None and callable(getattr(runner, "workspace_agy", None)):
                try:
                    workdir_real = runner.workspace_agy()
                except Exception:
                    workdir_real = None
        snapshot_previo = self._snapshot_carpeta(workdir_real)
        quiere_abrir = self._pide_abrir_resultado_agente(texto_lower)

        instrucciones_extra = [
            f"Directorio de trabajo actual: {workdir_real or 'workspace dedicado de KALIX'}.",
            "Si necesitas crear un documento Word (.docx), usa Python con la librería python-docx "
            f"(puedes ejecutar \"{python_exe}\"), guarda el archivo directamente en el directorio actual "
            "y elimina cualquier script temporal al terminar.",
            "Si necesitas crear una página web o juego en HTML, guárdalo como archivo .html autocontenido "
            "directamente en el directorio actual.",
            "Si necesitas crear y ejecutar un script de Python, hazlo en el directorio actual y verifica que funcione.",
            "NO intentes abrir navegadores, Word ni ventanas gráficas desde la terminal en segundo plano: "
            "KALIX abrirá el archivo resultante directamente en el escritorio del usuario cuando corresponda.",
            "Al finalizar, responde en una o dos frases cortas, en texto plano sin Markdown ni asteriscos, "
            "confirmando qué creaste o corregiste y el nombre exacto del archivo.",
        ]
        if es_continuacion and ctx_previo:
            archivos_previos = [a for a in (ctx_previo.get("archivos") or []) if a]
            detalle_archivos = (
                f" Archivos involucrados: {', '.join(archivos_previos[:5])}."
                if archivos_previos else ""
            )
            instrucciones_extra.insert(
                1,
                "CONTINUACIÓN DE TAREA RECIENTE: el usuario está corrigiendo o ajustando la tarea "
                f"anterior ('{ctx_previo.get('peticion', '')}').{detalle_archivos} "
                "Inspecciona y edita el archivo existente en lugar de crear uno duplicado."
            )
        prompt_agente = f"{texto.strip()}\n\n" + "\n".join(instrucciones_extra)

        self._responder(
            ">>> [AGENTE IA] 🤖 Trabajando en segundo plano con Antigravity...",
            "Dame un momento, estoy trabajando en eso.",
            widget=("Agente IA", "Preparando entorno...", "🤖", 0))

        progreso_actual = 10

        def _al_progresar(step_type, etiqueta):
            nonlocal progreso_actual
            progreso_actual = self._estimar_progreso_agente(step_type, progreso_actual)
            self._emitir_estado_ia("trabajando", etiqueta)
            self._emitir_progreso_trabajo(progreso_actual, etiqueta, "agente")
            self.widget_signal.emit("Agente IA", etiqueta, "🤖", 0)

        try:
            with self._pensando_con_ia(
                modo="trabajando",
                detalle="Iniciando agente...",
                progreso=progreso_actual,
                categoria="agente",
            ) as turno:
                respuesta = self.brain.ejecutar_tarea_agente(
                    prompt=prompt_agente,
                    cwd=cwd,
                    mode="auto",
                    on_progreso=_al_progresar,
                )
            if not self._turno_vigente(turno):
                self._emitir_progreso_trabajo(-2, "", "")
                self.terminal_signal.emit(">>> [AGENTE IA] 🗑️ Descartado: lo cancelaste.")
                return False
            self._emitir_progreso_trabajo(100, "Tarea completada", "listo")

            tocados = self._archivos_tocados_agente(workdir_real, snapshot_previo) if workdir_real else []
            if not tocados and es_continuacion and ctx_previo:
                tocados = [a for a in (ctx_previo.get("archivos") or []) if os.path.isfile(a)]

            if quiere_abrir and workdir_real:
                creados = self._archivos_creados_para_abrir(workdir_real, snapshot_previo)
                if not creados and tocados:
                    creados = [
                        r for r in tocados
                        if os.path.splitext(r)[1].lower() in self._EXTS_AUTOABRIR
                    ]
                if creados:
                    archivo_principal = creados[0]
                    try:
                        os.startfile(archivo_principal)
                        self._registrar_abierto("archivo", ruta=archivo_principal)
                        self.terminal_signal.emit(
                            f">>> [AGENTE IA] 📂 Abriendo en tu equipo: "
                            f"{os.path.basename(archivo_principal)}"
                        )
                    except Exception as err_abrir:
                        self.terminal_signal.emit(
                            f">>> [AGENTE IA] ⚠️ No pude abrir "
                            f"{os.path.basename(archivo_principal)}: {err_abrir}"
                        )

            self._ultimo_contexto_agente = {
                "peticion": texto.strip(),
                "respuesta": respuesta,
                "cwd": workdir_real or "",
                "archivos": list(tocados),
                "timestamp": time.time(),
            }
            registrar = getattr(self.brain, "registrar_tarea_agente", None)
            if callable(registrar):
                try:
                    registrar(
                        peticion=texto.strip(),
                        respuesta=respuesta,
                        cwd=workdir_real,
                        archivos=tocados,
                    )
                except Exception:
                    pass

            if self.config.get("IA", "save_history"):
                threading.Thread(
                    target=self._guardar_tarea_agente_si_permitida,
                    args=(texto.strip(), respuesta, list(tocados), workdir_real),
                    daemon=True,
                ).start()

            self._responder(
                f"[KALIX (Agente)]: {respuesta}",
                widget=("Agente IA", "Tarea completada.", "✅", 5000))
            return True
        except Exception as e:
            if self._es_error_tipo(e, CanceladoPorUsuario):
                self.widget_signal.emit("Agente IA", "Cancelado.", "🛑", 3000)
                return False
            self.terminal_signal.emit(f">>> [ERROR AGENTE IA]: {e}")
            self.widget_signal.emit("Agente IA", f"Error: {e}", "❌", 6000)
            self._responder(texto_voz=self._excusa_de_ia(e))
            return False

    def _h_programa_un(self, texto, texto_lower):
        if self._usa_cerebro_cli_agente():
            return self._ejecutar_con_agente(texto, texto_lower)

        self._responder(
            ">>> [DEV_AGENT] 🟢 Activando modo de desarrollo autónomo...",
            "Activando agente de desarrollo.",
            widget=("DevAgent", "Programando en entorno seguro...", "💻", 0))
        try:
            prompt = (f"Actúa como un desarrollador experto en Python. {texto}. "
                      f"Devuélveme ÚNICAMENTE el código en Python, sin markdown "
                      f"extra, solo el bloque ```python ... ```")
            with self._pensando_con_ia(modo="trabajando", detalle="Generando código...") as turno:
                respuesta = self.brain.generate(prompt=prompt)
            if not self._turno_vigente(turno):
                self.terminal_signal.emit(
                    ">>> [DEV_AGENT] 🗑️ Descartado: lo cancelaste.")
                return
            codigo = self.dev_agent.extract_code(respuesta)

            if not codigo:
                self._responder(
                    ">>> [DEV_AGENT] ⚠️ No pude extraer código válido de la respuesta.",
                    "No pude generar código válido para eso.",
                    widget=("DevAgent", "No pude extraer código válido.", "⚠️", 6000))
                return

            ruta = self.dev_agent.save_script(codigo, "script_autonomo.py")
            exito, resultado = self.dev_agent.execute_script(ruta)

            if exito:
                self._responder(
                    ">>> [DEV_AGENT] ✅ Ejecución perfecta.\n" + resultado,
                    "Código ejecutado con éxito.",
                    widget=("DevAgent", "Script ejecutado con éxito.", "✅", 5000))
            else:
                self._responder(
                    ">>> [DEV_AGENT] ❌ El script falló al ejecutarse.\n" + resultado,
                    "El script falló al ejecutarse.",
                    widget=("DevAgent", "El script falló al ejecutarse.", "❌", 6000))
        except Exception as e:
            if self._es_error_tipo(e, CanceladoPorUsuario):
                return
            self.terminal_signal.emit(f">>> [ERROR DEV]: {str(e)}")
            self.widget_signal.emit("DevAgent", f"Error: {e}", "❌", 6000)

    # ------------------------------------------------------------
    # Manejadores: archivos
    # ------------------------------------------------------------
    @staticmethod
    def _es_creacion_archivo_generativa(texto_lower, resto):
        """Distingue una petición de redactar/generar un documento de un .txt simple."""
        normal = normalizar_intencion(texto_lower)
        resto_norm = normalizar_intencion(resto).strip()
        if not resto_norm:
            return False
        indicadores_formato = (
            "word", "docx", "pdf", "excel", "xlsx", "powerpoint", "pptx",
            "html", "python", "javascript", "css", "json", "csv", "markdown",
            "diapositivas", "presentacion", "hoja de calculo", "pagina web",
            "juego", "codigo", "script", "programa",
        )
        if any(re.search(rf"\b{re.escape(k)}\b", normal) for k in indicadores_formato):
            return True
        indicadores_generacion = (
            "resumen", "informe", "ensayo", "articulo", "biografia", "guion",
            "analisis", "explicacion", "historia sobre", "acerca de", "sobre ",
            "en el que", "en la que", "donde se", "donde explique", "donde hable",
            "que indique", "que explique", "que hable", "que describa",
            "que resuma", "que contenga", "en mi escritorio", "en el escritorio",
            "en descargas",
        )
        if any(k in resto_norm for k in indicadores_generacion):
            return True
        # Una nota simple sin "llamado" ni separador de contenido no suele tener
        # más de 6 palabras; una frase larga suele ser una instrucción para la IA.
        if (
            " llamado " not in f" {normal} "
            and " llamada " not in f" {normal} "
            and len(resto_norm.split()) > 6
        ):
            return True
        return False

    def _h_crea_un_archivo(self, texto, texto_lower):
        resto = self._recortar_prefijo(texto, texto_lower, ["crea un archivo llamado", "crea una nota llamada",
                       "crea el archivo llamado", "crea un archivo",
                       "crea una nota", "crea el archivo"])

        nombre, contenido = resto, ""
        tiene_separador = False
        for separador in [" con el contenido ", " que diga "]:
            indice = resto.lower().find(separador)
            if indice >= 0:
                nombre, contenido = resto[:indice], resto[indice + len(separador):]
                tiene_separador = True
                break

        if not tiene_separador and self._es_creacion_archivo_generativa(texto_lower, resto):
            usa_agente = getattr(self, "_usa_cerebro_cli_agente", None)
            if callable(usa_agente) and usa_agente():
                return self._ejecutar_con_agente(texto, texto_lower)
            return self._chat_con_ia(texto)

        respuesta = self.file_controller.crear_archivo(nombre.strip(), contenido.strip())
        ruta_creada = getattr(self.file_controller, "ultima_ruta_creada", None)
        if isinstance(ruta_creada, str) and ruta_creada:
            self._registrar_abierto("archivo", ruta=ruta_creada)
        self._responder(f"[KALIX]: {respuesta}")

    def _h_elimina_el_archivo(self, texto, texto_lower):
        consulta = quitar_palabras(
            texto_lower, ["elimina el archivo", "borra el archivo", "llamado"])
        self._responder(
            f"[KALIX]: {self.file_controller.eliminar_archivo(consulta)}")

    def _h_renombra_el_archivo(self, texto, texto_lower):
        resto = quitar_palabras(texto_lower, ["renombra el archivo"])
        consulta, nuevo_nombre = partir_en_dos(resto, " a ")
        if consulta is None:
            self._responder(
                "[KALIX]: No entendí el nombre nuevo. Dímelo así: renombra "
                "el archivo notas a apuntes.")
            return
        self._responder(
            f"[KALIX]: {self.file_controller.renombrar_archivo(consulta, nuevo_nombre)}")

    def _h_mueve_el_archivo(self, texto, texto_lower):
        resto = quitar_palabras(texto_lower, ["mueve el archivo"])
        consulta, destino = partir_en_dos(resto, " a ")
        if consulta is None:
            self._responder(
                "[KALIX]: No entendí a dónde moverlo. Dímelo así: mueve el "
                "archivo notas a documentos.")
            return
        self._responder(
            f"[KALIX]: {self.file_controller.mover_archivo(consulta, destino)}")

    _TIPOS_ARCHIVO_VOZ = {
        "word": (".docx", ".doc"),
        "docx": (".docx", ".doc"),
        "doc": (".doc", ".docx"),
        "excel": (".xlsx", ".xls", ".csv"),
        "xlsx": (".xlsx", ".xls"),
        "hoja de calculo": (".xlsx", ".xls", ".csv"),
        "powerpoint": (".pptx", ".ppt"),
        "pptx": (".pptx", ".ppt"),
        "presentacion": (".pptx", ".ppt"),
        "pdf": (".pdf",),
        "html": (".html", ".htm"),
        "python": (".py",),
        "script": (".py", ".bat", ".cmd", ".ps1"),
        "texto": (".txt", ".md"),
        "txt": (".txt",),
        "imagen": (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"),
        "exe": (".exe",),
        "ejecutable": (".exe", ".msi", ".bat", ".cmd"),
    }

    _UBICACION_CARPETA_ACTUAL = "__carpeta_actual__"

    _RUTA_ABS_EN_FRASE_RE = re.compile(
        r"(?:^|\s)(?:que\s+(?:est[aá]|tengo|hay|se\s+encuentra)\s+)?"
        r"(?:dentro\s+de|en|de|del)\s+"
        r"(?:(?:la|mi|esta|esa)\s+(?:carpeta|directorio|folder)\s+)?"
        r'(?:"([a-zA-Z]:[\\/][^"]+)"|\'([a-zA-Z]:[\\/][^\']+)\'|([a-zA-Z]:[\\/].+?))\s*$',
        re.IGNORECASE,
    )

    _PATRON_CARPETA_ACTUAL = re.compile(
        r"\b(?:(?:que\s+(?:esta|tengo|hay|se\s+encuentra)\s+)?"
        r"(?:(?:dentro\s+de|en|de)\s+(?:esa|esta|la\s+misma)\s+(?:carpeta|directorio|folder)"
        r"|(?:de\s+|en\s+)?ahi(?:\s+dentro)?"
        r"|(?:de\s+)?adentro))\b"
    )

    _CARPETAS_SISTEMA_DIRECTAS = frozenset({
        "escritorio", "desktop", "descargas", "downloads",
        "documentos", "documents", "imagenes", "videos",
        "musica", "workspace",
    })

    _DOMINIO_WEB_RE = re.compile(
        r"^(?:https?://\S+|www\.\S+|"
        r"[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?"
        r"(?:\.[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?)*"
        r"\.(?:com|org|net|edu|gov|io|dev|app|ai|es|pe|mx|co|tv|gg|me|info|xyz|ar|cl|br|uk|de|fr|jp)"
        r"(?:/\S*)?)$",
        re.IGNORECASE,
    )

    @classmethod
    def _recortar_verbo_apertura(cls, texto):
        """Quita el verbo inicial de apertura preservando mayúsculas y rutas reales."""
        bruto = (texto or "").strip()
        bruto_norm = normalizar_intencion(bruto)
        prefijos = sorted(
            [normalizar_intencion(p) for p in COMANDOS_ARCHIVO]
            + ["abreme", "abrir", "abre", "abro", "abra", "inicia", "iniciar"],
            key=len,
            reverse=True,
        )
        for pref in prefijos:
            if bruto_norm == pref:
                return ""
            if bruto_norm.startswith(pref + " "):
                return bruto[len(pref):].strip()
        return bruto

    @classmethod
    def _es_url_o_dominio(cls, texto):
        candidato = (texto or "").strip().strip('"\'.,;:¿?¡!')
        if not candidato or " " in candidato:
            return None
        if not cls._DOMINIO_WEB_RE.match(candidato):
            return None
        if not re.match(r"^https?://", candidato, re.IGNORECASE):
            return "https://" + candidato
        return candidato

    @classmethod
    def _parsear_objetivo_apertura(cls, texto_lower, texto_original=None):
        """
        Analiza una frase de apertura natural y devuelve:
        `(tipo_explicito, objetivo, ubicacion, extensiones)`.

        Ejemplos:
          - "abre la carpeta fichi que está en mi escritorio"
              -> ("carpeta", "fichi", "escritorio", None)
          - "abre fichi que está en mi escritorio"
              -> (None, "fichi", "escritorio", None)
          - "abre la carpeta documentos"
              -> ("carpeta", "", "documentos", None)
          - "abre el archivo nikola tesla que está en mi escritorio"
              -> ("archivo", "nikola tesla", "escritorio", None)
          - "abre el archivo de esa carpeta llamado fritchii"
              -> ("archivo", "fritchii", "__carpeta_actual__", None)
          - "abre el archivo fritchii en C:\\Users\\...\\Fritchii-v5.8.4"
              -> ("archivo", "fritchii", "C:\\Users\\...\\Fritchii-v5.8.4", None)
        """
        bruto = (texto_original if texto_original is not None else texto_lower) or ""
        limpio = normalizar_intencion(texto_lower)
        tipo_explicito = None
        bruto_sin_pref = bruto.strip()

        prefijos_archivo = sorted(
            [normalizar_intencion(p) for p in COMANDOS_ARCHIVO],
            key=len,
            reverse=True,
        )
        for pref in prefijos_archivo:
            if limpio == pref:
                limpio = ""
                bruto_sin_pref = ""
                tipo_explicito = "archivo"
                break
            if limpio.startswith(pref + " "):
                limpio = limpio[len(pref):].strip()
                bruto_sin_pref = cls._recortar_prefijo(
                    bruto, texto_lower, COMANDOS_ARCHIVO, por_defecto=limpio
                )
                tipo_explicito = "archivo"
                break

        prefijos_verbo = ("ábreme", "abreme", "iniciar", "inicia", "abrir", "abre", "abro", "abra")
        if tipo_explicito is None:
            for pref in ("abreme", "iniciar", "inicia", "abrir", "abre", "abro", "abra"):
                if limpio == pref:
                    limpio = ""
                    bruto_sin_pref = ""
                    break
                if limpio.startswith(pref + " "):
                    limpio = limpio[len(pref):].strip()
                    bruto_sin_pref = cls._recortar_prefijo(
                        bruto, texto_lower, prefijos_verbo, por_defecto=limpio
                    )
                    break

        # 0) Proteger rutas absolutas de Windows/UNC ANTES de retirar palabras como
        #    "kalix" o alias de sistema como "documents" que pueden aparecer dentro de la ruta.
        candidato_ruta = re.sub(r"^\s*(?:por\s+favor|kalix)\s+", "", bruto_sin_pref, flags=re.IGNORECASE).strip()
        candidato_ruta = re.sub(r"\s+(?:por\s+favor|kalix)\s*$", "", candidato_ruta, flags=re.IGNORECASE).strip()
        candidato_sin_comillas = candidato_ruta.strip('"\'.,;:¿?¡!')
        if re.match(r"^(?:[a-zA-Z]:[\\/]|\\\\)", candidato_sin_comillas):
            return tipo_explicito, candidato_sin_comillas, None, None

        ubicacion = None
        m_ruta_abs = cls._RUTA_ABS_EN_FRASE_RE.search(bruto_sin_pref)
        if m_ruta_abs:
            ubicacion_abs = (
                m_ruta_abs.group(1) or m_ruta_abs.group(2) or m_ruta_abs.group(3) or ""
            ).strip()
            ubicacion_abs = re.sub(
                r"\s+(?:por\s+favor|kalix)\s*$", "", ubicacion_abs, flags=re.IGNORECASE
            ).strip(' "\'.,;:¿?¡!')
            if ubicacion_abs:
                ubicacion = ubicacion_abs
                limpio = normalizar_intencion(bruto_sin_pref[:m_ruta_abs.start()])

        limpio = re.sub(r"\b(?:por favor|kalix)\b", " ", limpio)
        limpio = re.sub(r"\s+", " ", limpio).strip(" .,;:¿?¡!")

        # Caso especial "mis fotos" -> carpeta de imágenes (distinto de la app "fotos").
        if ubicacion is None and re.fullmatch(r"mis\s+fotos", limpio):
            return "carpeta", "", "fotos", None

        # 1) Extraer cláusula de ubicación ANTES de detectar la palabra "carpeta",
        #    para que "... que está en la carpeta universidad" o "... de esa carpeta"
        #    fijen la ubicación sin confundir el objetivo con una carpeta.
        if ubicacion is None:
            m_actual = cls._PATRON_CARPETA_ACTUAL.search(limpio)
            if m_actual:
                ubicacion = cls._UBICACION_CARPETA_ACTUAL
                limpio = (limpio[:m_actual.start()] + " " + limpio[m_actual.end():]).strip()

        if ubicacion is None:
            ubicacion_conocida = None
            patron_carpeta_conocida = re.compile(
                r"\b(?:que\s+(?:esta|tengo|hay|se\s+encuentra)\s+)?"
                r"(?:(?:dentro\s+de|en|del|de)\s+(?:(?:la|mi)\s+carpeta\s+(?:de\s+)?)?(?:mi|el|la|mis|los|las)?\s*)?"
                r"(escritorio|desktop|descargas|downloads|documentos|documents|"
                r"imagenes|fotos|videos|musica|workspace)\b"
            )
            m_carpeta = patron_carpeta_conocida.search(limpio)
            if m_carpeta:
                ubicacion_conocida = m_carpeta.group(1)
                limpio = (limpio[:m_carpeta.start()] + " " + limpio[m_carpeta.end():]).strip()

            subcarpeta = None
            # a) Carpeta nombrada en medio de la frase antes de "llamado / que se llama":
            #    "de la carpeta fritchii llamado fritchii", "dentro de fritchii llamado fritchii"
            patron_carpeta_antes_nombre = re.compile(
                r"\b(?:(?:que\s+(?:esta|tengo|hay|se\s+encuentra)\s+(?:dentro\s+de|en)\s+"
                r"(?:(?:la|mi|una)\s+(?:carpeta|directorio|folder)\s+(?:de\s+|llamada\s+)?|(?:la|el|mi)\s+)?)|"
                r"(?:dentro\s+de\s+(?:(?:la|mi|una)\s+(?:carpeta|directorio|folder)\s+(?:de\s+|llamada\s+)?|(?:la|el|mi)\s+)?)|"
                r"(?:(?:en|de)\s+(?:la|mi|una)\s+(?:carpeta|directorio|folder)\s+(?:de\s+|llamada\s+)?))"
                r"([a-z0-9_\-. ]{2,45}?)"
                r"(?=\s+(?:llamado|llamada|titulado|titulada|que\s+se\s+llama)\b)"
            )
            m_antes = patron_carpeta_antes_nombre.search(limpio)
            if m_antes:
                subcarpeta = m_antes.group(1).strip(" .,;:¿?¡!")
                limpio = (limpio[:m_antes.start()] + " " + limpio[m_antes.end():]).strip()
            else:
                # b) Carpeta nombrada al final de la frase:
                #    "dentro de la carpeta fritchii", "dentro de fritchii",
                #    "en la carpeta fritchii", "de la carpeta fritchii",
                #    "que está en la carpeta universidad"
                patron_carpeta_libre = re.compile(
                    r"\b(?:(?:que\s+(?:esta|tengo|hay|se\s+encuentra)\s+(?:dentro\s+de|en)\s+"
                    r"(?:(?:la|mi|una)\s+(?:carpeta|directorio|folder)\s+(?:de\s+|llamada\s+)?|(?:la|el|mi)\s+)?)|"
                    r"(?:dentro\s+de\s+(?:(?:la|mi|una)\s+(?:carpeta|directorio|folder)\s+(?:de\s+|llamada\s+)?|(?:la|el|mi)\s+)?)|"
                    r"(?:(?:en|de)\s+(?:la|mi|una)\s+(?:carpeta|directorio|folder)\s+(?:de\s+|llamada\s+)?))"
                    r"([a-z0-9_\-. ]{2,45}?)\s*$"
                )
                m_libre = patron_carpeta_libre.search(limpio)
                if m_libre:
                    subcarpeta = m_libre.group(1).strip(" .,;:¿?¡!")
                    limpio = limpio[:m_libre.start()].strip()
                elif tipo_explicito == "archivo" and ubicacion_conocida is None:
                    # c) Forma corta "abre el archivo fritchii en fritchii"
                    m_en = re.search(
                        r"^(.+?)\s+en\s+(?:(?:el|la|mi)\s+)?([a-z0-9_\-. ]{2,45})\s*$",
                        limpio,
                    )
                    if m_en:
                        cand_carpeta = m_en.group(2).strip(" .,;:¿?¡!")
                        if cand_carpeta and cand_carpeta not in cls._TIPOS_ARCHIVO_VOZ:
                            subcarpeta = cand_carpeta
                            limpio = m_en.group(1).strip()

            if subcarpeta and ubicacion_conocida:
                ubicacion = (subcarpeta, ubicacion_conocida)
            else:
                ubicacion = subcarpeta or ubicacion_conocida

        # 2) Detectar si el objetivo restante menciona explícitamente carpeta/directorio.
        if tipo_explicito is None and re.search(r"\b(?:carpeta|directorio|folder)\b", limpio):
            tipo_explicito = "carpeta"
            limpio = re.sub(
                r"\b(?:(?:el|la|mi|una|esta|esa)\s+)?(?:carpeta|directorio|folder)\b(?:\s+(?:de|del))?",
                " ",
                limpio,
                count=1,
            )

        # 3) Retirar conectores residuales que ensucian el nombre real.
        limpio = re.sub(
            r"\b(?:llamado|llamada|titulado|titulada|que\s+se\s+llama|"
            r"que\s+esta|que\s+tengo|que\s+hay)\b",
            " ",
            limpio,
        )
        limpio = re.sub(r"^(?:el|la|los|las|un|una|mi|mis|de|del)\s+", "", limpio).strip()
        limpio = re.sub(r"\s+(?:que|esta|en|mi|el|la|de|del|dentro)$", "", limpio).strip()
        limpio = re.sub(r"\s+", " ", limpio).strip(" .,;:¿?¡!")
        if re.fullmatch(r"(?:el|la|los|las|un|una|mi|mis|de|del)", limpio):
            limpio = ""

        # 4) Detectar mención de tipo de archivo ("word", "pdf", "excel", etc.)
        #    solo si el usuario no pidió explícitamente una carpeta.
        extensiones = None
        if tipo_explicito != "carpeta":
            for tipo, exts in sorted(cls._TIPOS_ARCHIVO_VOZ.items(), key=lambda kv: len(kv[0]), reverse=True):
                patron_tipo = re.compile(rf"(?:^|\s)(?:(?:archivo|documento)\s+)?(?:de\s+)?{re.escape(tipo)}(?:\s|$)")
                if patron_tipo.search(limpio):
                    extensiones = exts
                    limpio = patron_tipo.sub(" ", limpio, count=1)
                    limpio = re.sub(r"^(?:de|del|el|la|un|una)\s+", "", limpio).strip()
                    limpio = re.sub(r"\s+", " ", limpio).strip(" .,;:¿?¡!")
                    break

        return tipo_explicito, limpio, ubicacion, extensiones

    @classmethod
    def _parsear_objetivo_archivo(cls, texto_lower, texto_original=None):
        """
        Extrae `(objetivo, carpeta, extensiones)` de órdenes naturales como:
          - "abre el archivo word que está en mi escritorio" -> ("", "escritorio", (".docx", ".doc"))
          - "abre el archivo nikola tesla que está en mi escritorio" -> ("nikola tesla", "escritorio", None)
          - "abre el archivo contrato" -> ("contrato", None, None)
        """
        _tipo, objetivo, carpeta, extensiones = cls._parsear_objetivo_apertura(
            texto_lower, texto_original=texto_original
        )
        return objetivo, carpeta, extensiones

    def _buscar_archivo_seguro(self, objetivo, carpeta=None, extensiones=None):
        """Invoca `file_reader.find_file` soportando mocks de 1 solo argumento en tests."""
        ruta = None
        if carpeta is not None or extensiones is not None:
            try:
                ruta = self.file_reader.find_file(
                    objetivo, carpeta=carpeta, extensiones=extensiones
                )
            except TypeError:
                ruta = self.file_reader.find_file(objetivo)
        else:
            ruta = self.file_reader.find_file(objetivo)
        if isinstance(ruta, (str, os.PathLike)):
            ruta_str = os.fspath(ruta)
            return ruta_str if ruta_str else None
        return None

    def _buscar_carpeta_segura(self, objetivo, carpeta_padre=None):
        """Invoca `file_reader.find_folder` de forma segura frente a mocks."""
        buscador = getattr(self.file_reader, "find_folder", None)
        if not callable(buscador):
            return None
        try:
            ruta = buscador(objetivo, carpeta_padre=carpeta_padre)
        except TypeError:
            ruta = buscador(objetivo)
        if isinstance(ruta, (str, os.PathLike)):
            ruta_str = os.fspath(ruta)
            return ruta_str if ruta_str else None
        return None

    def _ultimo_error_file_reader(self):
        detalle = getattr(self.file_reader, "ultimo_error", "")
        return detalle if isinstance(detalle, str) and detalle.strip() else ""

    def _registrar_abierto(self, tipo, ruta=None, nombre=None):
        """Recuerda el último archivo, carpeta o programa abierto para poder responder a 'ciérralo' o 'esa carpeta'."""
        brain = getattr(self, "brain", None)
        reg_local = getattr(brain, "registrar_contexto_local", None)
        if tipo == "archivo" and ruta:
            basename = os.path.basename(ruta)
            base, ext = os.path.splitext(basename)
            self._ultimo_abierto = {
                "tipo": "archivo",
                "ruta": ruta,
                "nombre": basename,
                "base": base,
                "ext": ext.lower(),
            }
            if callable(reg_local):
                try:
                    reg_local("archivo", ruta)
                except Exception:
                    pass
        elif tipo == "carpeta" and ruta:
            nombre_carp = os.path.basename(os.path.normpath(ruta)) or ruta
            self._ultimo_abierto = {
                "tipo": "carpeta",
                "ruta": ruta,
                "nombre": nombre_carp,
                "base": nombre_carp,
            }
            self._ultima_carpeta_abierta = ruta
            if callable(reg_local):
                try:
                    reg_local("carpeta", ruta)
                except Exception:
                    pass
        elif tipo == "programa" and nombre:
            self._ultimo_abierto = {
                "tipo": "programa",
                "nombre": str(nombre).strip(),
            }

    def _obtener_carpeta_reciente(self, incluir_fallback_archivo=True):
        """Devuelve la ruta existente de la última carpeta abierta (o carpeta del último archivo/agente)."""
        carpeta = getattr(self, "_ultima_carpeta_abierta", None)
        if carpeta and os.path.isdir(carpeta):
            return carpeta
        ultimo = getattr(self, "_ultimo_abierto", None)
        if isinstance(ultimo, dict):
            ruta = ultimo.get("ruta") or ""
            if ultimo.get("tipo") == "carpeta" and ruta and os.path.isdir(ruta):
                return ruta
            if incluir_fallback_archivo and ultimo.get("tipo") == "archivo" and ruta:
                padre = os.path.dirname(ruta)
                if padre and os.path.isdir(padre):
                    return padre
        if incluir_fallback_archivo:
            obtener_ctx = getattr(self, "_obtener_contexto_agente_reciente", None)
            if callable(obtener_ctx):
                try:
                    ctx = obtener_ctx()
                except Exception:
                    ctx = None
                if isinstance(ctx, dict):
                    cwd = ctx.get("cwd") or ""
                    if cwd and os.path.isdir(cwd):
                        return cwd
        return None

    @staticmethod
    def _etiqueta_ubicacion(ubicacion):
        """Convierte una ubicación o ruta en una etiqueta natural para mensajes de voz/texto."""
        if not ubicacion:
            return ""
        txt = str(ubicacion).strip()
        if os.path.isabs(txt):
            nombre = os.path.basename(os.path.normpath(txt)) or txt
            return f" en la carpeta '{nombre}'"
        return f" en {txt}"

    def _resolver_ubicacion_busqueda(self, ubicacion):
        """
        Resuelve marcadores de ubicación (`__carpeta_actual__` o `(subcarpeta, padre)`).
        Devuelve `(ubicacion_resuelta, error_si_fallo)`.
        """
        if ubicacion == self._UBICACION_CARPETA_ACTUAL:
            carpeta_reciente = self._obtener_carpeta_reciente()
            if carpeta_reciente:
                return carpeta_reciente, None
            return None, "No tengo ninguna carpeta abierta recientemente. Dime en qué carpeta está el archivo."

        if isinstance(ubicacion, tuple) and len(ubicacion) == 2:
            subcarpeta, padre = ubicacion
            ruta_dir = self._buscar_carpeta_segura(subcarpeta, carpeta_padre=padre)
            if ruta_dir:
                return ruta_dir, None
            detalle = self._ultimo_error_file_reader()
            if detalle:
                return None, detalle
            return None, f"No encontré ninguna carpeta llamada '{subcarpeta}' en {padre}."

        return ubicacion, None

    def _abrir_ruta_local(self, ruta, tipo=None):
        """Abre un archivo o carpeta local con el sistema operativo y lo registra."""
        tipo_real = tipo or ("carpeta" if os.path.isdir(ruta) else "archivo")
        nombre = os.path.basename(os.path.normpath(ruta)) or ruta
        try:
            carpeta_trabajo = (
                os.path.dirname(ruta)
                if tipo_real == "archivo" and os.path.isfile(ruta)
                else None
            )
            if carpeta_trabajo and os.path.isdir(carpeta_trabajo):
                try:
                    os.startfile(ruta, cwd=carpeta_trabajo)
                except TypeError:
                    os.startfile(ruta)
            else:
                os.startfile(ruta)
        except Exception as e:
            verbo = "la carpeta" if tipo_real == "carpeta" else "el archivo"
            return False, f"Encontré {verbo} '{nombre}', pero no pude abrirlo: {e}"
        self._registrar_abierto(tipo_real, ruta=ruta)
        if tipo_real == "carpeta":
            return True, f"Abriendo la carpeta '{nombre}'."
        return True, f"Abriendo '{nombre}'."

    @staticmethod
    def _puntaje_coincidencia_local(ruta, objetivo, es_carpeta=False):
        """Devuelve 2 si el nombre coincide exactamente, 1 si coincide parcialmente."""
        nombre = os.path.basename(os.path.normpath(ruta))
        if not es_carpeta:
            nombre, _ = os.path.splitext(nombre)
        norm_ruta = " ".join(normalizar_intencion(nombre).replace("_", " ").replace("-", " ").split())
        norm_obj = " ".join(normalizar_intencion(objetivo).replace("_", " ").replace("-", " ").split())
        return 2 if norm_obj and norm_ruta == norm_obj else 1

    def _buscar_archivo_con_contexto_reciente(self, objetivo, carpeta=None, extensiones=None):
        """Si no se indicó carpeta explícita, prueba primero la última carpeta abierta por el usuario."""
        if carpeta is None and (objetivo or extensiones):
            carpeta_reciente = self._obtener_carpeta_reciente(incluir_fallback_archivo=False)
            if carpeta_reciente:
                ruta_reciente = self._buscar_archivo_seguro(
                    objetivo, carpeta=carpeta_reciente, extensiones=extensiones
                )
                if ruta_reciente:
                    return ruta_reciente
        return self._buscar_archivo_seguro(objetivo, carpeta=carpeta, extensiones=extensiones)

    def _intentar_abrir_local(self, objetivo, *, ubicacion=None, extensiones=None, tipo_explicito=None):
        """Resuelve y abre una carpeta y/o archivo local según las pistas de la frase."""
        ubicacion_resuelta, err_ubic = self._resolver_ubicacion_busqueda(ubicacion)
        if err_ubic:
            return False, err_ubic
        donde = self._etiqueta_ubicacion(ubicacion_resuelta)

        if tipo_explicito == "carpeta":
            ruta_dir = self._buscar_carpeta_segura(objetivo, carpeta_padre=ubicacion_resuelta)
            if ruta_dir:
                return self._abrir_ruta_local(ruta_dir, tipo="carpeta")
            detalle = self._ultimo_error_file_reader()
            if detalle:
                return False, detalle
            etiqueta = objetivo or ubicacion_resuelta or "pedida"
            return False, f"No encontré ninguna carpeta llamada '{etiqueta}'{donde if objetivo else ''}."

        if tipo_explicito == "archivo" or extensiones:
            ruta_arch = self._buscar_archivo_con_contexto_reciente(
                objetivo, carpeta=ubicacion_resuelta, extensiones=extensiones
            )
            if ruta_arch:
                return self._abrir_ruta_local(ruta_arch, tipo="archivo")
            detalle = self._ultimo_error_file_reader()
            if detalle:
                return False, detalle
            etiqueta = objetivo or "de ese tipo"
            return False, f"No encontré ningún archivo '{etiqueta}'{donde}."

        if not objetivo and not ubicacion_resuelta:
            return False, None

        ruta_dir = self._buscar_carpeta_segura(objetivo, carpeta_padre=ubicacion_resuelta)
        err_dir = self._ultimo_error_file_reader()

        ruta_arch = None
        err_arch = ""
        if objetivo:
            ruta_arch = self._buscar_archivo_con_contexto_reciente(
                objetivo, carpeta=ubicacion_resuelta
            )
            err_arch = self._ultimo_error_file_reader()

        if ruta_dir and ruta_arch:
            # Si el usuario acaba de abrir esta misma carpeta y pide un nombre que
            # coincide con un archivo dentro de ella, abre el archivo en vez de reabrir la carpeta.
            carpeta_reciente = self._obtener_carpeta_reciente(incluir_fallback_archivo=False)
            if (
                carpeta_reciente
                and os.path.normcase(os.path.abspath(ruta_dir))
                == os.path.normcase(os.path.abspath(carpeta_reciente))
                and os.path.normcase(os.path.abspath(ruta_arch)).startswith(
                    os.path.normcase(os.path.abspath(ruta_dir)) + os.sep
                )
            ):
                return self._abrir_ruta_local(ruta_arch, tipo="archivo")
            p_dir = self._puntaje_coincidencia_local(ruta_dir, objetivo, es_carpeta=True)
            p_arch = self._puntaje_coincidencia_local(ruta_arch, objetivo, es_carpeta=False)
            if p_dir >= p_arch:
                return self._abrir_ruta_local(ruta_dir, tipo="carpeta")
            return self._abrir_ruta_local(ruta_arch, tipo="archivo")
        if ruta_dir:
            return self._abrir_ruta_local(ruta_dir, tipo="carpeta")
        if ruta_arch:
            return self._abrir_ruta_local(ruta_arch, tipo="archivo")

        if err_dir:
            return False, err_dir
        if err_arch:
            return False, err_arch
        if ubicacion_resuelta:
            return False, f"No encontré ninguna carpeta ni archivo llamado '{objetivo}'{donde}."
        return False, None

    def _h_leer_o_abrir_archivo(self, texto, texto_lower):
        normal = normalizar_intencion(texto_lower)
        abrir = any(v in normal for v in ("abre", "abreme", "abrir"))
        objetivo, carpeta, extensiones = self._parsear_objetivo_archivo(
            texto_lower, texto_original=texto
        )
        if not objetivo and not extensiones:
            return False

        carpeta_resuelta, err_ubic = self._resolver_ubicacion_busqueda(carpeta)
        if err_ubic:
            self._responder(f"[KALIX]: {err_ubic}")
            return False

        if abrir:
            if objetivo and os.path.isabs(objetivo) and os.path.isfile(objetivo):
                ok, msg = self._abrir_ruta_local(objetivo, tipo="archivo")
                self._responder(f"[KALIX]: {msg}")
                return ok

            ruta = self._buscar_archivo_con_contexto_reciente(
                objetivo, carpeta=carpeta_resuelta, extensiones=extensiones
            )
            # Respaldo seguro para "abre el archivo notas en español" si "español" no es una carpeta real.
            if (
                not ruta
                and isinstance(carpeta, str)
                and carpeta != self._UBICACION_CARPETA_ACTUAL
                and not os.path.isabs(carpeta)
                and not re.search(r"\b(?:carpeta|directorio|folder|dentro\s+de)\b", normal)
                and str(getattr(self.file_reader, "ultimo_error", "")).startswith(
                    "No encontré ninguna carpeta llamada"
                )
            ):
                consulta_compuesta = f"{objetivo} en {carpeta}".strip()
                ruta = self._buscar_archivo_con_contexto_reciente(
                    consulta_compuesta, carpeta=None, extensiones=extensiones
                )
                if ruta:
                    carpeta_resuelta = None

            if ruta:
                ok, msg = self._abrir_ruta_local(ruta, tipo="archivo")
                self._responder(f"[KALIX]: {msg}")
                return ok

            detalle = getattr(self.file_reader, "ultimo_error", "")
            if detalle:
                self._responder(f"[KALIX]: {detalle}")
            else:
                etiqueta = objetivo or "de ese tipo"
                donde = self._etiqueta_ubicacion(carpeta_resuelta)
                self._responder(
                    f"[KALIX]: No encontré ningún archivo '{etiqueta}'{donde}."
                )
            return False

        consulta_lectura = objetivo
        if not consulta_lectura and extensiones:
            ruta_encontrada = self._buscar_archivo_con_contexto_reciente(
                "", carpeta=carpeta_resuelta, extensiones=extensiones
            )
            if ruta_encontrada:
                consulta_lectura = ruta_encontrada
        elif carpeta_resuelta or extensiones:
            ruta_encontrada = self._buscar_archivo_con_contexto_reciente(
                objetivo, carpeta=carpeta_resuelta, extensiones=extensiones
            )
            if ruta_encontrada:
                consulta_lectura = ruta_encontrada
        else:
            carpeta_reciente = self._obtener_carpeta_reciente(incluir_fallback_archivo=False)
            if carpeta_reciente:
                ruta_encontrada = self._buscar_archivo_seguro(
                    objetivo, carpeta=carpeta_reciente
                )
                if ruta_encontrada:
                    consulta_lectura = ruta_encontrada

        contenido = self.file_reader.extract_text(consulta_lectura or objetivo)
        if es_error_archivo(contenido):
            self._responder(f"[KALIX]: {contenido}",
                            "No pude leer ese archivo.")
            return False

        # provider=None: se usa el que tenga puesto el usuario. Forzar Ollama
        # aquí dejaba la función muerta en cualquier equipo sin Ollama
        # levantado, aunque Gemini estuviera perfectamente configurado.
        turno = getattr(self, "_turno", 0)
        try:
            with self._pensando_con_ia() as turno:
                respuesta = self.brain.generate(prompt=f"Resume:\n{contenido}")
        except Exception as e:
            if not self._turno_vigente(turno):
                return False
            self.terminal_signal.emit(f">>> [ERROR RESUMEN]: {e}")
            self._responder(texto_voz=self._excusa_de_ia(e))
            return False
        if self._turno_vigente(turno):
            self._responder(f"[KALIX]: {respuesta}")
            return True
        return False

    # ------------------------------------------------------------
    # Manejadores: inventario
    # ------------------------------------------------------------
    def _h_agrega_al_inventario(self, texto, texto_lower):
        resto = quitar_palabras(
            texto_lower, ["agrega al inventario", "añade al inventario"])
        numeros = re.findall(r'\d+', resto)
        cantidad = int(numeros[0]) if numeros else 1
        nombre = re.sub(r'\d+', '', resto).strip()
        if not nombre or cantidad <= 0:
            self._responder("[KALIX]: No entendí qué objeto o qué cantidad quieres agregar al inventario.")
            return
        total = self.inventory.agregar_item(nombre, cantidad)
        self._responder(
            f"[KALIX]: Añadidos {cantidad} de '{nombre}' al inventario. "
            f"Total actual: {total}.")

    def _h_quita_del_inventario(self, texto, texto_lower):
        resto = quitar_palabras(
            texto_lower, ["quita del inventario", "elimina del inventario"])
        numeros = re.findall(r'\d+', resto)

        if numeros:
            cantidad = int(numeros[0])
            nombre = re.sub(r'\d+', '', resto).strip()
            quedan = self.inventory.quitar_item(nombre, cantidad)
            respuesta = (f"Quedan {quedan} de '{nombre}' en el inventario."
                         if quedan else f"'{nombre}' ya no está en el inventario.")
        else:
            nombre = resto.strip()
            eliminado = self.inventory.eliminar_item(nombre)
            respuesta = (f"'{nombre}' eliminado del inventario." if eliminado
                         else f"No encontré '{nombre}' en el inventario.")

        self._responder(f"[KALIX]: {respuesta}")

    def _h_cuanto_tengo_de(self, texto, texto_lower):
        nombre = texto_lower
        for basura in ["cuánto tengo de", "cuanto tengo de", "cuántos tengo de",
                       "cuantos tengo de"]:
            if basura in texto_lower:
                nombre = texto_lower.split(basura, 1)[1].strip()
                break

        resultados = self.inventory.buscar_item(nombre)
        if resultados:
            detalle = "; ".join(f"{cant} de {nom}" for nom, cant, _cat, _ubi in resultados)
            respuesta = f"Tienes {detalle} en el inventario."
        else:
            respuesta = f"No tengo registrado '{nombre}' en el inventario."
        self._responder(f"[KALIX]: {respuesta}")

    def _h_muestrame_el_inventario(self, texto, texto_lower):
        inventario = self.inventory.listar_inventario()
        if not inventario:
            self._responder("[KALIX]: El inventario está vacío.")
            return

        en_pantalla = "\n".join(f"  - {nom}: {cant}"
                                for nom, cant, _cat, _ubi in inventario)
        dictado = ", ".join(f"{cant} de {nom}"
                            for nom, cant, _cat, _ubi in inventario)
        self._responder(f"[KALIX]:\n{en_pantalla}",
                        f"En el inventario tienes: {dictado}.")

    # ------------------------------------------------------------
    # Manejadores: teclado
    # ------------------------------------------------------------
    def _h_escribe(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] ⌨️ Usando teclado virtual...")
        a_escribir = self._recortar_prefijo(texto, texto_lower, ["escribe", "redacta"])
        self._responder(
            f"[KALIX]: {self.manos.escribir_texto(a_escribir)}")

    def _h_presiona(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] ⌨️ Ejecutando pulsación...")
        tecla = quitar_palabras(
            texto_lower, ["presiona", "pulsa", "la tecla", "la", "tecla",
                          "porfa", "por favor"])
        self._responder(f"[KALIX]: {self.manos.presionar_tecla(tecla)}")

    # ------------------------------------------------------------
    # Manejadores: casa inteligente
    # ------------------------------------------------------------
    def _h_iot_dispositivo(self, texto, texto_lower):
        estado = "on" if texto_lower.startswith(("enciende", "prende")) else "off"

        dispositivo = quitar_palabras(
            texto_lower, ["enciende", "prende", "apaga", "las", "los", "la",
                          "el", "por favor"])
        if not dispositivo:
            return

        self.terminal_signal.emit(
            f">>> [SISTEMA] 💡 Enviando pulso IoT ({estado.upper()}) a {dispositivo}...")
        self.widget_signal.emit(
            "Smart Home", f"Comando IoT: {estado.upper()} -> {dispositivo}",
            "🔌", 4000)
        self._responder(
            f"[KALIX (IoT)]: {self.iot.control_device(dispositivo, estado)}")

    def _h_modo_cine(self, texto, texto_lower):
        normal = normalizar_intencion(texto_lower)
        escena = ("cine" if "cine" in normal or "pelicula" in normal
                  else "buenos días")
        self.terminal_signal.emit(
            f">>> [SISTEMA] 🎬 Activando Macro IoT: {escena.upper()}...")
        self.widget_signal.emit(
            "Smart Home", f"Ejecutando escena: {escena.capitalize()}", "🏠", 5000)
        self._responder(f"[KALIX (IoT)]: {self.iot.activate_scene(escena)}")

    # ------------------------------------------------------------
    # Manejadores: atajos y programas
    # ------------------------------------------------------------
    def _h_nueva_pestana(self, texto, texto_lower):
        if "nueva pestaña" in texto_lower:
            atajo = "nueva pestaña"
        elif "ventana" in texto_lower:
            atajo = "cerrar ventana"
        elif "pestaña" in texto_lower:
            atajo = "cerrar pestaña"
        else:
            atajo = "mostrar escritorio"
        self.terminal_signal.emit(f"[KALIX]: {self.manos.ejecutar_atajo(atajo)}")

    _EXT_A_APP_CIERRE = {
        ".docx": "word",
        ".doc": "word",
        ".xlsx": "excel",
        ".xls": "excel",
        ".pptx": "powerpoint",
        ".ppt": "powerpoint",
        ".txt": "bloc de notas",
        ".log": "bloc de notas",
    }

    def _cerrar_ultimo_abierto(self):
        """Cierra limpiamente el último archivo o programa que abrió KALIX."""
        ultimo = getattr(self, "_ultimo_abierto", None)
        if not ultimo:
            self._responder("[KALIX]: No tengo registrado ningún archivo o programa recién abierto.")
            return False

        if ultimo.get("tipo") == "archivo":
            nombre = ultimo.get("nombre", "")
            base = ultimo.get("base", "")
            ext = ultimo.get("ext", "")
            ui = getattr(self, "ui_nativa", None)

            # Archivos HTML abiertos en una pestaña del navegador: cerrar solo la pestaña
            # en vez de matar todo el navegador del usuario.
            if ext in (".html", ".htm"):
                if ui is not None and callable(getattr(ui, "enfocar_ventana", None)):
                    res_foco = str(ui.enfocar_ventana(base) or "")
                    if not res_foco.startswith("No encontré"):
                        self.manos.ejecutar_atajo("cerrar pestaña")
                        self._ultimo_abierto = None
                        self._responder(f"[KALIX]: Cerrando '{nombre}'.")
                        return True
                self.manos.ejecutar_atajo("cerrar pestaña")
                self._ultimo_abierto = None
                self._responder(f"[KALIX]: Cerrando la pestaña de '{nombre}'.")
                return True

            # Documentos/archivos de escritorio: enviar WM_CLOSE directo a su ventana
            # para cierre ordenado (así Word/Excel limpian su archivo oculto ~$*).
            if ui is not None and base and callable(getattr(ui, "cerrar_ventana", None)):
                res_win = str(ui.cerrar_ventana(base) or "")
                if res_win.startswith("Cerrando"):
                    self._ultimo_abierto = None
                    self._responder(f"[KALIX]: {res_win}")
                    return True

            # Respaldo: cierre ordenado por nombre de aplicación asociada a la extensión.
            app = self._EXT_A_APP_CIERRE.get(ext)
            if app:
                res_app = self.manos.cerrar_programa(app)
                self._ultimo_abierto = None
                self._responder(f"[KALIX]: {res_app}")
                return not str(res_app).startswith(("No encontré", "Error"))

            self._responder(f"[KALIX]: No encontré la ventana abierta de '{nombre}'.")
            return False

        if ultimo.get("tipo") == "carpeta":
            nombre = ultimo.get("nombre", "")
            ruta_cerrada = ultimo.get("ruta", "")
            ui = getattr(self, "ui_nativa", None)
            if ui is not None and nombre and callable(getattr(ui, "cerrar_ventana", None)):
                res_win = str(ui.cerrar_ventana(nombre) or "")
                if res_win.startswith("Cerrando"):
                    self._ultimo_abierto = None
                    if (
                        ruta_cerrada
                        and getattr(self, "_ultima_carpeta_abierta", None) == ruta_cerrada
                    ):
                        self._ultima_carpeta_abierta = None
                        brain = getattr(self, "brain", None)
                        limpiar_local = getattr(brain, "limpiar_carpeta_local", None)
                        if callable(limpiar_local):
                            try:
                                limpiar_local(ruta_cerrada)
                            except Exception:
                                pass
                    self._responder(f"[KALIX]: {res_win}")
                    return True
            self._responder(f"[KALIX]: No encontré la ventana abierta de la carpeta '{nombre}'.")
            return False

        nombre_prog = ultimo.get("nombre", "")
        if nombre_prog:
            res_prog = self.manos.cerrar_programa(nombre_prog)
            self._ultimo_abierto = None
            self._responder(f"[KALIX]: {res_prog}")
            return not str(res_prog).startswith(("No encontré", "Error"))
        return False

    def _h_cerrar_programa(self, texto, texto_lower):
        normal = normalizar_intencion(texto_lower).strip(" .,;:¿?¡!")
        # Referencia directa al último archivo, carpeta o programa recién abierto: "ciérralo", "cierra eso", etc.
        if normal in (
            "cierralo", "cierrala", "cierramelo", "cierramela",
            "cierra eso", "cierra ese archivo", "cierra el archivo",
            "cierra ese documento", "cierra el documento",
            "cierra esa carpeta", "cierra la carpeta",
            "cerrar eso", "cerrar ese archivo", "cerrar el archivo",
            "cerrar esa carpeta", "cerrar la carpeta",
        ):
            return self._cerrar_ultimo_abierto()

        # Cierre explícito de un archivo o carpeta por nombre: "cierra el archivo X", "cierra la carpeta fichi"
        m_arch = re.match(
            r"^(?:cierra|cerrar|cierrame)\s+(?:el\s+|la\s+|ese\s+|esa\s+)?(?:archivo|documento|carpeta|directorio)\s+(.+)$",
            normal,
        )
        if m_arch:
            objetivo_arch = m_arch.group(1).strip(" .,;:¿?¡!")
            ui = getattr(self, "ui_nativa", None)
            if objetivo_arch and ui is not None and callable(getattr(ui, "cerrar_ventana", None)):
                res_win = str(ui.cerrar_ventana(objetivo_arch) or "")
                if res_win.startswith("Cerrando"):
                    self._responder(f"[KALIX]: {res_win}")
                    return True

        programa = quitar_palabras(
            texto_lower, ["cerrar", "cierra", "ciérrame", "cierrame", "ciérralo", "cierralo",
                          "ciérrala", "cierrala", "ciérramelo", "cierramelo",
                          "ciérramela", "cierramela", "cierro",
                          "cierre", "sierra", "sierro", "mata", "el", "la", "los", "las"])
        if programa:
            res = self.manos.cerrar_programa(programa)
            if str(res).startswith("No encontré"):
                ui = getattr(self, "ui_nativa", None)
                if ui is not None and callable(getattr(ui, "cerrar_ventana", None)):
                    res_win = str(ui.cerrar_ventana(programa) or "")
                    if res_win.startswith("Cerrando"):
                        res = res_win
            self.terminal_signal.emit(f"[KALIX]: {res}")

    def _h_abrir_programa(self, texto, texto_lower):
        programa = quitar_palabras(
            texto_lower, ["abrir", "abre", "ábreme", "abreme", "abro", "abra",
                          "inicia", "iniciar", "el", "la", "los", "las"])
        if not programa:
            return False

        # 1) Ruta literal existente en el equipo (archivo o carpeta), preservando mayúsculas.
        crudo = self._recortar_verbo_apertura(texto)
        ruta_literal = os.path.expanduser(crudo.strip().strip('"\''))
        if ruta_literal and os.path.isabs(ruta_literal) and os.path.exists(ruta_literal):
            ok, msg = self._abrir_ruta_local(ruta_literal)
            self._responder(f"[KALIX]: {msg}")
            return ok

        tipo_explicito, objetivo, ubicacion, extensiones = self._parsear_objetivo_apertura(
            texto_lower, texto_original=texto
        )

        # 2) URLs explícitas o atajos web conocidos (solo si no piden carpeta/ubicación local).
        if tipo_explicito != "carpeta" and ubicacion is None:
            prog_norm = normalizar_intencion(programa).strip(" .,;:¿?¡!")
            if prog_norm in ("youtube", "youtube.com", "www.youtube.com"):
                respuesta = self.manos.abrir_url("https://www.youtube.com")
                exito = not str(respuesta).startswith(("No encontré", "No pude", "[Error del Sistema]:",
                                                       "Error al abrir la URL:"))
                if exito:
                    self._registrar_abierto("programa", nombre=programa)
                self._responder(f"[KALIX]: {respuesta}")
                return exito
            if prog_norm in ("google", "google.com", "www.google.com",
                             "buscador de google", "buscador google"):
                respuesta = self.manos.abrir_url("https://www.google.com")
                exito = not str(respuesta).startswith(("No encontré", "No pude", "[Error del Sistema]:",
                                                       "Error al abrir la URL:"))
                if exito:
                    self._registrar_abierto("programa", nombre=programa)
                self._responder(f"[KALIX]: {respuesta}")
                return exito
            url_directa = self._es_url_o_dominio(crudo)
            if url_directa:
                respuesta = self.manos.abrir_url(url_directa)
                exito = not str(respuesta).startswith(("No encontré", "No pude", "[Error del Sistema]:",
                                                       "Error al abrir la URL:"))
                if exito:
                    self._registrar_abierto("programa", nombre=url_directa)
                self._responder(f"[KALIX]: {respuesta}")
                return exito

        # 3) Petición explícita de carpeta ("abre la carpeta fichi que está en mi escritorio",
        #    "abre la carpeta proyectos", "abre mis fotos", etc.).
        if tipo_explicito == "carpeta":
            ok, msg = self._intentar_abrir_local(
                objetivo, ubicacion=ubicacion, tipo_explicito="carpeta"
            )
            self._responder(f"[KALIX]: {msg}")
            return ok

        # 4) Alias de carpeta del usuario sin ambigüedad ("abre documentos", "abre mi escritorio",
        #    "abre descargas", "abre imágenes", "abre videos", "abre música").
        if not objetivo and not extensiones and ubicacion in self._CARPETAS_SISTEMA_DIRECTAS:
            ok, msg = self._intentar_abrir_local(
                "", ubicacion=ubicacion, tipo_explicito="carpeta"
            )
            self._responder(f"[KALIX]: {msg}")
            return ok

        # 5) Petición con ubicación local explícita y objetivo/tipo ("abre fichi que está
        #    en mi escritorio", "abre nikola tesla que está en mi escritorio",
        #    "abre el word que está en mi escritorio").
        if ubicacion is not None and (objetivo or extensiones):
            ok, msg = self._intentar_abrir_local(
                objetivo, ubicacion=ubicacion, extensiones=extensiones, tipo_explicito=tipo_explicito
            )
            if ok or msg:
                self._responder(f"[KALIX]: {msg}")
                return ok

        # 6) Genérico: primero intentar aplicación del sistema; si no existe, buscar
        #    archivo o carpeta local coincidente.
        respuesta = self.manos.abrir_programa(programa)
        if str(respuesta).startswith("No encontré"):
            ok_local, msg_local = self._intentar_abrir_local(
                objetivo if (objetivo or extensiones) else programa,
                ubicacion=ubicacion,
                extensiones=extensiones,
            )
            if ok_local or msg_local:
                self._responder(f"[KALIX]: {msg_local}")
                return ok_local

        exito = not str(respuesta).startswith(("No encontré", "No pude", "[Error del Sistema]:",
                                               "Error al abrir la URL:"))
        if exito:
            self._registrar_abierto("programa", nombre=programa)
        self._responder(f"[KALIX]: {respuesta}")
        return exito

    # ------------------------------------------------------------
    # Manejadores: descargas
    # ------------------------------------------------------------
    def _h_cambia_la_carpeta_de_descargas_a(self, texto, texto_lower):
        ruta = self._recortar_prefijo(
            texto, texto_lower,
            ["cambia la carpeta de descargas a", "guarda las descargas en",
             "descarga las cosas en"], por_defecto="").strip('"')

        if not ruta:
            self._responder("[KALIX]: No entendí a qué carpeta quieres que descargue.")
            return

        try:
            self.media_downloader.set_carpeta_descargas(ruta)
            self.config.set("Paths", "download_folder", ruta)
            respuesta = f"Listo. A partir de ahora descargaré en {ruta}."
        except Exception as e:
            respuesta = f"No pude usar esa carpeta: {e}"
        self._responder(f"[KALIX]: {respuesta}")

    def _h_abre_la_carpeta_de_descargas(self, texto, texto_lower):
        try:
            os.startfile(self.media_downloader.carpeta_descargas)
            respuesta = "Ahí la tienes."
        except Exception as e:
            respuesta = f"No pude abrir la carpeta: {e}"
        self._responder(f"[KALIX]: {respuesta}")

    # ------------------------------------------------------------
    # Manejadores: multimedia
    # ------------------------------------------------------------
    def _consulta_multimedia(self, texto, texto_lower, prefijos):
        """
        Aísla lo que hay que buscar en una orden de descarga.

        Se limpia sobre texto_lower, pero si el original traía una URL se usa
        esa: los IDs de YouTube distinguen mayúsculas y minúsculas.
        """
        consulta = texto_lower
        for basura in prefijos:
            consulta = consulta.replace(basura, "")
        url_original = _URL_RE.search(texto)
        return url_original.group(0) if url_original else consulta.strip()

    def _h_descarga_el_video(self, texto, texto_lower):
        consulta = self._consulta_multimedia(texto, texto_lower, [
            "descarga el video de youtube", "descarga el video de",
            "descarga un video de", "descarga video de", "descarga el video",
            "descarga un video", "descarga video"])

        self._responder(
            f">>> [DOWNLOADER] Descargando video: '{consulta}'...",
            "Iniciando descarga del video, esto puede tardar.",
            widget=("Descarga", f"Descargando video: {consulta}...", "⬇️", 0))

        def _al_progresar_video(pct):
            self.progress_signal.emit("Descarga", pct)
            self._emitir_progreso_trabajo(int(pct), "Descargando video…", "descarga")

        self._emitir_progreso_trabajo(0, "Descargando video…", "descarga")
        try:
            exito, respuesta = self.media_downloader.descargar_video(
                consulta,
                on_progreso=_al_progresar_video)
        except Exception as e:
            exito, respuesta = False, f"Error al descargar el video: {e}"

        if exito:
            self._emitir_progreso_trabajo(100, "Video descargado", "listo")
        else:
            self._emitir_progreso_trabajo(-2, "", "")
        self.widget_signal.emit("Descarga", respuesta,
                                "✅" if exito else "❌", 6000)
        self._responder(f"[KALIX]: {respuesta}")
        return exito

    def _h_descarga_el_audio(self, texto, texto_lower):
        consulta = self._consulta_multimedia(texto, texto_lower, [
            "descarga el audio de youtube", "descarga el audio de",
            "descarga la música de", "descarga la musica de", "descarga mp3 de",
            "descarga la canción de", "descarga la cancion de",
            "descarga el audio", "descarga la música", "descarga la musica",
            "descarga mp3", "descarga la canción", "descarga la cancion"])

        self._responder(
            f">>> [DOWNLOADER] Descargando audio: '{consulta}'...",
            "Iniciando descarga del audio, esto puede tardar.",
            widget=("Descarga", f"Descargando audio: {consulta}...", "🎧", 0))

        def _al_progresar_audio(pct):
            self.progress_signal.emit("Descarga", pct)
            self._emitir_progreso_trabajo(int(pct), "Descargando audio…", "descarga")

        self._emitir_progreso_trabajo(0, "Descargando audio…", "descarga")
        try:
            exito, respuesta = self.media_downloader.descargar_audio(
                consulta,
                on_progreso=_al_progresar_audio)
        except Exception as e:
            exito, respuesta = False, f"Error al descargar el audio: {e}"

        if exito:
            self._emitir_progreso_trabajo(100, "Audio descargado", "listo")
        else:
            self._emitir_progreso_trabajo(-2, "", "")

        self.widget_signal.emit("Descarga", respuesta,
                                "✅" if exito else "❌", 6000)
        self._responder(f"[KALIX]: {respuesta}")
        return exito

    def _h_convierte_el_archivo(self, texto, texto_lower):
        resto = quitar_palabras(texto_lower, ["convierte el archivo"])
        consulta, formato = partir_en_dos(resto, " a ")
        if consulta is None:
            self._responder(
                "[KALIX]: No entendí a qué formato. Dímelo así: convierte el "
                "archivo video punto mp4 a mp3.")
            return
        self.terminal_signal.emit(
            f">>> [FILE_PROCESSOR] Convirtiendo '{consulta}' a {formato}...")
        try:
            respuesta = self.file_processor.convertir_archivo(consulta, formato)
        except Exception as e:
            respuesta = f"Error al convertir el archivo: {e}"
        self._responder(f"[KALIX]: {respuesta}")

    def _h_spotify(self, texto, texto_lower):
        busqueda = limpiar_busqueda_spotify(texto)
        if not busqueda:
            self.widget_signal.emit("Spotify", "Abriendo Spotify...", "🎵", 4000)
            self._responder(f"[KALIX]: {self.manos.abrir_programa('spotify')}")
            return
        self._ultima_musica = {
            "consulta": busqueda,
            "plataforma": "spotify",
            "timestamp": time.time(),
        }
        self.widget_signal.emit("Spotify", f"Buscando: {busqueda}...", "🎵", 6000)
        self._responder(f"[KALIX]: {self.manos.reproducir_en_spotify(busqueda)}")

    def _h_youtube(self, texto, texto_lower):
        busqueda = quitar_palabras(
            texto_lower, [
                "busca en youtube", "quiero ver", "quiero escuchar",
                "reproduce", "reproducir", "reproduzco", "reproduzca",
                "reprodúceme", "reproduceme", "ponme", "poner", "ponga", "pon",
                "búscame", "buscame", "buscar", "busca", "busco",
                "escuchar", "escucha", "en youtube", "youtube",
            ])
        if busqueda:
            self._ultima_musica = {
                "consulta": busqueda,
                "plataforma": "youtube",
                "timestamp": time.time(),
            }
        self.widget_signal.emit("YouTube", f"Reproduciendo: {busqueda}", "▶️", 6000)
        self._responder(f"[KALIX]: {self.manos.reproducir_en_youtube(busqueda)}")

    # Salida unificada
    def _responder(self, texto_consola=None, texto_voz=None, widget=None,
                   bloqueante=False):
        """
        Única salida de KALIX hacia el usuario (consola, voz y widget).

        texto_consola: qué se escribe. None para hablar sin escribir.
        texto_voz:     qué se dice, si difiere de lo escrito.
                       Cadena vacía para escribir sin hablar.
        widget:        (titulo, descripcion, icono, duracion_ms)
        bloqueante:    hablar en este hilo en vez de lanzar uno nuevo.
        """
        if widget:
            self.widget_signal.emit(*widget)
        if texto_consola:
            self.terminal_signal.emit(texto_consola)

        captura = getattr(self, "_captura_respuesta_local", None)
        if isinstance(captura, list):
            crudo = texto_consola if texto_consola is not None else texto_voz
            if crudo and not str(crudo).lstrip().startswith(">>>"):
                limpio_cap = quitar_etiqueta_de_consola(str(crudo)).strip()
                if limpio_cap:
                    captura.append(limpio_cap)

        dictado = texto_voz if texto_voz is not None else texto_consola
        if not dictado:
            return

        # Cuando no se pide un texto de voz aparte, lo que se dicta es lo
        # mismo que se escribe -y lo que se escribe lleva la etiqueta de la
        # consola. Hay que quitarla: si no, KALIX dice su propio nombre
        # antes de cada respuesta ("KALIX: Michael Jackson fue...") porque
        # está leyendo en voz alta el "[KALIX]:" del principio de la línea.
        # El markdown y los emojis los quita ya el motor de voz.
        limpio = quitar_etiqueta_de_consola(str(dictado))
        if not limpio:
            return

        if bloqueante:
            self.voice.speak_blocking(limpio)
        else:
            threading.Thread(target=self.voice.speak_blocking,
                             args=(limpio,), daemon=True).start()

    # ============================================================
    # ⚠️ SISTEMA DE CONFIRMACIÓN PARA ACCIONES IRREVERSIBLES
    # ============================================================
    def _pedir_confirmacion(self, descripcion, accion):
        """
        Deja una acción en espera hasta que el usuario la confirme.

        Existe porque el reconocimiento de voz se equivoca: "apaga el equipo"
        puede salir de una frase que no era esa. Para lo que no tiene deshacer
        (apagar, vaciar la papelera, enviar un correo), pedimos una segunda
        señal explícita antes de actuar.

        Salvo que el usuario haya desactivado las confirmaciones en el Panel
        de Control. Ese interruptor existía desde hacía versiones y no lo
        leía nadie: se podía desmarcar y KALIX seguía preguntando igual.
        """
        if not self.config.get("Automation", "confirm_destructive"):
            self.terminal_signal.emit(
                f">>> [SISTEMA] ⚡ {descripcion} (sin confirmar: lo tienes "
                f"desactivado en el Panel de Control)")
            try:
                resultado = accion()
                if resultado:
                    self._responder(f"[KALIX]: {resultado}")
            except Exception as e:
                self._responder(f"[KALIX]: No pude completar la acción: {e}")
            return

        with self._bloqueo_confirmacion:
            self._confirmacion_pendiente = {
                "clave": object(),
                "descripcion": descripcion,
                "accion": accion,
                "creado": time.time(),
            }
        self._responder(
            f">>> [CONFIRMACIÓN] ⚠️ {descripcion}\n"
            "Di 'confirmar' para continuar, o 'cancelar' para descartarlo.",
            f"{descripcion}. ¿Confirmas? Di confirmar o cancelar."
        )

    def _confirmacion_vigente(self):
        """¿Hay una acción esperando y todavía dentro del plazo?"""
        if not self._confirmacion_pendiente:
            return False
        limite = int(self.config.get("Automation", "confirm_timeout") or 60)
        if time.time() - self._confirmacion_pendiente["creado"] > limite:
            self._confirmacion_pendiente = None
            return False
        return True

    def _retirar_confirmacion(self, esperada):
        with self._bloqueo_confirmacion:
            if not self._confirmacion_vigente():
                return None
            pendiente = self._confirmacion_pendiente
            if esperada and pendiente["clave"] is not esperada.clave:
                return None
            self._confirmacion_pendiente = None
            return pendiente

    def _confirmar(self, esperada=None):
        """Ejecuta la acción pendiente."""
        pendiente = self._retirar_confirmacion(esperada)
        if not pendiente:
            self._responder("[KALIX]: No hay nada pendiente de confirmar.")
            return

        self.terminal_signal.emit(f">>> [SISTEMA] ✅ Confirmado: {pendiente['descripcion']}")
        try:
            resultado = pendiente["accion"]()
            if resultado:
                self._responder(f"[KALIX]: {resultado}")
        except Exception as e:
            self._responder(f"[KALIX]: No pude completar la acción: {e}")

    def _cancelar_confirmacion(self, esperada=None):
        """Descarta la acción pendiente."""
        pendiente = self._retirar_confirmacion(esperada)
        if not pendiente:
            self._responder("[KALIX]: No hay nada pendiente que cancelar.")
            return
        descripcion = pendiente["descripcion"]
        self._responder("[KALIX]: Cancelado. No hice nada.", "Cancelado. No hice nada.")
        self.terminal_signal.emit(f">>> [SISTEMA] 🚫 Descartado: {descripcion}")

    # Modo Centinela
    def _sentinel_worker(self):
        self.terminal_signal.emit(">>> [CENTINELA] 👁️ Vigilancia de presencia activada.")
        camara_abierta = False
        ausente_previo = False
        ausencia_contador = 0
        try:
            self.vision.start_camera()
            camara_abierta = True
            while self.centinela_activo and self.running:
                presente = self.vision.check_presence()
                if not presente:
                    ausencia_contador += 1  # Si no te ve, suma 1 al contador de sospecha
                else:
                    ausencia_contador = 0  # Si te ve aunque sea un segundo, se relaja y vuelve a 0
                # Si no te ve por 3 ciclos seguidos (9 segundos) y antes estabas -> Pausar música
                if ausencia_contador >= 3 and not ausente_previo:
                    self.terminal_signal.emit(">>> [CENTINELA] Ausencia confirmada. Pausando multimedia...")
                    pyautogui.press('playpause')
                    ausente_previo = True
                # Si te ve y estabas ausente -> Reanudar música al instante
                elif presente and ausente_previo:
                    self.terminal_signal.emit(">>> [CENTINELA] Usuario regresó. Reanudando multimedia...")
                    pyautogui.press('playpause')
                    self._responder(
                        texto_voz="Bienvenido de vuelta, Arquitecto.",
                        widget=("Modo Centinela",
                                "¡Bienvenido de vuelta! Reanudando sesión.", "👋", 4000))
                    ausente_previo = False
                for _ in range(6):
                    if not self.centinela_activo or not self.running:
                        break
                    time.sleep(0.5)
        except Exception as e:
            with self._bloqueo_estado:
                self.centinela_activo = False
            self.terminal_signal.emit(f">>> [ERROR CENTINELA]: {e}")
        finally:
            if camara_abierta:
                try:
                    self.vision.stop_camera()
                except Exception:
                    pass
            with self._bloqueo_estado:
                if getattr(self, "_hilo_centinela", None) is threading.current_thread():
                    self._hilo_centinela = None
                if self.centinela_activo and self.running:
                    self._hilo_centinela = threading.Thread(
                        target=self._sentinel_worker, daemon=True)
                    self._hilo_centinela.start()

    # Lector continuo
    def _lector_continuo_worker(self, intervalo=4):
        """
        Lee la pantalla en voz alta cada vez que su contenido cambia.

        El OCR tarda segundos, así que no se puede ejecutar en bucle cerrado.
        En su lugar se compara una miniatura de 32x32 de la pantalla (barato,
        instantáneo) y solo se gasta un ciclo de OCR cuando de verdad hubo un
        cambio visual. Así el lector puede quedarse encendido sin freír la CPU.
        """
        self.terminal_signal.emit(">>> [LECTOR CONTINUO] 📖 Vigilando cambios en pantalla...")
        firma = None
        primera_pasada = True

        try:
            while self.lector_continuo_activo and self.running:
                try:
                    hubo_cambio, firma = self.vision.pantalla_cambio(firma)

                    if hubo_cambio and not primera_pasada:
                        texto = self.vision.read_screen(1)
                        if texto and not es_error_visual(texto):
                            # Solo el principio: leer una pantalla entera en voz
                            # alta es interminable y el usuario pierde el hilo.
                            fragmento = texto.strip()[:400]
                            # Bloqueante: este bucle ya corre en su propio hilo, y
                            # tiene que terminar de leer antes de mirar otra vez.
                            self._responder(f">>> [LECTOR] {fragmento}",
                                            bloqueante=True)

                    primera_pasada = False
                except Exception as e:
                    try:
                        self.terminal_signal.emit(f">>> [ERROR LECTOR CONTINUO]: {e}")
                    except RuntimeError:
                        break

                # Espera troceada para que apagarlo sea inmediato
                for _ in range(intervalo):
                    if not self.lector_continuo_activo or not self.running:
                        break
                    time.sleep(1)
        finally:
            limpiar = getattr(self, "_finalizar_hilo_lector_continuo", None)
            if callable(limpiar):
                limpiar()
            try:
                self.terminal_signal.emit(">>> [LECTOR CONTINUO] ⏹️ Detenido.")
            except RuntimeError:
                pass

    # Cola de comandos
    def encolar(self, texto, origen="voz", *, decision=None):
        """
        Punto de entrada de todo lo que pide el usuario.

        Antes, escuchar y ejecutar ocurrían en el mismo hilo: mientras
        Gemini tardaba cuatro segundos en contestar, KALIX no oía nada.
        Ahora escuchar solo apunta la petición y un trabajador la atiende.

        Devuelve el Comando encolado, o None si se atendió como corte.
        """
        if not texto or len(texto.strip()) <= 2:
            return None

        interrumpio = origen == "voz" and bool(getattr(texto, "interrumpio", False))
        if self._es_corte(texto, estaba_hablando=interrumpio):
            self.cancelar_en_curso()
            return None

        # --- Puerta del "pensando" ---
        # Mientras espera a la IA, KALIX está mudo y con el micrófono
        # abierto: no hay eco propio que filtrar, así que TODO lo que suene
        # en la habitación se transcribe y entra en la cola. Eso es lo que
        # encadenaba respuesta tras respuesta -pides una cosa, el micro pilla
        # media frase tuya mientras piensa, y al terminar contesta las dos-.
        #
        # Durante ese rato solo se escucha "cancelar". Lo demás se descarta
        # aquí y se dice en la consola, para que no parezca que no oyó.
        #
        # La puerta NO se aplica si además está hablando. Los dos estados
        # coinciden más de lo que parece: mientras una respuesta suena en su
        # hilo, el trabajador ya está pensando el comando siguiente. Si la
        # puerta ganara ahí, interrumpir una respuesta larga sería imposible
        # justo cuando más falta hace -que es el caso que hay que arreglar-.
        # Hablando hay eco propio que filtrar y el filtro anti-eco ya sabe
        # separar la voz del usuario; callado no hay nada que filtrar, y por
        # eso hace falta la puerta.
        hablando = bool(getattr(self.voice, "is_speaking", False)) or interrumpio
        if self.pensando and origen == "voz" and not hablando:
            self.terminal_signal.emit(
                f">>> [PENSANDO] 🔇 Ignoré «{texto.strip()}»: estoy esperando "
                f"a la IA. Di «cancelar» si quieres que lo deje.")
            return None

        # Hablarle a KALIX mientras habla es interrumpirlo. Da igual que la
        # orden sea "cállate" o "abre Spotify": el usuario ya no quiere oír
        # lo de antes. Antes solo callaban las frases de corte, así que
        # pedirle algo a mitad de una respuesta larga hacía las dos cosas a
        # la vez -seguía recitando Y abría Spotify-.
        #
        # Va aquí y no en el trabajador porque el trabajador puede estar
        # ocupado: callar tiene que ser inmediato, no esperar turno.
        if hablando:
            try:
                self.voice.stop_audio()
            except Exception:
                pass
            # Y se pasa de turno: lo que la IA estuviera cocinando para la
            # pregunta anterior ya no se dice. Cortar tiene que borrar la
            # respuesta, no solo bajar el volumen.
            self._invalidar_turno()

        with self._bloqueo_estado:
            self._comandos_creados += 1
            identificador = f"cmd{self._comandos_creados}"
        comando = Comando(texto=texto, origen=origen, decision=decision,
                          identificador=identificador)
        self._anunciar(comando, Estado.ENCOLADO)
        self._cola.put(comando)
        return comando

    def _es_corte(self, texto, estaba_hablando=False):
        """
        ¿Es un "cállate" y hay algo que callar?

        Solo cuenta como corte si de verdad hay algo en marcha -incluida una
        consulta a la IA en vuelo-. Si no hay nada, "cancela" sigue
        significando lo de siempre -descartar la acción pendiente de
        confirmar- y entra en la cola como un comando más.
        """
        # Sin tildes a los dos lados: "callate" y "cállate" son la misma
        # orden, y el transcriptor entrega una u otra según le dé.
        limpio = normalizar_intencion(self._sin_nombre(texto)).strip(" \t\n.,;:¿?¡!")

        # "kalix, cancela" tiene que valer igual que "cancela". El nombre se
        # quita en procesar_comando, pero el corte se decide ANTES de llegar
        # ahí: a propósito, porque si entrara en la cola esperaría detrás del
        # comando lento que precisamente se quiere cortar.
        if limpio not in _CANCELAR_NORM:
            return False

        return bool(estaba_hablando or self._cola.qsize()
                    or self._comando_en_curso
                    or self.pensando
                    or getattr(self.voice, "is_speaking", False))

    @property
    def pensando(self):
        """
        ¿Hay una consulta a la IA EN VIGOR esperando respuesta?

        No es un simple booleano, y el motivo es un fallo real: al cancelar,
        la petición HTTP sigue viva en su hilo, así que un booleano apagado
        en el `finally` no se apagaba hasta que Gemini contestaba, varios
        segundos después. Durante todo ese rato la puerta seguía cerrada y
        KALIX ignoraba la siguiente pregunta:

            >>> [SISTEMA] 🛑 Cortado.
            >>> [PENSANDO] 🔇 Ignoré «dime quién fue Isaac Newton»...

        Atándolo al turno, cancelar lo apaga en el acto: el turno que estaba
        pensando deja de ser el vigente y la puerta se abre, aunque la
        petición de antes siga en el aire.
        """
        with self._bloqueo_estado:
            return (self._pensando_turno is not None
                    and self._pensando_turno == self._turno)

    @pensando.setter
    def pensando(self, valor):
        """Existe para poder montar el estado en los tests."""
        with self._bloqueo_estado:
            self._pensando_turno = self._turno if valor else None

    @staticmethod
    def _estimar_progreso_agente(step_type, anterior=10):
        """Convierte eventos del agente CLI en un porcentaje monotónico 10..96."""
        clave = str(step_type or "").strip().lower()
        if clave == "user_input":
            return max(anterior, 14)
        if clave in ("list_dir", "find_by_name", "grep_search", "view_file",
                     "search_web", "read_url_content", "open_browser_url", "read_browser_page"):
            return min(56, max(anterior + 7, 26))
        if clave in ("write_to_file", "replace_file_content", "multi_replace_file_content",
                     "generate_image") or any(k in clave for k in ("file", "write", "edit")):
            return min(82, max(anterior + 9, 58))
        if clave in ("run_command", "command_status") or "command" in clave or "terminal" in clave:
            return min(88, max(anterior + 6, 74))
        if clave == "agent_response":
            return max(anterior, 92)
        if clave == "finish":
            return max(anterior, 96)
        return min(86, max(anterior + 5, 22))

    def _emitir_progreso_trabajo(self, porcentaje, detalle="", categoria=""):
        """Emite el progreso de trabajo (-2 inactivo, -1 indeterminado, 0..100)."""
        senal = getattr(self, "trabajo_progreso_signal", None)
        if senal is not None and hasattr(senal, "emit"):
            try:
                senal.emit(int(porcentaje), detalle or "", categoria or "")
            except Exception:
                pass

    def _emitir_estado_ia(self, estado, detalle=""):
        """Emite el estado de pensamiento/trabajo hacia la ventana y animaciones."""
        senal = getattr(self, "ia_estado_signal", None)
        if senal is not None and hasattr(senal, "emit"):
            try:
                senal.emit(estado, detalle or "")
            except Exception:
                pass

    def _invalidar_turno(self):
        """
        Da por caducado lo que la IA esté cocinando ahora mismo y aborta
        cualquier subproceso CLI activo (gemini / agy).
        """
        with getattr(self, "_bloqueo_estado", contextlib.nullcontext()):
            estaba_pensando = (self._pensando_turno is not None
                               and self._pensando_turno == self._turno)
            self._turno += 1
            nuevo_turno = self._turno
        if estaba_pensando:
            self.terminal_signal.emit(
                ">>> [IA] 🗑️ Descarto lo que estaba preparando.")
        brain = getattr(self, "brain", None)
        cancelar = getattr(brain, "cancelar_activo", None) if brain is not None else None
        if callable(cancelar):
            try:
                cancelar()
            except Exception:
                pass
        self._emitir_estado_ia("inactivo", "")
        self._emitir_progreso_trabajo(-2, "", "")
        return nuevo_turno

    def _turno_vigente(self, turno):
        """¿Sigue interesando la respuesta de este turno, o ya la cortaron?"""
        with getattr(self, "_bloqueo_estado", contextlib.nullcontext()):
            return turno == self._turno

    @contextlib.contextmanager
    def _pensando_con_ia(self, modo="pensando", detalle="", *, progreso=-1, categoria=None):
        """
        Marca el rato en que KALIX espera a la IA y notifica el estado visual
        (`pensando` o `trabajando`) para que las animaciones reaccionen.
        """
        with getattr(self, "_bloqueo_estado", contextlib.nullcontext()):
            turno = self._turno
            self._pensando_turno = turno
        emitir = getattr(self, "_emitir_estado_ia", None)
        emitir_prog = getattr(self, "_emitir_progreso_trabajo", None)
        cat = categoria or ("agente" if modo == "trabajando" else "pensando")
        if callable(emitir):
            emitir(modo, detalle)
        if callable(emitir_prog):
            emitir_prog(progreso, detalle, cat)
        fallo = False
        try:
            yield turno
        except BaseException:
            fallo = True
            raise
        finally:
            # Solo se suelta si nadie entró detrás. Sin esta guarda, una
            # petición vieja que termina tarde apagaría la puerta mientras
            # la pregunta NUEVA sigue esperando a la IA.
            with getattr(self, "_bloqueo_estado", contextlib.nullcontext()):
                liberar = self._pensando_turno == turno
                if liberar:
                    self._pensando_turno = None
            if liberar:
                if callable(emitir):
                    emitir("inactivo", "")
                if fallo and callable(emitir_prog):
                    emitir_prog(-2, "", "")

    def cancelar_en_curso(self):
        """
        Corta el dictado y vacía la cola.

        No se puede matar el comando que ya se está ejecutando -un hilo de
        Python no se interrumpe desde fuera-, pero sí callar lo que está
        diciendo y tirar lo que venía detrás, que es lo que el usuario
        quiere cuando dice "para".
        """
        self._descartar_pendientes()
        descartados = 0
        while True:
            try:
                comando = self._cola.get_nowait()
            except queue.Empty:
                break
            if comando is not None:
                self._anunciar(comando, Estado.CANCELADO)
                if comando.tarea_id is not None:
                    self.tarea_resultado_signal.emit(comando.tarea_id, False, "Cancelada antes de ejecutar")
                descartados += 1
            self._cola.task_done()

        # Pasar de turno tira la respuesta que la IA todavía esté preparando
        # y, de paso, reabre el micrófono en el acto: el turno que estaba
        # pensando deja de ser el vigente. Sin esto, decir "cancelar"
        # mientras KALIX pensaba solo vaciaba la cola, y la pregunta
        # siguiente se quedaba fuera hasta que Gemini contestara a la
        # anterior. El propio _invalidar_turno() se encarga de decirlo.
        self._invalidar_turno()

        try:
            self.voice.stop_audio()
        except Exception:
            pass

        detalle = f" Descarté {descartados} en espera." if descartados else ""
        self.terminal_signal.emit(f">>> [SISTEMA] 🛑 Cortado.{detalle}")
        return descartados

    def freno_de_emergencia(self):
        """
        Para TODO lo que KALIX esté haciendo, sin apagarlo.

        Es lo que ejecuta el atajo global del Panel de Control. La diferencia
        con cancelar_en_curso() es el alcance: aquel corta la voz y la cola,
        pero deja corriendo lo que de verdad te impide usar el equipo -el
        piloto automático repitiendo una macro sobre tu teclado y tu ratón-.

        Devuelve una lista de lo que se detuvo, para poder decirlo.
        """
        detenido = self._descartar_pendientes()

        descartados = self.cancelar_en_curso()
        if descartados:
            detenido.append(f"{descartados} comandos en espera")

        # Lo primero de verdad: es lo único que el usuario no puede parar por
        # sus propios medios, porque le está robando el teclado.
        try:
            if getattr(self.autopilot, "activo", False):
                self.autopilot.detener()
                detenido.append("el piloto automático")
        except Exception:
            pass

        try:
            if self.motor_macros.cancelar_reproduccion():
                detenido.append("la reproducción de macro")
        except Exception:
            pass
        try:
            if getattr(self.motor_macros, "grabando", False):
                self.motor_macros.detener_escucha()
                detenido.append("la grabación de macro")
        except Exception:
            pass

        bloqueo = getattr(self, "_bloqueo_estado", None)
        if bloqueo is not None:
            bloqueo.acquire()
        try:
            if self.centinela_activo:
                self.centinela_activo = False
                detenido.append("el centinela")
        finally:
            if bloqueo is not None:
                bloqueo.release()

        # G3 del contrato: el freno de emergencia también desarma los
        # gestos. Es el único freno que funciona cuando KALIX ya te ha
        # tomado el teclado, y unas manos que siguen mandando clics
        # después de pulsarlo lo dejarían a medias.
        if self.gestos_activos:
            self._parar_gestos()
            detenido.append("el control por gestos")

        if bloqueo is not None:
            bloqueo.acquire()
        try:
            if self.lector_continuo_activo:
                self.lector_continuo_activo = False
                detenido.append("el lector continuo")
        finally:
            if bloqueo is not None:
                bloqueo.release()

        resumen = ("Detuve " + ", ".join(detenido) + "."
                   if detenido else "No había nada en marcha.")
        self.terminal_signal.emit(f">>> [FRENO] 🛑 {resumen}")
        return detenido

    def _anunciar(self, comando, estado):
        comando.estado = estado
        self.comando_signal.emit(comando.identificador, comando.texto, estado)

    def _worker_comandos(self):
        """Atiende la cola de uno en uno, en su propio hilo."""
        while self.running:
            comando = self._cola.get()
            if comando is None:  # centinela de apagado
                self._cola.task_done()
                break

            self._comando_en_curso = comando
            self._anunciar(comando, Estado.EJECUTANDO)
            try:
                if comando.decision is not None:
                    exito = self._resolver_revision(*comando.decision)
                    detalle = "Decisión atendida" if exito else "Solicitud no vigente"
                elif comando.tarea_id is not None and comando.texto.lower().startswith(("macro:", "macro ")):
                    nombre = comando.texto[6:].strip()
                    exito, detalle = self.motor_macros.ejecutar_macro(nombre, esperar=True)
                else:
                    exito = self.procesar_comando(comando.texto, origen=comando.origen) is not False
                    detalle = "Ejecutada" if exito else "Falló la ejecución"
                if not comando.resultado_pendiente:
                    self._anunciar(comando, Estado.TERMINADO if exito else Estado.FALLIDO)
                    if comando.tarea_id is not None:
                        self.tarea_resultado_signal.emit(comando.tarea_id, exito, detalle)
            except Exception as e:
                self._anunciar(comando, Estado.FALLIDO)
                self.terminal_signal.emit(f">>> [ERROR KERNEL]: {e}")
                if comando.tarea_id is not None:
                    self.tarea_resultado_signal.emit(comando.tarea_id, False, str(e))
            finally:
                self._comando_en_curso = None
                self._cola.task_done()

    def _informar_del_umbral(self, calibrado, medido, efectivo):
        """
        Dice con qué umbral se está escuchando, y de dónde sale ese número.

        Se cuenta SIEMPRE, no solo cuando hay algo que reprochar. El umbral
        de escucha es el ajuste que más cambia el comportamiento de KALIX y
        el que menos se ve: un valor bajo no da ningún error, solo hace que
        la grabación se dispare con el ruido -y con el eco de los propios
        altavoces, que es de donde salía el bucle-. Los efectos no se
        atribuyen a su causa: parece que el reconocimiento "va a rachas" y
        se acaba culpando al modelo.

        Medido en este equipo: con 165 se acertaban 20 de 24 órdenes y con
        500, las 24 (reduciendo falsos comandos a cero).

        Todo va dentro de un try: esto se llama desde run(), que es el hilo
        que escucha. Que un mensaje de diagnóstico deje a KALIX sordo sería
        bastante peor que no decir nada.
        """
        try:
            if not calibrado:
                self.terminal_signal.emit(
                    f">>> [MICRÓFONO] Umbral de escucha: {efectivo:.0f}, el que "
                    f"fijaste en el Panel de Control. No se calibra el entorno: "
                    f"tu número manda.")
                return

            if medido is not None and efectivo > medido:
                # El suelo entró en acción. Se dice: un umbral que cambia a
                # espaldas del usuario es justo lo que causó el problema
                # que el suelo viene a arreglar.
                self.terminal_signal.emit(
                    f">>> [MICRÓFONO] Tu habitación mide {medido:.0f}, por debajo "
                    f"del mínimo de {efectivo:.0f}. Escucho con {efectivo:.0f}.\n"
                    f"    Con un umbral tan bajo la grabación se dispara con el "
                    f"ruido de fondo -y con el eco de mis propios altavoces-.\n"
                    f"    Si te ignora, bájalo en Panel de Control → Voz → "
                    f"«Umbral de escucha».")
                return

            self.terminal_signal.emit(
                f">>> [MICRÓFONO] Umbral de escucha: {efectivo:.0f} (calibrado "
                f"con el ruido de tu habitación).")
        except Exception as e:
            print(f"[KALIX] No pude informar del umbral de escucha: {e}")

    def run(self):
        self.terminal_signal.emit(">>> [SISTEMA] Calibrando entorno acústico...")
        # Calibrar es cosa del motor de voz, que es quien sabe si el usuario
        # fijó el umbral a mano. Antes se calibraba aquí y sin preguntar, y
        # eso borraba el ajuste del Panel de Control en cada arranque.
        self._informar_del_umbral(*self.voice.calibrar_entorno(segundos=1))

        threading.Thread(target=self._worker_comandos, daemon=True).start()

        self.terminal_signal.emit(">>> [SISTEMA] Escucha Full-Duplex ACTIVADA.")
        self.terminal_signal.emit(">>> [SISTEMA] Arquitectura Híbrida EN LÍNEA.")
        self.terminal_signal.emit("-" * 40)

        # Este bucle ya solo escucha y apunta. Nunca se queda esperando a
        # que termine un comando, que es lo que antes dejaba a KALIX sordo.
        fallos_seguidos = 0
        while self.running:
            try:
                texto = self.voice.listen(continuous=True)
                if not self.running:
                    break
                self.encolar(texto, origen="voz")
                fallos_seguidos = 0
            except Exception as e:
                if not self.running:
                    break
                # Abrir el micrófono puede fallar por causas ajenas a KALIX:
                # desconectar el USB, que Windows lo reasigne, que otra app
                # lo tome en exclusiva. listen() protege lo de dentro, pero
                # no la apertura del stream, así que la excepción subía
                # hasta aquí, mataba este hilo y KALIX se quedaba sordo para
                # siempre sin decir ni una palabra.
                fallos_seguidos += 1
                if fallos_seguidos in (1, 10):
                    self.terminal_signal.emit(
                        f">>> [MICRÓFONO] ⚠️ No pude escuchar: {e}. Reintentando...")
                if fallos_seguidos == 1:
                    self._responder(
                        texto_voz="Perdí el micrófono. Sigo intentándolo.")
                # Sin pausa esto sería un bucle de errores a toda velocidad.
                time.sleep(min(fallos_seguidos, 5))
    def _trabajo_en_turno(self, funcion, al_terminar):
        """Reserva el turno antes de lanzar el hilo y descarta resultados tardíos."""
        with self._bloqueo_estado:
            turno = self._turno
            self._pensando_turno = turno
        comando = self._comando_en_curso
        tarea_id = getattr(comando, "tarea_id", None)
        if comando is not None:
            comando.resultado_pendiente = True

        def ejecutar():
            exito, detalle = False, "Cancelada durante la ejecución"
            try:
                resultado = funcion()
                if self._turno_vigente(turno):
                    mostrado = al_terminar(resultado)
                    resultado_fallido = (isinstance(resultado, tuple) and resultado
                                         and resultado[0] is False)
                    exito = mostrado is not False and not resultado_fallido
                    detalle = "Ejecutada" if exito else str(resultado)
            except Exception as e:
                detalle = str(e)
                if self._turno_vigente(turno):
                    self._responder(f"[KALIX]: No pude completar la tarea: {e}")
            finally:
                with self._bloqueo_estado:
                    if self._pensando_turno == turno:
                        self._pensando_turno = None
                if comando is not None:
                    estado = (Estado.CANCELADO if not self._turno_vigente(turno)
                              else Estado.TERMINADO if exito else Estado.FALLIDO)
                    self._anunciar(comando, estado)
                if tarea_id is not None:
                    self.tarea_resultado_signal.emit(tarea_id, exito, detalle)
        hilo = threading.Thread(target=ejecutar, daemon=True)
        hilo.start()
        return hilo

    def _trabajo_academico(self, etiqueta, funcion):
        """
        Ejecuta una tarea del modo estudiante en segundo plano.
        Estas operaciones llaman al LLM y tardan varios segundos: hacerlas en
        el hilo del router congelaría la escucha del micrófono mientras tanto.
        """
        self.widget_signal.emit("Modo Estudiante", f"{etiqueta}...", "🎓", 0)
        self.terminal_signal.emit(f">>> [ESTUDIANTE] {etiqueta}...")

        def mostrar(resultado):
            fallo = (str(resultado).startswith(("No pude procesar la petición académica:",
                                               "No me diste ningún material."))
                     or resultado in ("No tengo el lector de archivos disponible.",
                                      "No tengo el córtex visual disponible.",
                                      "No logré leer texto en la pantalla.")
                     or (isinstance(resultado, str) and es_error_archivo(resultado)))
            self._responder(
                f"[KALIX (Estudiante)]:\n{resultado}",
                widget=("Modo Estudiante", f"{etiqueta} {'falló' if fallo else 'listo'}",
                        "⚠️" if fallo else "✅", 5000),
                bloqueante=True)
            return not fallo

        return self._trabajo_en_turno(funcion, mostrar)

    _INTENCIONES_SIN_HISTORIAL_LOCAL = frozenset({
        "borra_el_historial_de_conversaciones",
        "programa_un",
        "te_acuerdas",
        "confirmar_accion",
        "cancelar_accion",
        "confirmar_envio",
        "cancelar_envio",
        "modo_silencio",
        "kalix_despierta",
        "gesto_clic",
        "gesto_parar",
        "gesto_colocar_ventana",
        "gesto_pestana_siguiente",
        "gesto_pestana_anterior",
    })

    def _contar_historial_corto(self):
        brain = getattr(self, "brain", None)
        historial = getattr(brain, "_historial_cli", None)
        return len(historial) if isinstance(historial, list) else -1

    def _registrar_turno_local(self, texto_usuario, fragmentos_respuesta):
        """Anota una acción local en el historial corto para dar continuidad a la IA."""
        if not fragmentos_respuesta:
            return
        resumen = " ".join(str(f).strip() for f in fragmentos_respuesta if str(f).strip()).strip()
        if not resumen:
            return
        brain = getattr(self, "brain", None)
        registrar = getattr(brain, "registrar_turno_corto", None)
        if callable(registrar):
            try:
                registrar(texto_usuario, resumen, origen="local")
            except Exception:
                pass

    def procesar_comando(self, texto, origen="voz"):
        """
        Motor central de interpretación de comandos de KALIX.

        Acepta tanto lo transcrito por voz como lo escrito en la barra de
        comandos de la GUI, así KALIX no depende del micrófono.

        El cuerpo es corto a propósito. Lo que decide qué hace cada frase
        es la tabla de _construir_registro(), no el orden de este método:
        aquí solo quedan las tres cosas que no son despacho de intenciones
        -la compuerta del modo silencio, la normalización del texto y el
        apagado de emergencia- y la salida por defecto hacia la IA.
        """
        texto = self._sin_nombre(texto)
        texto_lower = texto.lower().strip()
        normal = normalizar_intencion(texto_lower)
        self.ultima_intencion = None

        if origen == "voz":
            if self.modo_silencio:
                if re.match(r"^(?:despierta|vuelve a escuchar|activate|reanudar escucha)\b", normal):
                    self.modo_silencio = False
                    self._responder(">>> [KALIX]: 🟢 Sistema reactivado.",
                                    "Sistemas en línea, te escucho.")
                return
            if re.match(r"^(?:deja de escuchar|modo silencio|suspender escucha|vete a dormir)\b", normal):
                self.modo_silencio = True
                self._responder(">>> [KALIX]: 🔴 Modo Silencio ACTIVADO.",
                                "Micrófono silenciado.")
                return

        self.terminal_signal.emit(f"[USER]: {texto}")

        # Su propio nombre al principio de la frase no es parte de la orden.
        # El nombre sale del Panel de Control ("Voz / Palabra clave"): estaba
        # quemado como "kalix", así que quien lo cambiara en los ajustes
        # seguía teniendo que decir "kalix" para que se le ignorara.
        # --- Apagado de emergencia ---
        # No pasa por el registro a propósito: tiene que funcionar aunque la
        # tabla esté mal. La ventana recibe el cierre en el hilo de Qt.
        if self._es_apagado_de_emergencia(texto_lower):
            self.freno_de_emergencia()
            # El aviso termina antes de solicitar el cierre de la ventana.
            self._responder(
                ">>> [SISTEMA] ⚠️ Iniciando secuencia de apagado...",
                "Desconectando sistemas centrales. Hasta luego, Arquitecto.",
                bloqueante=True)
            # El cierre común cancela y espera la limpieza de los motores
            # del núcleo, de la ventana y del HUD antes de salir del proceso.
            self.running = False
            self.apagado_signal.emit()
            return True

        # --- Despacho ---
        intencion = self.registro.resolver(texto_lower, origen=origen)
        if intencion:
            self.ultima_intencion = intencion.id
            captura_previa = getattr(self, "_captura_respuesta_local", None)
            captura_actual = []
            self._captura_respuesta_local = captura_actual
            historial_antes = self._contar_historial_corto()
            try:
                resultado = intencion.handler(texto, texto_lower)
            except Exception as e:
                # Un manejador que revienta no puede llevarse por delante el
                # hilo de escucha: sin esto, un fallo en una sola intención
                # deja a KALIX sordo hasta reiniciarlo.
                self._responder(
                    f">>> [ERROR] La intención '{intencion.id}' falló: {e}",
                    "Algo falló al ejecutar ese comando.")
                return False
            finally:
                self._captura_respuesta_local = captura_previa
            exito = resultado is not False
            if (
                exito
                and intencion.id not in self._INTENCIONES_SIN_HISTORIAL_LOCAL
                and self._contar_historial_corto() == historial_antes
            ):
                self._registrar_turno_local(texto, captura_actual)
            return exito

        # --- Salida por defecto: nadie la reclamó, va a la IA ---
        return self._chat_con_ia(texto)

    #: Órdenes que matan el proceso. Sin tildes: es la forma normalizada
    #: con la que se comparan, porque el transcriptor entrega "apagate"
    #: tan a menudo como "apágate".
    FRASES_DE_APAGADO = ("apagate", "apagar sistema", "desconectate",
                         "cierra el sistema")

    @classmethod
    def _es_apagado_de_emergencia(cls, texto_lower):
        """
        ¿Esta frase pide apagar KALIX?

        Dos cambios respecto a lo que había, y el segundo importa más:

        1. Se comparan las formas sin tildes. Antes se exigía "apágate"
           literal, así que la transcripción -perfectamente correcta-
           "apagate" no disparaba el apagado y acababa en `iot_dispositivo`
           intentando apagar un aparato llamado "te".

        2. Tiene que ser la frase ENTERA o su principio, no una subcadena
           en cualquier posición. Antes bastaba con que la palabra
           apareciera en algún sitio: preguntarle "¿cómo se dice apágate en
           inglés?" mataba el proceso. Al hacer el emparejado más laxo con
           las tildes, dejar además la subcadena suelta habría multiplicado
           ese riesgo.
        """
        normalizado = normalizar_intencion(texto_lower).strip(" .,;:¡!¿?")
        return any(normalizado == frase or normalizado.startswith(frase + " ")
                   for frase in cls.FRASES_DE_APAGADO)

    #: Cómo se nombra a cada cerebro en voz alta. "ollama" dicho tal cual
    #: no le dice nada a nadie; lo que importa no es la marca sino que es
    #: el de casa y rinde menos.
    CEREBROS_EN_VOZ = {
        "agy_cli": "Antigravity",
        "ollama": "el cerebro local",
    }

    def _aviso_de_cerebro(self, pedido, respondio):
        """
        Qué decir cuando NO contesta el cerebro que se pidió.

        Devuelve "" cuando no hay nada que anunciar, que es casi siempre.

        La regla es avisar en los CAMBIOS, no en cada respuesta. Una cuota
        agotada dura hasta el día siguiente: con decenas de preguntas por
        medio, repetir el aviso en todas convierte algo útil en un castigo,
        y el usuario aprende a ignorarlo justo antes de la vez que
        importaba. Se avisa al caer y se avisa al volver.

        El aviso de vuelta no es cortesía: sin él, quien oyó "te responde
        el cerebro local" no tiene forma de saber cuándo dejó de ser
        verdad, y sigue desconfiando de respuestas que ya son buenas.
        """
        if not respondio:
            return ""

        if respondio == pedido:
            if self._cerebro_degradado is None:
                return ""
            self._cerebro_degradado = None
            return (f"{self.CEREBROS_EN_VOZ.get(pedido, pedido)} vuelve a "
                    f"responder con normalidad.")

        if self._cerebro_degradado == respondio:
            return ""  # ya se avisó de este mismo salto
        self._cerebro_degradado = respondio

        nombre_pedido = self.CEREBROS_EN_VOZ.get(pedido, pedido)
        nombre_real = self.CEREBROS_EN_VOZ.get(respondio, respondio)

        locales = getattr(self.brain, "PROVEEDORES_LOCALES", frozenset())
        if respondio in locales:
            # El salto de nube a local es el que de verdad se nota, y es
            # el que explica por qué de repente responde peor.
            return (f"Aviso: {nombre_pedido} no ha podido responder, así que "
                    f"a partir de ahora te contesta {nombre_real}. Es más "
                    f"limitado, y la personalidad que elegiste se va a notar "
                    f"menos. Suele ser la cuota diaria agotada.")
        return (f"Aviso: {nombre_pedido} no ha podido responder, "
                f"te contesta {nombre_real}.")

    #: Intenciones no destructivas que la IA puede rescatar mediante
    #: `[[ACCION: <orden>]]` cuando el despachador literal no atrapó una
    #: orden mal transcrita o redactada de forma natural. Nunca incluye
    #: acciones de apagado, borrado, terminal ni envío de mensajes.
    INTENCIONES_RESCATE_IA = frozenset({
        "spotify",
        "youtube",
        "abrir_programa",
        "cerrar_programa",
        "leer_o_abrir_archivo",
        "busca_en_internet",
        "navega_a",
        "sube_el_volumen",
        "sube_el_brillo",
        "luces_rgb",
        "que_hora_es",
        "que_clima_hace",
        "cuanta_bateria",
        "estado_del_sistema",
        "minimiza_todo",
        "nueva_pestana",
        "toma_una_captura",
        "abre_la_carpeta_de_descargas",
        "mira_mi_pantalla",
        "lee_mi_pantalla",
        "que_tengo_pendiente",
        "busca_en_mi_drive",
    })

    _PATRON_RESCATE_IA = re.compile(
        r"\[\[\s*ACCION\s*:\s*([^\[\]\r\n]+?)\s*\]\]",
        re.IGNORECASE,
    )

    @classmethod
    def _extraer_rescate_ia(cls, respuesta):
        """Separa una directiva `[[ACCION: ...]]` y devuelve `(orden, texto_limpio)`."""
        texto = str(respuesta or "")
        coincidencia = cls._PATRON_RESCATE_IA.search(texto)
        orden = coincidencia.group(1).strip() if coincidencia else None
        limpio = cls._PATRON_RESCATE_IA.sub("", texto)
        limpio = re.sub(r"\s+", " ", limpio).strip()
        return orden, limpio

    def _chat_con_ia(self, texto):
        """
        Conversación libre: lo que ninguna intención reclama.

        En modo CLI despacha preguntas rápidas a `gemini_cli`, tareas de
        archivos/Word/código a `agy_cli` y búsquedas en navegador con resumen
        en paralelo.
        """
        texto_lower = texto.lower().strip()
        if "busca en mi navegador" in texto_lower or "busca en el navegador" in texto_lower:
            handler_web = getattr(self, "_h_busca_en_internet", None)
            if callable(handler_web):
                return handler_web(texto, texto_lower)

        reabrir = getattr(self, "_intentar_reabrir_archivo_reciente", None)
        if callable(reabrir) and reabrir(texto_lower):
            return True

        cambiar_musica = getattr(self, "_intentar_cambiar_plataforma_musica", None)
        if callable(cambiar_musica) and cambiar_musica(texto, texto_lower):
            return True

        abrir_en_carpeta = getattr(self, "_intentar_abrir_en_carpeta_reciente", None)
        if callable(abrir_en_carpeta):
            res_carpeta = abrir_en_carpeta(texto, texto_lower)
            if res_carpeta is not None:
                return res_carpeta

        usa_agente = getattr(self, "_usa_cerebro_cli_agente", None)
        es_agente = getattr(self, "_es_peticion_agente", None)
        es_continuacion = getattr(self, "_es_continuacion_agente", None)
        if callable(usa_agente) and usa_agente():
            if callable(es_agente) and es_agente(texto_lower):
                return self._ejecutar_con_agente(texto, texto_lower)
            if callable(es_continuacion) and es_continuacion(texto_lower):
                return self._ejecutar_con_agente(texto, texto_lower, continuacion=True)

        proveedor = (self.config.get("IA", "provider") or "agy_cli").lower()
        if proveedor not in ("agy_cli", "ollama"):
            proveedor = "agy_cli"
        personalidad = getattr(self.brain, "personalidad_nombre", "?")
        self.terminal_signal.emit(
            f">>> [SISTEMA] Procesando con IA ({proveedor} | {personalidad})...")
        turno = getattr(self, "_turno", 0)
        try:
            modo_visual = "pensando"
            con_respaldo = bool(self.config.get("IA", "auto_fallback"))
            with self._pensando_con_ia(modo=modo_visual, detalle="Consultando IA...") as turno:
                respuesta = self.brain.generate(
                    prompt=texto,
                    provider=proveedor,
                    con_respaldo=con_respaldo,
                )

            if not self._turno_vigente(turno):
                print(f"[KALIX] Respuesta del turno {turno} descartada "
                      f"(llegó tarde).")
                return False

            respondio = getattr(self.brain, "ultimo_proveedor", None)
            aviso = self._aviso_de_cerebro(proveedor, respondio)
            if aviso:
                motivo_fallo = str(getattr(self.brain, "ultimo_error_respaldo", "") or "").strip()
                if motivo_fallo:
                    self.terminal_signal.emit(
                        f">>> [SISTEMA] ⚠️ {aviso} (Motivo: {motivo_fallo[:220]})"
                    )
                else:
                    self.terminal_signal.emit(f">>> [SISTEMA] ⚠️ {aviso}")

            extraer = getattr(self, "_extraer_rescate_ia", None)
            orden_ia, texto_sin_marca = (
                extraer(respuesta) if callable(extraer) else (None, respuesta))
            if orden_ia:
                registro = getattr(self, "registro", None)
                sin_nombre = getattr(self, "_sin_nombre", lambda s: s)
                permitidas = getattr(self, "INTENCIONES_RESCATE_IA", frozenset())
                orden_limpia = sin_nombre(orden_ia)
                orden_lower = orden_limpia.lower().strip()
                intencion = (registro.resolver(orden_lower, origen="texto")
                             if registro is not None else None)
                if intencion and intencion.id in permitidas:
                    self.terminal_signal.emit(
                        f">>> [SISTEMA] 🔁 IA redirigió a acción local "
                        f"({intencion.id}): {orden_limpia}")
                    self.ultima_intencion = intencion.id
                    try:
                        resultado = intencion.handler(orden_limpia, orden_lower)
                    except Exception as e:
                        self._responder(
                            f">>> [ERROR] La intención '{intencion.id}' falló: {e}",
                            "Algo falló al ejecutar ese comando.")
                        return False
                    return resultado is not False
                # Si la IA devolvió una etiqueta fuera de la lista segura,
                # nunca se ejecuta ni se lee la marca en voz alta.
                respuesta = texto_sin_marca or (
                    "Para esa acción dime la orden directamente y la ejecuto.")

            limpio = respuesta
            self._responder(f"[KALIX]: {respuesta}",
                            texto_voz=f"{aviso} {respuesta}" if aviso else None)

            if self.config.get("IA", "save_history"):
                threading.Thread(
                    target=self._guardar_conversacion_si_permitida,
                    args=(texto, limpio),
                    daemon=True
                ).start()
            return True
        except Exception as e:
            es_tipo = getattr(self, "_es_error_tipo", None)
            cancel_cls = globals().get("CanceladoPorUsuario")
            if callable(es_tipo) and cancel_cls is not None and es_tipo(e, cancel_cls):
                return False
            if self._turno_vigente(turno):
                self.terminal_signal.emit(f">>> [ERROR KERNEL]: {str(e)}")
                self._responder(texto_voz=self._excusa_de_ia(e))
            return False

    def _guardar_conversacion_si_permitida(self, texto, respuesta):
        # La preferencia puede cambiar después de encolar la persistencia.
        if self.running and self.config.get("IA", "save_history"):
            self.brain.memory.guardar_conversacion(texto, respuesta)

    def _guardar_tarea_agente_si_permitida(self, texto, respuesta, archivos=None, cwd=None):
        """Archiva en el Hipocampo una tarea del agente junto con sus archivos."""
        cfg = getattr(self, "config", None)
        if not (getattr(self, "running", False) and cfg is not None and cfg.get("IA", "save_history")):
            return
        memoria = getattr(self.brain, "memory", None)
        if memoria is None:
            return
        guardar_agente = getattr(memoria, "guardar_tarea_agente", None)
        if callable(guardar_agente):
            guardar_agente(texto, respuesta, archivos=archivos, cwd=cwd)
        else:
            guardar_conv = getattr(memoria, "guardar_conversacion", None)
            if callable(guardar_conv):
                guardar_conv(texto, respuesta)

    #: Qué se dice cuando la IA no puede contestar. Un mensaje por causa:
    #: "no tengo conexión" y "se acabó la cuota" piden cosas distintas del
    #: usuario, y con un único "algo falló" no hay forma de saber cuál es.
    def _excusa_de_ia(self, error):
        if self._es_error_tipo(error, SinConexion):
            return "No tengo conexión con la IA ahora mismo."
        if self._es_error_tipo(error, SinCredenciales):
            return ("No hay ningún proveedor de IA configurado. Revisa el "
                    "cerebro o inicia sesión en tu CLI desde Preferencias.")
        if self._es_error_tipo(error, LimiteExcedido):
            return "La cuota de la IA está agotada. Inténtalo en un rato."
        return "No pude contestar a eso."

    def procesar_comando_manual(self, texto):
        """Punto de entrada para lo escrito en la barra de comandos."""
        self.encolar(texto, origen="texto")


    def inyectar_pensamiento(self, comando, descripcion, tarea_id):
        """Recibe comandos autónomos del Scheduler en segundo plano sin interrumpir la escucha."""
        self.terminal_signal.emit(f"\n>>> [RELOJ BIOLÓGICO] ⏱️ HORA ALCANZADA: {descripcion}")

        with self._bloqueo_estado:
            self._comandos_creados += 1
            identificador = f"cmd{self._comandos_creados}"
        peticion = Comando(texto=comando.strip(), origen="programado",
                          identificador=identificador, tarea_id=tarea_id)
        self._anunciar(peticion, Estado.ENCOLADO)
        self._cola.put(peticion)

    def stop(self):
        bloqueo = getattr(self, "_bloqueo_estado", None)
        if bloqueo is not None:
            bloqueo.acquire()
        try:
            self.running = False
            self.centinela_activo = False  # Para matar el hilo de la cámara
            self.lector_continuo_activo = False
        finally:
            if bloqueo is not None:
                bloqueo.release()
        if getattr(self, "bucle_gestos", None) is not None:
            self._parar_gestos()
        self._invalidar_turno()
        self._descartar_pendientes()
        for atributo, metodo in (("autopilot", "detener"), ("motor_macros", "cancelar_reproduccion")):
            motor = getattr(self, atributo, None)
            if motor is not None:
                try:
                    getattr(motor, metodo)()
                    if atributo == "motor_macros":
                        motor.esperar_liberacion(timeout=0.5)
                except Exception as e:
                    self.terminal_signal.emit(f">>> [CIERRE] No pude detener {atributo}: {e}")
        cancelar = getattr(self.voice, "cancelar_escucha", None)
        if cancelar is not None:
            cancelar()
        # El trabajador está bloqueado en cola.get(); sin este centinela se
        # quedaría ahí para siempre y wait() no volvería nunca.
        self._cola.put(None)
        return self.wait(2000)
