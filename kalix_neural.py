import os
import re
import json
import threading
import time
import pyautogui # <--- IMPORTANTE: Para pausar la música
from PyQt6.QtCore import QThread, pyqtSignal

# Importamos los módulos originales
from voice_engine import VoiceEngine
from llm_router import LLMRouter 
from system_controller import SystemController
from dev_agent import DevAgent
from file_reader import FileReader
from vision_engine import VisionEngine
from google_agent import GoogleAgent # <--- Agente Cloud
from iot_controller import IoTController
from datetime import datetime
from kalix_database import KalixDatabase # Necesario para interactuar con la DB
from macro_engine import MacroEngine # <--- FASE 5: El Córtex Motor
from rgb_controller import RGBController # <--- FASE 2: Control estético RGB
from file_controller import FileController # <--- FASE 2: CRUD de archivos
from inventory_manager import InventoryManager # <--- FASE 2: Inventario local
from media_downloader import MediaDownloader # <--- FASE 6: Descarga de video/audio
from file_processor import FileProcessor # <--- FASE 6: Conversión multimedia
from autopilot_engine import AutopilotEngine # <--- FASE 6: Piloto automático (bucle de macros)
from retroarch_controller import RetroArchController # <--- FASE 6: Puente hacia RetroArch
from config_manager import ConfigManager # <--- FASE 6.6: Carpeta de descargas configurable

# --- Módulos nuevos (Fases 3, 5 y 7) ---
from comms_manager import CommsManager        # <--- FASE 3.4: Mensajería unificada
from student_mode import StudentMode          # <--- FASE 3.5: Suite académica
from task_simplifier import TaskSimplifier    # <--- FASE 5.3: Simplificación de tareas
from terminal_agent import TerminalAgent      # <--- FASE 7.2: Consola controlada
from native_ui import NativeUI                # <--- FASE 7.2: Control de ventanas
from kalix_scan_ip import SecurityAuditor     # <--- FASE 7.3: Auditoría de exposición
from kalix_heart import SystemMonitor         # <--- FASE 7.3: Reporte puntual del núcleo
from kalix_intenciones import Intencion, Registro, coincide_por_raices  # <--- FASE 8.0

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

# El control de ventanas es un solo comando con seis verbos. El orden
# importa poco aquí, pero el prefijo más largo debe poder distinguirse:
# todos terminan en "la ventana de", así que no se solapan entre sí.
PREFIJOS_VENTANA = {
    "enfoca la ventana de": "enfocar_ventana",
    "cambia a la ventana de": "enfocar_ventana",
    "minimiza la ventana de": "minimizar_ventana",
    "maximiza la ventana de": "maximizar_ventana",
    "restaura la ventana de": "restaurar_ventana",
    "cierra la ventana de": "cerrar_ventana",
}

