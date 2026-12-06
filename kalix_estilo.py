"""Controles de Materia compartidos por las superficies auxiliares de Kalix."""


def fondo_transparente(widget):
    """Se aplica al contenedor, sin borrar el fondo de sus controles hijos."""
    if not widget.objectName():
        widget.setObjectName("ContenedorTransparente")
    widget.setStyleSheet(f"#{widget.objectName()} {{ background: transparent; }}")


def controles_materia(p):
    borde = p.get("borde", p["superficie"])
    return f"""
        QWidget {{ background: transparent; color: {p['texto']}; font-family: 'Segoe UI'; font-size: 12px; }}
        QDialog {{ background: {p['lienzo']}; }}
        QLabel {{ background: transparent; border: none; }}
        QLabel[papel='ceja'] {{ color: {p['texto_tenue_solido']}; font-size: 10px; letter-spacing: 2px; }}
        QLabel[papel='titulo'] {{ color: {p['texto']}; font-family: Georgia; font-size: 32px; font-weight: 400; }}
        QLabel[papel='ayuda'] {{ color: {p['texto_tenue_solido']}; font-size: 11px; }}
        QPushButton {{ color: {p['texto']}; background: {p['mate']}; border: 1px solid {borde};
            border-radius: 9px; padding: 8px 12px; min-height: 18px; }}
        QPushButton:hover {{ background: {p['superficie']}; border-color: {p['senal']}; }}
        QPushButton:focus {{ border: 1px solid {p['senal']}; }}
        QPushButton:disabled {{ color: {p['texto_tenue_solido']}; background: transparent; border-color: {borde}; }}
        QPushButton[principal='true'] {{ background: {p['senal']}; color: {p['lienzo']}; border: none; font-weight: 600; }}
        QComboBox, QLineEdit, QSpinBox, QTextEdit, QPlainTextEdit {{
            background: {p['mate']}; color: {p['texto']}; border: 1px solid {borde};
            border-radius: 9px; padding: 8px 10px; min-height: 20px;
            selection-background-color: {p['senal']}; selection-color: {p['lienzo']}; }}
        QComboBox:focus, QLineEdit:focus, QSpinBox:focus, QTextEdit:focus {{ border-color: {p['senal']}; }}
        QComboBox::drop-down {{ border: none; width: 24px; }}
        QComboBox QAbstractItemView {{ background: {p['mate']}; color: {p['texto']};
            border: 1px solid {borde}; selection-background-color: {p['superficie']}; selection-color: {p['senal']}; }}
        QCheckBox {{ color: {p['texto']}; spacing: 8px; padding: 3px 0; }}
        QSlider::groove:horizontal {{ background: {p['superficie']}; height: 4px; border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {p['senal']}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ background: {p['senal']}; width: 14px; height: 14px;
            margin: -5px 0; border-radius: 7px; }}
        QScrollArea, QStackedWidget, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
        QScrollBar:vertical {{ background: transparent; width: 7px; margin: 3px 0; }}
        QScrollBar::handle:vertical {{ background: {borde}; min-height: 32px; border-radius: 3px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    """
