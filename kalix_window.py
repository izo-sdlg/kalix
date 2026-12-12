import sys
import os
import subprocess
import re
from html import escape as html_escape
import winreg
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QFrame, QLineEdit,
    QProgressBar, QGraphicsOpacityEffect,
    QSystemTrayIcon, QMenu, QPushButton, QSizePolicy
)
from PyQt6.QtGui import (
    QAction, QShortcut, QKeySequence
)
from PyQt6.QtCore import (
    Qt, QTimer, QMargins, QPropertyAnimation, QEasingCurve, QVariantAnimation, pyqtSignal
)
import qdarktheme

from kalix_widgets import AreaMensajesSinBarras, DynamicWidget
from kalix_espectro import EspectroWidget
from kalix_audio_nivel import LectorNivelMic
import kalix_aplausos
from kalix_hotkeys import AtajoDeEmergencia
from kalix_iconos import BotonIcono
import kalix_paletas
from config_manager import ConfigManager
from kalix_heart import SystemMonitor
from kalix_neural import NeuralThread, Estado
from kalix_scan_ip import NetworkScanner
from kalix_scheduler import KalixScheduler
from macro_engine import MacroEngine
from kalix_overlay import KalixOverlay
from kalix_mascota import MascotaEscritorio
from kalix_espacio_ui import EspacioKalix
from kalix_bitacora import PanelBitacora

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

# Se resuelve al importar, no al reiniciar: si algo cambiase el directorio de
# trabajo durante la sesión, una ruta relativa dejaría a KALIX sin saber cómo
# volver a arrancarse.
RUTA_ENTRADA = os.path.abspath(sys.argv[0])
RAIZ_KALIX = os.path.dirname(os.path.abspath(__file__))


