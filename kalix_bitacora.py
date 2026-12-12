"""Bitácora de sesión: lectura, búsqueda y exportación, sin modificar los logs."""
from datetime import datetime
from html import escape
import re

from PyQt6.QtCore import Qt, QPoint, QSaveFile, QIODevice, QSize, pyqtSignal
from PyQt6.QtGui import QTextCursor
from PyQt6.QtWidgets import (
    QFileDialog, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QTabBar, QTextEdit, QVBoxLayout,
)

from disenos.isla.tema import Interruptor, PulsoEstado, TarjetaLuz, icono_vector
from kalix_estilo import controles_materia


class RegistroActividad(QTextEdit):
    cambiado = pyqtSignal()
    lectura_anterior = pyqtSignal()
    LIMITE = 2000

    def __init__(self, paleta, parent=None, en_isla=True):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setObjectName("RegistroActividad")
        self.setAccessibleName("Actividad de la sesión de Kalix")
        self.setPlaceholderText("Aquí aparecerá la actividad de esta sesión.")
        self.entradas = []
        self.paleta = paleta
        self.consulta = ""
        self.categoria = "todos"
        self.seguir = True
        self.en_isla = True
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        barra = self.verticalScrollBar()
        barra.actionTriggered.connect(lambda _: self._revisar_scroll(barra.value(), barra.sliderPosition()))

    def _revisar_scroll(self, previo, actual):
        if self.seguir and actual < previo:
            self.lectura_anterior.emit()

    def keyPressEvent(self, event):
        previo = self.verticalScrollBar().value()
        super().keyPressEvent(event)
        self._revisar_scroll(previo, self.verticalScrollBar().value())

    def wheelEvent(self, event):
        previo = self.verticalScrollBar().value()
        super().wheelEvent(event)
        self._revisar_scroll(previo, self.verticalScrollBar().value())

    @staticmethod
    def clasificar(texto):
        t = texto.casefold()
        if any(marca in t for marca in ("❌", "⚠", "[error]", "falló", "fallo", "no disponible", "error:")):
            return "avisos", "AVISO"
        if "[user]" in t or "[usuario]" in t:
            return "conversacion", "TÚ"
        if "[kalix]" in t or re.search(r"\[kalix\s*\([^)]+\)\]", t):
            return "conversacion", "KALIX"
        if "[voz]" in t or "micrófono" in t or "[microfono]" in t:
            return "voz", "VOZ"
        if any(marca in t for marca in ("macro", "[acción]", "[accion]", "cola:", "captura", "descarg")):
            return "acciones", "ACCIÓN"
        return "sistema", "SISTEMA"

    def append(self, contenido):
        crudo = str(contenido)
        categoria, rol = self.clasificar(crudo)
        cuerpo = re.sub(
            r"^\s*(?:>+\s*)?(?:\[(?:USER|USUARIO|KALIX(?:\s*\([^)]+\))?|SISTEMA|VOZ|MICRÓFONO|MICROFONO)\]\s*:?[ \t]*\r?\n?)?",
            "",
            crudo,
            flags=re.I,
        )
        entrada = {"hora": datetime.now().strftime("%H:%M:%S"), "texto": cuerpo,
                   "crudo": crudo, "categoria": categoria, "rol": rol}
        self.entradas.append(entrada)
        caducada = self.entradas.pop(0) if len(self.entradas) > self.LIMITE else None
        self._actualizar_lectura(entrada, caducada)
        self.cambiado.emit()

    def _actualizar_lectura(self, entrada, caducada):
        quitar = caducada and self._coincide(caducada)
        agregar = self._coincide(entrada)
        if not (quitar or agregar):
            return
        # El cursor de escritura es independiente de la selección del lector.
        barra = self.verticalScrollBar()
        ancla = self.cursorForPosition(QPoint(1, 1))
        altura = self.cursorRect(ancla).top()
        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        if quitar:
            cursor.movePosition(QTextCursor.MoveOperation.NextBlock, QTextCursor.MoveMode.KeepAnchor)
            if not cursor.hasSelection():
                cursor.movePosition(QTextCursor.MoveOperation.End, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
        if agregar:
            cursor.movePosition(QTextCursor.MoveOperation.End)
            if not self.document().isEmpty():
                cursor.insertBlock()
            cursor.insertHtml(self._html(entrada))
        cursor.endEditBlock()
        if self.seguir:
            barra.setValue(barra.maximum())
        else:
            barra.setValue(barra.value() + self.cursorRect(ancla).top() - altura)

    def _coincide(self, entrada):
        return ((self.categoria == "todos" or entrada["categoria"] == self.categoria)
                and self.consulta in entrada["crudo"].casefold())

    def _html(self, entrada):
        cuerpo = escape(entrada["texto"]).replace("\n", "<br>")
        colores = {
            "avisos": "#e69f45",
            "voz": "#5eb6ff",
            "acciones": "#4fd18b",
            "conversacion": "#a896ff" if entrada["rol"] == "KALIX" else "#f5f5f7",
            "sistema": "#8e8ea0",
        }
        c_rol = colores.get(entrada["categoria"], "#5eb6ff")
        return (f"<span style='color:{c_rol};font-family:Consolas,monospace;font-size:10px;font-weight:700'>{entrada['rol']}</span>"
                f"&nbsp;&nbsp;<span style='color:#71717a;font-family:Consolas,monospace;font-size:10px'>{entrada['hora']}</span><br>"
                f"<span style='font-size:12px;color:#ececf2'>{cuerpo}</span>")

    def _repintar(self):
        posicion = self.verticalScrollBar().value()
        filas = (self._html(e) for e in self.entradas if self._coincide(e))
        self.setHtml("".join(f"<p style='margin:0'>{fila}</p>" for fila in filas))
        barra = self.verticalScrollBar()
        barra.setValue(barra.maximum() if self.seguir else min(posicion, barra.maximum()))

    def filtrar(self, consulta="", categoria="todos"):
        self.consulta = consulta.strip().casefold()
        self.categoria = categoria
        self._repintar()
        self.cambiado.emit()

    def aplicar_paleta(self, p):
        self.paleta = p
        self._repintar()

    def texto_exportable(self):
        return "\n".join(f"{e['hora']}  {e['crudo']}" for e in self.entradas)


class PanelBitacora(QFrame):
    def __init__(self, paleta, parent=None, en_isla=True):
        super().__init__(parent)
        self.en_isla = True
        self.setObjectName("CajonBitacora")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        caja = QVBoxLayout(self)
        caja.setContentsMargins(4, 2, 4, 4)
        caja.setSpacing(8)

        cabecera = QHBoxLayout()
        cabecera.setSpacing(8)
        ico_b = QLabel()
        ico_b.setPixmap(icono_vector("bitacora", "#5eb6ff", tam=17).pixmap(QSize(17, 17)))
        cabecera.addWidget(ico_b)
        self.titulo = QLabel("Actividad de la sesión")
        self.titulo.setProperty("papel", "titulo")
        cabecera.addWidget(self.titulo)
        self.pulso_bitacora = PulsoEstado("EN VIVO", "#4fd18b", vivo=True)
        cabecera.addWidget(self.pulso_bitacora)
        cabecera.addStretch()
        self.seguir = Interruptor("Seguir en vivo", acento="#f5f5f7")
        self.seguir.setChecked(True)
        cabecera.addWidget(self.seguir)
        caja.addLayout(cabecera)

        self.busqueda = QLineEdit()
        self.busqueda.setPlaceholderText("Buscar en esta sesión…")
        self.busqueda.setClearButtonEnabled(True)
        self.busqueda.setAccessibleName("Buscar en la bitácora")
        caja.addWidget(self.busqueda)

        filtros = QHBoxLayout()
        self.filtro = QTabBar()
        for etiqueta, clave in (("Todo", "todos"), ("Conversación", "conversacion"),
                                ("Voz", "voz"), ("Acciones", "acciones"),
                                ("Sistema", "sistema"), ("Avisos", "avisos")):
            self.filtro.setTabData(self.filtro.addTab(etiqueta), clave)
        self.filtro.setAccessibleName("Filtrar actividad")
        self.filtro.setDrawBase(False)
        self.filtro.setExpanding(False)
        filtros.addWidget(self.filtro)
        filtros.addStretch()
        caja.addLayout(filtros)

        self.registro = RegistroActividad(paleta)
        self.registro.lectura_anterior.connect(lambda: self.seguir.setChecked(False))
        marco_reg = TarjetaLuz("#5eb6ff", intensidad=0.40, radio=16)
        ml = QVBoxLayout(marco_reg)
        ml.setContentsMargins(8, 8, 8, 8)
        ml.addWidget(self.registro)
        caja.addWidget(marco_reg, 1)

        pie = QHBoxLayout()
        self.contador = QLabel("Todavía no hay actividad")
        self.contador.setProperty("papel", "ayuda")
        self.exportar = QPushButton("Exportar sesión…")
        self.exportar.setIcon(icono_vector("exportar", "#5eb6ff", tam=14))
        self.exportar.setIconSize(QSize(14, 14))
        self.exportar.clicked.connect(self.exportar_sesion)
        pie.addWidget(self.contador, 1)
        pie.addWidget(self.exportar)
        caja.addLayout(pie)

        self.busqueda.textChanged.connect(self._filtrar)
        self.filtro.currentChanged.connect(self._filtrar)
        self.seguir.toggled.connect(self._seguir)
        self.registro.cambiado.connect(self._contar)
        self.aplicar_paleta(paleta)

    def _filtrar(self, *_):
        categoria = self.filtro.tabData(self.filtro.currentIndex())
        self.registro.filtrar(self.busqueda.text(), categoria)

    def _seguir(self, activo):
        self.registro.seguir = bool(activo)
        self.pulso_bitacora.configurar("EN VIVO" if activo else "PAUSADA",
                                       "#4fd18b" if activo else "#71717a", vivo=bool(activo))
        if activo:
            barra = self.registro.verticalScrollBar()
            barra.setValue(barra.maximum())

    def _contar(self):
        total = len(self.registro.entradas)
        visibles = sum(self.registro._coincide(e) for e in self.registro.entradas)
        self.contador.setText(f"{visibles} de {total} entradas" if total else "Todavía no hay actividad")
        buscando = self.registro.consulta or self.registro.categoria != "todos"
        self.registro.setPlaceholderText("Ninguna entrada coincide con estos filtros." if buscando else
                                         "Aquí aparecerá la actividad de esta sesión.")
        self.exportar.setEnabled(bool(total))

    def aplicar_paleta(self, p):
        self.setStyleSheet(controles_materia(p) + """
            QFrame#CajonBitacora {
                background: transparent;
                border: none;
            }
            QLabel[papel='titulo'] { font-family: 'Segoe UI'; font-size: 16px; font-weight: 600; color: #f5f5f7; }
            QLabel[papel='ayuda'] { color: #8e8e9b; font-size: 11px; }
            QTextEdit#RegistroActividad {
                background: transparent;
                color: #f5f5f7;
                border: none;
                padding: 4px 6px;
            }
            QLineEdit {
                background: #0e0e13;
                color: #f5f5f7;
                border: 1px solid rgba(255, 255, 255, 0.09);
                border-radius: 10px;
                padding: 7px 11px;
            }
            QLineEdit:focus, QTextEdit#RegistroActividad:focus {
                border-color: rgba(255, 255, 255, 0.28);
            }
            QTabBar::tab {
                background: #17171e;
                color: #9e9ea9;
                padding: 5px 11px;
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 9px;
                margin-right: 4px;
                font-size: 11px;
            }
            QTabBar::tab:hover:!selected { background: #20202a; color: #ececf2; }
            QTabBar::tab:selected {
                background: #f5f5f7;
                color: #09090b;
                border-color: #f5f5f7;
                font-weight: 600;
            }
            QPushButton {
                background: #1b1b22;
                color: #ececf2;
                border: 1px solid rgba(255, 255, 255, 0.10);
                border-radius: 10px;
                padding: 6px 12px;
            }
            QPushButton:hover { background: #25252f; border-color: rgba(255, 255, 255, 0.20); }
            QPushButton:disabled { background: #121217; color: #5a5a66; border-color: rgba(255, 255, 255, 0.04); }
        """)
        self.registro.aplicar_paleta(p)
        self._contar()

    def exportar_sesion(self):
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar bitácora de sesión", "kalix-bitacora.txt", "Texto (*.txt)")
        if not ruta:
            return
        archivo = QSaveFile(ruta)
        datos = self.registro.texto_exportable().encode("utf-8")
        if not archivo.open(QIODevice.OpenModeFlag.WriteOnly):
            self.contador.setText("No pude abrir el destino. Prueba otra carpeta.")
            return
        if archivo.write(datos) != len(datos):
            archivo.cancelWriting()
            self.contador.setText("No pude escribir el archivo completo.")
            return
        if archivo.commit():
            self.contador.setText("Sesión exportada")
        else:
            self.contador.setText("No pude guardar la sesión. Prueba otra carpeta.")
