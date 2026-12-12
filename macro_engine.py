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
        # Los callbacks de pynput corren en hilos distintos y encolan eventos con
        # timestamp absoluto; el cálculo de retrasos se hace en detener_escucha().
        self._eventos_queue = queue.Queue()
        self._grabacion_lock = threading.Lock()
        self.tiempo_inicio = 0
        self.teclado_listener = None
        self.raton_listener = None
        self.overlay_ref = None # Referencia al HUD para ignorar sus clics
        self._overlay_hwnd = None
        self._hud_rect_cache = None
        # Cada encargo tiene su propia cancelación, incluida la espera en
        # cola. Las secuencias se serializan para no mezclar teclas retenidas.
        self._ejecucion_lock = threading.Lock()
        self._reproduccion_lock = threading.RLock()
        self._reproducciones = set()

    def _detener_listeners(self):
        """Detiene y libera ambos listeners de hardware de forma independiente."""
        for attr in ("teclado_listener", "raton_listener"):
            listener = getattr(self, attr, None)
            setattr(self, attr, None)
            if listener is not None:
                try:
                    listener.stop()
                except Exception as e:
                    print(f"[MACRO ENGINE] ⚠️ Error deteniendo {attr}: {e}")

    @staticmethod
    def _rect_widget_fisico(widget):
        """Calcula (x1, y1, x2, y2) en píxeles físicos para un widget Qt."""
        geo = widget.frameGeometry() if hasattr(widget, "frameGeometry") else widget.geometry()
        dpr = 1.0
        if hasattr(widget, "devicePixelRatioF"):
            try:
                dpr = float(widget.devicePixelRatioF()) or 1.0
            except Exception:
                dpr = 1.0
        x1 = geo.x() * dpr
        y1 = geo.y() * dpr
        x2 = (geo.x() + geo.width()) * dpr
        y2 = (geo.y() + geo.height()) * dpr
        return (x1, y1, x2, y2)

    def _capturar_geometria_hud(self, overlay_widget):
        """Captura HWND (Windows) y rectángulo físico desde el hilo de la GUI."""
        self._overlay_hwnd = None
        self._hud_rect_cache = None
        if overlay_widget is None:
            return
        try:
            import os
            if os.name == "nt" and hasattr(overlay_widget, "winId"):
                hwnd = int(overlay_widget.winId())
                if hwnd:
                    self._overlay_hwnd = hwnd
        except Exception:
            self._overlay_hwnd = None
        try:
            self._hud_rect_cache = self._rect_widget_fisico(overlay_widget)
        except Exception:
            self._hud_rect_cache = None

    def iniciar_grabacion(self, overlay_widget=None):
        self._detener_listeners()
        self.overlay_ref = overlay_widget
        self._capturar_geometria_hud(overlay_widget)
        self.eventos = []
        self._eventos_queue = queue.Queue()  # limpia cualquier residuo de una grabación anterior
        with self._grabacion_lock:
            self.grabando = True
        self.tiempo_inicio = time.monotonic()

        self.teclado_listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self.raton_listener = mouse.Listener(on_click=self._on_click)
        try:
            self.teclado_listener.start()
            self.raton_listener.start()
        except Exception:
            with self._grabacion_lock:
                self.grabando = False
            self._detener_listeners()
            raise
        print("[MACRO ENGINE] 🔴 Grabando Teclado y Ratón (Escudo HUD Activado)...")

    def detener_escucha(self):
        """Detiene los espías de hardware antes de pedir el nombre en la interfaz."""
        with self._grabacion_lock:
            self.grabando = False
        self._detener_listeners()
        self._overlay_hwnd = None
        self._hud_rect_cache = None

        # Los callbacks revalidan grabando bajo el mismo lock antes de insertar.
        # Ordenar timestamps evita retardos negativos entre hilos de entrada.
        eventos_crudos = []
        while True:
            try:
                eventos_crudos.append(self._eventos_queue.get_nowait())
            except queue.Empty:
                break

        self.eventos = []
        tiempo_previo = self.tiempo_inicio
        for evento in sorted(eventos_crudos, key=lambda e: e['_timestamp']):
            ts = evento.pop('_timestamp')
            evento['retraso'] = max(0.0, ts - tiempo_previo)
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
        """Filtro espacial en píxeles físicos y thread-safe: ignora clics en el HUD."""
        hwnd = getattr(self, "_overlay_hwnd", None)
        if hwnd:
            try:
                import ctypes
                from ctypes import wintypes
                user32 = ctypes.windll.user32
                if not user32.IsWindowVisible(hwnd):
                    return False
                rect = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    return rect.left <= x <= rect.right and rect.top <= y <= rect.bottom
            except Exception:
                pass
        rect_cache = getattr(self, "_hud_rect_cache", None)
        if rect_cache is not None:
            x1, y1, x2, y2 = rect_cache
            return x1 <= x <= x2 and y1 <= y <= y2
        if self.overlay_ref:
            try:
                x1, y1, x2, y2 = self._rect_widget_fisico(self.overlay_ref)
                return x1 <= x <= x2 and y1 <= y <= y2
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
    def _registrar_evento(self, evento):
        with self._grabacion_lock:
            if not self.grabando:
                return
            evento['_timestamp'] = time.monotonic()
            self._eventos_queue.put(evento)

    def _on_press(self, key):
        if not self.grabando: return
        self._registrar_evento({
            'tipo': 'teclado_press',
            'tecla': self._tecla_a_string(key),
        })

    def _on_release(self, key):
        if not self.grabando: return
        self._registrar_evento({
            'tipo': 'teclado_release',
            'tecla': self._tecla_a_string(key),
        })

    def _on_click(self, x, y, button, pressed):
        if not self.grabando: return
            
        # El Escudo: Evitamos grabar clics hechos para detener la grabación
        if self._es_clic_en_hud(x, y):
            return
            
        self._registrar_evento({
            'tipo': 'raton_click',
            'x': x,
            'y': y,
            'boton': button.name,
            'pressed': pressed,
        })

    # ==========================================
    # 🚀 REPRODUCCIÓN FANTASMA
    # ==========================================
    def ejecutar_macro(self, nombre, esperar=False):
        """Reproduce en segundo plano, o espera el resultado con esperar=True."""
        cancelacion = threading.Event()
        with self._reproduccion_lock:
            self._reproducciones.add(cancelacion)
        delegado = False
        try:
            print(f"[MACRO ENGINE] 🚀 Preparando macro: {nombre}")
            resultado = self.db.cargar_macro(nombre)
            if not resultado:
                print("[MACRO ENGINE] ❌ Rutina no encontrada en la base de datos.")
                return False, "Macro no encontrada"
            try:
                eventos_guardados = json.loads(resultado[0])
                if not isinstance(eventos_guardados, list):
                    return False, "La macro no contiene una lista de eventos válida."
            except (ValueError, TypeError):
                return False, "La macro contiene datos inválidos."
            if cancelacion.is_set():
                return False, "La macro fue cancelada."
            if esperar:
                delegado = True
                exito = self._reproducir(eventos_guardados, cancelacion)
                detalle = ("Macro completada." if exito else
                           "La macro fue cancelada." if cancelacion.is_set() else
                           "La macro tuvo eventos fallidos.")
                return exito, detalle
            # El Event ya está registrado ANTES de lanzar el hilo: un freno
            # entre el encargo y su arranque también invalida la reproducción.
            threading.Thread(target=self._reproducir,
                             args=(eventos_guardados, cancelacion), daemon=True).start()
            delegado = True
            return True, "Ejecutando..."
        finally:
            if not delegado:
                with self._reproduccion_lock:
                    self._reproducciones.discard(cancelacion)

    @property
    def reproduciendo(self):
        """Hay un encargo cargando, esperando turno, ejecutando o liberando entradas."""
        with self._reproduccion_lock:
            return bool(self._reproducciones)

    def cancelar_reproduccion(self, cancelacion=None):
        """Cancela un Event concreto o todos los encargos presentes; devuelve bool."""
        with self._reproduccion_lock:
            pendientes = list(self._reproducciones) if cancelacion is None else [cancelacion]
            hubo_corte = any(not evento.is_set() for evento in pendientes)
            for evento in pendientes:
                evento.set()
            return hubo_corte

    def esperar_liberacion(self, timeout=0.5):
        """Espera acotada a la liberación final de entradas, útil antes de salir."""
        adquirido = self._ejecucion_lock.acquire(timeout=max(0.0, float(timeout)))
        if adquirido:
            self._ejecucion_lock.release()
        return adquirido

    def _string_a_tecla(self, tecla_str):
        """Deserializa el texto de vuelta a teclas ejecutables por Python."""
        if tecla_str.startswith('Key.'):
            return getattr(Key, tecla_str.replace('Key.', ''), None)
        elif tecla_str.startswith('KeyCode.'):
            vk = int(tecla_str.replace('KeyCode.', ''))
            return KeyCode.from_vk(vk)
        else:
            return tecla_str

    def _reproducir(self, eventos, cancelacion=None):
        """Ejecuta una secuencia; False significa cancelación o eventos fallidos."""
        cancelacion = cancelacion if cancelacion is not None else threading.Event()
        with self._reproduccion_lock:
            self._reproducciones.add(cancelacion)
        try:
            with self._ejecucion_lock:
                return self._reproducir_eventos(eventos, cancelacion)
        finally:
            with self._reproduccion_lock:
                self._reproducciones.discard(cancelacion)

    def _reproducir_eventos(self, eventos, cancelacion):
        """El algoritmo que mueve los hilos invisibles del teclado y ratón."""
        eventos_fallidos = 0
        teclas_abiertas, botones_abiertos = set(), set()
        try:
            for indice, evento in enumerate(eventos):
                try:
                    if cancelacion.wait(timeout=max(0.0, float(evento['retraso']))):
                        break
                    if evento['tipo'] == 'teclado_press':
                        tecla = self._string_a_tecla(evento['tecla'])
                        if tecla:
                            with self._reproduccion_lock:
                                if cancelacion.is_set():
                                    break
                                teclas_abiertas.add(tecla)
                                self.teclado.press(tecla)
                    elif evento['tipo'] == 'teclado_release':
                        tecla = self._string_a_tecla(evento['tecla'])
                        if tecla:
                            with self._reproduccion_lock:
                                if cancelacion.is_set():
                                    break
                                self.teclado.release(tecla)
                                teclas_abiertas.discard(tecla)
                    elif evento['tipo'] == 'raton_click':
                        with self._reproduccion_lock:
                            if cancelacion.is_set():
                                break
                            self.raton.position = (evento['x'], evento['y'])
                        if cancelacion.wait(timeout=0.01):
                            break
                        boton = getattr(Button, evento['boton'], Button.left)
                        with self._reproduccion_lock:
                            if cancelacion.is_set():
                                break
                            if evento['pressed']:
                                botones_abiertos.add(boton)
                                self.raton.press(boton)
                            else:
                                self.raton.release(boton)
                                botones_abiertos.discard(boton)
                except Exception as e:
                    eventos_fallidos += 1
                    tipo = evento.get('tipo', '?') if isinstance(evento, dict) else '?'
                    print(f"[MACRO ENGINE] ⚠️ Evento #{indice} ({tipo}) falló y fue omitido: {e}")
        finally:
            for controlador, abiertas in ((self.teclado, teclas_abiertas),
                                           (self.raton, botones_abiertos)):
                for tecla_o_boton in abiertas:
                    try:
                        controlador.release(tecla_o_boton)
                    except Exception as e:
                        eventos_fallidos += 1
                        print(f"[MACRO ENGINE] ⚠️ No pude liberar {tecla_o_boton}: {e}")

        if cancelacion.is_set():
            print("[MACRO ENGINE] ⏹️ Secuencia motriz cancelada; entradas liberadas.")
        elif eventos_fallidos:
            print(f"[MACRO ENGINE] ✅ Secuencia motriz finalizada con {eventos_fallidos} evento(s) omitido(s).")
        else:
            print("[MACRO ENGINE] ✅ Secuencia motriz finalizada con éxito.")
        return not cancelacion.is_set() and eventos_fallidos == 0
