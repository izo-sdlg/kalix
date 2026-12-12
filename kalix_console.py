"""
KALIX - Blindaje de Consola
===========================
Importar este módulo (idealmente lo PRIMERO de todo) arregla el mayor
problema silencioso de KALIX en Windows.

El problema
-----------
Casi todos los módulos de KALIX imprimen mensajes con emojis
("💾 Macro guardada", "🔴 Grabando", "⏱️ Reloj en línea"). La consola de
Windows arranca en el codepage cp1252, que no sabe representar esos
caracteres, así que un simple print() lanza:

    UnicodeEncodeError: 'charmap' codec can't encode character '\\U0001f527'

Eso no es un mensaje feo: es una EXCEPCIÓN que mata el hilo donde ocurre.
Un print de diagnóstico dentro del scheduler o del motor de macros podía
tumbar ese subsistema entero sin dejar rastro claro.

La solución
-----------
Reconfiguramos stdout/stderr a UTF-8 con errors="replace". El "replace" es
la red de seguridad: aunque el terminal siga sin poder mostrar un símbolo,
se dibuja un '?' en vez de reventar. Un print jamás debe poder matar a KALIX.

Uso:
    import kalix_console   # basta con importarlo
"""

import os
import sys


def configurar_consola():
    """Deja stdout/stderr a prueba de emojis. Seguro de llamar varias veces."""
    # 1. Habilitar secuencias ANSI (colores) en la consola de Windows 10+
    if os.name == "nt":
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            handle = kernel32.GetStdHandle(-11)
            if handle and handle != -1:
                modo = ctypes.c_uint32()
                if kernel32.GetConsoleMode(handle, ctypes.byref(modo)):
                    ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
                    kernel32.SetConsoleMode(
                        handle, modo.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING
                    )
        except Exception:
            pass

    # 2. Forzar UTF-8 con degradación elegante en lugar de excepción.
    #    Cuando KALIX corre empaquetado con pythonw.exe no hay consola y
    #    sys.stdout puede ser None: por eso el guard antes de tocar nada.
    for flujo in ("stdout", "stderr"):
        canal = getattr(sys, flujo, None)
        if canal is None:
            continue
        try:
            canal.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            # Python < 3.7 o flujo no reconfigurable (redirigido a un pipe raro).
            pass


# Se ejecuta al importar: por eso basta con "import kalix_console".
configurar_consola()
