import sys
import os  # <--- IMPORTANTE PARA EL REINICIO REAL
import subprocess  # <--- NUEVO: Para relanzar KALIX desde el Panel de Control
import re          # <--- NUEVO: Para sacar la cifra de una respuesta
from html import escape as html_escape  # el texto de KALIX se pinta como HTML
import winreg # <--- NUEVO: Para el auto-arranque en Windows
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QFrame, QTextEdit, QLineEdit,
    QProgressBar, QGraphicsOpacityEffect,
    QSystemTrayIcon, QMenu, QPushButton # <--- NUEVO: Para el Modo Fantasma
)
from PyQt6.QtGui import (
    QAction, QPixmap, QPainter, QColor, QRadialGradient,
    QShortcut, QKeySequence
)
from PyQt6.QtCore import (
    Qt, QTimer, QRect, QPropertyAnimation, QEasingCurve, QVariantAnimation, pyqtSignal
)
import qdarktheme
import threading  # <--- ¡AQUÍ ESTÁ LA SOLUCIÓN!

from kalix_widgets import DynamicWidget
from kalix_espectro import EspectroWidget, AnilloMini
from kalix_audio_nivel import LectorNivelMic
import kalix_aplausos
from kalix_hotkeys import AtajoDeEmergencia
from kalix_iconos import BotonIcono
import kalix_paletas
from config_manager import ConfigManager
from kalix_heart import SystemMonitor
from kalix_neural import NeuralThread, Estado
from kalix_scan_ip import NetworkScanner
from kalix_settings import SettingsWindow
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