class KalixWindow(QMainWindow):
    # El atajo global llega en el hilo de pynput. Tocar un widget de Qt
    # desde ahí revienta la aplicación, así que la pulsación se reenvía por
    # señal y se atiende en el hilo de la interfaz, que es donde se puede.
    freno_signal = pyqtSignal()
    apagado_signal = pyqtSignal()

    def __init__(self, modo_isla=True):
        super().__init__()
        self.modo_isla = True
        self.isla = None
        self._ultima_orden_isla = None
        self._metricas_isla = None
        self.config = ConfigManager()
        self._preparar_materia()
        self._setup_window()
        self._apply_theme()

        self.overlay = KalixOverlay(config=self.config)
        self.overlay.accion_signal.connect(self._manejar_accion_overlay)

        self._build_ui()
        self.espectro.set_movimiento(self.config.get("GUI", "movimiento") != "quieto")
        self._crear_mascota()
        self.setup_tray_icon()

        self._start_heartbeat()
        self._start_network_scanner()
        self._start_neural_engine()
        self.motor_macros = MacroEngine()
        self._start_scheduler()
        self._arrancar_atajo_de_emergencia()
        self._montar_atajos_de_ventana()

    def _preparar_materia(self):
        """Migra la identidad una vez y conserva una copia de la anterior."""
        if self.config.get("GUI", "materia_version", 0) >= 1:
            return
        anterior = {k: self.config.get("GUI", k) for k in (
            "paleta", "espectro_forma", "espectro_tam", "opacity")}
        self.config.set_many({"GUI": {"materia_version": 1, "apariencia_anterior": anterior,
                                      "paleta": "nacar", "espectro_forma": "enjambre",
                                      "espectro_tam": 220, "opacity": 1.0}})

    def _crear_mascota(self):
        self.mascota = MascotaEscritorio(self.config)
        self.mascota.abrir_solicitado.connect(self.mostrar_ventana)
        self.mascota.ocultar_solicitado.connect(lambda: self.establecer_mascota_visible(False))
        self.mascota.mostrar_solicitado.connect(lambda: self.establecer_mascota_visible(True))
        self.mascota.microfono_solicitado.connect(lambda: self._alternar_microfono(desde="la mascota"))
        self.mascota.contexto_solicitado.connect(self._abrir_contexto_desde_mascota)
        self.destroyed.connect(self.mascota.barra.deleteLater)
        self.establecer_mascota_visible(bool(self.config.get("Mascota", "visible")), guardar=False)

    def mostrar_ventana(self):
        if self.isla is not None:
            self.isla.abrir_espacio()

    def _abrir_contexto_desde_mascota(self):
        self.espacio.traer_portapapeles()
        if self.isla is not None:
            self.isla.abrir("Contexto")

    def actualizar_actividad_mascota(self):
        mascota = getattr(self, "mascota", None)
        if mascota:
            ia_activa = getattr(self, "_ia_estado", "inactivo") in ("pensando", "trabajando")
            mascota.set_ocupada(
                ia_activa
                or bool(getattr(self, "_comandos_activos", set()))
                or bool(getattr(getattr(self, "espacio", None), "_consultas", {}))
            )

    def alternar_mascota(self):
        self.establecer_mascota_visible(not self.mimo_visible)

    def establecer_mascota_visible(self, visible, guardar=True):
        visible = bool(visible)
        if guardar and not self.config.set("Mascota", "visible", visible):
            self.terminal_text.append("> No pude guardar la preferencia de la mascota; se aplica durante esta sesión.")
        self.mimo_visible = visible
        self.mascota.barra.reflejar_visible(visible)
        if self.isla is not None:
            self.isla.reflejar_mimo(visible)

    def elegir_paleta(self, nombre):
        if nombre not in ("nacar", "glaciar"):
            return
        if not self.config.set("GUI", "paleta", nombre):
            self.terminal_text.append("> No pude guardar la paleta; se aplica durante esta sesión.")
        self.paleta = kalix_paletas.obtener(nombre)
        self._apply_theme()
        self._aplicar_paleta()
        self.overlay.aplicar_paleta_nueva(self.paleta)

    # Atajos de ventana (F1 · F2 · F3)
    #: (tecla, acción del HUD, nombre corto para la tarjeta «Atajos»).
    ATAJOS_VENTANA = (
        ("F1", "modo_estudiante", "Modo estudiante"),
        ("F2", "captura",         "Captura"),
        ("F3", "toggle_microfono", "Silenciar"),
    )

    def _montar_atajos_de_ventana(self):
        """
        Registra F1, F2 y F3 como atajos de la APLICACIÓN, no del sistema.

        No son globales a propósito. El freno de emergencia sí lo es porque
        tiene que funcionar cuando una macro te ha robado el teclado; estos
        tres, no: secuestrar F1 en todo Windows le quitaría la ayuda a
        cualquier programa que estés usando. Con ApplicationShortcut basta
        con que KALIX -la ventana o el HUD- tenga el foco.

        Pasan por _manejar_accion_overlay, el mismo camino que los clics del
        HUD, para que tecla y clic no puedan divergir nunca.
        """
        self.atajos_ventana = []
        for tecla, accion, _ in self.ATAJOS_VENTANA:
            atajo = QShortcut(QKeySequence(tecla), self)
            atajo.setContext(Qt.ShortcutContext.ApplicationShortcut)
            atajo.activated.connect(
                lambda a=accion: self._manejar_accion_overlay(a))
            self.atajos_ventana.append(atajo)

    def toggle_hud(self):
        if self.isla is not None:
            self.isla.abrir("Voz y gestos")

    def _setup_window(self):
        self.setWindowTitle("Kalix · Tu espacio")
        self.setWindowOpacity(self.config.get("GUI", "opacity") or 0.95)

    def setWindowOpacity(self, value):
        super().setWindowOpacity(value)
        if self.isla is not None:
            self.isla.actualizar_opacidad()

    def _apply_theme(self):
        qdarktheme.setup_theme("dark")

    # Construcción de la interfaz
    def _build_ui(self):
        """Arma la estructura de ventana, escena central, tarjetas y paneles."""
        self._widgets_activos = {}  # título -> DynamicWidget, para actualizar en vez de apilar
        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))
        self._aire = 7 if (self.config.get("GUI", "densidad") == "compacta") else 11
        self._estado_visual = "reposo"

        # Estado del karaoke y del pulso (lo lee el vigilante de la voz)
        self._karaoke_texto = ""
        self._karaoke_spans = []
        self._karaoke_indice = -1
        self._karaoke_activo = False
        self._ultimo_speech_id = 0
        self._medida_objetivo = None
        self._animaciones = {}
        self._contador_medida = QVariantAnimation(self)
        self._contador_medida.setDuration(610)
        self._contador_medida.setStartValue(0.)
        self._contador_medida.setEndValue(1.)
        self._contador_medida.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._contador_medida.valueChanged.connect(self._mostrar_avance_medida)
        self._reloj_pulso = QTimer(self, interval=210)
        self._reloj_pulso.timeout.connect(self._lanzar_pulso_pendiente)

        self.central_widget = QWidget()
        self.central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(self.central_widget)

        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # ---------- barra de estado (visible al desplegar "Equipo, red y atajos") ----------
        self.barra_titulo = QFrame()
        self.barra_titulo.setObjectName("BarraTitulo")
        barra = QHBoxLayout(self.barra_titulo)
        barra.setContentsMargins(13, 7, 13, 7)
        barra.setSpacing(9)

        self.chip_estado = QLabel("● REPOSO")
        self.chip_modelo = QLabel("—")
        self.chip_voz = QLabel("—")
        self.chip_cola = QLabel("")
        self.chip_cola.setVisible(False)
        for widget in (self.chip_estado, self.chip_modelo, self.chip_voz, self.chip_cola):
            barra.addWidget(widget)
        barra.addStretch()
        self.botones_paleta = []
        for clave, titulo in (("nacar", "Nácar"), ("glaciar", "Glaciar")):
            boton_paleta = QPushButton(titulo)
            boton_paleta.setCheckable(True)
            boton_paleta.clicked.connect(lambda _=False, n=clave: self.elegir_paleta(n))
            boton_paleta.setToolTip(f"Cambiar a la paleta {titulo}")
            self.botones_paleta.append((clave, boton_paleta))
            barra.addWidget(boton_paleta)
        self.main_layout.addWidget(self.barra_titulo)

        # ---------- cuerpo ----------
        self.cuerpo = QHBoxLayout()
        self.cuerpo.setContentsMargins(self._aire, 0, self._aire, self._aire)
        self.cuerpo.setSpacing(self._aire)

        # --- escena central ---
        self.escena = QFrame()
        self.escena.setObjectName("Escena")
        self.escena.setMinimumWidth(0)
        escena_v = QVBoxLayout(self.escena)
        escena_v.setContentsMargins(2, 0, 2, 2)
        escena_v.setSpacing(9)

        self.zona_avisos = QWidget()
        self.zona_avisos.setObjectName("ZonaAvisos")
        self.zona_avisos.setStyleSheet("background: transparent;")
        self.zona_avisos.setMinimumWidth(0)
        self.zona_avisos.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        self.widgets_layout = QVBoxLayout(self.zona_avisos)
        self.widgets_layout.setContentsMargins(0, 0, 0, 0)
        self.widgets_layout.setSpacing(6)
        self.widgets_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.zona_avisos.hide()

        self.espectro = EspectroWidget(
            paleta=self.paleta,
            forma=self.config.get("GUI", "espectro_forma") or "aro",
            tam=self.config.get("GUI", "espectro_tam") or 150,
            escala=0.48,
        )
        self.lbl_estado_orbe = QLabel("EN REPOSO")
        self.lbl_estado_orbe.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.lbl_estado_orbe.setWordWrap(True)
        self.lbl_estado_orbe.setMinimumWidth(0)
        self.lbl_estado_orbe.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        from disenos.isla.tema import BarrasVivas, PulsoEstado, TarjetaLuz
        self.hero_presencia = TarjetaLuz("#5eb6ff", intensidad=0.78, radio=18)
        self.hero_presencia.setObjectName("HeroPresenciaIsla")
        self.hero_presencia.setMinimumWidth(0)
        hero_h = QHBoxLayout(self.hero_presencia)
        hero_h.setContentsMargins(14, 12, 16, 12)
        hero_h.setSpacing(14)
        hero_h.addWidget(self.espectro, 0, Qt.AlignmentFlag.AlignVCenter)
        self.titulo_presencia = QLabel()
        self.titulo_presencia.setProperty("papel", "tituloIsla")
        self.titulo_presencia.setWordWrap(True)
        self.titulo_presencia.setMinimumWidth(0)
        self.titulo_presencia.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.titulo_presencia.setStyleSheet("font-size: 18px; font-weight: 700; color: #ffffff; background: transparent;")
        self.pulso_presencia = PulsoEstado("EN VIVO", "#5eb6ff")
        self.barras_presencia = BarrasVivas("#5eb6ff")
        fila_estado = QHBoxLayout()
        fila_estado.setContentsMargins(0, 0, 0, 0)
        fila_estado.setSpacing(8)
        fila_estado.addWidget(self.pulso_presencia, 0, Qt.AlignmentFlag.AlignVCenter)
        fila_estado.addStretch(1)
        fila_estado.addWidget(self.barras_presencia, 0, Qt.AlignmentFlag.AlignVCenter)
        estado = QVBoxLayout()
        estado.setContentsMargins(0, 0, 0, 0)
        estado.setSpacing(5)
        estado.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        estado.addLayout(fila_estado)
        estado.addWidget(self.titulo_presencia)
        estado.addWidget(self.lbl_estado_orbe)
        self.barra_trabajo = QProgressBar()
        self.barra_trabajo.setObjectName("BarraTrabajoEspacio")
        self.barra_trabajo.setTextVisible(False)
        self.barra_trabajo.setFixedHeight(3)
        self.barra_trabajo.setRange(0, 100)
        self.barra_trabajo.setValue(0)
        self.barra_trabajo.hide()
        estado.addWidget(self.barra_trabajo)
        hero_h.addLayout(estado, 1)
        escena_v.addWidget(self.hero_presencia)
        escena_v.addWidget(self.zona_avisos)

        # tarjetas de conversación
        self.tarjeta_tu, self.lbl_tu_quien, self.lbl_tu = self._crear_tarjeta("TÚ")
        self.tarjeta_kalix, self.lbl_kalix_quien, self.lbl_kalix = self._crear_tarjeta("KALIX")

        # fila del dato medido (la que anima el "pulso")
        self.fila_medida = QWidget()
        self.fila_medida.setStyleSheet("background: transparent;")
        medida = QHBoxLayout(self.fila_medida)
        medida.setContentsMargins(0, 3, 0, 0)
        medida.setSpacing(9)
        self.lbl_cifra = QLabel("0")
        self.lbl_unidad = QLabel("")
        self.barra_dato = QProgressBar()
        self.barra_dato.setRange(0, 100)
        self.barra_dato.setValue(0)
        self.barra_dato.setTextVisible(False)
        self.barra_dato.setFixedHeight(5)
        medida.addWidget(self.lbl_cifra)
        medida.addWidget(self.lbl_unidad)
        medida.addWidget(self.barra_dato, 1)
        medida.addStretch(0)
        self.fila_medida.setVisible(False)
        self.tarjeta_kalix.layout().addWidget(self.fila_medida)

        self.area_mensajes = AreaMensajesSinBarras()
        self.area_mensajes.contenido_layout.addWidget(self.tarjeta_tu)
        self.area_mensajes.contenido_layout.addWidget(self.tarjeta_kalix)
        self.area_mensajes.hide()
        escena_v.addWidget(self.area_mensajes)

        # barra de comando
        self.btn_micro = BotonIcono("microfono", "Silenciar / reactivar el micrófono",
                                    self.paleta["senal"], 30)
        self.btn_micro.setObjectName("BotonMicro")
        self.btn_micro.clicked.connect(lambda: self._alternar_microfono())
        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("Pregúntale o pídele algo a Kalix…")
        self.command_input.setAccessibleName("Mensaje para Kalix")
        self.command_input.returnPressed.connect(self._enviar_comando_texto)
        self.btn_send_command = BotonIcono("enviar", "Enviar comando de texto a KALIX",
                                           "#09090b", 30)
        self.btn_send_command.setObjectName("BotonEnviar")
        self.btn_send_command.clicked.connect(self._enviar_comando_texto)

        self.capsula_comando = QFrame()
        self.capsula_comando.setObjectName("CapsulaComando")
        cap_l = QHBoxLayout(self.capsula_comando)
        cap_l.setContentsMargins(6, 5, 6, 5)
        cap_l.setSpacing(8)
        cap_l.addWidget(self.btn_micro)
        cap_l.addWidget(self.command_input, 1)
        cap_l.addWidget(self.btn_send_command)
        escena_v.addWidget(self.capsula_comando)

        # --- tarjetas de estado (EspacioKalix las inserta en su propia vista) ---
        self.mini_maquina, self.val_maquina = self._crear_mini(
            "Máquina", [("cpu", "CPU"), ("ram", "RAM"), ("disco", "Disco")]
        )
        self.mini_red, self.val_red = self._crear_mini(
            "Red", [("wifi", "Wi-Fi"), ("ip", "Mi IP"), ("equipos", "Equipos")]
        )
        self.mini_atajos, self.val_atajos = self._crear_mini(
            "Atajos", [(accion, nombre) for _, accion, nombre in self.ATAJOS_VENTANA]
        )
        for tecla, accion, _ in self.ATAJOS_VENTANA:
            self.val_atajos[accion].setText(tecla)
        self.mini_atajos.setToolTip(
            "Funcionan con KALIX en primer plano.\n"
            "El freno de emergencia sí es global: mira la bitácora al arrancar."
        )

        self.espacio = EspacioKalix(self)
        self.cuerpo.addWidget(self.espacio, 1)
        self.main_layout.addLayout(self.cuerpo)

        # ---------- bitácora ----------
        self.cajon = PanelBitacora(self.paleta, self.central_widget)
        self.terminal_text = self.cajon.registro
        self.cajon.setVisible(False)

        self._aplicar_paleta()

    # piezas reutilizables
    def _crear_mini(self, titulo, filas):
        """Tarjeta de estado: un título y pares clave/valor. Devuelve (marco, valores)."""
        marco = QFrame()
        marco.setObjectName("Mini")
        caja = QVBoxLayout(marco)
        caja.setContentsMargins(11, 9, 11, 10)
        caja.setSpacing(5)

        etiqueta = QLabel(titulo.upper())
        etiqueta.setProperty("clase", "titulo_mini")
        caja.addWidget(etiqueta)

        valores = {}
        for clave, nombre in filas:
            fila = QHBoxLayout()
            fila.setSpacing(8)
            izq = QLabel(nombre)
            izq.setProperty("clase", "clave")
            der = QLabel("—")
            der.setProperty("clase", "valor")
            der.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            fila.addWidget(izq)
            fila.addStretch()
            fila.addWidget(der)
            caja.addLayout(fila)
            valores[clave] = der

        return marco, valores

    def _crear_tarjeta(self, quien):
        """Tarjeta de conversación. Devuelve (marco, etiqueta_de_quien, etiqueta_de_texto)."""
        marco = QFrame()
        marco.setObjectName("Tarjeta")
        marco.setMinimumWidth(0)
        caja = QVBoxLayout(marco)
        caja.setContentsMargins(13, 10, 13, 10)
        caja.setSpacing(4)

        lbl_quien = QLabel(quien)
        lbl_quien.setProperty("clase", "quien")
        caja.addWidget(lbl_quien)

        lbl_texto = QLabel("")
        lbl_texto.setWordWrap(True)
        lbl_texto.setMinimumWidth(0)
        lbl_texto.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lbl_texto.setTextFormat(Qt.TextFormat.RichText)
        lbl_texto.setProperty("clase", "dicho")
        caja.addWidget(lbl_texto)

        marco.setVisible(False)
        return marco, lbl_quien, lbl_texto

    # =======================================================
    # 🎨 PALETA
    # =======================================================
    def _aplicar_paleta(self):
        """Viste la conversación y widgets integrados en la isla (Obsidiana Kalix)."""
        p = self.paleta
        senal, segundo = p["senal"], p["segundo"]
        for clave, boton_paleta in self.botones_paleta:
            boton_paleta.setChecked(self.config.get("GUI", "paleta") == clave)
            boton_paleta.setStyleSheet(
                f"QPushButton {{ color: #d8d8e2; background: transparent; border: 1px solid rgba(255,255,255,0.14);"
                f" border-radius: 10px; padding: 4px 12px; font-size: 10px; }}"
                f"QPushButton:checked {{ background: rgba(255,255,255,0.12); color: #f5f5f7; border-color: {senal}; }}")

        compacta = self._aire <= 7
        cuerpo = 12 if compacta else 13
        ui = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"
        mono = "Consolas, 'Cascadia Mono', monospace"

        self.central_widget.setStyleSheet("#CentralWidget { background: transparent; border: none; }")
        self.barra_titulo.setStyleSheet("QFrame#BarraTitulo { background: transparent; border: none; }")
        self.escena.setStyleSheet("QFrame#Escena { background: transparent; border: none; }")
        self.espectro.set_paleta(p)
        self.lbl_estado_orbe.setStyleSheet("color: #a4a4b2; font-size: 12px; background: transparent;")

        estilo_chip = f"""
            QLabel {{
                color: #b4b4c2;
                font-family: {mono};
                font-size: 9px;
                letter-spacing: 1px;
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 9px;
                padding: 3px 9px;
                background: transparent;
            }}
        """
        self.chip_modelo.setStyleSheet(estilo_chip)
        self.chip_voz.setStyleSheet(estilo_chip)
        self.chip_cola.setStyleSheet(f"""
            QLabel {{
                color: {senal};
                font-family: {mono};
                font-size: 9px;
                letter-spacing: 1px;
                border: 1px solid {kalix_paletas.rgba(senal, 0.40)};
                border-radius: 9px;
                padding: 3px 9px;
                background: {kalix_paletas.rgba(senal, 0.10)};
            }}
        """)

        self.tarjeta_tu.setStyleSheet(
            "QFrame#Tarjeta { background: #111116; border: 1px solid rgba(255, 255, 255, 0.07); border-radius: 13px; }"
        )
        self.tarjeta_kalix.setStyleSheet(
            "QFrame#Tarjeta { background: #15151d; border: 1px solid rgba(255, 255, 255, 0.11); border-radius: 13px; }"
        )
        self.lbl_tu_quien.setStyleSheet(
            f"QLabel {{ color: #7e7e8a; font-family: {mono}; font-size: 9px; font-weight: 600;"
            " letter-spacing: 2px; background: transparent; border: none; }"
        )
        self.lbl_kalix_quien.setStyleSheet(
            f"QLabel {{ color: #7cc4ff; font-family: {mono}; font-size: 9px; font-weight: 600;"
            " letter-spacing: 2px; background: transparent; border: none; }"
        )
        self.lbl_tu.setStyleSheet(
            f"color: #c8c8d4; font-family: {ui}; font-size: {cuerpo}px;"
            " background: transparent; border: none;"
        )
        self.lbl_kalix.setStyleSheet(
            f"color: #f5f5f7; font-family: {ui}; font-size: {cuerpo + 1}px;"
            " background: transparent; border: none;"
        )
        self.lbl_cifra.setStyleSheet(
            f"color: #f5f5f7; font-family: {mono}; font-size: 19px;"
            " background: transparent; border: none;"
        )
        self.lbl_unidad.setStyleSheet(
            f"color: #a4a4b2; font-family: {ui}; font-size: 10px;"
            " background: transparent; border: none;"
        )
        self.barra_dato.setStyleSheet(f"""
            QProgressBar {{
                background: rgba(255,255,255,0.13);
                border: none;
                border-radius: 3px;
            }}
            QProgressBar::chunk {{
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                            stop:0 {senal}, stop:1 {segundo});
                border-radius: 3px;
            }}
        """)

        estilo_mini = "QFrame#Mini { background: #121218; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 12px; }"
        for tarjeta in (self.mini_maquina, self.mini_red, self.mini_atajos):
            tarjeta.setStyleSheet(estilo_mini)
            for etiqueta in tarjeta.findChildren(QLabel):
                clase = etiqueta.property("clase")
                if clase == "titulo_mini":
                    etiqueta.setStyleSheet(
                        f"color: #8e8ea0; font-family: {mono}; font-size: 8px;"
                        " letter-spacing: 3px; background: transparent; border: none;"
                    )
                elif clase == "clave":
                    etiqueta.setStyleSheet(
                        f"color: #b4b4c2; font-family: {ui}; font-size: {cuerpo - 1}px;"
                        " background: transparent; border: none;"
                    )
                elif clase == "valor":
                    etiqueta.setStyleSheet(
                        f"color: #f5f5f7; font-family: {mono}; font-size: {cuerpo - 1}px;"
                        " background: transparent; border: none;"
                    )

        silenciado = bool(getattr(self, "_micro_pintado", False))
        self._micro_pintado = None
        self._reflejar_microfono(silenciado)

        self.capsula_comando.setStyleSheet("""
            QFrame#CapsulaComando {
                background: #121218;
                border: 1px solid rgba(255, 255, 255, 0.11);
                border-radius: 16px;
            }
        """)
        self.btn_send_command.setStyleSheet("""
            QPushButton#BotonEnviar {
                background: #f5f5f7;
                border: 1px solid #f5f5f7;
                border-radius: 14px;
            }
            QPushButton#BotonEnviar:hover { background: #ffffff; }
        """)
        self.btn_send_command.set_color("#09090b")
        self.command_input.setStyleSheet(f"""
            QLineEdit {{
                background: transparent;
                color: #f5f5f7;
                border: none;
                padding: 6px 4px;
                font-family: {ui};
                font-size: {cuerpo}px;
                selection-background-color: rgba(94, 182, 255, 0.32);
            }}
        """)

        self.cajon.aplicar_paleta(p)
        for aviso in list(self._widgets_activos.values()):
            try:
                aviso.aplicar_paleta(p)
            except Exception:
                pass
        self._pintar_chip_estado()
        espacio = getattr(self, "espacio", None)
        if espacio is not None:
            espacio.aplicar_paleta(p)
        mascota = getattr(self, "mascota", None)
        if mascota is not None:
            mascota.aplicar_config()

    # =======================================================
    # 🔦 ESTADO VISUAL (reposo / escuchando / pensando / trabajando / hablando)
    # =======================================================
    def _pintar_chip_estado(self):
        p = self.paleta
        estado = self._estado_visual
        detalle = getattr(self, "_ia_detalle", "")
        color = {
            "reposo": "#9e9ea9",
            "escuchando": p["senal"],
            "hablando": p["segundo"],
            "pensando": "#5ec4a8",
            "trabajando": "#e69f45",
        }.get(estado, p["senal"])
        borde = ("rgba(255,255,255,0.12)" if estado == "reposo"
                 else kalix_paletas.rgba(color, 0.40))
        fondo = ("transparent" if estado == "reposo"
                 else kalix_paletas.rgba(color, 0.10))
        self.chip_estado.setText(f"●  {estado.upper()}")
        self.chip_estado.setStyleSheet(f"""
            QLabel {{
                color: {color};
                font-family: Consolas, 'Cascadia Mono', monospace;
                font-size: 9px;
                letter-spacing: 1px;
                border: 1px solid {borde};
                border-radius: 9px;
                padding: 3px 10px;
                background: {fondo};
            }}
        """)
        self.titulo_presencia.setText({
            "reposo": "Aquí estoy",
            "escuchando": "Te escucho",
            "hablando": "Kalix responde",
            "pensando": "Pensando...",
            "trabajando": "Trabajando en tu tarea",
        }.get(estado, "Aquí estoy"))
        self.lbl_estado_orbe.setText({
            "reposo": "Micrófono en pausa · pulsa o escribe abajo",
            "escuchando": "Puedes hablar directamente o escribir",
            "hablando": "Voz en curso",
            "pensando": detalle or "Consultando la IA",
            "trabajando": detalle or "Antigravity ejecutando en segundo plano",
        }.get(estado, detalle))
        acento_isla = {
            "reposo": "#6c7a96",
            "escuchando": "#5eb6ff",
            "hablando": "#9e8cff",
            "pensando": "#5ec4a8",
            "trabajando": "#e69f45",
        }.get(estado, "#5eb6ff")
        self.hero_presencia.set_acento(acento_isla, intensidad=0.52 if estado == "reposo" else 0.82)
        tag = {
            "reposo": "EN PAUSA",
            "escuchando": "EN VIVO",
            "hablando": "HABLANDO",
            "pensando": "PENSANDO",
            "trabajando": "TRABAJANDO",
        }.get(estado, "EN VIVO")
        self.pulso_presencia.configurar(tag, acento_isla, vivo=estado != "reposo")
        nivel_barras = {
            "hablando": 0.85,
            "trabajando": 0.90,
            "pensando": 0.65,
        }.get(estado, 0.55)
        self.barras_presencia.configurar(acento_isla, activo=estado != "reposo", nivel=nivel_barras)
        self._ajustar_isla_conversacion()

    def _set_estado_visual(self, estado):
        """Un único sitio decide el estado: chip, orbe, rótulo, Mimo, HUD e isla."""
        if estado == self._estado_visual:
            return
        self._estado_visual = estado
        self._reflejar_actividad_isla()
        self.espectro.set_estado(estado)
        self._pintar_chip_estado()
        mascota = getattr(self, "mascota", None)
        if mascota is not None:
            mascota.set_estado(estado)

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "set_estado"):
            try:
                overlay.set_estado(estado, getattr(self, "_ia_detalle", ""))
            except TypeError:
                overlay.set_estado(estado)

        if estado != "escuchando":
            self.espectro.set_bandas(None)
            if overlay is not None and hasattr(overlay, "set_bandas"):
                overlay.set_bandas(None)

    def _alternar_microfono(self, desde="la ventana"):
        if not hasattr(self, "neural"):
            self.terminal_text.append("> ⚠️ El núcleo neural todavía no está listo.")
            return
        self.neural.modo_silencio = not getattr(self.neural, "modo_silencio", False)
        estado = "silenciado" if self.neural.modo_silencio else "reactivado"
        self.terminal_text.append(f"> 🎤 Micrófono {estado} desde {desde}.")
        self._reflejar_microfono(self.neural.modo_silencio)

    def _reflejar_microfono(self, silenciado):
        silenciado = bool(silenciado)
        if getattr(self, "_micro_pintado", None) == silenciado:
            return
        self._micro_pintado = silenciado

        color = "#e06c75" if silenciado else "#5eb6ff"
        self.btn_micro.nombre = "silencio" if silenciado else "microfono"
        self.btn_micro.setToolTip(
            "Reactivar el micrófono" if silenciado else "Silenciar el micrófono")
        self.btn_micro.setStyleSheet(f"""
            QPushButton#BotonMicro {{
                background: {kalix_paletas.rgba(color, 0.12)};
                border: 1px solid {kalix_paletas.rgba(color, 0.45)};
                border-radius: 15px;
            }}
            QPushButton#BotonMicro:hover {{ background: {kalix_paletas.rgba(color, 0.26)}; }}
        """)
        self.btn_micro.set_color(color)

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "reflejar_microfono"):
            overlay.reflejar_microfono(silenciado)
        mascota = getattr(self, "mascota", None)
        if mascota is not None:
            mascota.reflejar_microfono(silenciado)

    def _reflejar_modo_estudiante(self, activo):
        activo = bool(activo)
        if getattr(self, "_estudiante_pintado", None) == activo:
            return
        self._estudiante_pintado = activo

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "marcar_modo_estudiante"):
            overlay.marcar_modo_estudiante(activo)

    # =======================================================
    # 🗄️ BITÁCORA EN LA ISLA
    # =======================================================
    def alternar_cajon(self):
        if self.isla is None:
            return
        if self.isla.seccion == "Bitácora":
            self.isla.volver()
        else:
            self.isla.abrir("Bitácora")

    # =======================================================
    # ⚙️ APLICAR CAMBIOS DEL PANEL DE CONTROL EN CALIENTE
    # =======================================================
    def aplicar_config_visual(self):
        """Repinta KALIX con la apariencia recién guardada, sin reiniciar."""
        self.config.load_config()

        self.setWindowOpacity(self.config.get("GUI", "opacity") or 0.95)
        self._apply_theme()

        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))
        self._aire = 7 if (self.config.get("GUI", "densidad") == "compacta") else 11
        if self.isla is not None:
            self.isla.margen_cuerpo = QMargins(self._aire, 0, self._aire, self._aire)
            if self.isla.seccion in self.isla.ESPACIO:
                self.cuerpo.setContentsMargins(0, 0, 0, 0)
            else:
                self.cuerpo.setContentsMargins(self.isla.margen_cuerpo)
        else:
            self.cuerpo.setContentsMargins(self._aire, 0, self._aire, self._aire)
        self.cuerpo.setSpacing(self._aire)

        self.espectro.set_forma(self.config.get("GUI", "espectro_forma") or "aro")
        self.espectro.set_tamano(self.config.get("GUI", "espectro_tam") or 150)
        self.espectro.set_movimiento(self.config.get("GUI", "movimiento") != "quieto")

        lector = getattr(self, "lector_nivel", None)
        if not self.config.get("Voice", "mic_reactivo"):
            self._detener_lector_nivel()
            self.espectro.set_bandas(None)
        elif lector is not None:
            lector.set_microfono(self.config.get("Voice", "mic_index", -1))
        else:
            self._arrancar_lector_nivel()

        self._aplicar_paleta()

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "aplicar_paleta_nueva"):
            overlay.aplicar_paleta_nueva(self.paleta)

        estado = self._estado_visual
        self._estado_visual = None
        self._set_estado_visual(estado)

        self._refrescar_chips()

        if hasattr(self, "mascota"):
            self.mascota.aplicar_config()
            self.establecer_mascota_visible(self.config.get("Mascota", "visible"), guardar=False)

        self.central_widget.update()

    def show_dynamic_widget(self, title, description, icon="⚡", duration_ms=5000):
        """
        Instancia un widget dinámico y lo inyecta en la zona de avisos de la GUI.
        Si ya hay un widget en pantalla con el mismo título (ej. "Descarga"),
        lo actualiza en su lugar en vez de apilar uno nuevo encima -- así un
        widget de "en progreso" (duration_ms=0) se cierra correctamente cuando
        llega su resultado final, en vez de quedar pegado en pantalla.
        """
        widget_existente = self._widgets_activos.get(title)
        if widget_existente is not None and not getattr(widget_existente, "_eliminando", False):
            if widget_existente.actualizar(description, icon, duration_ms) is not False:
                self._sincronizar_avisos_isla()
                return

        widget = DynamicWidget(
            title, description, icon, duration_ms, paleta=self.paleta,
        )
        widget.cambio_layout.connect(self._sincronizar_avisos_isla)
        widget.destroyed.connect(lambda _=None, t=title, w=widget: self._al_cerrar_aviso(t, w))
        self._widgets_activos[title] = widget
        self.widgets_layout.addWidget(widget)
        self._sincronizar_avisos_isla()

    def _al_cerrar_aviso(self, title, widget=None):
        if widget is None or self._widgets_activos.get(title) is widget:
            self._widgets_activos.pop(title, None)
        try:
            from PyQt6 import sip
            if sip.isdeleted(self):
                return
            if self.zona_avisos is not None and sip.isdeleted(self.zona_avisos):
                return
            if sip.isdeleted(self.escena):
                return
            if self.isla is not None and (sip.isdeleted(self.isla) or getattr(self.isla, "terminando", False)):
                return
        except Exception:
            return
        self._sincronizar_avisos_isla()

    def _sincronizar_avisos_isla(self):
        try:
            from PyQt6 import sip
            if sip.isdeleted(self) or sip.isdeleted(self.escena):
                return
            if self.isla is not None and (sip.isdeleted(self.isla) or getattr(self.isla, "terminando", False)):
                return
        except Exception:
            return
        if self.zona_avisos is not None:
            if sip.isdeleted(self.zona_avisos):
                return
            hay_visibles = any(
                not sip.isdeleted(w) and not w._cerrando and not w.isHidden()
                for w in list(self._widgets_activos.values())
            )
            self.zona_avisos.setVisible(hay_visibles)
            self.zona_avisos.updateGeometry()
            if self.escena.layout() is not None:
                self.escena.layout().invalidate()
            self.escena.updateGeometry()
            padre = self.escena.parentWidget()
            if padre is not None and not sip.isdeleted(padre):
                padre.updateGeometry()
        self._ajustar_isla_conversacion()

    def _ajustar_isla_conversacion(self):
        if self.isla is not None:
            self.isla._ajustar_extension("Conversación")

    def altura_conversacion_isla(self, ancho_contenido, alto_disponible=540):
        """
        Calcula la altura real que necesita la escena de Conversación en la isla
        para el ancho dado y ajusta la altura de la zona de mensajes sin barras
        de modo que hero, avisos, mensajes y cápsula siempre quepan íntegros.
        Devuelve la altura total estimada de `self.escena`.
        """
        ancho = max(320, int(ancho_contenido))
        escena_l = self.escena.layout()
        em = escena_l.contentsMargins()
        espacio = escena_l.spacing()
        ancho_interior = max(280, ancho - em.left() - em.right())

        # 1) Hero de presencia
        h_espectro = max(92, self.espectro.height() or self.espectro.sizeHint().height())
        hero_m = self.hero_presencia.layout().contentsMargins()
        ancho_col_hero = max(180, ancho_interior - hero_m.left() - hero_m.right()
                             - self.espectro.width() - self.hero_presencia.layout().spacing())
        h_tit = self.titulo_presencia.heightForWidth(ancho_col_hero)
        if h_tit < 0:
            h_tit = self.titulo_presencia.sizeHint().height()
        h_sub = self.lbl_estado_orbe.heightForWidth(ancho_col_hero)
        if h_sub < 0:
            h_sub = self.lbl_estado_orbe.sizeHint().height()
        h_texto_hero = 22 + 5 + max(22, h_tit) + 5 + max(16, h_sub)
        h_hero = max(h_espectro, h_texto_hero) + hero_m.top() + hero_m.bottom() + 2

        # 2) Notificaciones activas (DynamicWidget)
        avisos_activos = [
            w for w in list(self._widgets_activos.values())
            if not w._cerrando and not w.isHidden()
        ]
        if self.zona_avisos is not None:
            self.zona_avisos.setVisible(bool(avisos_activos))
        h_avisos = 0
        if avisos_activos:
            h_avisos = sum(w.altura_estimada(ancho_interior) for w in avisos_activos)
            h_avisos += self.widgets_layout.spacing() * (len(avisos_activos) - 1)

        # 3) Cápsula de comando
        h_capsula = max(44, self.capsula_comando.sizeHint().height()) if hasattr(self, "capsula_comando") else 44

        # 4) Mensajes (tarjeta TÚ + tarjeta KALIX) dentro de AreaMensajesSinBarras
        tarjetas_visibles = [t for t in (self.tarjeta_tu, self.tarjeta_kalix) if not t.isHidden()]
        if self.area_mensajes is not None:
            self.area_mensajes.setVisible(bool(tarjetas_visibles))

        bloques_fijos = [h_hero]
        if h_avisos > 0:
            bloques_fijos.append(h_avisos)
        bloques_fijos.append(h_capsula)

        if not tarjetas_visibles:
            return em.top() + em.bottom() + sum(bloques_fijos) + espacio * max(0, len(bloques_fijos) - 1)

        # Restamos los bloques fijos reales + el hueco del bloque de mensajes
        num_bloques = len(bloques_fijos) + 1
        alto_fijo_total = em.top() + em.bottom() + sum(bloques_fijos) + espacio * (num_bloques - 1)
        alto_max_mensajes = max(96, min(340, int(alto_disponible) - alto_fijo_total))

        h_tarjetas = 0
        for idx, tarjeta in enumerate(tarjetas_visibles):
            tm = tarjeta.layout().contentsMargins()
            ancho_txt = max(180, ancho_interior - tm.left() - tm.right() - 4)
            lbl_q = self.lbl_tu_quien if tarjeta is self.tarjeta_tu else self.lbl_kalix_quien
            lbl_t = self.lbl_tu if tarjeta is self.tarjeta_tu else self.lbl_kalix
            h_q = max(16, lbl_q.sizeHint().height())
            h_t = lbl_t.heightForWidth(ancho_txt)
            if h_t < 0:
                h_t = lbl_t.sizeHint().height()
            h_extra = 0
            if tarjeta is self.tarjeta_kalix and not self.fila_medida.isHidden():
                h_extra = max(28, self.fila_medida.sizeHint().height()) + tarjeta.layout().spacing()
            h_calc = tm.top() + tm.bottom() + h_q + tarjeta.layout().spacing() + max(22, h_t) + h_extra + 8
            h_hint = tarjeta.heightForWidth(ancho_interior)
            h_card = max(h_calc, h_hint if h_hint > 0 else 0)
            h_tarjetas += h_card
            if idx > 0:
                h_tarjetas += self.area_mensajes.contenido_layout.spacing() if self.area_mensajes is not None else 8

        h_slot_mensajes = min(h_tarjetas, alto_max_mensajes)
        if self.area_mensajes is not None:
            self.area_mensajes.setFixedHeight(h_slot_mensajes)
            self.area_mensajes.updateGeometry()
        if self.escena.layout() is not None:
            self.escena.layout().invalidate()
        self.escena.updateGeometry()
        if self.escena.parentWidget() is not None:
            self.escena.parentWidget().updateGeometry()

        return alto_fijo_total + h_slot_mensajes

    def reiniciar_kalix(self):
        """
        Relanza KALIX desde cero para que los cambios que no se pueden aplicar
        en caliente (claves de API, proveedor de IA) entren en vigor, sin tener
        que volver a lanzar el comando a mano en la terminal.

        El orden importa:
          1. Se levanta el proceso nuevo, DESPEGADO de este (si falla, no se
             toca nada y KALIX sigue vivo).
          2. Recién entonces se sueltan cámara, micrófono, altavoces e hilos.
          3. Y se mata este proceso.

        Funciona igual ejecutando el .py que el .exe de PyInstaller.
        Devuelve False si no pudo relanzar (y en ese caso KALIX sigue en pie).
        """
        if getattr(sys, 'frozen', False):
            # Compilado con PyInstaller: sys.executable YA es KALIX.exe
            comando = [sys.executable] + sys.argv[1:]
        else:
            comando = [sys.executable, RUTA_ENTRADA] + sys.argv[1:]

        try:
            banderas = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            subprocess.Popen(
                comando,
                cwd=RAIZ_KALIX,
                creationflags=banderas,
                close_fds=True,
            )
        except Exception as e:
            print(f"[KALIX] ❌ No pude relanzar KALIX: {e}")
            return False

        print("[KALIX] 🔄 Reiniciando el núcleo...")
        if hasattr(self, 'tray_icon'):
            self.tray_icon.hide()
        if hasattr(self, 'overlay'):
            self.overlay.hide()
        self.hide()

        self._liberar_recursos()
        os._exit(0)

    def _open_settings(self):
        if self.isla is not None:
            self.isla.abrir("Ajustes de Kalix")

    def _abrir_carpeta_descargas(self):
        """Abre en el Explorador la carpeta donde se guardan las descargas."""
        if hasattr(self, 'neural') and hasattr(self.neural, 'media_downloader'):
            try:
                os.startfile(self.neural.media_downloader.carpeta_descargas)
            except Exception as e:
                self.terminal_text.append(f"> ⚠️ No pude abrir la carpeta de descargas: {e}")
        else:
            self.terminal_text.append("> ⚠️ El núcleo neural todavía no está listo.")

    def _start_heartbeat(self):
        self.monitor = SystemMonitor()
        self.monitor.update_signal.connect(self._update_monitor_ui)
        self.monitor.alerta_signal.connect(self._mostrar_alerta_sistema)
        self.monitor.start()

    def _start_scheduler(self):
        self.reloj = KalixScheduler()
        # Conectamos el reloj a la interfaz principal
        self.reloj.tarea_lista_signal.connect(self._ejecutar_tarea_del_reloj)
        # Conectamos también al núcleo neural para inyección de pensamientos
        if hasattr(self, 'neural'):
            self.reloj.tarea_lista_signal.connect(self.neural.inyectar_pensamiento)
            self.neural.tarea_resultado_signal.connect(self.reloj.registrar_resultado)
        self.reloj.start()

    # ==============================================================
    # 🛑 FRENO DE EMERGENCIA (atajo global)
    # ==============================================================
    def _arrancar_atajo_de_emergencia(self):
        """
        Monta el atajo del Panel de Control (por defecto ctrl+shift+q).

        Existe porque el piloto automático y las macros toman el teclado y el
        ratón: cuando eso se descontrola, no hay forma de pararlo desde la
        propia interfaz, y decir "para" depende de que el micrófono acierte.

        Si no se puede montar (permisos, combinación mal escrita) KALIX
        arranca igual, pero se dice en la consola: un freno que no existe y
        que el usuario cree tener es peor que no tenerlo.
        """
        self.freno_signal.connect(self._freno_de_emergencia)
        self.apagado_signal.connect(self.close_application)

        self.atajo_emergencia = None
        self.remontar_atajo_de_emergencia(
            self.config.get("Hotkeys", "kill_switch") or "ctrl+shift+q"
        )

    def remontar_atajo_de_emergencia(self, combinacion=None):
        """Monta o remonta el freno con la combinación indicada; devuelve True si cambió."""
        combinacion = (combinacion or self.config.get("Hotkeys", "kill_switch")
                       or "ctrl+shift+q").strip()

        anterior = getattr(self, "atajo_emergencia", None)
        if anterior is not None:
            if anterior.combinacion == combinacion and anterior.activo:
                return False          # ya está vigilando eso mismo
            anterior.detener()        # suelta el espía global antes de otro

        self.atajo_emergencia = AtajoDeEmergencia(
            combinacion,
            al_frenar=self.freno_signal.emit,
            al_apagar=self.apagado_signal.emit,
        )

        if self.atajo_emergencia.arrancar():
            self.terminal_text.append(
                f"> 🛑 Freno de emergencia en <b>{combinacion}</b>. "
                f"Púlsalo dos veces seguidas para apagar KALIX."
            )
            return True

        # Un freno que no existe y que el usuario cree tener es peor que no
        # tenerlo: si la combinación nueva no se pudo montar, se dice y se
        # vuelve a la que funcionaba.
        motivo = self.atajo_emergencia.motivo
        self.terminal_text.append(
            f"> ⚠️ No pude activar el freno de emergencia en «{combinacion}» ({motivo})."
        )
        respaldo = self.config.defaults("Hotkeys", "kill_switch")
        if combinacion != respaldo:
            self.atajo_emergencia = AtajoDeEmergencia(
                respaldo,
                al_frenar=self.freno_signal.emit,
                al_apagar=self.apagado_signal.emit,
            )
            if self.atajo_emergencia.arrancar():
                self.terminal_text.append(
                    f"> 🛑 Sigo con el anterior: <b>{respaldo}</b>."
                )
        return False

    def _freno_de_emergencia(self):
        """Primera pulsación: parar todo, sin apagar."""
        detenido = []
        if hasattr(self, "neural"):
            try:
                detenido = self.neural.freno_de_emergencia()
            except Exception as e:
                print(f"[KALIX] No pude completar el freno del núcleo: {e}")

        # Las macros de la ventana son otras: el motor del núcleo graba, este
        # reproduce desde la interfaz.
        try:
            if self.motor_macros.cancelar_reproduccion():
                detenido.append("la reproducción de macro de la ventana")
        except Exception:
            pass
        try:
            if getattr(self.motor_macros, "grabando", False):
                self.motor_macros.detener_escucha()
        except Exception:
            pass

        motor_hud = getattr(getattr(self, "overlay", None), "motor_macros", None)
        try:
            if motor_hud is not None and motor_hud.cancelar_reproduccion():
                detenido.append("la reproducción de macro del HUD")
        except Exception:
            pass
        try:
            if motor_hud is not None and motor_hud.grabando:
                motor_hud.detener_escucha()
                detenido.append("grabación del HUD")
        except Exception:
            pass

        resumen = ("Detuve " + ", ".join(detenido) if detenido
                   else "No había nada en marcha")
        self.show_dynamic_widget("Freno de emergencia", f"{resumen}.", "🛑", 6000)

    def _ejecutar_tarea_del_reloj(self, comando, descripcion, tarea_id):
        """KALIX despierta cuando el reloj interno detona una tarea agendada."""
        self.terminal_text.append(f"> ⏰ [RELOJ INTERNO]: ¡Es hora! -> {descripcion}")
        
        # El núcleo ejecuta y confirma; la ventana solo presenta el aviso.

    def _update_monitor_ui(self, data):
        """Pinta los signos vitales en la tarjeta «Máquina», el espectro y la isla."""
        cpu = data.get("cpu", 0) or 0
        ram = data.get("ram", 0) or 0
        self._metricas_isla = round(cpu), round(ram)
        if self.isla is not None:
            self.isla.metrics = self._metricas_isla
            self.isla.refresh()
        disco = data.get("disco")

        self.val_maquina["cpu"].setText(f"{round(cpu)}%")
        if data.get("ram_total_gb"):
            self.val_maquina["ram"].setText(
                f"{data.get('ram_usada_gb', 0)} / {data['ram_total_gb']} GB"
            )
        else:
            self.val_maquina["ram"].setText(f"{round(ram)}%")

        if disco is not None:
            if data.get("disco_libre_gb"):
                self.val_maquina["disco"].setText(f"{data['disco_libre_gb']} GB libres")
            else:
                self.val_maquina["disco"].setText(f"{round(disco)}%")

        self.espectro.set_vitales(cpu=cpu, ram=ram, disco=disco)

        # Lo que no cabe en tres filas se cuenta en el tooltip de la tarjeta.
        extras = []
        if data.get("red_bajada_kbs") is not None:
            extras.append(f"Red: ↓{data.get('red_bajada_kbs', 0):.0f} ↑{data.get('red_subida_kbs', 0):.0f} KB/s")
        if data.get("temperatura"):
            extras.append(f"Temperatura: {data['temperatura']}°C")
        if data.get("bateria") is not None:
            simbolo = "⚡" if data.get("cargando") else "🔋"
            extras.append(f"{simbolo} Batería: {data['bateria']}%")
        if data.get("uptime"):
            extras.append(f"Encendido: {data['uptime']}")
        if extras:
            self.mini_maquina.setToolTip("\n".join(extras))

    def _mostrar_alerta_sistema(self, nivel, mensaje):
        """Aviso visual cuando un recurso del equipo se dispara."""
        self.terminal_text.append(f"> ⚠️ [ALERTA] {mensaje}")
        self.show_dynamic_widget("Alerta del Sistema", mensaje, "⚠️", 8000)

    # Acciones de la barra de herramientas flotante
    def _manejar_accion_overlay(self, accion):
        """
        Traduce los botones del HUD a acciones concretas.

        El overlay no habla directamente con el núcleo neural: emite una
        señal y este método decide. Así los botones siguen respondiendo
        aunque el motor neural todavía esté arrancando.
        """
        if accion == "toggle_consola":
            if self.isla is not None:
                self.isla.abrir("Conversación")
            return

        if accion == "captura":
            carpeta = self.config.get("Paths", "screenshot_folder")
            mensaje, _ = self.neural.manos.capturar_pantalla(carpeta) if hasattr(self, "neural") else ("El núcleo no está listo.", None)
            self.terminal_text.append(f"> 📸 {mensaje}")
            self.show_dynamic_widget("Captura", mensaje, "📸", 4000)
            return

        if not hasattr(self, "neural"):
            self.terminal_text.append("> ⚠️ El núcleo neural todavía no está listo.")
            return

        if accion == "toggle_microfono":
            self._alternar_microfono(desde="el HUD")

        elif accion == "toggle_gestos":
            comando = ("desactiva los gestos" if self.neural.gestos_activos
                       else "activa los gestos")
            self.neural.procesar_comando_manual(comando)

        elif accion in ("activar_gestos", "desactivar_gestos"):
            activar = accion == "activar_gestos"
            if activar != self.neural.gestos_activos:
                self.neural.procesar_comando_manual("activa los gestos" if activar else "desactiva los gestos")

        elif accion.startswith("sensibilidad_gestos:"):
            self.neural.cambiar_sensibilidad_gestos(int(accion.split(":", 1)[1]))

        elif accion == "leer_pantalla":
            self.terminal_text.append("> 📖 Leyendo la pantalla...")
            self.neural.procesar_comando_manual("lee mi pantalla")

        elif accion == "modo_estudiante":
            # El estado real lo decide el módulo, y lo recoge el vigía de la
            # voz en la vuelta siguiente: así la fila también se entera
            # cuando el modo se activa por voz y no desde este botón.
            self.neural.procesar_comando_manual("modo estudiante")

        elif accion == "modo_trabajo":
            self.neural.procesar_comando_manual("modo trabajo")

    def _start_network_scanner(self):
        self.scanner = NetworkScanner()
        self.scanner.scan_results_signal.connect(self._update_network_ui)
        self.scanner.start()

    def _update_network_ui(self, data):
        """El radar de la LAN, resumido en la tarjeta «Red»."""
        equipos = data.get("devices", []) or []
        self.val_red["wifi"].setText(str(data.get("net_info", "Red local"))[:18])
        self.val_red["ip"].setText(str(data.get("local_ip", "—")))
        self.val_red["equipos"].setText(str(len(equipos)))

        if equipos:
            lista = "\n".join(f"► {dispositivo['ip']}" for dispositivo in equipos[:8])
            if len(equipos) > 8:
                lista += f"\n...y {len(equipos) - 8} más"
            self.mini_red.setToolTip(lista)

    def _start_neural_engine(self):
        self._ia_estado = "inactivo"
        self._ia_detalle = ""
        self._trabajo_progreso = (-2, "", "")
        self._timer_ocultar_trabajo = QTimer(self)
        self._timer_ocultar_trabajo.setSingleShot(True)
        self._timer_ocultar_trabajo.timeout.connect(self._ocultar_barra_trabajo)

        self.neural = NeuralThread()
        self.neural.terminal_signal.connect(self._update_terminal)
        self.neural.apagado_signal.connect(self.close_application)
        self.neural.estado_gestos_signal.connect(self._actualizar_estado_gestos)
        self.neural.widget_signal.connect(self.show_dynamic_widget)
        self.neural.progress_signal.connect(self._update_widget_progress)
        self.neural.comando_signal.connect(self._on_estado_de_comando)
        if hasattr(self.neural, "ia_estado_signal"):
            self.neural.ia_estado_signal.connect(self._on_estado_ia)
        if hasattr(self.neural, "trabajo_progreso_signal"):
            self.neural.trabajo_progreso_signal.connect(self._on_progreso_trabajo)
        self.neural.start()

        # Late 30 veces por segundo: decide el estado (reposo/escuchando/hablando)
        # y va encendiendo las palabras al ritmo exacto de la voz.
        self._vigia_voz = QTimer(self)
        self._vigia_voz.timeout.connect(self._vigilar_voz)
        self._vigia_voz.start(33)
        self._vigia_gestos = QTimer(self)
        self._vigia_gestos.timeout.connect(self._actualizar_vista_gestos)
        self._vigia_gestos.start(120)

        # El micrófono del orbe se abre DESPUÉS, a propósito: el núcleo acaba
        # de arrancar y lo primero que hace es calibrar el ruido ambiente
        # (adjust_for_ambient_noise, un segundo entero con el micro tomado).
        # Esperamos a que termine para no tocarle el dispositivo justo ahí.
        self.lector_nivel = None
        QTimer.singleShot(4000, self._arrancar_lector_nivel)

        self._refrescar_chips()

    def _actualizar_estado_gestos(self, estado):
        # Filtra avisos del hilo que quedaron encolados antes del apagado.
        if not self.neural.gestos_activos:
            estado = "apagado"
        self.overlay.set_estado_gestos(estado)

    def _actualizar_vista_gestos(self):
        menu = self.overlay.menu_gestos
        vista = self.neural.vista_de_gestos(menu.isVisible())
        if vista is not None:
            menu.set_vista(vista, vista.get("ultima_accion"))

    def _refrescar_chips(self):
        """Actualiza los rótulos de cerebro y voz en la barra de título."""
        proveedor = (self.config.get("IA", "provider") or "agy_cli").upper()
        self.chip_modelo.setText(proveedor)
        voz = (self.config.get("Voice", "tts_voice") or "").split("-")[-1].replace("Neural", "")
        local = bool(getattr(getattr(getattr(self, "neural", None), "voice", None),
                             "voz_respaldo_activa", False))
        self._voz_local_visible = local
        self.chip_voz.setText("VOZ · LOCAL" if local else (f"VOZ · {voz.upper()}" if voz else "VOZ"))
        self.overlay.set_voz_local(local)

    # =======================================================
    # 📥 COLA DE COMANDOS
    # =======================================================
    def _on_estado_de_comando(self, identificador, texto, estado):
        """Actualiza el contador de cola en barra y registra en bitácora los fallos."""
        activos = getattr(self, "_comandos_activos", {})
        if estado == Estado.EJECUTANDO:
            activos[identificador] = texto
        else:
            activos.pop(identificador, None)
        self._comandos_activos = activos
        self.actualizar_actividad_mascota()
        esperando = getattr(self, "_comandos_esperando", None)
        if esperando is None:
            esperando = self._comandos_esperando = {}

        if estado == Estado.ENCOLADO:
            esperando[identificador] = texto
        else:
            esperando.pop(identificador, None)

        # Solo lo que espera turno: lo que se está ejecutando ya se ve por
        # el chip de estado y por la propia respuesta.
        cuantos = len(esperando)
        self.chip_cola.setText(
            f"COLA · {cuantos}" if cuantos else "")
        self.chip_cola.setVisible(bool(cuantos))

        if estado == Estado.CANCELADO:
            self.terminal_text.append(f"> 🗑️ Descartado de la cola: «{texto}»")
        elif estado == Estado.FALLIDO:
            self.terminal_text.append(f"> ❌ Falló: «{texto}»")
        resultado = {Estado.TERMINADO: "Listo", Estado.CANCELADO: "Cancelado",
                     Estado.FALLIDO: "Fallido"}.get(estado)
        if resultado:
            self._ultima_orden_isla = resultado, texto
        self._reflejar_actividad_isla(resultado)

        # Sincronizar la barra de progreso de la cabecera y la isla con la cola/resultado.
        prog_actual, _det_actual, cat_actual = getattr(self, "_trabajo_progreso", (-2, "", ""))
        if estado == Estado.ENCOLADO and prog_actual < 0 and cat_actual not in ("agente", "descarga"):
            self._on_progreso_trabajo(-1, f"En cola ({cuantos})", "cola")
        elif estado == Estado.EJECUTANDO and prog_actual == -2:
            cat_cmd = "cola" if cuantos else "agente"
            etiqueta_cmd = f"{texto[:28]} · {cuantos} en cola" if cuantos else texto[:34]
            self._on_progreso_trabajo(-1, etiqueta_cmd, cat_cmd)
        elif estado == Estado.TERMINADO and not activos and not esperando:
            if prog_actual != -2 and cat_actual != "listo":
                self._on_progreso_trabajo(100, "Tarea completada", "listo")
        elif estado in (Estado.CANCELADO, Estado.FALLIDO) and not activos and not esperando:
            self._on_progreso_trabajo(-2, "", "")

    def _ocultar_barra_trabajo(self):
        barra = getattr(self, "barra_trabajo", None)
        if barra is not None:
            barra.hide()
        self._trabajo_progreso = (-2, "", "")

    def _on_progreso_trabajo(self, porcentaje, detalle="", categoria=""):
        """Actualiza la barra de progreso en la ventana/Espacio y la reenvía a la Isla."""
        self._trabajo_progreso = (int(porcentaje), (detalle or "").strip(), (categoria or "").strip())
        timer = getattr(self, "_timer_ocultar_trabajo", None)
        if timer is not None:
            timer.stop()

        barra = getattr(self, "barra_trabajo", None)
        if barra is not None:
            if porcentaje <= -2:
                barra.hide()
            else:
                color = {
                    "agente": "#e69f45",
                    "trabajando": "#e69f45",
                    "pensando": "#5ec4a8",
                    "descarga": "#5eb6ff",
                    "cola": "#9e8cff",
                    "listo": "#4fd18b",
                }.get(categoria, "#e69f45")
                barra.setStyleSheet(
                    f"QProgressBar {{ background: rgba(255,255,255,0.12); border: none; border-radius: 1px; }}"
                    f"QProgressBar::chunk {{ background: {color}; border-radius: 1px; }}"
                )
                if porcentaje < 0:
                    barra.setRange(0, 0)
                else:
                    barra.setRange(0, 100)
                    barra.setValue(max(0, min(100, int(porcentaje))))
                barra.show()
                if categoria == "listo" and timer is not None:
                    timer.start(2200)

        isla = getattr(self, "isla", None)
        if isla is not None and hasattr(isla, "set_trabajo_progreso"):
            isla.set_trabajo_progreso(porcentaje, detalle, categoria)

    def _on_estado_ia(self, estado, detalle=""):
        """Sincroniza las animaciones de ventana, espectro, Mimo, HUD e Isla con la IA."""
        self._ia_estado = estado or "inactivo"
        self._ia_detalle = (detalle or "").strip()
        mascota = getattr(self, "mascota", None)
        if mascota is not None and hasattr(mascota, "set_detalle_ia"):
            mascota.set_detalle_ia(self._ia_detalle)
        self.actualizar_actividad_mascota()

        if self._ia_estado in ("pensando", "trabajando"):
            if self._estado_visual == self._ia_estado:
                self._pintar_chip_estado()
                overlay = getattr(self, "overlay", None)
                if overlay is not None and hasattr(overlay, "set_estado"):
                    try:
                        overlay.set_estado(self._ia_estado, self._ia_detalle)
                    except TypeError:
                        overlay.set_estado(self._ia_estado)
                self._reflejar_actividad_isla()
            else:
                voz = getattr(getattr(self, "neural", None), "voice", None)
                if not getattr(voz, "is_playing", False):
                    self._set_estado_visual(self._ia_estado)
        else:
            self._reflejar_actividad_isla()

    def _reflejar_actividad_isla(self, aviso=None):
        if self.isla is not None:
            activos = list(getattr(self, "_comandos_activos", {}).values())
            detalle_ia = getattr(self, "_ia_detalle", "")
            if detalle_ia and getattr(self, "_ia_estado", "inactivo") in ("pensando", "trabajando"):
                activos = [detalle_ia] + activos
            self.isla.receive_activity(self._estado_visual,
                                       activos,
                                       list(getattr(self, "_comandos_esperando", {}).values()),
                                       self._ultima_orden_isla, aviso)

    def iniciar_isla(self, mostrar=False, animar_entrada=False, *, esperar_entrada=False):
        from kalix_isla import IslaPrincipal
        self.isla = IslaPrincipal(self)
        for atajo in self.atajos_ventana:
            atajo.setParent(self.isla)
        self.establecer_mascota_visible(self.mimo_visible, guardar=False)
        self.isla.metrics = self._metricas_isla
        self._reflejar_actividad_isla()
        QApplication.instance().aboutToQuit.connect(self.isla.finalizar)
        if esperar_entrada:
            return
        if (mostrar or not self.config.get("System", "start_minimized")
                or self.config.get("Overlay", "show_on_startup")):
            if animar_entrada:
                self.isla.reproducir_entrada_aplausos(al_terminar=self.saludar_por_aplausos)
            else:
                self.isla.show()
                if mostrar:
                    self.isla.expand(True)

    def saludar_por_aplausos(self):
        from kalix_sonidos_aplausos import primer_saludo_del_dia, reproducir_clip

        if primer_saludo_del_dia() and self.config.get("System", "voice_enabled"):
            reproducir_clip("saludo")

    def apagar_por_aplausos(self, *, duracion=None):
        """Reproduce la secuencia de cierre con «! !» y cara incómoda antes de apagar Kalix."""
        if getattr(self, "_apagando_por_aplausos", False):
            return
        self._apagando_por_aplausos = True
        if getattr(self, "isla", None) is not None:
            self.isla.reproducir_cierre_aplausos(
                duracion=duracion, al_terminar=self.close_application,
                despedir=self.config.get("System", "voice_enabled"))
        else:
            self.close_application()

    def _update_widget_progress(self, title, porcentaje):
        """Actualiza la barra de progreso de un widget ya visible (ej. descargas)."""
        widget = self._widgets_activos.get(title)
        if widget is not None:
            widget.actualizar_progreso(porcentaje)
        if title == "Descarga":
            self._on_progreso_trabajo(int(porcentaje), "Descargando…", "descarga")

    def _update_terminal(self, text):
        """
        Todo sigue yendo a la bitácora, como siempre. Además, dos prefijos que
        el núcleo ya emitía se aprovechan para llenar las tarjetas:

            [USER]:   -> lo que dijiste o escribiste
            [KALIX...]-> la respuesta (se muestra ya, aunque la voz tarde)
        """
        self.terminal_text.append(text)

        limpio = (text or "").strip()
        if limpio.startswith("[USER]:"):
            self._mostrar_tarjeta_tu(limpio[len("[USER]:"):].strip())
            return

        if limpio.startswith("[KALIX"):
            cuerpo = limpio.split("]:", 1)[-1].strip()
            if cuerpo:
                self._mostrar_respuesta_kalix(cuerpo, con_karaoke=False)

    # =======================================================
    # 💬 TARJETAS DE CONVERSACIÓN
    # =======================================================
    def _mostrar_tarjeta_tu(self, texto):
        if not texto:
            return
        self.lbl_tu.setText(html_escape(texto))
        nueva = self.tarjeta_tu.isHidden()
        self.tarjeta_tu.setVisible(True)
        if self.area_mensajes is not None:
            self.area_mensajes.setVisible(True)
        self._ajustar_isla_conversacion()
        if self.area_mensajes is not None:
            self.area_mensajes.verticalScrollBar().setValue(0)
        self._animar_entrada(self.tarjeta_tu, nueva=nueva)

    def _mostrar_respuesta_kalix(self, texto, con_karaoke=True, palabras=None):
        """
        Pone la respuesta en su tarjeta y arranca la animación elegida.

        con_karaoke=False es el camino de respaldo: la respuesta aparece en
        cuanto el núcleo la escribe, sin esperar a la voz. Si después KALIX
        la dice, la misma tarjeta pasa a encenderse palabra por palabra.
        """
        texto = (texto or "").strip()
        if not texto:
            return

        # Si la voz ya está diciendo esto mismo, no lo repintamos en plano.
        if not con_karaoke and self._karaoke_activo and texto[:40] in self._karaoke_texto:
            return

        self._karaoke_texto = texto
        self._karaoke_spans = self._mapear_palabras(texto, palabras or [])
        self._karaoke_indice = -1
        self._karaoke_activo = bool(con_karaoke and self._karaoke_spans)

        modo = self.config.get("GUI", "texto_anim") or "cinta"
        if self._karaoke_activo and modo in ("cinta", "ola", "maquina"):
            self._pintar_texto_animado(-1)
        else:
            self._pintar_texto_animado(None)  # completo, sin animación

        nueva = self.tarjeta_kalix.isHidden()
        self.tarjeta_kalix.setVisible(True)
        if self.area_mensajes is not None:
            self.area_mensajes.setVisible(True)
        self._preparar_medida(texto)
        self._ajustar_isla_conversacion()
        if self.area_mensajes is not None:
            QTimer.singleShot(0, self._enfocar_respuesta_kalix)
        self._animar_entrada(self.tarjeta_kalix, self._disparar_pulso, nueva=nueva)

    def _enfocar_respuesta_kalix(self):
        if self.area_mensajes is None:
            return
        bar = self.area_mensajes.verticalScrollBar()
        if bar.maximum() <= 0:
            return
        # Sitúa el inicio de la respuesta de Kalix visible arriba para leerla desde el principio.
        y_kalix = self.tarjeta_kalix.y()
        bar.setValue(min(bar.maximum(), max(0, y_kalix - 4)))

    def _mapear_palabras(self, texto, palabras):
        """
        Cruza los tiempos que da edge-tts con la frase que se ve en pantalla.

        Hace falta porque el servicio devuelve las palabras ya normalizadas
        ("15.9 GB" viene junto, la puntuación no viene) y aquí necesitamos
        saber qué trozo EXACTO del texto encender en cada momento.
        """
        tramos = []
        cursor = 0
        for palabra in palabras or []:
            token = (palabra.get("texto") or "").strip()
            if not token:
                continue
            posicion = texto.find(token, cursor)
            if posicion < 0:
                continue  # el servicio lo normalizó; esa palabra se salta
            tramos.append({
                "ini": posicion,
                "fin": posicion + len(token),
                "inicio_ms": palabra.get("inicio_ms", 0),
                "duracion_ms": palabra.get("duracion_ms", 0),
            })
            cursor = posicion + len(token)
        return tramos

    def _pintar_texto_animado(self, indice):
        """
        Dibuja la respuesta según la animación elegida.

            indice None -> todo encendido (modo «directa» o final de frase)
            indice  -1  -> nada dicho todavía
            indice  n   -> n palabras dichas, la n es la que suena ahora
        """
        texto = self._karaoke_texto
        if not texto:
            return

        modo = self.config.get("GUI", "texto_anim") or "cinta"
        vivo = "#f5f5f7"
        apagado = "#6e6e7a"
        color_cursor = "#5eb6ff"

        def _fmt(fragmento):
            return html_escape(fragmento).replace("\n", "<br>")

        if indice is None or not self._karaoke_spans:
            self.lbl_kalix.setText(
                f'<span style="color:{vivo}">{_fmt(texto)}</span>'
            )
            return

        if modo == "maquina":
            # Letra a letra: el corte va hasta el final de la palabra que suena.
            corte = self._karaoke_spans[indice]["fin"] if indice >= 0 else 0
            visible = _fmt(texto[:corte])
            cursor = f'<span style="color:{color_cursor}">▌</span>' if corte < len(texto) else ""
            self.lbl_kalix.setText(f'<span style="color:{vivo}">{visible}</span>{cursor}')
            return

        if indice < 0:
            self.lbl_kalix.setText(
                f'<span style="color:{apagado}">{_fmt(texto)}</span>'
            )
            return

        tramo = self._karaoke_spans[min(indice, len(self._karaoke_spans) - 1)]
        antes = _fmt(texto[:tramo["ini"]])
        ahora = _fmt(texto[tramo["ini"]:tramo["fin"]])
        despues = _fmt(texto[tramo["fin"]:])

        if modo == "ola":
            # Sin resaltado de la palabra actual: solo aparece y se queda.
            self.lbl_kalix.setText(
                f'<span style="color:{vivo}">{antes}{ahora}</span>'
                f'<span style="color:{apagado}">{despues}</span>'
            )
            return

        # cinta: lo dicho encendido, lo que suena en blanco, lo que falta en penumbra
        self.lbl_kalix.setText(
            f'<span style="color:{vivo}">{antes}</span>'
            f'<span style="color:#ffffff">{ahora}</span>'
            f'<span style="color:{apagado}">{despues}</span>'
        )

    # =======================================================
    # ✨ MOVIMIENTO: ENTRADA -> PULSO
    # =======================================================
    def _movimiento_tarjetas(self):
        if self.isla and not self.isla.motion:
            return "quieto"
        return self.config.get("GUI", "movimiento") or "entrada_pulso"

    def _animar_entrada(self, tarjeta, al_terminar=None, *, nueva):
        previa = self._animaciones.pop(tarjeta, None)
        opacidad = 0.
        if previa is not None:
            opacidad = tarjeta.graphicsEffect().opacity()
            previa.stop()
            previa.deleteLater()
        movimiento = self._movimiento_tarjetas()
        if movimiento in ("quieto", "pulso") or (not nueva and previa is None):
            tarjeta.setGraphicsEffect(None)
            if al_terminar and movimiento != "quieto":
                al_terminar()
            return

        efecto = QGraphicsOpacityEffect(tarjeta)
        efecto.setOpacity(opacidad)
        tarjeta.setGraphicsEffect(efecto)
        fundido = QPropertyAnimation(efecto, b"opacity", tarjeta)
        fundido.setDuration(200)
        fundido.setEasingCurve(QEasingCurve.Type.OutCubic)
        fundido.setStartValue(opacidad)
        fundido.setEndValue(1.)

        def terminar():
            self._animaciones.pop(tarjeta, None)
            tarjeta.setGraphicsEffect(None)
            fundido.deleteLater()
            if al_terminar:
                al_terminar()

        fundido.finished.connect(terminar)
        self._animaciones[tarjeta] = fundido
        fundido.start()

    def _preparar_medida(self, texto):
        """
        Busca la primera cifra medible de la respuesta. Si la hay, la fila del
        dato aparece y el pulso la anima si está habilitado; sin pulso se
        muestra el valor final. Si no hay una medida, la fila queda escondida.
        """
        self._contador_medida.stop()
        self._reloj_pulso.stop()
        self._medida_objetivo = None
        # La unidad es obligatoria: sin ella, una hora ("06:35") o una fecha
        # se colaban como si fueran una medida y quedaba un «6.0» sin sentido.
        coincidencia = re.search(
            r'(\d+(?:[.,]\d+)?)\s*(%|GB|MB|KB|TB|°C|km/h|km|Mbps)', texto
        )
        if not coincidencia:
            self.fila_medida.setVisible(False)
            return

        try:
            valor = float(coincidencia.group(1).replace(",", "."))
        except ValueError:
            self.fila_medida.setVisible(False)
            return

        unidad = coincidencia.group(2) or ""
        movimiento = self._movimiento_tarjetas()
        con_pulso = movimiento in ("entrada_pulso", "pulso")
        self._medida_objetivo = valor
        self.lbl_unidad.setText(unidad)
        cifra = ("0" if valor >= 10 else "0.0") if con_pulso else (
            f"{valor:.0f}" if valor >= 10 else f"{valor:.1f}")
        self.lbl_cifra.setText(cifra)
        self.barra_dato.setValue(0 if con_pulso else int(min(100, valor)))
        # Primero se muestra la fila y DESPUÉS se decide la barra: si se
        # esconde estando el padre oculto, Qt la vuelve a mostrar con él.
        self.fila_medida.setVisible(True)
        self.barra_dato.setVisible(unidad == "%")

    def _disparar_pulso(self):
        """La cifra cuenta hacia arriba, la barra se llena y el orbe suelta anillos."""
        movimiento = self._movimiento_tarjetas()
        if movimiento not in ("entrada_pulso", "pulso"):
            return

        self.espectro.lanzar_onda()
        self._pulsos_pendientes = 2
        self._reloj_pulso.start()
        if self._medida_objetivo is not None:
            self._contador_medida.start()

    def _lanzar_pulso_pendiente(self):
        if self.espectro.isVisible() and self._movimiento_tarjetas() != "quieto":
            self.espectro.lanzar_onda()
        self._pulsos_pendientes -= 1
        if not self._pulsos_pendientes:
            self._reloj_pulso.stop()

    def _mostrar_avance_medida(self, avance):
        objetivo = self._medida_objetivo
        valor = objetivo * avance
        self.lbl_cifra.setText(f"{valor:.0f}" if objetivo >= 10 else f"{valor:.1f}")
        if not self.barra_dato.isHidden():
            self.barra_dato.setValue(int(min(100, valor)))

    # =======================================================
    # 🎙️ NIVEL REAL DEL MICRÓFONO PARA EL ORBE
    # =======================================================
    def _arrancar_lector_nivel(self):
        """
        Abre el lector de nivel, si el usuario lo quiere.

        Es un extra puramente visual: pase lo que pase aquí, la escucha de
        comandos no se toca. Por eso todo va envuelto y el peor final posible
        es una línea en la bitácora diciendo por qué no hubo espectro real.
        """
        if not self.config.get("Voice", "mic_reactivo"):
            return
        if getattr(self, "lector_nivel", None) is not None:
            return

        try:
            salida = getattr(getattr(getattr(self, "neural", None), "voice", None),
                             "salida_audio", None)
            if salida is not None and hasattr(salida, "ultimo_pcm"):
                lector = LectorNivelMic(config=self.config, fuente_compartida=salida)
            else:
                lector = LectorNivelMic(config=self.config)
            if not lector.arrancar():
                self.terminal_text.append(
                    f"> 🎙️ Espectro sin micrófono real: {lector.motivo}. Sigo escuchando igual."
                )
                return
            self.lector_nivel = lector
        except Exception as e:
            self.terminal_text.append(f"> 🎙️ No pude abrir el lector de nivel ({e}). Sigo escuchando igual.")
            return

        # El hilo tarda en abrir el stream, y si el driver se resiste reintenta
        # un par de veces antes de rendirse. Preguntamos cuando ya se sabe.
        QTimer.singleShot(4000, self._informar_lector_nivel)

    def _informar_lector_nivel(self):
        lector = getattr(self, "lector_nivel", None)
        if lector is None:
            return
        if lector.disponible:
            self.terminal_text.append("> 🎙️ Espectro enganchado al micrófono: el orbe se mueve con tu voz.")
        else:
            self.terminal_text.append(
                f"> 🎙️ Espectro en animación propia: {lector.motivo or 'el micrófono no se dejó abrir dos veces'}."
            )

    def _detener_lector_nivel(self):
        lector = getattr(self, "lector_nivel", None)
        self.lector_nivel = None
        if lector is not None:
            try:
                lector.detener()
            except Exception:
                pass

    def _alimentar_orbe_con_microfono(self, escuchando):
        """
        Le pasa al orbe lo que entra por el micrófono, solo mientras escucha.

        Fuera de ese estado no publicamos nada: cuando KALIX habla manda el
        karaoke (los tiempos de edge-tts) y en reposo el rótulo dice
        "micrófono en pausa", así que sería mentira que el orbe reaccionara.
        """
        lector = getattr(self, "lector_nivel", None)
        if lector is None:
            return

        lector.pausar(not escuchando)
        if not escuchando:
            return

        lectura = lector.leer()
        if lectura is None:
            return  # sin dato fresco: el widget se anima solo, como siempre

        nivel, bandas = lectura
        self.espectro.set_nivel(nivel)
        self.espectro.set_bandas(bandas)
        if hasattr(self, "mascota"):
            self.mascota.set_nivel(nivel)

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "set_bandas"):
            overlay.set_nivel(nivel)
            overlay.set_bandas(bandas)

    # =======================================================
    # 🎤 VIGILANTE DE LA VOZ (estado + karaoke)
    # =======================================================
    def _vigilar_voz(self):
        """
        Late 30 veces por segundo. Es el único sitio que decide en qué estado
        está KALIX y qué palabra le toca encenderse.
        """
        neural = getattr(self, "neural", None)
        voz = getattr(neural, "voice", None) if neural is not None else None
        if voz is None:
            return

        if bool(getattr(voz, "voz_respaldo_activa", False)) != getattr(self, "_voz_local_visible", False):
            self._refrescar_chips()

        # --- estado visual ---
        silenciado = bool(getattr(neural, "modo_silencio", False))
        reproduciendo = getattr(voz, "is_playing", False)
        estado_ia = getattr(self, "_ia_estado", "inactivo")
        if reproduciendo:
            self._set_estado_visual("hablando")
        elif estado_ia in ("pensando", "trabajando"):
            self._set_estado_visual(estado_ia)
        elif silenciado:
            self._set_estado_visual("reposo")
        else:
            self._set_estado_visual("escuchando")

        # --- interruptores que también se pueden mover por voz ---
        # Los dos cambian sin pasar por ningún botón ("modo silencio",
        # "modo estudiante"), así que se leen aquí en vez de confiar en que
        # quien los cambió se acuerde de avisar al dibujo. Ambas funciones
        # salen enseguida si nada cambió.
        self._reflejar_microfono(silenciado)
        self._reflejar_modo_estudiante(
            getattr(getattr(neural, "estudiante", None), "activo", False))

        # --- el orbe, con el micrófono de verdad mientras escucha ---
        self._alimentar_orbe_con_microfono(self._estado_visual == "escuchando")

        # --- frase nueva: arranca el karaoke ---
        speech_id = getattr(voz, "speech_id", 0)
        if reproduciendo and speech_id != self._ultimo_speech_id:
            self._ultimo_speech_id = speech_id
            self._mostrar_respuesta_kalix(
                getattr(voz, "last_speech_text", ""),
                con_karaoke=True,
                palabras=list(getattr(voz, "palabras", []) or []),
            )

        # --- avance palabra a palabra ---
        if not self._karaoke_activo:
            return

        if not reproduciendo:
            self._karaoke_activo = False
            self._pintar_texto_animado(None)   # al terminar, todo encendido
            return

        posicion = voz.posicion_ms()
        if posicion < 0:
            return

        indice = -1
        for numero, tramo in enumerate(self._karaoke_spans):
            if posicion >= tramo["inicio_ms"]:
                indice = numero
            else:
                break

        if indice != self._karaoke_indice:
            self._karaoke_indice = indice
            self._pintar_texto_animado(indice)

        # El orbe respira con las palabras: fuerte mientras suena una, bajo
        # en los silencios. Es dato real, no una animación inventada.
        if indice >= 0:
            tramo = self._karaoke_spans[indice]
            dentro = posicion <= (tramo["inicio_ms"] + tramo["duracion_ms"])
            nivel = 0.9 if dentro else 0.35
            self.espectro.set_nivel(nivel)
            if hasattr(self, "mascota"):
                self.mascota.set_nivel(nivel)
            overlay = getattr(self, "overlay", None)
            if overlay is not None and hasattr(overlay, "set_nivel"):
                overlay.set_nivel(nivel)

    def _enviar_comando_texto(self):
        """Envía lo escrito en la barra de comandos al mismo motor que la voz."""
        texto = self.command_input.text().strip()
        if not texto:
            return
        self.command_input.clear()
        self.enviar_texto(texto)

    def enviar_texto(self, texto):
        if hasattr(self, 'neural'):
            self.neural.procesar_comando_manual(texto)
        else:
            self.terminal_text.append("> ⚠️ El núcleo neural todavía no está listo.")

    # ==============================================================
    # ⚙️ MODO FANTASMA Y AUTO-ARRANQUE
    # ==============================================================
    def setup_tray_icon(self):
        """Configura el icono oculto en la bandeja de Windows."""
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))

        quit_action = QAction("Apagar KALIX", self)
        startup_action = QAction("Iniciar con Windows", self)
        startup_action.setCheckable(True)
        startup_action.setChecked(self.check_autostart())

        atajo_action = QAction("Atajo global (Ctrl+Shift+Alt+K)", self)
        atajo_action.setCheckable(True)
        atajo_action.triggered.connect(self._configurar_atajo)

        quit_action.triggered.connect(self.close_application)
        startup_action.triggered.connect(self.toggle_autostart)

        tray_menu = QMenu()
        self.accion_isla = tray_menu.addAction("Mostrar / plegar isla")
        self.accion_isla.triggered.connect(self.toggle_window)
        tray_menu.addAction(startup_action)
        tray_menu.addAction(atajo_action)
        tray_menu.aboutToShow.connect(lambda: atajo_action.setChecked(kalix_aplausos.atajo_activo()))
        tray_menu.addSeparator()
        tray_menu.addAction(quit_action)

        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()
        self.tray_icon.activated.connect(self.tray_activated)

    def _configurar_atajo(self, activar):
        try:
            kalix_aplausos.configurar_atajo(activar)
        except OSError as error:
            self.tray_icon.showMessage("Atajo global", f"No se pudo cambiar el atajo: {error}")
            return
        self.tray_icon.showMessage(
            "Atajo global (Ctrl+Shift+Alt+K)",
            "Activo. Pulsa Ctrl+Shift+Alt+K para abrir o cerrar Kalix."
            if activar else "Atajo global desactivado.",
        )

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggle_window()

    def toggle_window(self):
        if self.isla is None:
            return
        self.isla.show()
        self.isla.expand(not self.isla.opened)
        if self.isla.opened:
            self.isla.raise_()
            self.isla.activateWindow()

    def toggle_autostart(self, checked):
        key = winreg.HKEY_CURRENT_USER
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            registry_key = winreg.OpenKey(key, key_path, 0, winreg.KEY_ALL_ACCESS)
            try:
                if checked:
                    argumentos = kalix_aplausos.comando(sin_consola=True)
                    winreg.SetValueEx(registry_key, "KALIX_Core", 0, winreg.REG_SZ,
                                      subprocess.list2cmdline(argumentos))
                else:
                    try:
                        winreg.DeleteValue(registry_key, "KALIX_Core")
                    except FileNotFoundError:
                        pass
            finally:
                winreg.CloseKey(registry_key)
        except Exception as e:
            print(f">>> [ERROR REGISTRO]: {str(e)}")

    def check_autostart(self):
        key = winreg.HKEY_CURRENT_USER
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            registry_key = winreg.OpenKey(key, key_path, 0, winreg.KEY_READ)
            winreg.QueryValueEx(registry_key, "KALIX_Core")
            winreg.CloseKey(registry_key)
            return True
        except FileNotFoundError:
            return False

    def closeEvent(self, event):
        """Modificamos el cierre para que pase a Modo Fantasma en lugar de apagarse."""
        event.ignore()
        self.hide()

    def close_application(self):
        """Apaga todos los hilos de forma segura y libera el hardware."""
        if hasattr(self, 'tray_icon'):
            self.tray_icon.hide()
        if hasattr(self, 'overlay'):
            self.overlay.hide()

        self._liberar_recursos()
        os._exit(0)

    def _liberar_recursos(self):
        """
        Suelta el hardware y detiene los hilos. Lo usan tanto el apagado como
        el reinicio: si el micrófono o la cámara quedan tomados, el KALIX que
        arranca después no puede escuchar ni ver.
        """
        if getattr(self, "isla", None) is not None:
            self.isla.finalizar()
        if hasattr(self, "espacio"):
            self.espacio.cerrar()
        if hasattr(self, "mascota"):
            self.mascota.close()

        neural = getattr(self, "neural", None)
        if neural is not None:
            neural.running = False
            try:
                neural.freno_de_emergencia()
            except Exception as e:
                print(f"[KALIX] No pude completar el freno del núcleo al cerrar: {e}")

        motores = (getattr(self, "motor_macros", None),
                   getattr(getattr(self, "overlay", None), "motor_macros", None),
                   getattr(neural, "motor_macros", None))
        # Cortar los tres motores antes de esperar o cerrar otro recurso.
        for motor in motores:
            if motor is not None:
                try:
                    motor.cancelar_reproduccion()
                except Exception as e:
                    print(f"[KALIX] No pude cancelar un motor de macros: {e}")
        for motor in motores:
            if motor is not None:
                try:
                    motor.esperar_liberacion(timeout=0.5)
                    if motor.grabando:
                        motor.detener_escucha()
                except Exception as e:
                    print(f"[KALIX] No pude detener un motor de macros: {e}")

        # Primero detenemos lo que usa hardware (cámara, micrófono, altavoces)
        # para que Windows no deje esos dispositivos bloqueados tras el cierre.
        self._detener_lector_nivel()

        atajo = getattr(self, "atajo_emergencia", None)
        if atajo is not None:
            atajo.detener()  # suelta el espía global de teclado

        if hasattr(self, 'neural'):
            try:
                self.neural.centinela_activo = False
                self.neural.lector_continuo_activo = False
                if hasattr(self.neural, 'autopilot'):
                    self.neural.autopilot.detener()
                if hasattr(self.neural, 'vision'):
                    self.neural.vision.stop_camera()
                if hasattr(self.neural, 'voice'):
                    self.neural.voice.stop_audio()
                    self.neural.voice.shutdown()  # cierra el event loop del TTS
            except Exception as e:
                print(f"[KALIX] ⚠️ Error liberando hardware: {e}")

        for atributo in ('reloj', 'monitor', 'scanner', 'neural'):
            hilo = getattr(self, atributo, None)
            if hilo is not None:
                try:
                    hilo.stop()
                except Exception:
                    pass