class NeuralThread(QThread):
    terminal_signal = pyqtSignal(str)
    widget_signal = pyqtSignal(str, str, str, int)
    progress_signal = pyqtSignal(str, int)  # (título del widget, porcentaje 0-100)

    def __init__(self):
        super().__init__()
        self.config = ConfigManager()  # se crea primero: los demás módulos leen de él

        self.voice = VoiceEngine(config=self.config)  # FASE 3: voz configurable
        self.brain = LLMRouter()
        self.manos = SystemController()

        self.dev_agent = DevAgent(timeout=int(self.config.get("Automation", "script_timeout") or 15))
        self.file_reader = FileReader()
        self.vision = VisionEngine()
        self.google = GoogleAgent()
        self.iot = IoTController() # <--- NUEVA LÍNEA: Puente al mundo físico
        self.db = KalixDatabase() # <--- INYECTAMOS LA BASE DE DATOS
        self.motor_macros = MacroEngine() # <--- FASE 5: Control de teclado/ratón avanzado
        self.rgb = RGBController() # <--- FASE 2: Puente hacia OpenRGB
        self.file_controller = FileController() # <--- FASE 2: CRUD de archivos
        self.inventory = InventoryManager() # <--- FASE 2: Inventario local
        carpeta_descargas_config = self.config.get("Paths", "download_folder") or None
        self.media_downloader = MediaDownloader(carpeta_descargas=carpeta_descargas_config) # <--- FASE 6: Descarga de video/audio
        self.file_processor = FileProcessor() # <--- FASE 6: Conversión multimedia
        self.autopilot = AutopilotEngine(
            self.motor_macros,
            tope_seguridad=int(self.config.get("Automation", "autopilot_max_loops") or 100)
        )  # <--- FASE 6: Piloto automático
        self.retroarch = RetroArchController() # <--- FASE 6: Puente hacia RetroArch

        # --- Módulos nuevos ---
        self.comms = CommsManager(google_agent=self.google)          # FASE 3.4
        self.estudiante = StudentMode(                               # FASE 3.5
            brain=self.brain, file_reader=self.file_reader, vision_engine=self.vision
        )
        self.simplificador = TaskSimplifier(brain=self.brain, db=self.db)  # FASE 5.3
        self.terminal = TerminalAgent(                               # FASE 7.2
            nivel_seguridad=self.config.get("System", "security_level") or "normal"
        )
        self.ui_nativa = NativeUI()                                  # FASE 7.2
        self.auditor = SecurityAuditor()                             # FASE 7.3

        self.running = True
        self.modo_silencio = False
        self.centinela_activo = False # <--- Estado del Modo Centinela
        self.lector_continuo_activo = False  # FASE 4: blind reader en bucle

        # Cola de confirmación para acciones irreversibles (apagar, borrar,
        # enviar mensajes). Guarda una función a ejecutar solo si el usuario
        # confirma de viva voz. Ver _pedir_confirmacion() y _confirmar().
        self._confirmacion_pendiente = None

        # FASE 8.0: tabla de intenciones. Sustituye poco a poco a la cascada
        # de condicionales; ver _construir_registro().
        self.ultima_intencion = None
        self.registro = self._construir_registro()

    # ============================================================
    # 🗂️ REGISTRO DE INTENCIONES (FASE 8.0)
    # ============================================================
    def _construir_registro(self):
        """
        La tabla de intenciones, en migración desde la cascada.

        Sobre las prioridades: son el orden de ejecución del despachador
        original, no el número de línea. No coinciden, y la diferencia
        importa — el kill switch está escrito en la línea 839 pero se
        ejecuta antes que las 49 ramas de _despachar_modulos_nuevos, que
        empiezan en la 293. Se codificó así:

            1000 + línea   lo que iba antes de la delegación
            2000 + línea   las ramas de _despachar_modulos_nuevos
            3000 + línea   el resto de procesar_comando

        Mientras queden ramas sin migrar, el registro se consulta en el
        punto exacto donde estaba la llamada a _despachar_modulos_nuevos,
        y se migra en orden de ejecución. Así lo migrado siempre precede
        a lo que queda, y el comportamiento no cambia por el camino.
        """
        return Registro([
            # --- Confirmación y cancelación (lo primero de todo) ---
            Intencion(
                id="confirmar_envio",
                prioridad=2293,
                handler=self._h_confirmar_envio,
                frases=["confirmar envío", "confirmar envio",
                        "confirma el envío", "confirma el envio"],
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
                frases=["confirmar", "confirmo", "sí confirmo", "si confirmo",
                        "adelante", "sí, confirmo"],
                descripcion="Confirma la acción irreversible en espera.",
            ),
            Intencion(
                id="cancelar",
                prioridad=2310,
                handler=self._h_cancelar,
                modo="exacto",
                frases=["cancelar", "cancela", "olvídalo", "olvidalo",
                        "no, cancela", "déjalo", "dejalo"],
                descripcion="Descarta la acción en espera.",
            ),

            # --- Energía y sesión ---
            Intencion(
                id="bloquea_la_pantalla",
                prioridad=2323,
                handler=self._h_bloquea_la_pantalla,
                frases=["bloquea la pantalla", "bloquea el equipo",
                        "bloquea la sesión", "bloquea la sesion", "bloquea la pc"],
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
                frases=["cierra la sesión", "cierra la sesion",
                        "cerrar sesión de windows"],
                descripcion="Cierra la sesión de Windows. Pide confirmación.",
            ),
            Intencion(
                id="vacia_la_papelera",
                prioridad=2353,
                handler=self._h_vacia_la_papelera,
                frases=["vacía la papelera", "vacia la papelera",
                        "vaciar la papelera"],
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
                frases=["cuánta batería", "cuanta bateria", "nivel de batería",
                        "nivel de bateria", "cómo está la batería",
                        "como esta la bateria"],
                descripcion="Informa del nivel de batería.",
            ),

            # OJO: "activa el wifi" es subcadena de "desactiva el wifi", y con
            # esta prioridad gana. Es el comportamiento actual, bug incluido:
            # se arregla en su propio commit para que el golden lo registre.
            Intencion(
                id="activa_el_wifi",
                prioridad=2371,
                handler=self._h_activa_el_wifi,
                frases=["activa el wifi", "enciende el wifi", "activa el wi-fi"],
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
                        "como esta el sistema", "estado del núcleo",
                        "estado del nucleo", "signos vitales"],
                descripcion="Reporte de CPU, memoria y temperatura.",
            ),
            Intencion(
                id="escanea_mis_puertos",
                prioridad=2390,
                handler=self._h_escanea_mis_puertos,
                frases=["escanea mis puertos", "analiza mi seguridad",
                        "auditoría de seguridad", "auditoria de seguridad",
                        "qué puertos tengo abiertos", "que puertos tengo abiertos",
                        "escaneo de vulnerabilidades"],
                descripcion="Audita los puertos abiertos del equipo.",
            ),
            Intencion(
                id="que_hay_en_mi_red",
                prioridad=2400,
                handler=self._h_que_hay_en_mi_red,
                frases=["qué hay en mi red", "que hay en mi red", "escanea la red",
                        "qué equipos hay conectados", "que equipos hay conectados"],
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
                frases=["historial de comandos", "qué comandos has ejecutado",
                        "que comandos has ejecutado"],
                descripcion="Muestra los últimos comandos ejecutados.",
            ),

            # --- Ventanas y portapapeles ---
            Intencion(
                id="que_ventanas_tengo",
                prioridad=2430,
                handler=self._h_que_ventanas_tengo,
                frases=["qué ventanas tengo", "que ventanas tengo",
                        "lista las ventanas", "ventanas abiertas"],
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
                frases=["qué hay en el portapapeles", "que hay en el portapapeles",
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
                frases=["tengo correos", "revisa mi correo", "lee mis correos",
                        "correos sin leer", "revisa mi bandeja",
                        "tengo algún correo", "tengo algun correo"],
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
                condicion=lambda t: PATRON_ENVIO.search(t) is not None,
                descripcion="Prepara un correo o mensaje para revisión antes de enviarlo.",
            ),
            Intencion(
                id="estado_de_mensajeria",
                prioridad=2520,
                handler=self._h_estado_de_mensajeria,
                frases=["estado de mensajería", "estado de mensajeria",
                        "qué canales tienes"],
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
                frases=["estado de google", "estás conectado a google",
                        "estas conectado a google"],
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
                frases=["resume", "resúmeme", "resumeme"],
                excluye=["archivo"],  # "resume el archivo X" es otra intención
                descripcion="Resume un texto o lo que hay en pantalla.",
            ),
            Intencion(
                id="explicame",
                prioridad=2580,
                handler=self._h_explicame,
                modo="empieza",
                frases=["explícame", "explicame", "explica"],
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
                frases=["genera una cita", "cita en apa", "hazme una cita",
                        "referencia bibliográfica", "referencia bibliografica"],
                descripcion="Genera una referencia bibliográfica.",
            ),

            # --- Simplificador de tareas ---
            Intencion(
                id="simplifica_la_tarea",
                prioridad=2630,
                handler=self._h_simplifica_la_tarea,
                frases=["simplifica la tarea", "ayúdame a organizar",
                        "ayudame a organizar", "divide la tarea",
                        "por dónde empiezo", "por donde empiezo",
                        "descompón la tarea", "descompon la tarea"],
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
                frases=["siguiente paso", "siguiente", "ya lo hice", "listo el paso",
                        "paso anterior", "vuelve atrás", "vuelve atras", "el anterior",
                        "repite el paso", "repíteme el paso", "repiteme el paso",
                        "cuál era el paso", "cómo voy", "como voy", "cuánto falta",
                        "cuanto falta", "cancela la tarea", "deja la tarea",
                        "termina la guía", "termina la guia"],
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
                frases=["detén el lector", "deten el lector", "para de leer",
                        "desactiva el lector"],
                descripcion="Detiene el lector continuo.",
            ),

            # --- Auto-edición y código propio ---
            Intencion(
                id="analiza_tu_codigo",
                prioridad=2670,
                handler=self._h_analiza_tu_codigo,
                frases=["analiza tu código", "analiza tu codigo",
                        "analiza el archivo de código", "analiza el modulo",
                        "analiza el módulo"],
                descripcion="Analiza un módulo del propio KALIX.",
            ),
            Intencion(
                id="tus_copias_de_seguridad",
                prioridad=2680,
                handler=self._h_tus_copias_de_seguridad,
                frases=["tus copias de seguridad", "backups de código",
                        "backups de codigo", "qué respaldos tienes",
                        "que respaldos tienes"],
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
                frases=["qué recuerdas", "que recuerdas", "estado de tu memoria",
                        "cuánto recuerdas", "cuanto recuerdas"],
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
                frases=["qué hora es", "que hora es", "dime la hora",
                        "sabes la hora", "qué día es hoy", "que dia es hoy",
                        "qué fecha es", "que fecha es", "en qué fecha estamos",
                        "en que fecha estamos"],
                descripcion="Dice la hora o la fecha del sistema.",
            ),
            Intencion(
                id="que_clima_hace",
                prioridad=3050,
                handler=self._h_que_clima_hace,
                frases=["qué clima hace", "que clima hace", "cómo está el clima",
                        "como esta el clima", "reporte del clima", "dime el clima",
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
                        "iluminacion rgb", "color rgb"],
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
                frases=["activa el piloto automático", "activa el piloto automatico",
                        "inicia el piloto automático", "inicia el piloto automatico",
                        "inicia el piloto con la macro",
                        "activa el piloto con la macro"],
                descripcion="Repite una macro en bucle, con tope de seguridad.",
            ),
            Intencion(
                id="deten_el_piloto_automatico",
                prioridad=3080,
                handler=self._h_deten_el_piloto_automatico,
                frases=["detén el piloto automático", "detén el piloto automatico",
                        "detén el piloto", "para el piloto automático",
                        "para el piloto"],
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
                condicion=lambda t: (coincide_por_raices(t, ["ver", "macro"])
                                     or coincide_por_raices(t, ["macro", "tengo"])),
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

            # --- Visión y lectura de pantalla ---
            Intencion(
                id="mira_mi_pantalla",
                prioridad=3150,
                handler=self._h_mira_mi_pantalla,
                frases=["mira mi pantalla", "qué hay en la pantalla", "que ves",
                        "analiza mi pantalla"],
                descripcion="Describe con visión IA lo que hay en pantalla.",
            ),
            Intencion(
                id="lee_mi_pantalla",
                prioridad=3160,
                handler=self._h_lee_mi_pantalla,
                frases=["lee mi pantalla", "lee la pantalla",
                        "qué dice la pantalla", "extrae el texto"],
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
                descripcion="Busca en la web y abre los resultados.",
            ),
            Intencion(
                id="navega_a",
                prioridad=3200,
                handler=self._h_navega_a,
                modo="empieza",
                frases=["navega a", "abre la página", "abre la pagina"],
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
        ])

    # ------------------------------------------------------------
    # Manejadores: confirmación y cancelación
    # ------------------------------------------------------------
    def _h_confirmar_envio(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.comms.confirmar_envio()}")

    def _h_confirmar_comando(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.terminal.confirmar()}")

    def _h_confirmar(self, texto, texto_lower):
        if self.terminal.hay_pendiente():
            self._responder(f"[KALIX]: {self.terminal.confirmar()}")
        elif self.comms.hay_borrador_pendiente():
            self._responder(f"[KALIX]: {self.comms.confirmar_envio()}")
        else:
            self._confirmar()

    def _h_cancelar(self, texto, texto_lower):
        if self.terminal.hay_pendiente():
            self._responder(f"[KALIX]: {self.terminal.cancelar()}")
        elif self.comms.hay_borrador_pendiente():
            self._responder(f"[KALIX]: {self.comms.cancelar_envio()}")
        else:
            self._cancelar_confirmacion()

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
            reporte = self.auditor.reporte_legible("127.0.0.1")
            resumen = self.auditor.resumen_hablado("127.0.0.1")
            self.terminal_signal.emit(f"[KALIX (Seguridad)]:\n{reporte}")
            self.widget_signal.emit("Seguridad", "Auditoría completada", "✅", 5000)
            self.voice.speak_blocking(resumen)

        threading.Thread(target=auditar, daemon=True).start()

    def _h_que_hay_en_mi_red(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SEGURIDAD] 📡 Barriendo la red local...")

        def barrer():
            equipos = self.auditor.descubrir_equipos()
            if equipos:
                self.terminal_signal.emit(
                    "[KALIX (Red)]: Equipos detectados:\n  " + "\n  ".join(equipos))
                self.voice.speak_blocking(
                    f"Encontré {len(equipos)} equipos conectados a tu red.")
            else:
                self._responder("[KALIX]: No detecté otros equipos en tu red local.")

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
        self.terminal_signal.emit(f"[KALIX (Terminal)]:\n{mensaje}")
        self.widget_signal.emit("Terminal", f"{estado}: {comando[:40]}", icono, 5000)

        # La salida cruda de un comando no se dicta: puede ser enorme.
        if estado == "ok":
            self.voice.speak_blocking(
                "Comando ejecutado. Te dejo la salida en la consola.")
        else:
            threading.Thread(target=self.voice.speak_blocking,
                             args=(mensaje,), daemon=True).start()

    def _h_historial_de_comandos(self, texto, texto_lower):
        self.terminal_signal.emit(f"[KALIX]:\n{self.terminal.ver_historial()}")

    # ------------------------------------------------------------
    # Manejadores: ventanas y portapapeles
    # ------------------------------------------------------------
    def _h_que_ventanas_tengo(self, texto, texto_lower):
        resumen = self.ui_nativa.resumen_ventanas()
        self.terminal_signal.emit(f"[KALIX]:\n{resumen}")
        threading.Thread(
            target=self.voice.speak_blocking,
            args=(f"Tienes {len(self.ui_nativa.listar_ventanas())} ventanas "
                  f"abiertas. Te las listo en pantalla.",),
            daemon=True
        ).start()

    def _h_control_de_ventana(self, texto, texto_lower):
        for prefijo, nombre_metodo in PREFIJOS_VENTANA.items():
            if texto_lower.startswith(prefijo):
                objetivo = texto_lower[len(prefijo):].strip()
                metodo = getattr(self.ui_nativa, nombre_metodo)
                self._responder(f"[KALIX]: {metodo(objetivo)}")
                return

    def _h_minimiza_todo(self, texto, texto_lower):
        self._responder(f"[KALIX]: {self.ui_nativa.minimizar_todo()}")

    def _h_divide_la_pantalla_con(self, texto, texto_lower):
        resto = texto_lower.split("divide la pantalla con", 1)[1]
        izquierda, derecha = resto.split(" y ", 1)
        self._responder(
            f"[KALIX]: {self.ui_nativa.dividir_pantalla(izquierda.strip(), derecha.strip())}")

    def _h_que_hay_en_el_portapapeles(self, texto, texto_lower):
        contenido = self.ui_nativa.leer_portapapeles()
        self.terminal_signal.emit(f"[KALIX (Portapapeles)]: {contenido}")
        threading.Thread(target=self.voice.speak_blocking,
                         args=(contenido[:300],), daemon=True).start()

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
        mensaje = coincidencia.group(3).strip()
        canal = "whatsapp" if tipo == "whatsapp" else "correo"

        listo, revision = self.comms.preparar_envio(canal, destino, mensaje)
        self.terminal_signal.emit(f"[KALIX (Mensajería)]:\n{revision}")
        threading.Thread(target=self.voice.speak_blocking,
                         args=(revision,), daemon=True).start()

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
            self.terminal_signal.emit(f"[KALIX (Google)]: {mensaje}")
            self.widget_signal.emit(
                "Google", "Cuenta conectada" if exito else "Sin autorizar",
                "✅" if exito else "⚠️", 6000)
            self.voice.speak_blocking(mensaje)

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

        Se busca sobre texto_lower (para no fallar por acentos ni mayúsculas)
        pero se recorta sobre texto, que es el que conserva el contenido tal
        como lo dijo el usuario.
        """
        for prefijo in prefijos:
            if texto_lower.startswith(prefijo):
                return texto[len(prefijo):].strip()
        return texto if por_defecto is None else por_defecto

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
        problema = texto
        for basura in ["resuelve paso a paso", "resuélvelo paso a paso",
                       "resuelve este ejercicio"]:
            if basura in texto_lower:
                problema = texto_lower.split(basura, 1)[1].strip()
                break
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
        datos = texto
        for basura in ["genera una cita de", "genera una cita", "cita en apa de",
                       "cita en apa", "hazme una cita de", "hazme una cita"]:
            if basura in texto_lower:
                datos = texto_lower.split(basura, 1)[1].strip()
                break
        self._trabajo_academico(
            "Cita", lambda: self.estudiante.generar_cita(datos))

    # ------------------------------------------------------------
    # Manejadores: simplificación de tareas
    # ------------------------------------------------------------
    def _h_simplifica_la_tarea(self, texto, texto_lower):
        tarea = texto
        for basura in ["simplifica la tarea de", "simplifica la tarea",
                       "ayúdame a organizar", "ayudame a organizar",
                       "divide la tarea de", "divide la tarea",
                       "descompón la tarea de", "descompon la tarea de",
                       "por dónde empiezo con", "por donde empiezo con",
                       "por dónde empiezo", "por donde empiezo"]:
            if basura in texto_lower:
                tarea = texto_lower.split(basura, 1)[1].strip()
                break

        self.widget_signal.emit("Tareas", "Dividiendo en pasos...", "🧩", 0)

        def descomponer():
            exito, mensaje = self.simplificador.iniciar_guia(tarea)
            self.widget_signal.emit(
                "Tareas", "Guía lista" if exito else "No pude dividirla",
                "✅" if exito else "⚠️", 5000)
            self.terminal_signal.emit(f"[KALIX (Tareas)]: {mensaje}")
            if exito:
                self.terminal_signal.emit(self.simplificador.ver_todos_los_pasos())
            self.voice.speak_blocking(mensaje)

        threading.Thread(target=descomponer, daemon=True).start()

    def _h_simplificador_en_curso(self, texto, texto_lower):
        t = texto_lower
        if any(f in t for f in ["siguiente paso", "siguiente", "ya lo hice",
                                "listo el paso"]):
            self._responder(f"[KALIX]: {self.simplificador.siguiente_paso()}")
        elif any(f in t for f in ["paso anterior", "vuelve atrás", "vuelve atras",
                                  "el anterior"]):
            self._responder(f"[KALIX]: {self.simplificador.paso_anterior()}")
        elif any(f in t for f in ["repite el paso", "repíteme el paso",
                                  "repiteme el paso", "cuál era el paso"]):
            self._responder(f"[KALIX]: {self.simplificador.repetir_paso()}")
        elif any(f in t for f in ["cómo voy", "como voy", "cuánto falta",
                                  "cuanto falta"]):
            self._responder(f"[KALIX]: {self.simplificador.progreso()}")
        elif any(f in t for f in ["cancela la tarea", "deja la tarea",
                                  "termina la guía", "termina la guia"]):
            self.simplificador.finalizar()
            self._responder("[KALIX]: Guía de tarea cerrada.")

    # ------------------------------------------------------------
    # Manejadores: lector continuo
    # ------------------------------------------------------------
    def _h_lectura_continua(self, texto, texto_lower):
        if not self.lector_continuo_activo:
            self.lector_continuo_activo = True
            self._responder(
                ">>> [LECTOR CONTINUO] 📖 Activado.",
                "Lector continuo activado. Te leeré la pantalla cada vez que cambie.",
                widget=("Lector Continuo", "Vigilando cambios en pantalla", "📖", 5000)
            )
            threading.Thread(target=self._lector_continuo_worker, daemon=True).start()
        else:
            self.lector_continuo_activo = False
            self._responder(">>> [LECTOR CONTINUO] ⏹️ Desactivado.",
                            "Lector continuo desactivado.")

    def _h_deten_el_lector(self, texto, texto_lower):
        self.lector_continuo_activo = False
        self._responder("[KALIX]: Lector continuo detenido.")

    # ------------------------------------------------------------
    # Manejadores: auto-edición y código propio
    # ------------------------------------------------------------
    def _h_analiza_tu_codigo(self, texto, texto_lower):
        objetivo = ""
        for basura in ["analiza tu código", "analiza tu codigo",
                       "analiza el módulo", "analiza el modulo"]:
            if basura in texto_lower:
                objetivo = texto_lower.split(basura, 1)[1].strip()
                break

        if not objetivo:
            self._responder(
                "[KALIX]: Dime qué módulo quieres que analice, por ejemplo "
                "'analiza el módulo voice_engine'.")
            return

        if not objetivo.endswith(".py"):
            objetivo += ".py"
        self.terminal_signal.emit(
            f"[KALIX (DevAgent)]:\n{self.dev_agent.analizar_archivo(objetivo)}")
        threading.Thread(
            target=self.voice.speak_blocking,
            args=(f"Analicé {objetivo}. Te dejo el desglose en la consola.",),
            daemon=True).start()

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

    def _h_borra_el_historial_de_conversaciones(self, texto, texto_lower):
        self._pedir_confirmacion(
            "Voy a borrar todo el historial de conversaciones (los datos que "
            "me pediste guardar se conservan)",
            lambda: self.brain.memory.limpiar_conversaciones()[1]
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
            ciudad = texto_lower.split(" en ", 1)[1].strip()
        self._responder(f"[KALIX]: {self.manos.obtener_clima(ciudad)}")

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
        if "apaga" in texto_lower:
            respuesta = self.rgb.apagar()
        elif "enciende" in texto_lower:
            respuesta = self.rgb.encender()
        else:
            color_pedido = next(
                (color for color in self.rgb.COLORES.keys() if color in texto_lower),
                None)
            respuesta = (self.rgb.set_color(color_pedido) if color_pedido
                         else "No entendí a qué color quieres cambiar las luces.")
        self._responder(f"[KALIX]: {respuesta}")

    # ------------------------------------------------------------
    # Manejadores: macros, piloto automático y emulación
    # ------------------------------------------------------------
    def _h_ejecuta_la_macro(self, texto, texto_lower):
        nombre_macro = texto_lower
        for basura in ["ejecuta la macro", "inicia la macro", "inicia la rutina"]:
            nombre_macro = nombre_macro.replace(basura, "")
        nombre_macro = nombre_macro.strip()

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
        resto = texto_lower
        for basura in ["activa el piloto automático con la macro",
                       "activa el piloto automatico con la macro",
                       "inicia el piloto automático con la macro",
                       "inicia el piloto automatico con la macro",
                       "inicia el piloto con la macro",
                       "activa el piloto con la macro"]:
            resto = resto.replace(basura, "")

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
        t = texto_lower
        if "pausa" in t or "reanuda" in t:
            respuesta = self.retroarch.pausar()
        elif "reinicia" in t or "resetea" in t:
            respuesta = self.retroarch.reiniciar()
        elif "guarda el estado" in t:
            respuesta = self.retroarch.guardar_estado()
        elif "carga el estado" in t:
            respuesta = self.retroarch.cargar_estado()
        elif "avance rápido" in t or "avance rapido" in t:
            respuesta = self.retroarch.avance_rapido()
        elif ("estado de retroarch" in t or "cómo está retroarch" in t
                or "como esta retroarch" in t):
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
                r"agenda\w* la macro (.+?) para las (\d{1,2}:\d{2})\s*"
                r"(am|pm|a\.m\.|p\.m\.|de la tarde|de la noche|de la mañana)?",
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
        numeros = [int(s) for s in texto.split() if s.isdigit()]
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
        self.terminal_signal.emit(
            ">>> [SISTEMA] 🛡️ Iniciando Protocolo de Concentración...")
        self.widget_signal.emit(
            "Modo Trabajo", "Cerrando distracciones. Iniciando IDE.", "💼", 7000)
        threading.Thread(
            target=self.voice.speak_blocking,
            args=("Activando modo trabajo. Preparando tu entorno.",),
            daemon=True).start()
        try:
            self.terminal_signal.emit(
                f">>> [SISTEMA] ✅ {self.manos.activar_modo_trabajo()}")
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR MODO TRABAJO]: {str(e)}")

    def _h_activa_el_centinela(self, texto, texto_lower):
        if not self.centinela_activo:
            self.centinela_activo = True
            self.widget_signal.emit(
                "Modo Centinela", "Cámara activa. Pausaré la música si te vas.",
                "🛡️", 5000)
            threading.Thread(
                target=self.voice.speak_blocking,
                args=("Modo centinela activado. Vigilaré tu presencia.",),
                daemon=True).start()
            # El hilo de vigilancia aparte, para no congelar a KALIX
            threading.Thread(target=self._sentinel_worker, daemon=True).start()
        else:
            self.centinela_activo = False
            self.widget_signal.emit(
                "Modo Centinela", "Vigilancia desactivada.", "🛑", 5000)
            threading.Thread(target=self.voice.speak_blocking,
                             args=("Modo centinela desactivado.",),
                             daemon=True).start()

    # ------------------------------------------------------------
    # Manejadores: visión y lectura de pantalla
    # ------------------------------------------------------------
    def _h_mira_mi_pantalla(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] 👁️ Activando Nervio Óptico...")
        self.widget_signal.emit("Visión IA", "Analizando la pantalla...", "👁️", 5000)
        threading.Thread(target=self.voice.speak_blocking,
                         args=("Enfocando mi visión.",), daemon=True).start()
        try:
            ruta_imagen = self.vision.capture_screen(1)
            if ruta_imagen:
                # Con pocas palabras la frase es el disparador, no la pregunta.
                prompt = (texto if len(texto_lower.split()) > 4
                          else "Describe de forma concisa qué estás viendo en "
                               "esta imagen.")
                respuesta = self.brain.query_vision(prompt=prompt,
                                                    image_path=ruta_imagen)
                self._responder(f"[KALIX (Visión)]: {re.sub(r'[*#_]', '', respuesta)}")
                self.vision.clean_vision()
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR VISIÓN]: {str(e)}")

    def _h_lee_mi_pantalla(self, texto, texto_lower):
        screen_idx, pantalla_nom = 1, "la pantalla principal"
        if any(p in texto_lower for p in ["pantalla 1", "pantalla uno"]):
            screen_idx, pantalla_nom = 1, "la pantalla 1"
        elif any(p in texto_lower for p in ["pantalla 2", "pantalla dos"]):
            screen_idx, pantalla_nom = 2, "la pantalla 2"

        self.terminal_signal.emit(
            f">>> [SISTEMA] 📖 Activando Córtex Visual (OCR) en {pantalla_nom}...")
        self.widget_signal.emit(
            "Blind Reader", f"Extrayendo texto de {pantalla_nom}...", "📖", 5000)

        try:
            texto_extraido = self.vision.read_screen(screen_idx)
            if "No detecté" in texto_extraido or "Error" in texto_extraido:
                self.terminal_signal.emit(f">>> [OCR]: {texto_extraido}")
                threading.Thread(
                    target=self.voice.speak_blocking,
                    args=("No logré encontrar texto legible en la pantalla.",),
                    daemon=True).start()
                return

            self.terminal_signal.emit(
                ">>> [OCR] Texto extraído. Enviando a Gemini para resumen "
                "contextual...")
            prompt = (
                "He extraído este texto de mi pantalla usando OCR. Resúmelo de "
                "forma conversacional y dímelo de manera natural. Si es código "
                f"o muy largo, dame solo el contexto general:\n\n{texto_extraido}")
            respuesta = self.brain.generate(prompt=prompt, provider="gemini")
            self._responder(f"[KALIX (OCR)]: {re.sub(r'[*#_]', '', respuesta)}")
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR OCR]: {str(e)}")

    # ------------------------------------------------------------
    # Manejadores: calendario, Drive y web
    # ------------------------------------------------------------
    def _h_que_tengo_pendiente(self, texto, texto_lower):
        self.terminal_signal.emit(">>> [SISTEMA] 📅 Consultando Google Calendar...")
        self.widget_signal.emit("Google Calendar", "Sincronizando eventos...",
                                "📅", 5000)
        self._responder(f"[KALIX (Calendar)]: {self.google.get_upcoming_events()}")

    def _h_busca_en_mi_drive(self, texto, texto_lower):
        consulta = texto_lower
        for basura in ["busca en mi drive", "busca en google drive"]:
            consulta = consulta.replace(basura, "")
        consulta = consulta.strip()
        if not consulta:
            return
        self.widget_signal.emit("Google Drive", f"Buscando: {consulta}...",
                                "☁️", 5000)
        self._responder(f"[KALIX (Drive)]: {self.google.search_drive_files(consulta)}")

    def _h_busca_en_internet(self, texto, texto_lower):
        consulta = texto_lower
        for basura in ["busca en internet", "busca en google", "búscame",
                       "por favor"]:
            consulta = consulta.replace(basura, "")
        consulta = consulta.strip()
        self.widget_signal.emit("Búsqueda Web", f"Buscando: {consulta}...",
                                "🌐", 5000)
        self._responder(f"[KALIX]: {self.manos.buscar_en_internet(consulta)}")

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
        if "recuerda que " in texto_lower:
            dato = texto_lower.split("recuerda que ", 1)[1]
        else:
            dato = texto_lower.split("guarda que ", 1)[1]

        exito, _ = self.brain.memory.remember(dato.capitalize())
        if exito:
            self.widget_signal.emit("Hipocampo", "Recuerdo inyectado.", "🧠", 4000)
            self._responder(
                f">>> [HIPOCAMPO] ✅ Vector almacenado: '{dato}'",
                "Dato guardado en mi memoria permanente.")

    def _h_te_acuerdas(self, texto, texto_lower):
        self.terminal_signal.emit(
            ">>> [SISTEMA] 🧠 Consultando Hipocampo Local (Ollama)...")
        try:
            respuesta = self.brain.generate(prompt=texto, provider="ollama")
            self._responder(f"[KALIX]: {re.sub(r'[*#_]', '', respuesta)}")
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR MEMORIA LOCAL]: {str(e)}")

    # ------------------------------------------------------------
    # Manejadores: agente de desarrollo
    # ------------------------------------------------------------
    def _h_programa_un(self, texto, texto_lower):
        self.terminal_signal.emit(
            ">>> [DEV_AGENT] 🟢 Activando modo de desarrollo autónomo...")
        self.widget_signal.emit("DevAgent", "Programando en entorno seguro...",
                                "💻", 0)
        threading.Thread(target=self.voice.speak_blocking,
                         args=("Activando agente de desarrollo.",),
                         daemon=True).start()
        try:
            prompt = (f"Actúa como un desarrollador experto en Python. {texto}. "
                      f"Devuélveme ÚNICAMENTE el código en Python, sin markdown "
                      f"extra, solo el bloque ```python ... ```")
            respuesta = self.brain.generate(prompt=prompt, provider="gemini")
            codigo = self.dev_agent.extract_code(respuesta)

            if not codigo:
                self.terminal_signal.emit(
                    ">>> [DEV_AGENT] ⚠️ No pude extraer código válido de la respuesta.")
                self.widget_signal.emit("DevAgent", "No pude extraer código válido.",
                                        "⚠️", 6000)
                threading.Thread(
                    target=self.voice.speak_blocking,
                    args=("No pude generar código válido para eso.",),
                    daemon=True).start()
                return

            ruta = self.dev_agent.save_script(codigo, "script_autonomo.py")
            exito, resultado = self.dev_agent.execute_script(ruta)

            if exito:
                self.terminal_signal.emit(
                    ">>> [DEV_AGENT] ✅ Ejecución perfecta.\n" + resultado)
                self.widget_signal.emit("DevAgent", "Script ejecutado con éxito.",
                                        "✅", 5000)
                threading.Thread(target=self.voice.speak_blocking,
                                 args=("Código ejecutado con éxito.",),
                                 daemon=True).start()
            else:
                self.terminal_signal.emit(
                    ">>> [DEV_AGENT] ❌ El script falló al ejecutarse.\n" + resultado)
                self.widget_signal.emit("DevAgent", "El script falló al ejecutarse.",
                                        "❌", 6000)
                threading.Thread(target=self.voice.speak_blocking,
                                 args=("El script falló al ejecutarse.",),
                                 daemon=True).start()
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR DEV]: {str(e)}")
            self.widget_signal.emit("DevAgent", f"Error: {e}", "❌", 6000)

    def _coincide_intencion(self, texto, palabras_clave):
        for raiz in palabras_clave:
            if not re.search(r'\b' + re.escape(raiz) + r'\w*\b', texto):
                return False
        return True

    # ============================================================
    # 🗣️ SALIDA UNIFICADA
    # ============================================================
    def _responder(self, texto_consola, texto_voz=None, widget=None):
        """
        Atajo para el patrón que se repite en todo el router: escribir en la
        consola visual, hablar en un hilo aparte (para no bloquear la escucha)
        y opcionalmente mostrar un widget.

        widget: (titulo, descripcion, icono, duracion_ms)
        """
        if widget:
            self.widget_signal.emit(*widget)
        if texto_consola:
            self.terminal_signal.emit(texto_consola)

        dictado = texto_voz if texto_voz is not None else texto_consola
        if dictado:
            # Los símbolos de formato se leen fatal en voz alta.
            limpio = re.sub(r'[*#_`•▸→]', '', str(dictado))
            threading.Thread(target=self.voice.speak_blocking, args=(limpio,), daemon=True).start()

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
        """
        self._confirmacion_pendiente = {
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

    def _confirmar(self):
        """Ejecuta la acción pendiente."""
        if not self._confirmacion_vigente():
            self._responder("[KALIX]: No hay nada pendiente de confirmar.")
            return

        pendiente = self._confirmacion_pendiente
        self._confirmacion_pendiente = None  # se consume: nunca se ejecuta dos veces

        self.terminal_signal.emit(f">>> [SISTEMA] ✅ Confirmado: {pendiente['descripcion']}")
        try:
            resultado = pendiente["accion"]()
            if resultado:
                self._responder(f"[KALIX]: {resultado}")
        except Exception as e:
            self._responder(f"[KALIX]: No pude completar la acción: {e}")

    def _cancelar_confirmacion(self):
        """Descarta la acción pendiente."""
        if not self._confirmacion_pendiente:
            self._responder("[KALIX]: No hay nada pendiente que cancelar.")
            return
        descripcion = self._confirmacion_pendiente["descripcion"]
        self._confirmacion_pendiente = None
        self._responder(f"[KALIX]: Cancelado. No hice nada.", f"Cancelado. No hice nada.")
        self.terminal_signal.emit(f">>> [SISTEMA] 🚫 Descartado: {descripcion}")

    # ============================================================
    # 🛡️ HILO EN SEGUNDO PLANO: MODO CENTINELA (CAMERA BUS)
    # ============================================================
    def _sentinel_worker(self):
        self.terminal_signal.emit(">>> [CENTINELA] 👁️ Vigilancia de presencia activada.")
        self.vision.start_camera() 
        ausente_previo = False
        ausencia_contador = 0 # <--- NUEVO: Sistema de tolerancia
        while self.centinela_activo and self.running:
            presente = self.vision.check_presence()
            if not presente:
                ausencia_contador += 1 # Si no te ve, suma 1 al contador de sospecha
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
                self.widget_signal.emit("Modo Centinela", "¡Bienvenido de vuelta! Reanudando sesión.", "👋", 4000)
                threading.Thread(target=self.voice.speak_blocking, args=("Bienvenido de vuelta, Arquitecto.",), daemon=True).start()
                ausente_previo = False
            time.sleep(3)
        self.vision.stop_camera()

    # ============================================================
    # 📖 HILO EN SEGUNDO PLANO: BLIND READER CONTINUO (FASE 4.2)
    # ============================================================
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

        while self.lector_continuo_activo and self.running:
            try:
                hubo_cambio, firma = self.vision.pantalla_cambio(firma)

                if hubo_cambio and not primera_pasada:
                    texto = self.vision.read_screen(1)
                    if texto and not texto.startswith("Error") and "No detecté" not in texto:
                        # Solo el principio: leer una pantalla entera en voz
                        # alta es interminable y el usuario pierde el hilo.
                        fragmento = texto.strip()[:400]
                        self.terminal_signal.emit(f">>> [LECTOR] {fragmento}")
                        self.voice.speak_blocking(fragmento)

                primera_pasada = False
            except Exception as e:
                self.terminal_signal.emit(f">>> [ERROR LECTOR CONTINUO]: {e}")

            # Espera troceada para que apagarlo sea inmediato
            for _ in range(intervalo):
                if not self.lector_continuo_activo or not self.running:
                    break
                time.sleep(1)

        self.terminal_signal.emit(">>> [LECTOR CONTINUO] ⏹️ Detenido.")

    def run(self):
        self.terminal_signal.emit(">>> [SISTEMA] Calibrando entorno acústico...")
        with self.voice.microphone as source:
            self.voice.recognizer.adjust_for_ambient_noise(source, duration=1)
            
        self.terminal_signal.emit(">>> [SISTEMA] Escucha Full-Duplex ACTIVADA.")
        self.terminal_signal.emit(">>> [SISTEMA] Arquitectura Híbrida EN LÍNEA.")
        self.terminal_signal.emit("-" * 40)

        
        while self.running:
            texto = self.voice.listen(continuous=True)
            if texto and len(texto.strip()) > 2:
                self.procesar_comando(texto, origen="voz")
    def _trabajo_academico(self, etiqueta, funcion):
        """
        Ejecuta una tarea del modo estudiante en segundo plano.
        Estas operaciones llaman al LLM y tardan varios segundos: hacerlas en
        el hilo del router congelaría la escucha del micrófono mientras tanto.
        """
        self.widget_signal.emit("Modo Estudiante", f"{etiqueta}...", "🎓", 0)
        self.terminal_signal.emit(f">>> [ESTUDIANTE] {etiqueta}...")

        def ejecutar():
            try:
                resultado = funcion()
            except Exception as e:
                resultado = f"No pude completar la tarea académica: {e}"
            self.widget_signal.emit("Modo Estudiante", f"{etiqueta} listo", "✅", 5000)
            self.terminal_signal.emit(f"[KALIX (Estudiante)]:\n{resultado}")
            self.voice.speak_blocking(re.sub(r'[*#_`]', '', resultado))

        threading.Thread(target=ejecutar, daemon=True).start()

    def procesar_comando(self, texto, origen="voz"):
        """
        Motor central de interpretacion de comandos de KALIX.
        FASE 6.5: unificado para aceptar tanto texto transcrito por voz
        como texto escrito manualmente desde la barra de comandos de la
        GUI, asi KALIX no depende exclusivamente del microfono.
        """
        texto_lower = texto.lower().strip()
        self.ultima_intencion = None

        if origen == "voz":
            if self.modo_silencio:
                if any(frase in texto_lower for frase in ["kalix despierta", "vuelve a escuchar", "actívate", "reanudar escucha"]):
                    self.modo_silencio = False
                    self.terminal_signal.emit(">>> [KALIX]: 🟢 Sistema reactivado.")
                    threading.Thread(target=self.voice.speak_blocking, args=("Sistemas en línea, te escucho.",), daemon=True).start()
                return
            if any(frase in texto_lower for frase in ["deja de escuchar", "modo silencio", "suspender escucha", "vete a dormir"]):
                self.modo_silencio = True
                self.terminal_signal.emit(">>> [KALIX]: 🔴 Modo Silencio ACTIVADO.")
                threading.Thread(target=self.voice.speak_blocking, args=("Micrófono silenciado.",), daemon=True).start()
                return

        self.terminal_signal.emit(f"[USER]: {texto}")
        if texto_lower.startswith("kalix "):
            texto_lower = texto_lower.replace("kalix ", "", 1)
        texto_limpio = texto_lower

        # ============================================================
        # 0. KILL SWITCH 
        # ============================================================
        if any(comando in texto_lower for comando in ["apágate", "apagar sistema", "desconéctate", "cierra el sistema"]):
            self.terminal_signal.emit(">>> [SISTEMA] ⚠️ Iniciando secuencia de apagado...")
            self.voice.speak_blocking("Desconectando sistemas centrales. Hasta luego, Arquitecto.")
            # <--- NUEVO: Desbloqueamos el hardware antes de morir --->
            self.centinela_activo = False 
            self.vision.stop_camera() 
                    
            os._exit(0)

        # ============================================================
        # 0.4. 🆕 MÓDULOS NUEVOS (Fases 3, 4, 5 y 7)
        # Se consultan AQUÍ, temprano, a propósito: más abajo hay reglas muy
        # genéricas ("abre X", "apaga X", "cierra X", cualquier frase con
        # "youtube") que capturarían estos comandos antes de que llegaran a
        # su módulo. Devuelve True si ya atendió la petición.
        # ============================================================
        # FASE 8.0: el registro se consulta justo aquí, en el sitio que
        # ocupaba la delegación a _despachar_modulos_nuevos, que ya no existe:
        # sus 49 ramas están todas en la tabla. Lo que el registro no reclama
        # sigue bajando por la cascada de abajo, que aún queda por migrar.
        intencion = self.registro.resolver(texto_lower, origen=origen)
        if intencion:
            self.ultima_intencion = intencion.id
            intencion.handler(texto, texto_lower)
            return

        # ============================================================
        # 7.5. 📁 CRUD DE ARCHIVOS (FASE 2)
        # ============================================================
        elif texto_lower.startswith(("crea un archivo", "crea una nota", "crea el archivo")):
            resto = texto_lower
            for basura in ["crea un archivo llamado", "crea una nota llamada", "crea el archivo llamado", "crea un archivo", "crea una nota", "crea el archivo"]:
                resto = resto.replace(basura, "")
            resto = resto.strip()
            if " con el contenido " in resto:
                nombre_archivo, contenido = resto.split(" con el contenido ", 1)
            elif " que diga " in resto:
                nombre_archivo, contenido = resto.split(" que diga ", 1)
            else:
                nombre_archivo, contenido = resto, ""
            respuesta_sistema = self.file_controller.crear_archivo(nombre_archivo.strip(), contenido.strip())
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif any(frase in texto_lower for frase in ["elimina el archivo", "borra el archivo"]):
            query = texto_lower
            for basura in ["elimina el archivo", "borra el archivo", "llamado"]:
                query = query.replace(basura, "")
            respuesta_sistema = self.file_controller.eliminar_archivo(query.strip())
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif "renombra el archivo" in texto_lower and " a " in texto_lower:
            resto = texto_lower.replace("renombra el archivo", "").strip()
            query, nuevo_nombre = resto.rsplit(" a ", 1)
            respuesta_sistema = self.file_controller.renombrar_archivo(query.strip(), nuevo_nombre.strip())
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif "mueve el archivo" in texto_lower and " a " in texto_lower:
            resto = texto_lower.replace("mueve el archivo", "").strip()
            query, carpeta_destino = resto.rsplit(" a ", 1)
            respuesta_sistema = self.file_controller.mover_archivo(query.strip(), carpeta_destino.strip())
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        # ============================================================
        # 7.6. 📦 INVENTARIO LOCAL (FASE 2)
        # ============================================================
        elif texto_lower.startswith("agrega al inventario") or texto_lower.startswith("añade al inventario"):
            resto = texto_lower.replace("agrega al inventario", "").replace("añade al inventario", "").strip()
            numeros = re.findall(r'\d+', resto)
            cantidad = int(numeros[0]) if numeros else 1
            nombre_item = re.sub(r'\d+', '', resto).strip()
            nueva_cantidad = self.inventory.agregar_item(nombre_item, cantidad)
            respuesta_sistema = f"Añadidos {cantidad} de '{nombre_item}' al inventario. Total actual: {nueva_cantidad}."
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif texto_lower.startswith("quita del inventario") or texto_lower.startswith("elimina del inventario"):
            resto = texto_lower.replace("quita del inventario", "").replace("elimina del inventario", "").strip()
            numeros = re.findall(r'\d+', resto)
            if numeros:
                cantidad = int(numeros[0])
                nombre_item = re.sub(r'\d+', '', resto).strip()
                resultado = self.inventory.quitar_item(nombre_item, cantidad)
                respuesta_sistema = f"Quedan {resultado} de '{nombre_item}' en el inventario." if resultado else f"'{nombre_item}' ya no está en el inventario."
            else:
                nombre_item = resto.strip()
                eliminado = self.inventory.eliminar_item(nombre_item)
                respuesta_sistema = f"'{nombre_item}' eliminado del inventario." if eliminado else f"No encontré '{nombre_item}' en el inventario."
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif any(frase in texto_lower for frase in ["cuánto tengo de", "cuanto tengo de", "cuántos tengo de", "cuantos tengo de"]):
            for basura in ["cuánto tengo de", "cuanto tengo de", "cuántos tengo de", "cuantos tengo de"]:
                if basura in texto_lower:
                    nombre_item = texto_lower.split(basura, 1)[1].strip()
                    break
            resultados = self.inventory.buscar_item(nombre_item)
            if resultados:
                respuesta_sistema = "; ".join(f"{cant} de {nom}" for nom, cant, cat, ubi in resultados)
                respuesta_sistema = f"Tienes {respuesta_sistema} en el inventario."
            else:
                respuesta_sistema = f"No tengo registrado '{nombre_item}' en el inventario."
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif any(frase in texto_lower for frase in ["muéstrame el inventario", "muestrame el inventario", "qué hay en el inventario", "que hay en el inventario", "ver inventario"]):
            inventario = self.inventory.listar_inventario()
            if inventario:
                respuesta_texto = "\n".join(f"  - {nom}: {cant}" for nom, cant, cat, ubi in inventario)
                respuesta_dictado = ", ".join(f"{cant} de {nom}" for nom, cant, cat, ubi in inventario)
                self.terminal_signal.emit(f"[KALIX]:\n{respuesta_texto}")
                threading.Thread(target=self.voice.speak_blocking, args=(f"En el inventario tienes: {respuesta_dictado}.",), daemon=True).start()
            else:
                respuesta_sistema = "El inventario está vacío."
                self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
                threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        comandos_archivo = ["lee el archivo", "resumen del archivo", "abre el archivo", "analiza el archivo"]
        if any(comando in texto_lower for comando in comandos_archivo):
            intent_abrir = "abre" in texto_lower
            texto_limpio = texto_lower
            for basura in comandos_archivo + ["llamado", "descargas", "documentos", "escritorio", "por favor", "kalix"]:
                texto_limpio = texto_limpio.replace(basura, " ")
            archivo_objetivo = texto_limpio.strip()
            if archivo_objetivo:
                if intent_abrir:
                    filepath = self.file_reader.find_file(archivo_objetivo)
                    if filepath: os.startfile(filepath)
                else:
                    contenido = self.file_reader.extract_text(archivo_objetivo)
                    if "Error" not in contenido:
                        respuesta_ia = self.brain.generate(prompt=f"Resume:\n{contenido}", provider="ollama")
                        self.terminal_signal.emit(f"[KALIX (Ollama)]: {respuesta_ia}")
                        threading.Thread(target=self.voice.speak_blocking, args=(re.sub(r'[*#_]', '', respuesta_ia),), daemon=True).start()
            return

        # ============================================================
        # 8.5. ⌨️ ESCRIBIR / REDACTAR (faltaba portar de kalix_gui.py)
        # ============================================================
        elif "escribe " in texto_lower or "redacta " in texto_lower:
            self.terminal_signal.emit(">>> [SISTEMA] ⌨️ Usando teclado virtual...")
            if "escribe " in texto_lower:
                texto_a_escribir = texto_lower.split("escribe ", 1)[1]
            else:
                texto_a_escribir = texto_lower.split("redacta ", 1)[1]
            respuesta_sistema = self.manos.escribir_texto(texto_a_escribir.strip().capitalize())
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        # ============================================================
        # 8.6. ⌨️ PRESIONAR TECLAS (faltaba portar de kalix_gui.py)
        # ============================================================
        elif "presiona " in texto_lower or "pulsa " in texto_lower:
            self.terminal_signal.emit(">>> [SISTEMA] ⌨️ Ejecutando pulsación...")
            tecla = texto_lower
            for palabra in ["presiona", "pulsa", "la tecla", "la", "tecla", "porfa", "por favor"]:
                tecla = tecla.replace(palabra, "")
            respuesta_sistema = self.manos.presionar_tecla(tecla.strip())
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        # ============================================================
        # 8.7. 🏠 SMART HOME DINÁMICO (IoT)
        # ============================================================
        elif texto_lower.startswith(("enciende", "prende", "apaga")):
            estado = "on" if texto_lower.startswith(("enciende", "prende")) else "off"
                    
            # Filtramos las palabras para aislar el nombre del aparato
            dispositivo = texto_lower
            for palabra in ["enciende", "prende", "apaga", "las", "los", "la", "el", "por favor"]:
                dispositivo = dispositivo.replace(palabra, "")
            dispositivo = dispositivo.strip()
                    
            if dispositivo:
                self.terminal_signal.emit(f">>> [SISTEMA] 💡 Enviando pulso IoT ({estado.upper()}) a {dispositivo}...")
                self.widget_signal.emit("Smart Home", f"Comando IoT: {estado.upper()} -> {dispositivo}", "🔌", 4000)
                        
                respuesta = self.iot.control_device(dispositivo, estado)
                self.terminal_signal.emit(f"[KALIX (IoT)]: {respuesta}")
                threading.Thread(target=self.voice.speak_blocking, args=(respuesta,), daemon=True).start()
            return

        elif any(comando in texto_lower for comando in ["modo cine", "modo película", "buenos días"]):
            escena = "cine" if "cine" in texto_lower or "película" in texto_lower else "buenos días"
            self.terminal_signal.emit(f">>> [SISTEMA] 🎬 Activando Macro IoT: {escena.upper()}...")
            self.widget_signal.emit("Smart Home", f"Ejecutando escena: {escena.capitalize()}", "🏠", 5000)
                    
            respuesta = self.iot.activate_scene(escena)
            self.terminal_signal.emit(f"[KALIX (IoT)]: {respuesta}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta,), daemon=True).start()
            return

        # ============================================================
        # 9. ATAJOS Y CONTROL DE PROGRAMAS
        # IMPORTANTE: estos verbos de sistema (cerrar/abrir) SIEMPRE
        # antes que Spotify/YouTube. Si no, "abre spotify" o "cierra
        # youtube" se malinterpretan como búsquedas dentro del propio
        # servicio, porque "spotify"/"youtube" son substring de la frase.
        # ============================================================
        elif any(frase in texto_lower for frase in ["nueva pestaña", "cerrar ventana", "cierra esta ventana", "cerrar pestaña", "escritorio"]):
            atajo = "nueva pestaña" if "nueva pestaña" in texto_lower else "cerrar ventana" if "ventana" in texto_lower else "cerrar pestaña" if "pestaña" in texto_lower else "mostrar escritorio"
            self.terminal_signal.emit(f"[KALIX]: {self.manos.ejecutar_atajo(atajo)}")
            return

        elif any(palabra in texto_lower for palabra in ["cerrar", "cierra", "mata"]):
            programa = texto_lower.replace("cerrar", "").replace("cierra", "").replace("mata", "").replace("el", "").replace("la", "").strip()
            if programa: self.terminal_signal.emit(f"[KALIX]: {self.manos.cerrar_programa(programa)}")
            return

        elif texto_lower.startswith(("abre", "abrir", "inicia")):
            programa = texto_lower.replace("abrir", "").replace("abre", "").replace("inicia", "").replace("la", "").strip()
            if programa:
                resp = "Abriendo YouTube" if "youtube" in programa else "Abriendo Google" if "google" in programa else self.manos.abrir_programa(programa)
                if "youtube" in programa: os.system("start https://www.youtube.com")
                elif "google" in programa: os.system("start https://www.google.com")
                self.terminal_signal.emit(f"[KALIX]: {resp}")
                threading.Thread(target=self.voice.speak_blocking, args=(resp,), daemon=True).start()
            return

        # ============================================================
        # 9.4. 📂 CARPETA DE DESCARGAS (FASE 6.6)
        # ============================================================
        elif texto_lower.startswith(("cambia la carpeta de descargas a", "guarda las descargas en", "descarga las cosas en")):
            for basura in ["cambia la carpeta de descargas a", "guarda las descargas en", "descarga las cosas en"]:
                if texto_lower.startswith(basura):
                    ruta = texto[len(basura):].strip().strip('"')
                    break
            if not ruta:
                respuesta_sistema = "No entendí a qué carpeta quieres que descargue."
            else:
                try:
                    self.media_downloader.set_carpeta_descargas(ruta)
                    self.config.set("Paths", "download_folder", ruta)
                    respuesta_sistema = f"Listo. A partir de ahora descargaré en {ruta}."
                except Exception as e:
                    respuesta_sistema = f"No pude usar esa carpeta: {e}"
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif any(frase in texto_lower for frase in ["abre la carpeta de descargas", "muéstrame la carpeta de descargas", "muestrame la carpeta de descargas", "abre mis descargas"]):
            try:
                os.startfile(self.media_downloader.carpeta_descargas)
                respuesta_sistema = "Ahí la tienes."
            except Exception as e:
                respuesta_sistema = f"No pude abrir la carpeta: {e}"
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        # ============================================================
        # 9.5. ⬇️ DESCARGA Y CONVERSIÓN MULTIMEDIA (FASE 6)
        # IMPORTANTE: va ANTES de la sección 10 (Spotify/YouTube) porque
        # esa sección captura cualquier frase que contenga "youtube", y
        # "descarga el video de youtube X" caería ahí si no se intercepta primero.
        # ============================================================
        elif any(frase in texto_lower for frase in ["descarga el video", "descarga un video", "descarga video"]):
            query = texto_lower
            for basura in ["descarga el video de youtube", "descarga el video de", "descarga un video de", "descarga video de", "descarga el video", "descarga un video", "descarga video"]:
                query = query.replace(basura, "")
            query = query.strip()
            # texto_lower rompe las URLs (mayúsculas importan en los IDs de YouTube):
            # si el comando original traía una URL, usamos esa, no la versión en minúsculas.
            url_original = _URL_RE.search(texto)
            if url_original:
                query = url_original.group(0)
            self.widget_signal.emit("Descarga", f"Descargando video: {query}...", "⬇️", 0)
            threading.Thread(target=self.voice.speak_blocking, args=("Iniciando descarga del video, esto puede tardar.",), daemon=True).start()
            self.terminal_signal.emit(f">>> [DOWNLOADER] Descargando video: '{query}'...")
            try:
                exito, respuesta_sistema = self.media_downloader.descargar_video(
                    query, on_progreso=lambda pct: self.progress_signal.emit("Descarga", pct)
                )
            except Exception as e:
                exito, respuesta_sistema = False, f"Error al descargar el video: {e}"
            self.widget_signal.emit("Descarga", respuesta_sistema, "✅" if exito else "❌", 6000)
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif any(frase in texto_lower for frase in ["descarga el audio", "descarga la música", "descarga la musica", "descarga mp3", "descarga la canción", "descarga la cancion"]):
            query = texto_lower
            for basura in ["descarga el audio de youtube", "descarga el audio de", "descarga la música de", "descarga la musica de", "descarga mp3 de", "descarga la canción de", "descarga la cancion de", "descarga el audio", "descarga la música", "descarga la musica", "descarga mp3", "descarga la canción", "descarga la cancion"]:
                query = query.replace(basura, "")
            query = query.strip()
            url_original = _URL_RE.search(texto)
            if url_original:
                query = url_original.group(0)
            self.widget_signal.emit("Descarga", f"Descargando audio: {query}...", "🎧", 0)
            threading.Thread(target=self.voice.speak_blocking, args=("Iniciando descarga del audio, esto puede tardar.",), daemon=True).start()
            self.terminal_signal.emit(f">>> [DOWNLOADER] Descargando audio: '{query}'...")
            try:
                exito, respuesta_sistema = self.media_downloader.descargar_audio(
                    query, on_progreso=lambda pct: self.progress_signal.emit("Descarga", pct)
                )
            except Exception as e:
                exito, respuesta_sistema = False, f"Error al descargar el audio: {e}"
            self.widget_signal.emit("Descarga", respuesta_sistema, "✅" if exito else "❌", 6000)
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        elif "convierte el archivo" in texto_lower and " a " in texto_lower:
            resto = texto_lower.replace("convierte el archivo", "").strip()
            query, formato_destino = resto.rsplit(" a ", 1)
            self.terminal_signal.emit(f">>> [FILE_PROCESSOR] Convirtiendo '{query.strip()}' a {formato_destino.strip()}...")
            try:
                respuesta_sistema = self.file_processor.convertir_archivo(query.strip(), formato_destino.strip())
            except Exception as e:
                respuesta_sistema = f"Error al convertir el archivo: {e}"
            self.terminal_signal.emit(f"[KALIX]: {respuesta_sistema}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta_sistema,), daemon=True).start()
            return

        # ============================================================
        # 10. SPOTIFY Y YOUTUBE (búsquedas específicas dentro del servicio)
        # ============================================================
        elif "spotify" in texto_lower:
            busqueda = texto_lower.replace("reproduce", "").replace("pon ", "").replace("en spotify", "").replace("spotify", "").strip()
            self.widget_signal.emit("Spotify", f"Buscando: {busqueda}...", "🎵", 6000)
            respuesta = self.manos.reproducir_en_spotify(busqueda)
            self.terminal_signal.emit(f"[KALIX]: {respuesta}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta,), daemon=True).start()
            return

        elif "youtube" in texto_lower or "reproduce" in texto_lower:
            busqueda = texto_lower.replace("busca en youtube", "").replace("reproduce", "").replace("pon ", "").replace("en youtube", "").strip()
            self.widget_signal.emit("YouTube", f"Reproduciendo: {busqueda}", "▶️", 6000)
            respuesta = self.manos.reproducir_en_youtube(busqueda)
            self.terminal_signal.emit(f"[KALIX]: {respuesta}")
            threading.Thread(target=self.voice.speak_blocking, args=(respuesta,), daemon=True).start()
            return

        # ==========================================
        # 11. CHAT NORMAL CON LA IA (FALLBACK)
        # ==========================================
        # FASE 1.2: ya no se fuerza "gemini". Se usa el proveedor que el
        # usuario eligió en el Panel de Control, con respaldo automático a los
        # demás si ese falla.
        proveedor = self.config.get("IA", "provider") or "gemini"
        self.terminal_signal.emit(f">>> [SISTEMA] Procesando con IA ({proveedor})...")
        try:
            respuesta_ia = self.brain.generate(
                prompt=texto,
                provider=proveedor,
                con_respaldo=bool(self.config.get("IA", "auto_fallback")),
            )
            texto_limpio = re.sub(r'[*#_]', '', respuesta_ia)
            self.terminal_signal.emit(f"[KALIX]: {texto_limpio}")
            threading.Thread(target=self.voice.speak_blocking, args=(texto_limpio,), daemon=True).start()

            # FASE 5.1: archivamos el turno en la memoria vectorial para que
            # KALIX pueda recordar de qué se habló en sesiones anteriores.
            # Va en un hilo aparte porque generar el embedding tarda y no
            # debe retrasar la respuesta hablada.
            if self.config.get("IA", "save_history"):
                threading.Thread(
                    target=self.brain.memory.guardar_conversacion,
                    args=(texto, texto_limpio),
                    daemon=True
                ).start()
        except Exception as e:
            self.terminal_signal.emit(f">>> [ERROR KERNEL]: {str(e)}")

    def procesar_comando_manual(self, texto):
        """
        Punto de entrada para comandos escritos desde la barra de texto
        de la GUI (FASE 6.5). Se procesa en un hilo aparte para no bloquear
        la GUI ni la escucha de voz -- mismo patron que inyectar_pensamiento
        para comandos disparados por el Scheduler.
        """
        threading.Thread(target=self.procesar_comando, args=(texto, "texto"), daemon=True).start()


    def inyectar_pensamiento(self, comando, descripcion, tarea_id):
        """
        PUERTO DE INYECCIÓN NEURAL (FASE 5):
        Recibe comandos autónomos del Scheduler y los procesa en segundo plano
        sin interrumpir la escucha del micrófono.
        """
        self.terminal_signal.emit(f"\n>>> [RELOJ BIOLÓGICO] ⏱️ HORA ALCANZADA: {descripcion}")
        
        def procesar_inyeccion():
            comando_lower = comando.lower().strip()
            
            # --- CORRECCIÓN: Ahora entiende la sintaxis "macro:nombre" de tu DB ---
            if comando_lower.startswith("macro:"):
                nombre_macro = comando_lower.replace("macro:", "").strip()
                resultado = self.db.cargar_macro(nombre_macro)
                
                if resultado:
                    eventos = json.loads(resultado[0])
                    self.terminal_signal.emit(f"[KALIX]: Iniciando secuencia motriz autónoma '{nombre_macro}'...")
                    self.motor_macros._reproducir(eventos) 
                else:
                    self.terminal_signal.emit(f"[KALIX]: ⚠️ Macro '{nombre_macro}' no encontrada.")
            
            # Lógica 2: Si el scheduler manda un comando normal (ej: "abre spotify")
            else:
                self.terminal_signal.emit(f">>> [SISTEMA] Redirigiendo comando autónomo al núcleo lógico...")
                try:
                    # Inyectamos el texto directo al LLM o módulos sin usar voz
                    respuesta = self.brain.generate(prompt=comando_lower, provider="gemini")
                    texto_limpio = re.sub(r'[*#_]', '', respuesta)
                    self.terminal_signal.emit(f"[KALIX]: {texto_limpio}")
                    self.voice.speak_blocking(texto_limpio)
                except Exception as e:
                    self.terminal_signal.emit(f">>> [ERROR KERNEL]: Fallo en tarea programada: {str(e)}")
                    
        threading.Thread(target=procesar_inyeccion, daemon=True).start()

    def stop(self):
        self.running = False
        self.centinela_activo = False # Para matar el hilo de la cámara
        self.wait()