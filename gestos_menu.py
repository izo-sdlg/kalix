"""Panel de manos en la isla: cámara compartida, sensibilidad y guía de gestos."""
from PyQt6.QtCore import Qt, QSize, pyqtSignal, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton,
    QScrollArea, QFrame, QSlider, QSizePolicy, QApplication, QTabBar,
)

from disenos.isla.tema import PulsoEstado, TarjetaLuz, icono_vector

DISENOS = {
    "estudio": ("Estudio", "#0c141b", "#15212c", "#e6f0f5", "#91a8b8", "#5be0c0", "#263c4b"),
    "claro": ("Claro", "#f3f5f8", "#ffffff", "#182a3b", "#5f7285", "#1769c2", "#dbe3eb"),
    "lateral": ("Panel lateral", "#14121d", "#211d2e", "#f0ecfa", "#afa3c4", "#c2a0ff", "#3d3352"),
}


class MenuDeGestos(QWidget):
    apertura_solicitada = pyqtSignal()
    sensibilidad_cambiada = pyqtSignal(int)
    desactivar = pyqtSignal()
    activar = pyqtSignal()
    extension_por_cambiar = pyqtSignal()
    extension_cambiada = pyqtSignal()

    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.config = config
        self.en_isla = True
        self._rgb = None
        self._estado = "apagado"
        self.setObjectName("PanelGestos")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.guardar_timer = QTimer(self)
        self.guardar_timer.setSingleShot(True)
        self.guardar_timer.timeout.connect(self._guardar)

        caja = QVBoxLayout(self)
        caja.setContentsMargins(4, 2, 4, 4)
        caja.setSpacing(9)

        cabecera = QHBoxLayout()
        self.cabecera = cabecera
        self.vistas = QTabBar()
        self.vistas.setAccessibleName("Vistas del control de manos")
        self.vistas.setDrawBase(False)
        self.vistas.setExpanding(False)
        self.vistas.addTab("Seguimiento")
        self.vistas.addTab("Guía de gestos")
        cabecera.addWidget(self.vistas)
        cabecera.addStretch(1)
        self.diseno = QComboBox()
        self.diseno.setAccessibleName("Diseño del panel de gestos")
        for clave, datos in DISENOS.items():
            self.diseno.addItem(datos[0], clave)
        cabecera.addWidget(self.diseno)
        caja.addLayout(cabecera)

        self.pulso_gestos = PulsoEstado("APAGADO", "#6c7a96", vivo=False)
        fila_estado = QHBoxLayout()
        fila_estado.setSpacing(8)
        ico_manos = QLabel()
        ico_manos.setPixmap(icono_vector("manos", "#5ec4a8", tam=17).pixmap(QSize(17, 17)))
        fila_estado.addWidget(ico_manos)
        self.estado = QLabel()
        self.estado.setObjectName("EstadoGestos")
        self.estado.setWordWrap(True)
        fila_estado.addWidget(self.estado, 1)
        fila_estado.addWidget(self.pulso_gestos)
        caja.addLayout(fila_estado)

        self.cuerpo = QHBoxLayout()
        self.cuerpo.setSpacing(12)

        # --- vista 0: Seguimiento ---
        self.izquierda = QWidget()
        izq_l = QVBoxLayout(self.izquierda)
        izq_l.setContentsMargins(0, 0, 0, 0)
        izq_l.setSpacing(0)
        self.tarjeta_seg = TarjetaLuz("#5ec4a8", intensidad=0.64, radio=16)
        self.tarjeta_seg.setObjectName("TarjetaLuzManos")
        seg_l = QVBoxLayout(self.tarjeta_seg)
        seg_l.setContentsMargins(14, 12, 14, 12)
        seg_l.setSpacing(7)

        self.rotulo_camara = QLabel("Cámara en espejo")
        self.rotulo_camara.setObjectName("SeccionGestos")
        seg_l.addWidget(self.rotulo_camara)

        self.camara = QLabel("Activa los gestos para ver la cámara")
        self.camara.setObjectName("CamaraGestos")
        self.camara.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.camara.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
        self.camara.setFixedHeight(130)
        self.camara.setAccessibleName("Vista en espejo de la cámara")
        seg_l.addWidget(self.camara, 1)

        self.ayuda_control = QLabel("Todos disponibles · sin cambiar de modo")
        self.ayuda_control.setObjectName("EstadoGestos")
        self.ayuda_control.setWordWrap(True)
        seg_l.addWidget(self.ayuda_control)

        self.deteccion = QLabel("Llave: —     Actora: —")
        self.deteccion.setWordWrap(True)
        seg_l.addWidget(self.deteccion)

        self.rendimiento = QLabel("Seguimiento: esperando imágenes")
        self.rendimiento.setObjectName("NotaGestos")
        seg_l.addWidget(self.rendimiento)

        self.ultima_accion = QLabel("Última acción: —")
        self.ultima_accion.setObjectName("AccionGestos")
        self.ultima_accion.setWordWrap(True)
        seg_l.addWidget(self.ultima_accion)

        ajuste = QHBoxLayout()
        ajuste.addWidget(QLabel("Sensibilidad del puntero"), 1)
        self.valor_sensibilidad = QLabel()
        self.valor_sensibilidad.setObjectName("ValorSensibilidad")
        ajuste.addWidget(self.valor_sensibilidad)
        seg_l.addLayout(ajuste)

        self.sensibilidad = QSlider(Qt.Orientation.Horizontal)
        self.sensibilidad.setRange(10, 100)
        self.sensibilidad.setAccessibleName("Sensibilidad del puntero")
        valor = config.get("Gestos", "sensibilidad_puntero") if config else 30
        self.sensibilidad.setValue(int(valor or 30))
        self.valor_sensibilidad.setText(f"{self.sensibilidad.value()}%")
        self.sensibilidad.valueChanged.connect(self._ajustar_sensibilidad)
        seg_l.addWidget(self.sensibilidad)

        self.nota_sensibilidad = QLabel("Más precisión  ←   →  Más velocidad")
        self.nota_sensibilidad.setObjectName("NotaGestos")
        seg_l.addWidget(self.nota_sensibilidad)

        izq_l.addWidget(self.tarjeta_seg)
        self.cuerpo.addWidget(self.izquierda, 1)

        # --- vista 1: Guía de gestos ---
        self.derecha = QWidget()
        self.derecha.setMinimumWidth(0)
        self.derecha.setMinimumHeight(0)
        der_l = QVBoxLayout(self.derecha)
        der_l.setContentsMargins(0, 0, 0, 0)
        der_l.setSpacing(0)
        self.tarjeta_guia = TarjetaLuz("#5eb6ff", intensidad=0.48, radio=16)
        self.tarjeta_guia.setObjectName("TarjetaLuzManos")
        guia_l = QVBoxLayout(self.tarjeta_guia)
        guia_l.setContentsMargins(14, 12, 14, 12)
        guia_l.setSpacing(6)

        comandos_titulo = QLabel("COMANDOS")
        comandos_titulo.setObjectName("SeccionGestos")
        guia_l.addWidget(comandos_titulo)

        scroll = QScrollArea()
        self.lista_comandos = scroll
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setFixedHeight(176)
        scroll.setAccessibleName("Guía de los seis gestos")
        contenido = QWidget()
        filas = QVBoxLayout(contenido)
        filas.setContentsMargins(0, 0, 5, 0)
        filas.setSpacing(0)
        comandos = (
            ("01", "Palma fija · dar permiso", "Una mano abierta y quieta sirve como llave. Retírala para pausar."),
            ("02", "Índice · mover el cursor", "Con la otra mano, mueve el índice hacia donde quieras ir. El cursor se detiene cuando paras."),
            ("03", "Pellizco · hacer clic", "Junta pulgar e índice con los otros tres dedos extendidos. Abre para repetir."),
            ("04", "Palma en movimiento · pestañas", "Abre la mano actora y deslízala a derecha o izquierda. Cierra la llave al recolocar."),
            ("05", "V · ventana al otro monitor", "Mantén la V con la mano actora. Necesitas dos monitores y una ventana enfocada."),
            ("06", "Puño · apagar los gestos", "Cierra la mano actora mientras mantienes abierta la palma llave."),
        )
        for numero, nombre, detalle in comandos:
            tarjeta = QFrame()
            tarjeta.setObjectName("TarjetaGesto")
            fila = QHBoxLayout(tarjeta)
            fila.setContentsMargins(3, 8, 3, 8)
            indice = QLabel(numero)
            indice.setObjectName("NumeroGesto")
            fila.addWidget(indice, 0, Qt.AlignmentFlag.AlignTop)
            textos = QVBoxLayout()
            textos.setSpacing(4)
            titulo_comando = QLabel(nombre)
            titulo_comando.setWordWrap(True)
            titulo_comando.setObjectName("ComandoGestos")
            textos.addWidget(titulo_comando)
            descripcion = QLabel(detalle)
            descripcion.setWordWrap(True)
            descripcion.setObjectName("DetalleGesto")
            textos.addWidget(descripcion)
            fila.addLayout(textos, 1)
            filas.addWidget(tarjeta)
        filas.addStretch()
        scroll.setWidget(contenido)
        guia_l.addWidget(scroll, 1)

        self.aviso_ventana = QLabel()
        self.aviso_ventana.setWordWrap(True)
        self.aviso_ventana.setObjectName("NotaGestos")
        guia_l.addWidget(self.aviso_ventana)

        der_l.addWidget(self.tarjeta_guia)
        self.cuerpo.addWidget(self.derecha, 1)
        caja.addLayout(self.cuerpo, 1)

        self.freno = QLabel()
        self.freno.setWordWrap(True)
        self.freno.setObjectName("NotaGestos")
        caja.addWidget(self.freno)

        botones = QHBoxLayout()
        self.ocultar = QPushButton("Voz y gestos")
        self.ocultar.setIcon(icono_vector("voz", "#9a9aa7", tam=14))
        self.ocultar.setIconSize(QSize(14, 14))
        self.apagar = QPushButton("Activar gestos")
        self.apagar.setObjectName("ApagarGestos")
        self.apagar.setIcon(icono_vector("manos", "#09090b", tam=14))
        self.apagar.setIconSize(QSize(14, 14))
        self.apagar.clicked.connect(self._solicitar_gestos)
        botones.addWidget(self.ocultar)
        botones.addStretch()
        botones.addWidget(self.apagar)
        caja.addLayout(botones)

        clave = config.get("Gestos", "diseno_menu") if config else "estudio"
        self.diseno.setCurrentIndex(max(0, self.diseno.findData(clave)))
        self.diseno.currentIndexChanged.connect(self._cambiar_diseno)
        self.vistas.currentChanged.connect(self._mostrar_vista)
        self._mostrar_vista(0)
        self.set_estado("apagado")
        self._aplicar_estilo()

    def _mostrar_vista(self, indice):
        self.extension_por_cambiar.emit()
        self.izquierda.setVisible(indice == 0)
        self.derecha.setVisible(indice == 1)
        if indice == 0:
            self._pintar_camara()
        self.extension_cambiada.emit()

    def _solicitar_gestos(self):
        if self._estado == "apagado":
            self.activar.emit()
        else:
            self.desactivar.emit()

    def _ajustar_sensibilidad(self, valor):
        self.valor_sensibilidad.setText(f"{valor}%")
        self.sensibilidad_cambiada.emit(valor)
        self.guardar_timer.start(300)

    def _guardar(self):
        if self.config:
            self.config.set_many({"Gestos": {"sensibilidad_puntero": self.sensibilidad.value(),
                                             "diseno_menu": self.diseno.currentData()}})

    def _cambiar_diseno(self, *_args, guardar=True):
        self.extension_por_cambiar.emit()
        self._aplicar_estilo()
        self.extension_cambiada.emit()
        if guardar:
            self.guardar_timer.start(300)

    def _aplicar_estilo(self):
        claro = self.diseno.currentData() == "claro"
        if claro:
            base, brd_base, tarj, txt, ten, act, brd, cam = (
                "#edf2f8", "1px solid #cbd5e1", "#ffffff", "#182a3b",
                "#5f7285", "#1769c2", "#cbd5e1", "#e2e8f0",
            )
            sel_fg = "#ffffff"
        else:
            base, brd_base, tarj, txt, ten, act, brd, cam = (
                "transparent", "none", "#121218", "#f5f5f7",
                "#9a9aa7", "#f5f5f7", "rgba(255,255,255,0.08)", "#0c0c10",
            )
            sel_fg = "#09090b"
        self.setStyleSheet(f"""
            QWidget {{
                background: transparent; color: {txt}; border: none;
                font-family: 'Segoe UI'; font-size: 12px;
            }}
            QWidget#PanelGestos {{ background: {base}; border: {brd_base}; border-radius: 14px; color: {txt}; }}
            QWidget#PanelGestos QLabel {{ background: transparent; padding: 0; color: {txt}; }}
            QWidget#PanelGestos QLabel#NotaGestos, QWidget#PanelGestos QLabel#DetalleGesto,
            QWidget#PanelGestos QLabel#SeccionGestos {{ color: {ten}; font-size: 11px; }}
            QWidget#PanelGestos QLabel#SeccionGestos {{ font-size: 10px; font-weight: 600; letter-spacing: 2px; }}
            QWidget#PanelGestos QLabel#ComandoGestos {{ font-weight: 600; font-size: 12px; }}
            QWidget#PanelGestos QLabel#EstadoGestos, QWidget#PanelGestos QLabel#AccionGestos,
            QWidget#PanelGestos QLabel#NumeroGesto {{ color: {'#1769c2' if claro else '#5ec4a8'}; font-weight: 600; }}
            QWidget#PanelGestos QLabel#NumeroGesto {{ font-size: 11px; padding-right: 7px; }}
            QWidget#PanelGestos QLabel#ValorSensibilidad {{
                color: {'#182a3b' if claro else '#ffffff'};
                font: 700 12px 'Consolas', monospace;
                background: {'#e2e8f0' if claro else 'rgba(255,255,255,0.08)'};
                border-radius: 7px;
                padding: 2px 8px;
            }}
            QFrame#TarjetaGesto {{ background: transparent; border: none; border-bottom: 1px solid {brd}; border-radius: 0; }}
            QTabBar::tab {{
                background: {tarj}; color: {ten}; border: 1px solid {brd};
                margin-right: 5px; border-radius: 9px; padding: 5px 12px; font-weight: 500;
            }}
            QTabBar::tab:hover:!selected {{ color: {txt}; }}
            QTabBar::tab:selected {{ background: {act}; color: {sel_fg}; border-color: {act}; font-weight: 600; }}
            QWidget#PanelGestos QPushButton, QWidget#PanelGestos QComboBox {{
                background: {'#ffffff' if claro else '#1b1b23'}; color: {txt};
                border: 1px solid {brd}; padding: 6px 12px; border-radius: 10px;
            }}
            QComboBox QAbstractItemView {{ background: {tarj}; color: {txt}; selection-background-color: {brd}; }}
            QWidget#PanelGestos QPushButton:hover, QWidget#PanelGestos QComboBox:hover {{
                border-color: {'#1769c2' if claro else 'rgba(255,255,255,0.22)'};
            }}
            QWidget#PanelGestos QPushButton#ApagarGestos {{
                color: {sel_fg}; background: {act}; border-color: {act}; font-weight: 600;
            }}
            QWidget#PanelGestos QLabel#CamaraGestos {{
                background: {cam}; border: 1px solid {brd}; border-radius: 11px; color: {ten};
            }}
            QWidget#PanelGestos QSlider {{ background: transparent; padding: 0; border: none; }}
            QWidget#PanelGestos QSlider::groove:horizontal {{
                height: 6px; background: {'#cbd5e1' if claro else '#26262f'}; border-radius: 3px;
            }}
            QWidget#PanelGestos QSlider::sub-page:horizontal {{
                height: 6px; background: {act}; border-radius: 3px;
            }}
            QWidget#PanelGestos QSlider::add-page:horizontal {{
                height: 6px; background: {'#cbd5e1' if claro else '#26262f'}; border-radius: 3px;
            }}
            QWidget#PanelGestos QSlider::handle:horizontal {{
                width: 14px; height: 14px; margin: -4px 0; background: {act}; border-radius: 7px;
            }}
            QWidget#PanelGestos QScrollArea, QWidget#PanelGestos QScrollArea QWidget {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ width: 7px; background: transparent; }}
            QScrollBar::handle:vertical {{ background: {brd}; border-radius: 3px; min-height: 24px; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        """)

    def set_paleta(self, p):
        self._aplicar_estilo()

    def set_freno(self, combinacion):
        teclas = "+".join(parte.strip().capitalize() for parte in combinacion.split("+"))
        self.freno.setText(f"{teclas} · freno de emergencia     /     Cierra la palma llave para pausar.")

    def set_estado(self, estado):
        anterior = self._estado
        if estado == "apagado" or self._estado == "apagado":
            self._rgb = None
            self.camara.clear()
            self.camara.setText("Cámara apagada" if estado == "apagado" else "Conectando vista de cámara…")
            self.deteccion.setText("Llave: —     Actora: —")
            self.rendimiento.setText("Seguimiento: —")
            self.ultima_accion.setText("Última acción: —")
        cambio_de_altura = (anterior == "apagado") != (estado == "apagado")
        if cambio_de_altura:
            self.extension_por_cambiar.emit()
        self._estado = estado
        activo = estado != "apagado"
        self.apagar.setEnabled(True)
        self.apagar.setText("Desactivar gestos" if activo else "Activar gestos")
        self.estado.setText({"apagado": "Gestos apagados",
                             "esperando_llave": "Esperando la palma llave y la mano actora",
                             "armado": "Control armado · ambas manos reconocidas"}.get(estado, estado))
        if estado != "armado":
            self.ayuda_control.setText("Todos disponibles · sin cambiar de modo")
        mapa = {
            "apagado": ("APAGADO", "#6c7a96", False),
            "esperando_llave": ("ESPERANDO LLAVE", "#e69f45", True),
            "armado": ("ARMADO", "#4fd18b", True),
        }
        et, col, vivo = mapa.get(estado, ("ACTIVO", "#5ec4a8", True))
        self.pulso_gestos.configurar(et, col, vivo=vivo)
        self.tarjeta_seg.set_acento("#5ec4a8" if estado == "apagado" else col,
                                    intensidad=0.58 if estado == "apagado" else 0.78)
        for widget in (self.rotulo_camara, self.camara, self.ayuda_control, self.deteccion,
                       self.rendimiento, self.ultima_accion):
            widget.setVisible(activo)
        if cambio_de_altura:
            self.extension_cambiada.emit()

    def set_vista(self, vista, ultima_accion=None):
        if vista is None or self._estado == "apagado":
            return
        if "error" in vista:
            self._rgb = None
            self.camara.clear()
            self.camara.setText("No se pudo dibujar la vista de cámara")
            return
        self._rgb = vista["rgb"]
        if not self.izquierda.isHidden():
            self._pintar_camara()
        diag = vista["diagnostico"]
        rendimiento = vista.get("rendimiento", {})
        if rendimiento:
            self.rendimiento.setText(f"Seguimiento: {rendimiento['fps']:.0f} fps · análisis {rendimiento['inferencia_ms']:.0f} ms")
        controles = {"puntero": "Ahora: índice · mover el cursor", "pestanas": "Ahora: palma · cambiar pestaña",
                     "clic": "Ahora: pellizco · clic", "postura": "Todos disponibles · sin cambiar de modo",
                     "pausa": "Todos disponibles · esperando las manos"}
        self.ayuda_control.setText(controles.get(diag.get("control"), "Todos disponibles · sin cambiar de modo"))
        lineas = vista["manos"] or ["No se detectan manos"]
        self.deteccion.setText("\n".join(lineas))
        if diag.get("pose") in ("Victory", "Closed_Fist"):
            self.deteccion.setText(self.deteccion.text() + f"\nConfirmación: {min(3, diag.get('pose_veces', 0))}/3 fotogramas")
        elif not diag.get("habilitado"):
            self.deteccion.setText(self.deteccion.text() + "\nAbre la llave y deja ambas manos visibles, sin cruzarlas.")
        if ultima_accion:
            self.ultima_accion.setText(f"Última acción: {ultima_accion}")

    def _pintar_camara(self):
        if self._rgb is not None:
            alto, ancho, _ = self._rgb.shape
            imagen = QImage(self._rgb.data, ancho, alto, self._rgb.strides[0], QImage.Format.Format_RGB888).copy()
            self.camara.setPixmap(QPixmap.fromImage(imagen).scaled(
                self.camara.size(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, evento):
        super().resizeEvent(evento)
        if hasattr(self, "camara"):
            self._pintar_camara()

    def showEvent(self, evento):
        super().showEvent(evento)
        n = len(QApplication.screens())
        self.aviso_ventana.setText(f"{n} monitor{'es' if n != 1 else ''} detectado{'s' if n != 1 else ''}. "
                                  + ("Enfoca la ventana que quieras mover."
                                     if n > 1 else "La V necesita otro monitor para mover una ventana."))

    def mostrar(self):
        self.apertura_solicitada.emit()