def main(mostrar=False, animar_entrada=None, escena_inicial=None):
    app = QApplication(sys.argv)
    
    # Previene que la aplicación se cierre al esconder la última ventana (Modo Fantasma)
    app.setQuitOnLastWindowClosed(False) 
    if animar_entrada is None:
        animar_entrada = os.environ.pop("KALIX_ENTRADA_APLAUSOS", "") == "1"
    
    kalix_app = KalixWindow(modo_isla=True)
    kalix_app.iniciar_isla(mostrar, animar_entrada=animar_entrada,
                          esperar_entrada=escena_inicial is not None)

    with kalix_aplausos.recibir("mostrar") as abrir, kalix_aplausos.recibir("apagar") as apagar:
        def comprobar_aplausos():
            nonlocal escena_inicial
            if apagar.esperar():
                if escena_inicial is not None:
                    kalix_aplausos._comunicar(escena_inicial[2], enviar=True)
                    escena_inicial = None
                kalix_app.apagar_por_aplausos()
            elif escena_inicial is not None:
                proceso, lista, entrega = escena_inicial
                terminada = lista.esperar()
                estado = proceso.poll()
                if terminada or estado is not None:
                    escena_inicial = None
                    if kalix_app.isla is not None:
                        if not terminada and estado:
                            kalix_app.isla.reproducir_entrada_aplausos(
                                al_terminar=kalix_app.saludar_por_aplausos)
                        else:
                            kalix_app.isla.position()
                            kalix_app.isla.show()
                            kalix_app.isla.raise_()
                            kalix_aplausos._comunicar(entrega, enviar=True)
                            kalix_app.saludar_por_aplausos()
            elif abrir.esperar():
                if kalix_app.isla is None:
                    return
                escena = getattr(kalix_app.isla, "escena_aplausos", None)
                escena_visible = escena is not None and escena.isVisible()
                if not kalix_app.isla.isVisible() and not escena_visible:
                    kalix_app.isla.reproducir_entrada_aplausos(
                        al_terminar=kalix_app.saludar_por_aplausos)
                elif kalix_app.isla.isVisible():
                    kalix_app.isla.show()
                    kalix_app.isla.expand(True)
                    kalix_app.isla.raise_()

        reloj_aplausos = QTimer(app)
        reloj_aplausos.timeout.connect(comprobar_aplausos)
        reloj_aplausos.start(45)
        return app.exec()


if __name__ == "__main__":
    sys.exit(main())
