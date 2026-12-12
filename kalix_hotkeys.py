"""
Atajo global de emergencia de KALIX.

El problema que resuelve
------------------------
KALIX puede tomar el control del teclado y del ratón: el piloto automático
repite una macro en bucle, y una macro es una secuencia de clics y
pulsaciones reales. Cuando eso se descontrola, el usuario no puede pararlo
por los medios normales -no puede escribir en la barra de comandos porque
KALIX le está robando el teclado, y decir "para" por voz depende de que el
micrófono le entienda a la primera-.

El Panel de Control ya ofrecía un `kill_switch` (ctrl+shift+q) desde hacía
versiones, pero era una casilla que se guardaba en el JSON y no la leía
nadie: prometía un freno de emergencia que no existía.

Qué hace al pulsarlo
--------------------
    una vez     freno: calla, vacía la cola, detiene el piloto automático,
                las macros, el centinela y el lector continuo. KALIX sigue
                vivo y escuchando.
    dos veces   (en menos de 2 segundos) apaga KALIX del todo.

La doble pulsación existe para que un resbalón en el teclado no cierre la
sesión: frenar es reversible, apagar no.

Sobre el hilo
-------------
pynput entrega las pulsaciones en un hilo propio. Tocar widgets de Qt desde
ahí revienta la aplicación, así que quien use este módulo tiene que
reenviar la llamada al hilo de la interfaz (con una señal de Qt). Aquí no
se asume nada de eso: este módulo solo avisa.
"""
import threading
import time

import kalix_console  # noqa: F401


#: Nombres que pynput espera entre <> por ser teclas y no caracteres.
#: "win" y "windows" se traducen a <cmd>, que es como pynput llama a la
#: tecla de Windows.
_TECLAS_ESPECIALES = {
    "ctrl": "ctrl", "control": "ctrl",
    "alt": "alt", "altgr": "alt_gr",
    "shift": "shift",
    "cmd": "cmd", "win": "cmd", "windows": "cmd", "super": "cmd",
    "esc": "esc", "escape": "esc",
    "space": "space", "espacio": "space",
    "tab": "tab", "enter": "enter", "intro": "enter", "return": "enter",
    "backspace": "backspace", "delete": "delete", "supr": "delete",
    "insert": "insert", "home": "home", "end": "end",
    "pageup": "page_up", "pagedown": "page_down",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "pause": "pause", "print_screen": "print_screen",
}


def traducir_combinacion(texto):
    """
    Pasa "ctrl+shift+q" al formato de pynput: "<ctrl>+<shift>+q".

    Devuelve None si la combinación no se entiende, para que quien llame
    pueda avisar en vez de quedarse sin freno en silencio.
    """
    if not texto or not str(texto).strip():
        return None

    partes = [p.strip().lower() for p in str(texto).split("+") if p.strip()]
    if not partes:
        return None

    traducidas = []
    for parte in partes:
        if parte in _TECLAS_ESPECIALES:
            traducidas.append(f"<{_TECLAS_ESPECIALES[parte]}>")
        elif len(parte) == 1:
            traducidas.append(parte)
        elif parte.startswith("f") and parte[1:].isdigit() and 1 <= int(parte[1:]) <= 24:
            traducidas.append(f"<{parte}>")
        else:
            return None  # no sabemos qué tecla es: mejor decirlo

    # Una combinación de una sola tecla normal ("q") sería un desastre:
    # cualquier "q" que el usuario escribiera dispararía el freno.
    if len(traducidas) < 2:
        return None

    return "+".join(traducidas)


class AtajoDeEmergencia:
    """
    Vigila una combinación de teclas en todo el sistema y avisa.

    Se le dan dos funciones: `al_frenar` para la primera pulsación y
    `al_apagar` para la segunda dentro de la ventana. Ambas se llaman desde
    el hilo de pynput.
    """

    VENTANA_DOBLE = 2.0  # segundos entre las dos pulsaciones

    def __init__(self, combinacion, al_frenar, al_apagar=None,
                 ventana_doble=None):
        self.combinacion = combinacion
        self.al_frenar = al_frenar
        self.al_apagar = al_apagar
        self.ventana_doble = (self.VENTANA_DOBLE if ventana_doble is None
                              else ventana_doble)

        self.motivo = ""          # por qué no se pudo arrancar, si es el caso
        self._escucha = None
        self._ultima_pulsacion = 0.0
        self._candado = threading.Lock()

    @property
    def activo(self):
        return self._escucha is not None

    def arrancar(self, reloj=time.monotonic):
        """
        Empieza a vigilar. Devuelve True si se pudo.

        `reloj` es inyectable para poder probar la doble pulsación sin
        depender del tiempo real.
        """
        self._reloj = reloj
        if self._escucha is not None:
            return True

        combinacion = traducir_combinacion(self.combinacion)
        if combinacion is None:
            self.motivo = (f"No entiendo la combinación '{self.combinacion}'. "
                           f"Escríbela como 'ctrl+shift+q'.")
            return False

        try:
            from pynput import keyboard

            self._escucha = keyboard.GlobalHotKeys({combinacion: self.pulsar})
            self._escucha.daemon = True
            self._escucha.start()
            return True
        except Exception as e:
            # Sin permisos, sin sesión gráfica, pynput no disponible... El
            # freno es un extra: que falte no puede impedir que KALIX
            # arranque.
            self._escucha = None
            self.motivo = str(e)
            return False

    def detener(self):
        escucha = self._escucha
        self._escucha = None
        if escucha is not None:
            try:
                escucha.stop()
            except Exception:
                pass
            if threading.current_thread() is not escucha and hasattr(escucha, "join"):
                try:
                    escucha.join(timeout=0.5)
                except Exception:
                    pass

    def pulsar(self):
        """
        Una pulsación de la combinación.

        Público a propósito: es el punto por el que se puede probar todo el
        comportamiento sin tocar el teclado.
        """
        ahora = getattr(self, "_reloj", time.monotonic)()

        with self._candado:
            doble = (self._ultima_pulsacion > 0
                     and (ahora - self._ultima_pulsacion) <= self.ventana_doble)
            # Tras un apagado no se reinicia el contador: da igual, el
            # proceso se va. Tras un freno sí, para poder encadenar.
            self._ultima_pulsacion = 0.0 if doble else ahora

        callback = self.al_apagar if (doble and self.al_apagar is not None) else self.al_frenar
        if callback is None:
            return
        try:
            callback()
        except Exception as e:
            print(f"[ATAJO EMERGENCIA] ⚠️ Error en callback: {e}")
