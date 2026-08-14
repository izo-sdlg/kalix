import time
import json
import queue
import threading
from pynput import keyboard, mouse
from pynput.keyboard import Controller as KeyboardController, Key, KeyCode
from pynput.mouse import Controller as MouseController, Button
from kalix_database import KalixDatabase

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

class MacroEngine:
    """
    Córtex Motor Avanzado.
    Graba y reproduce secuencias exactas de teclado y ratón, soportando
    atajos complejos (Hotkeys) y bloqueando colisiones con la interfaz gráfica.
    """
    def __init__(self):
        self.teclado = KeyboardController()
        self.raton = MouseController()
        self.db = KalixDatabase()
        
        self.grabando = False
        self.eventos = []
        # FIX #13: los callbacks de pynput corren en hilos propios (uno para teclado,
        # otro para ratón) y escribían directo a self.eventos + self.tiempo_inicio sin
        # sincronización -> race condition real en el cálculo de 'retraso'. Ahora cada
        # callback solo hace un put() a esta Queue (thread-safe por diseño) con un
        # timestamp absoluto; el cálculo de retrasos se hace después, en un solo hilo,
        # al vaciar la cola en detener_escucha().
        self._eventos_queue = queue.Queue()
        self.tiempo_inicio = 0
        self.teclado_listener = None
        self.raton_listener = None
        self.overlay_ref = None # Referencia al HUD para ignorar sus clics

    def iniciar_grabacion(self, overlay_widget=None):
        self.overlay_ref = overlay_widget
        self.eventos = []
        self._eventos_queue = queue.Queue()  # limpia cualquier residuo de una grabación anterior
        self.grabando = True
        self.tiempo_inicio = time.time()

        # MODIFICACIÓN: Ahora escuchamos por separado cuando la tecla baja y cuando sube
        self.teclado_listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self.raton_listener = mouse.Listener(on_click=self._on_click)

        self.teclado_listener.start()
        self.raton_listener.start()
        print("[MACRO ENGINE] 🔴 Grabando Teclado y Ratón (Escudo HUD Activado)...")

    def detener_escucha(self):
        """Detiene los espías de hardware antes de pedir el nombre en la interfaz."""
        self.grabando = False
        if self.teclado_listener:
            self.teclado_listener.stop()
        if self.raton_listener:
            self.raton_listener.stop()

        # FIX #13: vaciamos la Queue (ya no hay hilos escribiendo, es seguro) y
        # calculamos 'retraso' de forma secuencial, en un solo hilo, a partir de
        # los timestamps absolutos capturados por cada callback.
        eventos_crudos = []
        while True:
            try:
                eventos_crudos.append(self._eventos_queue.get_nowait())
            except queue.Empty:
                break

        self.eventos = []
        tiempo_previo = self.tiempo_inicio
        for evento in eventos_crudos:
            ts = evento.pop('_timestamp')
            evento['retraso'] = ts - tiempo_previo
            tiempo_previo = ts
            self.eventos.append(evento)

        print(f"[MACRO ENGINE] ⏹️ Escucha detenida. Eventos capturados: {len(self.eventos)}")
        return self.eventos

    def guardar_eventos(self, nombre, eventos_capturados):
        """Inyecta la secuencia en el hipocampo estructurado (SQLite)."""
        if not eventos_capturados:
            print("[MACRO ENGINE] ⚠️ Macro vacía, no se guardará nada.")
            return False
            
        self.db.guardar_macro(nombre, eventos_capturados)
        return True

    def _es_clic_en_hud(self, x, y):
        """Filtro espacial: Si el clic ocurre dentro del HUD, se ignora."""
        if self.overlay_ref:
            try:
                geo = self.overlay_ref.geometry()
                # Verifica si las coordenadas X, Y del ratón chocan con la ventana del HUD
                if (geo.x() <= x <= geo.x() + geo.width() and 
                    geo.y() <= y <= geo.y() + geo.height()):
                    return True
            except Exception:
                pass
        return False

    def _tecla_a_string(self, key):
        """Serializa objetos de teclado a texto para la base de datos JSON."""
        if isinstance(key, Key):
            return f"Key.{key.name}"
        elif hasattr(key, 'vk') and key.vk is not None:
            return f"KeyCode.{key.vk}"
        return str(key).replace("'", "")

    # ==========================================
    # 🕵️‍♂️ CAPTURA DE EVENTOS EN TIEMPO REAL
    # ==========================================
    def _on_press(self, key):
        if not self.grabando: return
        self._eventos_queue.put({
            'tipo': 'teclado_press',
            'tecla': self._tecla_a_string(key),
            '_timestamp': time.time()
        })

    def _on_release(self, key):
        if not self.grabando: return
        self._eventos_queue.put({
            'tipo': 'teclado_release',
            'tecla': self._tecla_a_string(key),
            '_timestamp': time.time()
        })

    def _on_click(self, x, y, button, pressed):
        if not self.grabando: return
            
        # El Escudo: Evitamos grabar clics hechos para detener la grabación
        if self._es_clic_en_hud(x, y):
            return
            
        self._eventos_queue.put({
            'tipo': 'raton_click',
            'x': x,
            'y': y,
            'boton': button.name,
            'pressed': pressed,
            '_timestamp': time.time()
        })

    # ==========================================
    # 🚀 REPRODUCCIÓN FANTASMA
    # ==========================================
    def ejecutar_macro(self, nombre):
        """Busca y reproduce una rutina guardada en segundo plano."""
        print(f"[MACRO ENGINE] 🚀 Preparando macro: {nombre}")
        resultado = self.db.cargar_macro(nombre)
        
        if not resultado:
            print("[MACRO ENGINE] ❌ Rutina no encontrada en la base de datos.")
            return False, "Macro no encontrada"

        eventos_guardados = json.loads(resultado[0])
        # Usamos threading para que la PC no se congele mientras se mueve el mouse
        threading.Thread(target=self._reproducir, args=(eventos_guardados,), daemon=True).start()
        return True, "Ejecutando..."

    def _string_a_tecla(self, tecla_str):
        """Deserializa el texto de vuelta a teclas ejecutables por Python."""
        if tecla_str.startswith('Key.'):
            return getattr(Key, tecla_str.replace('Key.', ''), None)
        elif tecla_str.startswith('KeyCode.'):
            vk = int(tecla_str.replace('KeyCode.', ''))
            return KeyCode.from_vk(vk)
        else:
            return tecla_str

    def _reproducir(self, eventos):
        """El algoritmo que mueve los hilos invisibles del teclado y ratón."""
        eventos_fallidos = 0
        for indice, evento in enumerate(eventos):
            # FIX #12: cada evento se ejecuta en su propio try/except. Antes, si una
            # tecla no podía deserializarse (p.ej. _string_a_tecla lanzaba ValueError
            # con un vk corrupto), la excepción no se atrapaba en ningún lado y mataba
            # el hilo entero, interrumpiendo el resto de la macro sin aviso.
            try:
                time.sleep(evento['retraso'])

                if evento['tipo'] == 'teclado_press':
                    tecla = self._string_a_tecla(evento['tecla'])
                    if tecla: self.teclado.press(tecla)

                elif evento['tipo'] == 'teclado_release':
                    tecla = self._string_a_tecla(evento['tecla'])
                    if tecla: self.teclado.release(tecla)

                elif evento['tipo'] == 'raton_click':
                    self.raton.position = (evento['x'], evento['y'])
                    time.sleep(0.01) # Microsuspensión para asegurar el renderizado
                    boton = getattr(Button, evento['boton'], Button.left)

                    if evento['pressed']:
                        self.raton.press(boton)
                    else:
                        self.raton.release(boton)

            except Exception as e:
                eventos_fallidos += 1
                print(f"[MACRO ENGINE] ⚠️ Evento #{indice} ({evento.get('tipo', '?')}) falló y fue omitido: {e}")
                continue

        if eventos_fallidos:
            print(f"[MACRO ENGINE] ✅ Secuencia motriz finalizada con {eventos_fallidos} evento(s) omitido(s).")
        else:
            print("[MACRO ENGINE] ✅ Secuencia motriz finalizada con éxito.")