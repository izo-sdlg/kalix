"""Navegación y transición de las superficies de la isla en estilo Obsidiana."""
from PyQt6.QtCore import QEvent, QPointF, QSize, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from disenos.isla.tema import icono_vector


def flecha_despliegue(boton, abierto):
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(pixmap)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setPen(QPen(QColor("#a1a1aa"), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    alto, bajo = (15, 9) if abierto else (9, 15)
    trazo = QPainterPath(QPointF(4, alto))
    trazo.lineTo(12, bajo)
    trazo.lineTo(20, alto)
    pintor.drawPath(trazo)
    pintor.end()
    boton.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
    boton.setIconSize(QSize(11, 11))
    boton.setIcon(QIcon(pixmap))


class MenuSecciones(QScrollArea):
    def __init__(self, abrir, cerrar):
        super().__init__()
        self.cerrar = cerrar
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setStyleSheet("""
            QScrollArea, QWidget#Secciones { background: #08080a; border: 0; }
            QLabel { background: transparent; color: #f5f5f7; }
            QLabel#Grupo {
                color: #7e7e8a;
                font: 600 10px 'Consolas', 'Cascadia Mono', monospace;
                letter-spacing: 1.5px;
                padding-top: 4px;
            }
            QPushButton#Destino {
                background: #141419;
                border: 1px solid rgba(255, 255, 255, 0.07);
                border-radius: 12px;
                text-align: left;
                padding: 0;
            }
            QPushButton#Destino:checked {
                background: #20202a;
                border-color: rgba(255, 255, 255, 0.28);
            }
            QPushButton#Destino:hover, QPushButton#Destino:focus {
                background: #1c1c24;
                border-color: rgba(255, 255, 255, 0.18);
            }
        """)
        contenido = QWidget()
        contenido.setObjectName("Secciones")
        self.setWidget(contenido)
        layout = QVBoxLayout(contenido)
        layout.setContentsMargins(6, 2, 6, 8)
        layout.setSpacing(6)
        self.destinos = {}
        grupos = (
            ("ESPACIO", "#8e7ce6", (
                ("Conversación", "conversacion", "#5eb6ff"),
                ("Contexto", "contexto", "#8e7ce6"),
                ("Encargos", "encargos", "#5ec4a8"),
                ("Momentos", "momentos", "#b79cf2"),
                ("Rutinas", "rutinas", "#68b5c4"),
                ("Confirmaciones", "confirmaciones", "#e69f45"),
            )),
            ("HERRAMIENTAS", "#5eb6ff", (
                ("Voz y gestos", "voz", "#5eb6ff"),
                ("Control de manos", "manos", "#5ec4a8"),
                ("Bitácora", "bitacora", "#a1a1aa"),
                ("Mimo", "mimo", "#f5f5f7"),
                ("Bandeja", "bandeja", "#68a4df"),
                ("Portapapeles", "portapapeles", "#9d94bb"),
            )),
            ("PREFERENCIAS", "#c99672", (
                ("Ajustes de la isla", "isla", "#f5f5f7"),
                ("Ajustes de Kalix", "ajustes", "#c99672"),
            )),
        )
        for grupo, _tono, secciones in grupos:
            titulo = QLabel(grupo)
            titulo.setObjectName("Grupo")
            layout.addWidget(titulo)
            grid = QGridLayout()
            grid.setSpacing(7)
            for i, (nombre, icono, color) in enumerate(secciones):
                b = QPushButton()
                b.setObjectName("Destino")
                b.setAccessibleName(nombre)
                b.setCheckable(True)
                b.setMinimumHeight(42)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                fila = QHBoxLayout(b)
                fila.setContentsMargins(10, 0, 10, 0)
                fila.setSpacing(9)
                dibujo = QLabel()
                dibujo.setFixedSize(20, 20)
                dibujo.setPixmap(icono_vector(icono, color, tam=18).pixmap(QSize(18, 18)))
                dibujo.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                fila.addWidget(dibujo)
                etiqueta = QLabel(nombre)
                etiqueta.setStyleSheet("font-size: 12px; font-weight: 500; color: #ececf2;")
                etiqueta.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
                fila.addWidget(etiqueta, 1)
                b.clicked.connect(lambda _, n=nombre: abrir(n))
                self.destinos[nombre] = b
                b.installEventFilter(self)
                grid.addWidget(b, i // 3, i % 3)
            for col in range(3):
                grid.setColumnStretch(col, 1)
            layout.addLayout(grid)
            layout.addSpacing(3)
        layout.addStretch()

    def marcar(self, seccion):
        for nombre, boton in self.destinos.items():
            boton.setChecked(nombre == seccion)

    def eventFilter(self, objeto, evento):
        if evento.type() in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and evento.key() == Qt.Key.Key_Escape:
            evento.accept()
            if evento.type() == QEvent.Type.KeyPress:
                self.cerrar()
            return True
        return super().eventFilter(objeto, evento)