class FondoWidget(QWidget):
    """
    Lienzo de la ventana principal: pinta el papel tapiz de KALIX.

    Antes el fondo se ponía con `border-image` en una hoja de estilos. Eso
    fallaba por dos motivos:

      1. `border-image` estira la imagen hasta deformarla (una foto 16:9
         metida a la fuerza en la ventana).
      2. Los hijos (el QSplitter y los paneles) heredaban el fondo OPACO de
         qdarktheme -- `QWidget { background: rgba(32,33,36,1) }` -- y tapaban
         la imagen entera. Solo quedaba visible el marco de 10px de margen,
         que es exactamente el "solo se ven los bordes" que se reportaba.

    Pintando aquí, la imagen queda por debajo de todo, recortada al estilo
    "cover" (llena la ventana sin deformarse) y los paneles translúcidos la
    dejan ver según el deslizador de Transparencia de Paneles.
    """

    redimensionado = pyqtSignal()

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        self.redimensionado.emit()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap_original = QPixmap()
        self._pixmap_escalado = QPixmap()
        self._opacidad = 1.0
        self._tinte = None
        self._color_lienzo = QColor("#0f1022")

    def set_color_lienzo(self, color):
        self._color_lienzo = QColor(color)
        self.update()

    def set_opacidad(self, valor):
        """1.0 = foto a plena luz, 0.34 = atenuada, 0.0 = sin foto."""
        try:
            self._opacidad = max(0.0, min(1.0, float(valor)))
        except (TypeError, ValueError):
            self._opacidad = 1.0
        self.update()

    def set_tinte(self, color_hex):
        """
        Velo de color según el estado: cian cuando escucha, malva cuando habla.
        Se pinta aquí y no como widget aparte para no pelearse con el orden de
        apilado ni robar clics.
        """
        self._tinte = QColor(color_hex) if color_hex else None
        self.update()

    def set_imagen(self, ruta):
        """Carga (o quita, si la ruta viene vacía) la imagen de fondo."""
        self._pixmap_escalado = QPixmap()

        if not ruta:
            self._pixmap_original = QPixmap()
            self.update()
            return True

        if not os.path.exists(ruta):
            print(f"[KALIX GUI] ⚠️ La imagen de fondo ya no existe: {ruta}")
            self._pixmap_original = QPixmap()
            self.update()
            return False

        pixmap = QPixmap(ruta)
        if pixmap.isNull():
            print(f"[KALIX GUI] ⚠️ No pude leer la imagen de fondo: {ruta}")
            self._pixmap_original = QPixmap()
            self.update()
            return False

        self._pixmap_original = pixmap
        self.update()
        return True

    def tiene_imagen(self):
        return not self._pixmap_original.isNull()

    def paintEvent(self, event):
        super().paintEvent(event)   # el color de lienzo de la paleta

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), self._color_lienzo)

        if not self._pixmap_original.isNull() and self._opacidad > 0.01:
            # El reescalado es caro (las fotos suelen ser de varios miles de px),
            # así que se cachea y solo se rehace cuando cambia el tamaño.
            if self._pixmap_escalado.size() != self.size():
                self._pixmap_escalado = self._pixmap_original.scaled(
                    self.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
            painter.setOpacity(self._opacidad)
            x = (self.width() - self._pixmap_escalado.width()) // 2
            y = (self.height() - self._pixmap_escalado.height()) // 2
            painter.drawPixmap(x, y, self._pixmap_escalado)
            painter.setOpacity(1.0)

        if self._tinte is not None:
            velo = QRadialGradient(self.width() / 2, self.height() * 0.55,
                                   max(self.width(), self.height()) * 0.75)
            centro = QColor(self._tinte)
            centro.setAlphaF(0.20)
            borde = QColor(self._tinte)
            borde.setAlphaF(0.0)
            velo.setColorAt(0.0, centro)
            velo.setColorAt(1.0, borde)
            painter.fillRect(self.rect(), velo)

        painter.end()


class KalixWindow(QMainWindow):
    # El atajo global llega en el hilo de pynput. Tocar un widget de Qt
    # desde ahí revienta la aplicación, así que la pulsación se reenvía por
    # señal y se atiende en el hilo de la interfaz, que es donde se puede.
    freno_signal = pyqtSignal()
    apagado_signal = pyqtSignal()

    def __init__(self, modo_isla=False):
        super().__init__()
        self.modo_isla = modo_isla
        self.isla = None
        self._ultima_orden_isla = None
        self._metricas_isla = None
        self.config = ConfigManager()
        self._preparar_materia()
        self._setup_window()
        self._apply_theme()
        
        # --- INSTANCIA DEL OVERLAY (MISMO PROCESO QT) ---
        self.overlay = KalixOverlay(config=self.config)
        self.overlay.accion_signal.connect(self._manejar_accion_overlay)
        if not modo_isla and self.config.get("Overlay", "show_on_startup"):
            self.overlay.show()

        self._build_ui()
        self.espectro.set_movimiento(self.config.get("GUI", "movimiento") != "quieto")
        self._apply_custom_styles()
        self._crear_mascota()
        self.setup_tray_icon()
        
        self._start_heartbeat()
        self._start_network_scanner()
        self._start_neural_engine()
        self.motor_macros = MacroEngine()
        self._start_scheduler()
        self._arrancar_atajo_de_emergencia()
        self._montar_atajos_de_ventana()

        # =======================================================
        # <--- NUEVO: PRUEBA DE WIDGET AL INICIAR EL SISTEMA --->
        # =======================================================
        if not modo_isla:
            self.show_dynamic_widget("Tu espacio está listo",
                                     "Elige por dónde empezar. Mimo puede acompañarte en el escritorio.", "✦", 4000)

    def _preparar_materia(self):
        """Migra la identidad una vez y conserva una copia de la anterior."""
        if self.config.get("GUI", "materia_version", 0) >= 1:
            return
        anterior = {k: self.config.get("GUI", k) for k in (
            "paleta", "espectro_forma", "espectro_tam", "fondo_modo", "opacity")}
        self.config.set_many({"GUI": {"materia_version": 1, "apariencia_anterior": anterior,
                                      "paleta": "nacar", "espectro_forma": "enjambre",
                                      "espectro_tam": 220, "fondo_modo": "solido", "opacity": 1.0}})

    def _crear_mascota(self):
        self.mascota = MascotaEscritorio(self.config)
        self.mascota.abrir_solicitado.connect(self.mostrar_ventana)
        self.mascota.ocultar_solicitado.connect(lambda: self.establecer_mascota_visible(False))
        self.mascota.mostrar_solicitado.connect(lambda: self.establecer_mascota_visible(True))
        self.mascota.microfono_solicitado.connect(lambda: self._alternar_microfono(desde="la mascota"))
        self.mascota.contexto_solicitado.connect(self._abrir_contexto_desde_mascota)
        self.mascota.posicion_cambiada.connect(self._guardar_posicion_mascota)
        self.destroyed.connect(self.mascota.deleteLater)
        self.establecer_mascota_visible(bool(self.config.get("Mascota", "visible")), guardar=False)

    def mostrar_ventana(self):
        if self.modo_isla:
            self.isla.abrir_espacio()
            return
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _abrir_contexto_desde_mascota(self):
        self.espacio.traer_portapapeles()
        if self.modo_isla:
            self.isla.abrir("Contexto")
        else:
            self.espacio.flotar_contexto()

    def _guardar_posicion_mascota(self, x, y):
        if not self.config.set("Mascota", "posicion", [x, y]):
            self.terminal_text.append("> No pude guardar la posición de la mascota.")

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
        if not self.modo_isla or not self.mascota.isWindow():
            self.mascota.setVisible(visible)
        if self.modo_isla and self.isla is not None:
            self.isla.reflejar_mimo(visible)
        self.espacio.reflejar_mascota(visible)
        accion = getattr(self, "accion_mascota", None)
        if accion:
            accion.blockSignals(True)
            accion.setChecked(visible)
            accion.blockSignals(False)

    def elegir_paleta(self, nombre):
        if nombre not in ("nacar", "glaciar"):
            return
        if not self.config.set("GUI", "paleta", nombre):
            self.terminal_text.append("> No pude guardar la paleta; se aplica durante esta sesión.")
        self.paleta = kalix_paletas.obtener(nombre)
        self._apply_theme()
        self._aplicar_paleta()
        self.overlay.aplicar_paleta_nueva(self.paleta)

    # ==============================================================
    # ⌨️ ATAJOS DE LA VENTANA (F1 · F2 · F3)
    # ==============================================================
    #: (tecla, acción del HUD, nombre corto para la tarjeta «Atajos»).
    #
    # Estas tres teclas llevaban tiempo PINTADAS en dos sitios -la tarjeta
    # «Atajos» de la ventana y las filas del HUD- y no existían: no había un
    # solo QShortcut en el proyecto. Peor todavía, las dos listas no decían
    # lo mismo (la ventana prometía F1=HUD y F2=Apariencia; el HUD,
    # F1=Estudiante y F2=Captura), así que el usuario no podía ni saber cuál
    # de las dos versiones era la buena.
    #
    # Gana la del HUD: allí cada tecla está escrita al lado de la acción que
    # dispara, y son las tres cosas que se piden "ahora mismo". La tarjeta de
    # la ventana se corrige para decir lo mismo.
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
        if self.modo_isla:
            self.isla.abrir("Voz y gestos")
            return
        if self.overlay.isVisible():
            self.overlay.hide()
        else:
            self.overlay.show()

    def _setup_window(self):
        self.setWindowTitle("Kalix · Tu espacio")
        self.resize(self.config.get("GUI", "window_width") or 1000, self.config.get("GUI", "window_height") or 600)
        self.setWindowOpacity(self.config.get("GUI", "opacity") or 0.95)

    def setWindowOpacity(self, value):
        super().setWindowOpacity(value)
        if self.modo_isla and self.isla is not None:
            self.isla.actualizar_opacidad()

    def _apply_theme(self):
        p = kalix_paletas.obtener(self.config.get("GUI", "paleta"))
        tema = ("light" if p["clara"] else "dark") if "clara" in p else self.config.get("GUI", "theme")
        qdarktheme.setup_theme(tema or "dark")

    def _apply_custom_styles(self):
        """Papel tapiz y su atenuación, según lo elegido en el Panel de Control."""
        ruta = self.config.get("GUI", "bg_image") or ""
        modo = self.config.get("GUI", "fondo_modo") or "tenue"
        self.central_widget.set_opacidad({"foto": 1.0, "tenue": 0.55, "solido": 0.0}.get(modo, 1.0))
        if not self.central_widget.set_imagen(ruta) and ruta:
            # El archivo se movió o se borró: mejor decirlo que quedarse en negro
            self.terminal_text.append(
                f"> ⚠️ No pude cargar la imagen de fondo ({ruta}). Elige otra en el Motor de Theming."
            )

    # =======================================================
    # 🏗️ CONSTRUCCIÓN DE LA INTERFAZ
    # =======================================================
    def _build_ui(self):
        """
        La ventana se arma en tres columnas sobre el papel tapiz:

            riel de iconos · escena (orbe + conversación) · tarjetas de estado

        La bitácora no ocupa columna: vive en un cajón que sale del primer
        icono, igual que el HUD. Todo lo que se pinta con color sale de la
        paleta elegida; nada de colores sueltos en el código.
        """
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

        self.central_widget = FondoWidget()
        self.central_widget.setObjectName("CentralWidget")
        self.setCentralWidget(self.central_widget)

        self.main_layout = QVBoxLayout(self.central_widget)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.setSpacing(0)

        # ---------- barra de título ----------
        self.barra_titulo = QFrame()
        self.barra_titulo.setObjectName("BarraTitulo")
        barra = QHBoxLayout(self.barra_titulo)
        barra.setContentsMargins(13, 7, 13, 7)
        barra.setSpacing(9)

        self.lbl_marca = QLabel("KALIX")
        self.chip_estado = QLabel("● REPOSO")
        self.chip_modelo = QLabel("—")
        self.chip_voz = QLabel("—")
        # Solo aparece cuando hay algo esperando turno. El núcleo emitía el
        # estado de cada comando desde que existe la cola y no lo escuchaba
        # nadie: se podían apilar cinco órdenes sin ninguna señal de ello.
        self.chip_cola = QLabel("")
        self.chip_cola.setVisible(False)
        for widget in (self.lbl_marca, self.chip_estado, self.chip_modelo,
                       self.chip_voz, self.chip_cola):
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

        # --- riel de iconos ---
        self.riel = QFrame()
        self.riel.setObjectName("Riel")
        self.riel.setFixedWidth(52)
        riel_v = QVBoxLayout(self.riel)
        riel_v.setContentsMargins(0, 9, 0, 9)
        riel_v.setSpacing(6)
        riel_v.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        self.btn_cajon = self._crear_icono("bitacora", "Bitácora — historial de KALIX", self.alternar_cajon)
        self.btn_hud = self._crear_icono("hud", "Mostrar / ocultar el HUD de macros", self.toggle_hud)
        self.btn_settings = self._crear_icono("tema", "Apariencia y Panel de Control", self._open_settings)
        self.btn_descargas = self._crear_icono("descargas", "Abrir la carpeta de descargas", self._abrir_carpeta_descargas)
        for boton in (self.btn_cajon, self.btn_hud, self.btn_settings, self.btn_descargas):
            riel_v.addWidget(boton, alignment=Qt.AlignmentFlag.AlignHCenter)

        riel_v.addStretch()
        self.anillo_cpu = AnilloMini("CPU", "senal", self.paleta)
        self.anillo_ram = AnilloMini("RAM", "segundo", self.paleta)
        riel_v.addWidget(self.anillo_cpu, alignment=Qt.AlignmentFlag.AlignHCenter)
        riel_v.addWidget(self.anillo_ram, alignment=Qt.AlignmentFlag.AlignHCenter)
        # El riel anterior conserva los controles y los vitales para el HUD;
        # la navegación de Materia tiene nombres y recorridos propios.
        self.riel.setParent(self.central_widget)
        self.riel.hide()

        # --- escena central ---
        self.escena = QFrame()
        self.escena.setObjectName("Escena")
        escena_v = QVBoxLayout(self.escena)
        escena_v.setContentsMargins(self._aire + 3, self._aire + 3, self._aire + 3, self._aire + 3)
        escena_v.setSpacing(self._aire)

        self.widgets_layout = QVBoxLayout()   # aquí aterrizan los DynamicWidget
        self.widgets_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        escena_v.addLayout(self.widgets_layout)

        presencia = QHBoxLayout()
        presencia.setSpacing(24)
        self.lbl_invitacion = QLabel("Una pregunta.\nUn pequeño avance.\nAlgo que terminar.")
        self.lbl_invitacion.setWordWrap(True)
        presencia.addWidget(self.lbl_invitacion, 1)
        self.espectro = EspectroWidget(
            paleta=self.paleta,
            forma=self.config.get("GUI", "espectro_forma") or "aro",
            tam=self.config.get("GUI", "espectro_tam") or 150,
            escala=0.48 if self.modo_isla else 1.0,
        )
        self.lbl_estado_orbe = QLabel("EN REPOSO")
        self.lbl_estado_orbe.setAlignment(Qt.AlignmentFlag.AlignLeft)
        if self.modo_isla:
            from disenos.isla.tema import BarrasVivas, PulsoEstado, TarjetaLuz
            escena_v.setContentsMargins(2, 0, 2, 4)
            escena_v.setSpacing(10)
            self.hero_presencia = TarjetaLuz("#5eb6ff", intensidad=0.78, radio=18)
            self.hero_presencia.setObjectName("HeroPresenciaIsla")
            hero_h = QHBoxLayout(self.hero_presencia)
            hero_h.setContentsMargins(14, 12, 16, 12)
            hero_h.setSpacing(14)
            hero_h.addWidget(self.espectro, 0, Qt.AlignmentFlag.AlignVCenter)
            self.titulo_presencia = QLabel()
            self.titulo_presencia.setProperty("papel", "tituloIsla")
            self.titulo_presencia.setStyleSheet("font-size: 19px; font-weight: 700; color: #ffffff; background: transparent;")
            self.pulso_presencia = PulsoEstado("EN VIVO", "#5eb6ff")
            fila_tit = QHBoxLayout()
            fila_tit.setSpacing(8)
            fila_tit.addWidget(self.titulo_presencia)
            fila_tit.addWidget(self.pulso_presencia)
            fila_tit.addStretch(1)
            estado = QVBoxLayout()
            estado.setSpacing(4)
            estado.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            estado.addLayout(fila_tit)
            estado.addWidget(self.lbl_estado_orbe)
            hero_h.addLayout(estado, 1)
            self.barras_presencia = BarrasVivas("#5eb6ff")
            hero_h.addWidget(self.barras_presencia, 0, Qt.AlignmentFlag.AlignVCenter)
            escena_v.addWidget(self.hero_presencia)
        else:
            presencia.addWidget(self.espectro)
            escena_v.addLayout(presencia)
            escena_v.addWidget(self.lbl_estado_orbe)
            escena_v.addStretch(1)

        # tarjetas de conversación
        self.tarjeta_tu, self.lbl_tu_quien, self.lbl_tu = self._crear_tarjeta("TÚ")
        self.tarjeta_kalix, self.lbl_kalix_quien, self.lbl_kalix = self._crear_tarjeta("KALIX")

        # fila del dato medido (la que anima el "pulso")
        self.fila_medida = QWidget()
        # Los QWidget pelados heredan el fondo OPACO del tema oscuro y dibujan
        # una caja sobre el cristal. Hay que declararlos transparentes.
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
        # Cuando la cifra no es un porcentaje la barra se esconde; este muelle
        # se queda con el hueco para que el número no se estire por el panel.
        medida.addStretch(0)
        self.fila_medida.setVisible(False)
        self.tarjeta_kalix.layout().addWidget(self.fila_medida)

        escena_v.addWidget(self.tarjeta_tu)
        escena_v.addWidget(self.tarjeta_kalix)

        # barra de comando
        fila_comando = QHBoxLayout()
        fila_comando.setSpacing(8)
        self.btn_micro = BotonIcono("microfono", "Silenciar / reactivar el micrófono",
                                    self.paleta["senal"], 30)
        self.btn_micro.setObjectName("BotonMicro")
        # Con lambda y no directo: clicked() emite un booleano (el estado
        # "checked" del botón) y Qt se lo pasaría al primer parámetro, así
        # que la bitácora acabaría diciendo "silenciado desde False".
        self.btn_micro.clicked.connect(lambda: self._alternar_microfono())
        self.command_input = QLineEdit()
        self.command_input.setPlaceholderText("Dile algo a KALIX...")
        if self.modo_isla:
            self.command_input.setPlaceholderText("Pregúntale o pídele algo a Kalix…")
            self.command_input.setAccessibleName("Mensaje para Kalix")
        self.command_input.returnPressed.connect(self._enviar_comando_texto)
        self.btn_send_command = BotonIcono("enviar", "Enviar comando de texto a KALIX",
                                           self.paleta["lienzo"], 30)
        self.btn_send_command.setObjectName("BotonEnviar")
        self.btn_send_command.clicked.connect(self._enviar_comando_texto)
        if self.modo_isla:
            self.capsula_comando = QFrame()
            self.capsula_comando.setObjectName("CapsulaComando")
            cap_l = QHBoxLayout(self.capsula_comando)
            cap_l.setContentsMargins(6, 5, 6, 5)
            cap_l.setSpacing(8)
            cap_l.addWidget(self.btn_micro)
            cap_l.addWidget(self.command_input, 1)
            cap_l.addWidget(self.btn_send_command)
            escena_v.addWidget(self.capsula_comando)
        else:
            fila_comando.addWidget(self.btn_micro)
            fila_comando.addWidget(self.command_input, 1)
            fila_comando.addWidget(self.btn_send_command)
            escena_v.addLayout(fila_comando)


        # --- columna de tarjetas de estado ---
        self.costado = QWidget()
        self.costado.setStyleSheet("background: transparent;")
        self.costado.setFixedWidth(196)
        costado_v = QVBoxLayout(self.costado)
        costado_v.setContentsMargins(0, 0, 0, 0)
        costado_v.setSpacing(self._aire)

        self.mini_maquina, self.val_maquina = self._crear_mini(
            "Máquina", [("cpu", "CPU"), ("ram", "RAM"), ("disco", "Disco")]
        )
        self.mini_red, self.val_red = self._crear_mini(
            "Red", [("wifi", "Wi-Fi"), ("ip", "Mi IP"), ("equipos", "Equipos")]
        )
        # La tarjeta se construye desde ATAJOS_VENTANA, que es también de
        # donde salen los QShortcut de verdad: así no puede volver a
        # prometer una tecla que no existe ni contradecir al HUD.
        self.mini_atajos, self.val_atajos = self._crear_mini(
            "Atajos", [(accion, nombre) for _, accion, nombre in self.ATAJOS_VENTANA]
        )
        for tecla, accion, _ in self.ATAJOS_VENTANA:
            self.val_atajos[accion].setText(tecla)
        self.mini_atajos.setToolTip(
            "Funcionan con KALIX en primer plano (la ventana o el HUD).\n"
            "El freno de emergencia sí es global: mira la bitácora al arrancar."
        )

        for tarjeta in (self.mini_maquina, self.mini_red, self.mini_atajos):
            costado_v.addWidget(tarjeta)
        costado_v.addStretch()
        self.costado.setParent(self.central_widget)
        self.costado.hide()

        self.espacio = EspacioKalix(self)
        self.cuerpo.addWidget(self.espacio, 1)

        self.main_layout.addLayout(self.cuerpo)

        # ---------- cajón de la bitácora ----------
        # No va en el layout: flota por encima de la escena, como el HUD.
        self.cajon = PanelBitacora(self.paleta, self.central_widget, en_isla=self.modo_isla)
        self.cajon.cerrar_solicitado.connect(self.alternar_cajon)
        self.lbl_cajon = self.cajon.titulo
        self.btn_cerrar_cajon = self.cajon.cerrar
        # Conserva el punto de entrada de todos los módulos que registran actividad.
        self.terminal_text = self.cajon.registro

        self.cajon.setVisible(False)
        self._cajon_abierto = False
        self._anim_cajon = QPropertyAnimation(self.cajon, b"geometry", self)
        self._anim_cajon.setDuration(240)
        self._anim_cajon.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim_cajon.finished.connect(self._terminar_animacion_bitacora)
        if not self.modo_isla:
            self.central_widget.redimensionado.connect(self._ajustar_cajon)
        self.atajo_cerrar_bitacora = QShortcut(QKeySequence("Esc"), self.cajon)
        self.atajo_cerrar_bitacora.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.atajo_cerrar_bitacora.activated.connect(self.alternar_cajon)

        self._aplicar_paleta()

    # -------------------------------------------------------
    # piezas reutilizables
    # -------------------------------------------------------
    def _crear_icono(self, nombre, tooltip, accion):
        """Icono del riel. Va dibujado, no escrito: ver kalix_iconos."""
        boton = BotonIcono(nombre, tooltip, self.paleta["texto_tenue_solido"], 32)
        boton.setObjectName("IconoRiel")
        boton.clicked.connect(accion)
        return boton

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
        caja = QVBoxLayout(marco)
        caja.setContentsMargins(12, 9, 12, 10)
        caja.setSpacing(4)

        lbl_quien = QLabel(quien)
        lbl_quien.setProperty("clase", "quien")
        caja.addWidget(lbl_quien)

        lbl_texto = QLabel("")
        lbl_texto.setWordWrap(True)
        lbl_texto.setTextFormat(Qt.TextFormat.RichText)
        lbl_texto.setProperty("clase", "dicho")
        caja.addWidget(lbl_texto)

        marco.setVisible(False)
        return marco, lbl_quien, lbl_texto

    # =======================================================
    # 🎨 PALETA
    # =======================================================
    def _aplicar_paleta(self):
        """
        Viste toda la interfaz con la paleta elegida.

        REGLA IMPORTANTE: cada selector lleva el nombre del objeto
        (QFrame#Escena, no QFrame). En Qt, QLabel HEREDA de QFrame, así que
        una regla suelta para QFrame le pinta un borde y un fondo a cada
        etiqueta que haya dentro del panel. Eso llenaba la ventana de cajitas.
        """
        p = self.paleta
        alfa = self.config.get("GUI", "panel_alpha")
        alfa = 0.62 if alfa is None else float(alfa)
        vidrio = kalix_paletas.vidrio_rgba(p, alfa)
        vidrio_alto = kalix_paletas.vidrio_rgba(p, min(1.0, alfa + 0.10))
        filo = "rgba(255, 255, 255, 0.10)"
        senal, segundo = p["senal"], p["segundo"]
        for clave, boton_paleta in self.botones_paleta:
            boton_paleta.setChecked(self.config.get("GUI", "paleta") == clave)
            boton_paleta.setStyleSheet(
                f"QPushButton {{ color: {p['texto']}; background: transparent; border: 1px solid {p.get('borde', segundo)};"
                f" border-radius: 10px; padding: 4px 12px; font-size: 10px; }}"
                f"QPushButton:checked {{ background: {p['superficie']}; color: {senal}; }}")
        texto, tenue = p["texto"], p["texto_tenue"]
        compacta = self._aire <= 7
        radio = 12
        cuerpo = 12 if compacta else 13
        ui = "'Segoe UI Variable Text', 'Segoe UI', sans-serif"
        mono = "Consolas, 'Cascadia Mono', monospace"

        self.central_widget.setStyleSheet(f"#CentralWidget {{ background: {p['lienzo']}; }}")
        self.central_widget.set_color_lienzo(p["lienzo"])

        # ---------- barra de título ----------
        self.barra_titulo.setStyleSheet(f"""
            QFrame#BarraTitulo {{
                background: {kalix_paletas.rgba(p['lienzo'], 0.55)};
                border: none;
                border-bottom: 1px solid rgba(255,255,255,0.07);
            }}
        """)
        self.lbl_marca.setStyleSheet(
            f"color: {texto}; font-family: {ui}; font-size: 13px;"
            f" font-weight: 600; letter-spacing: 3px; background: transparent;"
        )
        estilo_chip = f"""
            QLabel {{
                color: {tenue};
                font-family: {mono};
                font-size: 9px;
                letter-spacing: 1px;
                border: 1px solid {filo};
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

        # ---------- paneles de cristal ----------
        for nombre, marco in (("Riel", self.riel), ("Escena", self.escena)):
            marco.setStyleSheet(f"""
                QFrame#{nombre} {{
                    background: {vidrio};
                    border: 1px solid {filo};
                    border-radius: {radio}px;
                }}
            """)

        # ---------- iconos del riel ----------
        self._estilo_icono = f"""
            QPushButton#IconoRiel {{
                background: rgba(255,255,255,0.05);
                border: 1px solid transparent;
                border-radius: 9px;
            }}
            QPushButton#IconoRiel:hover {{ background: rgba(255,255,255,0.12); }}
        """
        self._estilo_icono_activo = f"""
            QPushButton#IconoRiel {{
                background: {kalix_paletas.rgba(senal, 0.16)};
                border: 1px solid {kalix_paletas.rgba(senal, 0.40)};
                border-radius: 9px;
            }}
        """
        for boton in (self.btn_cajon, self.btn_hud, self.btn_settings, self.btn_descargas):
            boton.setStyleSheet(self._estilo_icono)
            boton.set_color(p["texto_tenue_solido"])
        if getattr(self, "_cajon_abierto", False):
            self.btn_cajon.setStyleSheet(self._estilo_icono_activo)
            self.btn_cajon.set_color(senal)

        self.anillo_cpu.set_paleta(p)
        self.anillo_ram.set_paleta(p)
        self.espectro.set_paleta(p)
        self.lbl_invitacion.setStyleSheet(
            f"color: {texto}; font-family: Georgia; font-size: 28px; line-height: 1.4; background: transparent;")

        self.lbl_estado_orbe.setStyleSheet(
            f"color: {tenue}; font-family: {mono}; font-size: 9px;"
            f" letter-spacing: 4px; background: transparent; border: none;"
        )

        # ---------- tarjetas ----------
        estilo_tarjeta = f"""
            QFrame#Tarjeta {{
                background: {vidrio_alto};
                border: 1px solid {filo};
                border-radius: {radio}px;
            }}
        """
        estilo_mini = f"""
            QFrame#Mini {{
                background: {vidrio};
                border: 1px solid {filo};
                border-radius: {radio}px;
            }}
        """
        self.tarjeta_tu.setStyleSheet(estilo_tarjeta)
        self.tarjeta_kalix.setStyleSheet(estilo_tarjeta)
        for tarjeta in (self.mini_maquina, self.mini_red, self.mini_atajos):
            tarjeta.setStyleSheet(estilo_mini)

        estilo_quien = (
            "QLabel {{ color: {color}; font-family: " + mono + "; font-size: 8px;"
            " letter-spacing: 3px; background: transparent; border: none; }}"
        )
        self.lbl_tu_quien.setStyleSheet(estilo_quien.format(color=tenue))
        self.lbl_kalix_quien.setStyleSheet(estilo_quien.format(color=senal))
        self.lbl_tu.setStyleSheet(
            f"color: {tenue}; font-family: {ui}; font-size: {cuerpo}px;"
            f" background: transparent; border: none;"
        )
        self.lbl_kalix.setStyleSheet(
            f"color: {texto}; font-family: {ui}; font-size: {cuerpo + 1}px;"
            f" background: transparent; border: none;"
        )

        self.lbl_cifra.setStyleSheet(
            f"color: {texto}; font-family: {mono}; font-size: 19px;"
            f" background: transparent; border: none;"
        )
        self.lbl_unidad.setStyleSheet(
            f"color: {tenue}; font-family: {ui}; font-size: 10px;"
            f" background: transparent; border: none;"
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

        # ---------- filas de las tarjetas de estado ----------
        for tarjeta in (self.mini_maquina, self.mini_red, self.mini_atajos):
            for etiqueta in tarjeta.findChildren(QLabel):
                clase = etiqueta.property("clase")
                if clase == "titulo_mini":
                    etiqueta.setStyleSheet(
                        f"color: {tenue}; font-family: {mono}; font-size: 8px;"
                        f" letter-spacing: 3px; background: transparent; border: none;"
                    )
                elif clase == "clave":
                    etiqueta.setStyleSheet(
                        f"color: {tenue}; font-family: {ui}; font-size: {cuerpo - 1}px;"
                        f" background: transparent; border: none;"
                    )
                elif clase == "valor":
                    etiqueta.setStyleSheet(
                        f"color: {texto}; font-family: {mono}; font-size: {cuerpo - 1}px;"
                        f" background: transparent; border: none;"
                    )

        # ---------- barra de comando ----------
        # El botón del micrófono lo viste _reflejar_microfono(), que además
        # sabe si está silenciado. Aquí solo se invalida el color cacheado
        # para que la paleta nueva entre: si se pintara a mano con 'senal',
        # un micrófono silenciado volvería a verse activo al cambiar de tema.
        silenciado = bool(getattr(self, "_micro_pintado", False))
        self._micro_pintado = None
        self._reflejar_microfono(silenciado)
        if self.modo_isla:
            self.central_widget.setStyleSheet("#CentralWidget { background: transparent; border: none; }")
            self.central_widget.set_color_lienzo("#08080a")
            self.barra_titulo.setStyleSheet("QFrame#BarraTitulo { background: transparent; border: none; }")
            self.escena.setStyleSheet("QFrame#Escena { background: transparent; border: none; }")
            estilo_tarjeta_isla = (
                "QFrame#Tarjeta { background: #121218; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 12px; }"
            )
            estilo_mini_isla = (
                "QFrame#Mini { background: #121218; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 12px; }"
            )
            self.tarjeta_tu.setStyleSheet(estilo_tarjeta_isla)
            self.tarjeta_kalix.setStyleSheet(estilo_tarjeta_isla)
            for tarjeta in (self.mini_maquina, self.mini_red, self.mini_atajos):
                tarjeta.setStyleSheet(estilo_mini_isla)
            if hasattr(self, "capsula_comando"):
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
        else:
            self.btn_send_command.setStyleSheet(f"""
                QPushButton#BotonEnviar {{
                    background: {senal};
                    border: none;
                    border-radius: 9px;
                }}
                QPushButton#BotonEnviar:hover {{ background: {segundo}; }}
            """)
            self.btn_send_command.set_color(p["lienzo"])
            self.command_input.setStyleSheet(f"""
                QLineEdit {{
                    background: rgba(0,0,0,0.30);
                    color: {texto};
                    border: 1px solid {filo};
                    border-radius: 15px;
                    padding: 7px 14px;
                    font-family: {ui};
                    font-size: {cuerpo}px;
                    selection-background-color: {kalix_paletas.rgba(senal, 0.35)};
                }}
                QLineEdit:focus {{ border-color: {kalix_paletas.rgba(senal, 0.55)}; }}
            """)

        # ---------- cajón de la bitácora ----------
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
            # Superficie editorial continua, sin la caja de cristal del orbe.
            self.escena.setStyleSheet("QFrame#Escena { background: transparent; border: none; }")
            if self.modo_isla:
                self.escena.setStyleSheet("QFrame#Escena { background: transparent; border: none; }")
                self.lbl_estado_orbe.setStyleSheet("color:#9a9aa7; font-size:11px; background:transparent;")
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
        # Hexadecimal, no "rgba(...)": este color también se mezcla más abajo.
        color = {
            "reposo": p["texto_tenue_solido"],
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
        self.lbl_estado_orbe.setText({
            "reposo": "MICRÓFONO EN PAUSA",
            "escuchando": "ESCUCHANDO · PUEDES HABLAR",
            "hablando": "HABLANDO",
            "pensando": (detalle.upper() if detalle else "PENSANDO RESPUESTA"),
            "trabajando": (detalle.upper() if detalle else "TRABAJANDO EN SEGUNDO PLANO"),
        }.get(estado, estado.upper()))
        if self.modo_isla:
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
            if hasattr(self, "hero_presencia"):
                self.hero_presencia.set_acento(acento_isla, intensidad=0.52 if estado == "reposo" else 0.82)
            if hasattr(self, "pulso_presencia"):
                tag = {
                    "reposo": "EN PAUSA",
                    "escuchando": "EN VIVO",
                    "hablando": "HABLANDO",
                    "pensando": "PENSANDO",
                    "trabajando": "TRABAJANDO",
                }.get(estado, "EN VIVO")
                self.pulso_presencia.configurar(tag, acento_isla, vivo=estado != "reposo")
            if hasattr(self, "barras_presencia"):
                nivel_barras = {
                    "hablando": 0.85,
                    "trabajando": 0.90,
                    "pensando": 0.65,
                }.get(estado, 0.55)
                self.barras_presencia.configurar(acento_isla, activo=estado != "reposo", nivel=nivel_barras)

    def _set_estado_visual(self, estado):
        """Un único sitio decide el estado: chip, orbe, rótulo y tinte del fondo."""
        if estado == self._estado_visual:
            return
        self._estado_visual = estado
        self._reflejar_actividad_isla()
        self.espectro.set_estado(estado)
        self._pintar_chip_estado()
        mascota = getattr(self, "mascota", None)
        if mascota is not None:
            mascota.set_estado(estado)

        # El HUD flotante habla el mismo idioma de estados que la ventana.
        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "set_estado"):
            try:
                overlay.set_estado(estado, getattr(self, "_ia_detalle", ""))
            except TypeError:
                overlay.set_estado(estado)

        # Al dejar de escuchar, el reparto por frecuencia del micrófono se
        # corta en seco. Si no, seguiría mandando sobre el dibujo casi medio
        # segundo más y se comería el arranque de la voz de KALIX.
        if estado != "escuchando":
            self.espectro.set_bandas(None)
            if overlay is not None and hasattr(overlay, "set_bandas"):
                overlay.set_bandas(None)

        if not self.modo_isla and self.config.get("GUI", "tinte_estado"):
            color = {
                "reposo": None,
                "escuchando": self.paleta["senal"],
                "hablando": self.paleta["segundo"],
                "pensando": "#5ec4a8",
                "trabajando": "#e69f45",
            }.get(estado)
            self.central_widget.set_tinte(color)
        else:
            self.central_widget.set_tinte(None)

    def _alternar_microfono(self, desde="la ventana"):
        """
        El interruptor de 'te escucho'.

        El estado vive en un único sitio -neural.modo_silencio- y todo lo
        demás (este botón, la fila del HUD, el chip de la barra) lo refleja.
        Antes el HUD llevaba su propia copia y las dos se separaban.
        """
        if not hasattr(self, "neural"):
            self.terminal_text.append("> ⚠️ El núcleo neural todavía no está listo.")
            return
        self.neural.modo_silencio = not getattr(self.neural, "modo_silencio", False)
        estado = "silenciado" if self.neural.modo_silencio else "reactivado"
        self.terminal_text.append(f"> 🎤 Micrófono {estado} desde {desde}.")
        # Sin esperar al vigía: pulsar un botón tiene que verse ya.
        self._reflejar_microfono(self.neural.modo_silencio)

    def _reflejar_microfono(self, silenciado):
        """
        Pinta el estado del micrófono en la ventana y en el HUD.

        Se llama desde el botón y también desde el vigía de la voz, que late
        30 veces por segundo: así las órdenes habladas ("modo silencio",
        "kalix despierta") también mueven el dibujo, aunque no pasen por
        ningún botón.
        """
        silenciado = bool(silenciado)
        if getattr(self, "_micro_pintado", None) == silenciado:
            return
        self._micro_pintado = silenciado

        p = self.paleta
        color = "#ff5c7a" if silenciado else p["senal"]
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
        """
        Enciende la fila del HUD cuando el modo estudiante está en marcha.

        Antes solo se refrescaba tras pulsar esa fila, con un temporizador de
        medio segundo. Activarlo por voz lo dejaba encendido por dentro y
        apagado en pantalla.
        """
        activo = bool(activo)
        if getattr(self, "_estudiante_pintado", None) == activo:
            return
        self._estudiante_pintado = activo

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "marcar_modo_estudiante"):
            overlay.marcar_modo_estudiante(activo)

    # =======================================================
    # 🗄️ CAJÓN DE LA BITÁCORA
    # =======================================================
    def _geometria_cajon(self, abierto):
        margen = 16
        arriba = self.barra_titulo.height() + margen
        ancho = min(720, max(460, round(self.central_widget.width() * 0.62)),
                    max(1, self.central_widget.width() - 2 * margen))
        alto = max(120, self.central_widget.height() - arriba - margen)
        x = self.central_widget.width() - ancho - margen if abierto else self.central_widget.width() + margen
        return QRect(x, arriba, ancho, alto)

    def alternar_cajon(self):
        if self.modo_isla:
            if self.isla.seccion == "Bitácora":
                self.isla.volver()
            else:
                self.isla.abrir("Bitácora")
            return
        abrir = not self._cajon_abierto
        self._cajon_abierto = abrir

        if not self.cajon.isVisible():
            self.cajon.setGeometry(self._geometria_cajon(False))
        self.cajon.setVisible(True)
        self.cajon.raise_()

        self._anim_cajon.stop()
        self._anim_cajon.setStartValue(self.cajon.geometry())
        self._anim_cajon.setEndValue(self._geometria_cajon(abrir))
        self._anim_cajon.start()
        self.espacio.btn_bitacora.setChecked(abrir)

        self.btn_cajon.setStyleSheet(
            self._estilo_icono_activo if abrir else self._estilo_icono
        )
        if abrir:
            self.cajon.busqueda.setFocus()

    def _terminar_animacion_bitacora(self):
        if not self._cajon_abierto:
            self.cajon.hide()

    def _ajustar_cajon(self):
        self._anim_cajon.stop()
        self.cajon.setGeometry(self._geometria_cajon(self._cajon_abierto))
        self._terminar_animacion_bitacora()

    def _guardar_tamano_ventana(self):
        """
        Recuerda cómo dejaste la ventana.

        `window_width` y `window_height` se leían al arrancar desde siempre,
        pero no los escribía nadie: la ventana volvía a 1000x600 en cada
        arranque por más que la estiraras.

        Se guarda al cerrar y no en resizeEvent porque redimensionar dispara
        decenas de eventos por segundo -el mismo motivo por el que el HUD
        guarda su posición al soltar el ratón y no al moverlo-.
        """
        if self.modo_isla or self.isMinimized() or self.isMaximized():
            return  # el tamaño de una ventana minimizada o maximizada no dice nada
        ancho, alto = self.width(), self.height()
        if ancho < 400 or alto < 300:
            return
        try:
            self.config.set_many({"GUI": {"window_width": ancho, "window_height": alto}})
        except Exception as e:
            print(f"[KALIX GUI] ⚠️ No pude guardar el tamaño de la ventana: {e}")

    # =======================================================
    # ⚙️ APLICAR CAMBIOS DEL PANEL DE CONTROL EN CALIENTE
    # =======================================================
    def aplicar_config_visual(self):
        """
        Repinta KALIX con la apariencia recién guardada, sin reiniciar.

        La ventana de ajustes escribe el JSON con su propia instancia de
        ConfigManager, así que aquí lo primero es releer el archivo: la copia
        que tiene la ventana principal en memoria ya está vieja.
        """
        self.config.load_config()

        self.setWindowOpacity(self.config.get("GUI", "opacity") or 0.95)
        self._apply_theme()

        self.paleta = kalix_paletas.obtener(self.config.get("GUI", "paleta"))
        self._aire = 7 if (self.config.get("GUI", "densidad") == "compacta") else 11
        self.cuerpo.setContentsMargins(self._aire, 0, self._aire, self._aire)
        self.cuerpo.setSpacing(self._aire)

        self.espectro.set_forma(self.config.get("GUI", "espectro_forma") or "aro")
        self.espectro.set_tamano(self.config.get("GUI", "espectro_tam") or 150)
        self.espectro.set_movimiento(self.config.get("GUI", "movimiento") != "quieto")

        # El micrófono del orbe sigue al que se acaba de elegir en el Panel,
        # y al interruptor que lo apaga entero.
        lector = getattr(self, "lector_nivel", None)
        if not self.config.get("Voice", "mic_reactivo"):
            self._detener_lector_nivel()
            self.espectro.set_bandas(None)
        elif lector is not None:
            lector.set_microfono(self.config.get("Voice", "mic_index", -1))
        else:
            self._arrancar_lector_nivel()

        self._aplicar_paleta()
        self._apply_custom_styles()

        overlay = getattr(self, "overlay", None)
        if overlay is not None and hasattr(overlay, "aplicar_paleta_nueva"):
            overlay.aplicar_paleta_nueva(self.paleta)

        # El tinte depende de la paleta nueva: se vuelve a pedir el estado actual.
        estado = self._estado_visual
        self._estado_visual = None
        self._set_estado_visual(estado)

        self._refrescar_chips()

        if hasattr(self, "mascota"):
            self.mascota.aplicar_config()
            self.establecer_mascota_visible(self.config.get("Mascota", "visible"), guardar=False)

        if not self.modo_isla:
            self.cajon.setGeometry(self._geometria_cajon(self._cajon_abierto))
        self.central_widget.update()

    # =======================================================
    # <--- NUEVO: FUNCIÓN PARA INVOCAR WIDGETS --->
    # =======================================================
    def show_dynamic_widget(self, title, description, icon="⚡", duration_ms=5000):
        """
        Instancia un widget dinámico y lo inyecta en la zona superior de la GUI.
        Si ya hay un widget en pantalla con el mismo título (ej. "Descarga"),
        lo actualiza en su lugar en vez de apilar uno nuevo encima -- así un
        widget de "en progreso" (duration_ms=0) se cierra correctamente cuando
        llega su resultado final, en vez de quedar pegado en pantalla.
        """
        widget_existente = self._widgets_activos.get(title)
        if widget_existente is not None:
            widget_existente.actualizar(description, icon, duration_ms)
            return

        widget = DynamicWidget(title, description, icon, duration_ms, paleta=self.paleta)
        widget.destroyed.connect(lambda _=None, t=title: self._widgets_activos.pop(t, None))
        self._widgets_activos[title] = widget
        self.widgets_layout.addWidget(widget)

    def rebuild_interface(self):
        """Alias histórico: reiniciar KALIX por completo."""
        return self.reiniciar_kalix()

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
        if self.modo_isla:
            self.isla.abrir("Ajustes de Kalix")
            return
        dialog = SettingsWindow(self)
        dialog.exec()

    def _abrir_carpeta_descargas(self):
        """FASE 6.6: abre en el Explorador la carpeta donde se guardan las descargas."""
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
        """
        Monta (o vuelve a montar) el freno con la combinación indicada.

        Existe como método público porque el Panel de Control lo llama al
        guardar. Antes el atajo se montaba una sola vez, en el arranque: la
        combinación nueva se guardaba en el JSON y no la vigilaba nadie
        hasta el siguiente arranque -y el panel, además, anunciaba que no
        hacía falta reiniciar-.

        Devuelve True si la combinación cambió y quedó montada.
        """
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
        """
        Pinta los signos vitales. El detalle completo (temperatura, batería,
        tráfico, tiempo encendido) va a la tarjeta «Máquina»; CPU y RAM además
        alimentan los micro-anillos del riel y los arcos del dial.
        """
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

        self.anillo_cpu.set_valor(cpu)
        self.anillo_ram.set_valor(ram)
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

    # ==============================================================
    # 🪟 ACCIONES DE LA BARRA DE HERRAMIENTAS FLOTANTE (FASE 5.2)
    # ==============================================================
    def _manejar_accion_overlay(self, accion):
        """
        Traduce los botones del HUD a acciones concretas.

        El overlay no habla directamente con el núcleo neural: emite una
        señal y este método decide. Así los botones siguen respondiendo
        aunque el motor neural todavía esté arrancando.
        """
        if accion == "toggle_consola":
            if self.modo_isla:
                self.isla.abrir("Conversación")
            else:
                self.toggle_window()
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
        self.neural = NeuralThread()
        self.neural.terminal_signal.connect(self._update_terminal)
        self.neural.apagado_signal.connect(self.close_application)
        self.neural.estado_gestos_signal.connect(self._actualizar_estado_gestos)
        self.neural.start()
        self.neural.widget_signal.connect(self.show_dynamic_widget)
        self.neural.progress_signal.connect(self._update_widget_progress)
        self.neural.comando_signal.connect(self._on_estado_de_comando)
        if hasattr(self.neural, "ia_estado_signal"):
            self.neural.ia_estado_signal.connect(self._on_estado_ia)
        self._ia_estado = "inactivo"
        self._ia_detalle = ""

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
        if estado != "apagado" and not self.modo_isla:
            self.overlay.show()

    def _actualizar_vista_gestos(self):
        menu = self.overlay.menu_gestos
        vista = self.neural.vista_de_gestos(menu.isVisible())
        if vista is not None:
            menu.set_vista(vista, vista.get("ultima_accion"))

    def _refrescar_chips(self):
        """
        Pone al día los rótulos de cerebro y voz de la barra de título.

        Se llama al arrancar y cada vez que se guardan ajustes. Antes solo
        ocurría lo primero: la voz sí cambiaba en caliente, pero el chip que
        la anuncia seguía diciendo la anterior hasta el siguiente arranque.
        """
        proveedor = (self.config.get("IA", "provider") or "gemini_cli").upper()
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
        """
        Enseña lo que le pasa a cada orden desde que entra hasta que sale.

        El núcleo emitía esto desde que existe la cola y no lo escuchaba
        nadie: se podían apilar varias órdenes -o ver una cancelada- sin
        ninguna señal en pantalla. Aquí se traduce a dos cosas visibles:
        un contador en la barra de título mientras haya gente esperando, y
        una línea en la bitácora cuando algo termina mal.
        """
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
        if self.modo_isla and getattr(self, "isla", None) is not None:
            self.isla.reproducir_cierre_aplausos(
                duracion=duracion, al_terminar=self.close_application,
                despedir=self.config.get("System", "voice_enabled"))
        else:
            self.close_application()

    def _alternar_isla(self):
        if self.modo_isla:
            self.toggle_window()
            return
        if self.isla is not None:
            self.isla.close()
            return
        from PyQt6.QtCore import QSettings
        from disenos.isla.isla import Island
        from kalix_paths import data_path
        settings = QSettings(data_path(".kalix-preview/preferencias-isla.ini"), QSettings.Format.IniFormat)
        isla = Island(settings, connected=True, media_enabled=True)
        self.isla = isla
        isla.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        isla.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        isla.closed.connect(self._isla_cerrada)
        self.destroyed.connect(isla.close)
        isla.metrics = self._metricas_isla
        self._reflejar_actividad_isla()
        self.accion_isla.setText("Cerrar isla de Kalix")
        isla.show()

    def _isla_cerrada(self):
        self.isla = None
        self.accion_isla.setText("Abrir isla de Kalix")

    def _update_widget_progress(self, title, porcentaje):
        """FASE 6.7: actualiza la barrita de progreso de un widget ya visible (ej. descargas)."""
        widget = self._widgets_activos.get(title)
        if widget is not None:
            widget.actualizar_progreso(porcentaje)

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
        if nueva and self.modo_isla and self.isla:
            self.isla._ajustar_extension()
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
        if nueva and self.modo_isla and self.isla:
            self.isla._ajustar_extension()
        self._preparar_medida(texto)
        self._animar_entrada(self.tarjeta_kalix, self._disparar_pulso, nueva=nueva)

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
        p = self.paleta
        vivo = p["segundo"]
        apagado = self._mezclar(p["segundo"], p["lienzo"], 0.72)

        if indice is None or not self._karaoke_spans:
            self.lbl_kalix.setText(
                f'<span style="color:{vivo}">{html_escape(texto)}</span>'
            )
            return

        if modo == "maquina":
            # Letra a letra: el corte va hasta el final de la palabra que suena.
            corte = self._karaoke_spans[indice]["fin"] if indice >= 0 else 0
            visible = html_escape(texto[:corte])
            cursor = f'<span style="color:{p["senal"]}">▌</span>' if corte < len(texto) else ""
            self.lbl_kalix.setText(f'<span style="color:{vivo}">{visible}</span>{cursor}')
            return

        if indice < 0:
            self.lbl_kalix.setText(
                f'<span style="color:{apagado}">{html_escape(texto)}</span>'
            )
            return

        tramo = self._karaoke_spans[min(indice, len(self._karaoke_spans) - 1)]
        antes = html_escape(texto[:tramo["ini"]])
        ahora = html_escape(texto[tramo["ini"]:tramo["fin"]])
        despues = html_escape(texto[tramo["fin"]:])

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

    @staticmethod
    def _mezclar(color_a, color_b, proporcion):
        """Mezcla dos colores hexadecimales. proporcion=1 devuelve color_b."""
        a, b = QColor(color_a), QColor(color_b)
        proporcion = max(0.0, min(1.0, proporcion))
        return QColor(
            round(a.red() + (b.red() - a.red()) * proporcion),
            round(a.green() + (b.green() - a.green()) * proporcion),
            round(a.blue() + (b.blue() - a.blue()) * proporcion),
        ).name()

    # =======================================================
    # ✨ MOVIMIENTO: ENTRADA -> PULSO
    # =======================================================
    def _movimiento_tarjetas(self):
        if self.modo_isla and self.isla and not self.isla.motion:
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
        """
        FASE 6.5: envía lo escrito en la barra de comandos al mismo motor
        (procesar_comando) que usa la voz, para casos donde el micrófono
        no sirve (URLs, texto largo/exacto, ambientes ruidosos, etc).
        """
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
        
        # Usamos un icono por defecto del sistema
        self.tray_icon.setIcon(self.style().standardIcon(self.style().StandardPixmap.SP_ComputerIcon))
        
        show_action = QAction("Mostrar / ocultar Kalix", self)
        quit_action = QAction("Apagar KALIX", self)
        self.accion_mascota = QAction("Mostrar mascota", self)
        self.accion_mascota.setCheckable(True)
        self.accion_mascota.setChecked(self.mascota.isVisible())
        self.accion_mascota.toggled.connect(self.establecer_mascota_visible)
        
        startup_action = QAction("Iniciar con Windows", self)
        startup_action.setCheckable(True)
        startup_action.setChecked(self.check_autostart())

        aplausos_action = QAction("Control por aplausos", self)
        aplausos_action.setCheckable(True)
        aplausos_action.triggered.connect(self._configurar_aplausos)
        
        show_action.triggered.connect(self.toggle_window)
        quit_action.triggered.connect(self.close_application)
        startup_action.triggered.connect(self.toggle_autostart)
        
        tray_menu = QMenu()
        if not self.modo_isla:
            tray_menu.addAction(show_action)
        self.accion_isla = tray_menu.addAction("Mostrar / plegar isla" if self.modo_isla else "Abrir isla de Kalix")
        self.accion_isla.triggered.connect(self._alternar_isla)
        if not self.modo_isla:
            tray_menu.addAction(self.accion_mascota)
        tray_menu.addAction(startup_action)
        tray_menu.addAction(aplausos_action)
        tray_menu.aboutToShow.connect(lambda: aplausos_action.setChecked(kalix_aplausos.detector_activo()))
        tray_menu.addSeparator() 
        tray_menu.addAction(quit_action)
        
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()
        
        self.tray_icon.activated.connect(self.tray_activated)

    def _configurar_aplausos(self, activar):
        try:
            kalix_aplausos.configurar_detector(activar)
        except OSError as error:
            self.tray_icon.showMessage("Control por aplausos", f"No se pudo cambiar la escucha: {error}")
            return
        self.tray_icon.showMessage(
            "Control por aplausos",
            "Dos para abrir Kalix · Tres para apagarlo." if activar else "Escucha por aplausos desactivada.",
        )

    def tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.toggle_window()

    def toggle_window(self):
        if self.modo_isla:
            self.isla.show()
            self.isla.expand(not self.isla.opened)
            if self.isla.opened:
                self.isla.raise_()
                self.isla.activateWindow()
            return
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.activateWindow()

    def toggle_autostart(self, checked):
        key = winreg.HKEY_CURRENT_USER
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            registry_key = winreg.OpenKey(key, key_path, 0, winreg.KEY_ALL_ACCESS)
            if checked:
                argumentos = [sys.executable]
                if not getattr(sys, "frozen", False):
                    argumentos.append(os.path.join(RAIZ_KALIX, "kalix_window.py"))
                winreg.SetValueEx(registry_key, "KALIX_Core", 0, winreg.REG_SZ,
                                  subprocess.list2cmdline(argumentos))
            else:
                winreg.DeleteValue(registry_key, "KALIX_Core")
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
        self._guardar_tamano_ventana()
        event.ignore()
        self.hide()
        
        if hasattr(self, 'tray_icon'):
            self.tray_icon.showMessage(
                "KALIX en Modo Fantasma",
                "El núcleo sigue operando en segundo plano.",
                QSystemTrayIcon.MessageIcon.Information,
                2000 
            )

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
            if self.modo_isla:
                self.isla.finalizar()
            else:
                self.isla.close()
        if hasattr(self, "espacio"):
            self.espacio.cerrar()
        if hasattr(self, "mascota"):
            self.mascota.close()
        # El tamaño se guarda antes de esconder nada: después, width() y
        # height() ya no dicen la verdad.
        try:
            self._guardar_tamano_ventana()
        except Exception:
            pass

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
