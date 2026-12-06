import json
import os
import shutil
import copy
import tempfile
import threading

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)
from kalix_paths import data_path


class ConfigManager:
    """
    Gestor de configuración de KALIX (FASE 3).

    Lee, guarda y mantiene la memoria base del sistema en un JSON local.

    Detalle importante: si el archivo existe pero viene de una versión anterior
    de KALIX, le faltarán claves nuevas. Antes eso hacía que get() devolviera
    None y reventara la GUI (ej. setChecked(None) -> TypeError). Ahora, al
    cargar, se hace una fusión profunda contra los valores de fábrica: se
    añaden las claves que falten sin tocar jamás las que el usuario ya eligió.
    """

    _locks = {}
    _locks_guard = threading.Lock()

    def __init__(self, config_file=None):
        self.config_file = os.fspath(config_file) if config_file is not None else data_path("kalix_config.json")
        identidad = os.path.normcase(os.path.realpath(self.config_file))
        with self._locks_guard:
            self._write_lock = self._locks.setdefault(identidad, threading.RLock())
        self.config_data = {}
        self._snapshot_guardado = {}
        self.load_config()

    # ==========================================================
    # 🏭 VALORES DE FÁBRICA
    # ==========================================================
    def _default_config(self):
        """Diccionario completo con todas las preferencias que KALIX entiende."""
        home = os.path.expanduser("~")
        return {
            "GUI": {
                "theme": "dark",
                "opacity": 0.95,
                "window_width": 1000,
                "window_height": 600,
                "panel_rgb": "30, 30, 46",
                "panel_alpha": 0.75,
                "text_color": "#cba6f7",
                "accent_color": "#00ffcc",
                "bg_image": "",
                # --- Apariencia de la interfaz fusionada ---
                "paleta": "nacar",
                "espectro_forma": "enjambre",
                "espectro_tam": 220,
                "texto_anim": "cinta",         # cinta | maquina | ola | directa
                "movimiento": "entrada_pulso", # entrada_pulso | entrada | pulso | quieto
                "densidad": "compacta",        # comoda | compacta
                "tinte_estado": True,          # teñir el fondo según escucha/habla
                "fondo_modo": "tenue",         # foto | tenue | solido
            },
            "Overlay": {
                "opacity": 0.95,
                "pos_x": 100,
                "pos_y": 100,
                "always_on_top": True,
                "show_on_startup": True,
                "compacto": False,
                "herramientas_abiertas": False,
            },
            "Mascota": {
                "visible": True,
                "animada": True,
                "tamano": 112,
                "posicion": None,
            },
            "System": {
                "voice_enabled": True,
                "security_level": "normal",  # bajo | normal | estricto
                "start_minimized": False,
            },
            "Gestos": {
                "sensibilidad_puntero": 30,
                "diseno_menu": "estudio",
            },
            "Voice": {
                "tts_voice": "es-MX-DaliaNeural",
                "tts_rate": 0,          # -50 a +50 (porcentaje sobre la velocidad normal)
                "tts_volume": 0,        # -50 a +50
                "mic_index": -1,        # -1 = micrófono predeterminado de Windows
                "energy_threshold": 0,  # 0 = calibración automática al arrancar
                "wake_word": "kalix",
                # Mueve el orbe con el volumen real del micrófono mientras
                # escucha. Abre un segundo stream de entrada en paralelo al de
                # la escucha de comandos; si tu driver no lo permite, apágalo
                # y el orbe vuelve a su animación de siempre.
                "mic_reactivo": True,

                # FASE 8.4 - Motor de reconocimiento de voz.
                #   whisper  faster-whisper en local: sin internet, sin cuota
                #            y sin mandar tu audio a nadie.
                #   google   el endpoint web de Google. Necesita conexión y
                #            envía cada frase a un tercero.
                "motor_stt": "whisper",
                # tiny | base | small | medium | large-v3-turbo | large-v3
                # small es el equilibrio ligero en CPU; large-v3-turbo ofrece
                # mucha mejor comprensión del español y nombres propios.
                "whisper_modelo": "small",
                # int8 en CPU, float16 si algún día hay GPU.
                "whisper_computo": "int8",
                # 0 = valor por defecto de faster-whisper (4 hilos). En CPUs
                # de 8+ núcleos conviene fijarlo a 8.
                "whisper_hilos": 0,
                # Se selecciona aec_continuo en este equipo ya comprobado;
                # instalaciones nuevas mantienen normal hasta configurarlo.
                "audio_backend": "normal",

                # Compatibilidad con configuraciones antiguas. La palabra
                # fue retirada por el usuario: preguntas y órdenes normales
                # interrumpen sin exigir nombre (11/10/2026).
                "palabra_clave_activa": False,
                "palabra_clave_modelo": "",
                # Cuánto tiene que parecerse para abrir la puerta. Súbelo si
                # se despierta sola, bájalo si te ignora.
                "palabra_clave_umbral": 0.5,
                # Descarta lo que no sea voz humana antes de puntuar, para
                # que un portazo o la música no la abran.
                "palabra_clave_vad": 0.5,
            },
            "IA": {
                "provider": "gemini_cli",  # gemini_cli | agy_cli | ollama | gemini | openai
                "gemini_cli_model": "",    # vacío = modelo por defecto de Gemini CLI
                "agy_model": "",           # vacío = modelo por defecto de Antigravity CLI
                "agy_effort": "low",       # low | medium | high
                "gemini_simple": True,
                "auto_fallback": True,     # si el proveedor principal falla, probar los otros
                "save_history": True,      # guardar conversaciones en la memoria vectorial
                "memory_top_k": 2,         # cuántos recuerdos inyectar por consulta (0 = desactivar)

                # FASE 8.6 - Cómo suena KALIX al contestar.
                # Los ids salen de kalix_personalidades.PERSONALIDADES:
                # kalix | seca | mentor | tecnica | cercana | personalizada.
                # "kalix" es el de siempre, así que una instalación que
                # nunca toque esto no nota que esta función existe.
                "personalidad": "kalix",
                # Solo se usa con personalidad="personalizada". Vacío
                # equivale a no haber elegido nada: se cae a "kalix".
                "personalidad_texto": "",
            },
            "Automation": {
                "confirm_destructive": True,  # pedir confirmación en apagar/borrar/etc
                "confirm_timeout": 60,        # segundos de validez de una confirmación
                "autopilot_max_loops": 100,   # tope de seguridad del piloto automático
                "script_timeout": 15,         # segundos máximos para un script generado
            },
            "Hotkeys": {
                "kill_switch": "ctrl+shift+q",
            },
            "Paths": {
                "download_folder": "",  # vacío = usar el default (Descargas/KALIX)
                "screenshot_folder": os.path.join(home, "Pictures", "KALIX"),
                "scripts_folder": "kalix_scripts",
                "agent_workspace": "",  # vacío = usar kalix_workspace aislado
            },
        }

    # ==========================================================
    # 💾 CARGA Y GUARDADO
    # ==========================================================
    def _fusionar_defaults(self, base, defaults):
        """
        Fusión profunda: recorre los valores de fábrica y añade a 'base'
        solo lo que no exista todavía. Devuelve (config, hubo_cambios).
        Nunca sobrescribe un valor que el usuario ya haya configurado.
        """
        cambios = False
        for categoria, valores in defaults.items():
            if categoria not in base or not isinstance(base.get(categoria), dict):
                base[categoria] = dict(valores)
                cambios = True
                continue
            for clave, valor in valores.items():
                if clave not in base[categoria]:
                    base[categoria][clave] = valor
                    cambios = True
        return base, cambios

    def load_config(self):
        """Carga el JSON. Si no existe, está corrupto o incompleto, lo repara."""
        with self._write_lock:
            self._load_config_locked()

    def _load_config_locked(self):
        defaults = self._default_config()

        if not os.path.exists(self.config_file):
            print(f"[KALIX SYS] Configuración no encontrada. Creando {self.config_file}...")
            self._snapshot_guardado = {}
            self.config_data = defaults
            self.save_config()
            return

        try:
            with open(self.config_file, "r", encoding="utf-8-sig") as f:
                cargado = json.load(f)
            if not isinstance(cargado, dict):
                raise ValueError("El archivo de configuración no contiene un objeto JSON.")
        except (json.JSONDecodeError, ValueError) as e:
            # Conservamos el archivo dañado por si el usuario quiere rescatar algo
            print(f"[KALIX ERROR] Configuración ilegible ({e}). Restaurando valores de fábrica...")
            try:
                shutil.copy(self.config_file, self.config_file + ".corrupto")
                print(f"[KALIX SYS] Copia del archivo dañado en {self.config_file}.corrupto")
            except Exception:
                pass
            self._snapshot_guardado = {}
            self.config_data = defaults
            self.save_config()
            return

        self._snapshot_guardado = copy.deepcopy(cargado)
        self.config_data, hubo_cambios = self._fusionar_defaults(cargado, defaults)
        if hubo_cambios:
            print("[KALIX SYS] 🔧 Configuración actualizada con las claves nuevas de esta versión.")
            self.save_config()
        else:
            self._snapshot_guardado = copy.deepcopy(self.config_data)
            print("[KALIX SYS] Configuración cargada correctamente.")

    @classmethod
    def _aplicar_parche(cls, actual, anterior, nuevo):
        """Fusiona solo lo modificado por esta instancia desde su última lectura."""
        for clave in anterior.keys() - nuevo.keys():
            actual.pop(clave, None)
        for clave, valor in nuevo.items():
            if clave in anterior and valor == anterior[clave]:
                continue
            if (isinstance(valor, dict)
                    and (clave not in anterior or isinstance(anterior[clave], dict))):
                destino = actual.get(clave)
                if not isinstance(destino, dict):
                    destino = {}
                    actual[clave] = destino
                cls._aplicar_parche(destino, anterior.get(clave, {}), valor)
            else:
                actual[clave] = copy.deepcopy(valor)

    def save_config(self, cambios=None, reemplazos=None):
        """
        Escribe el JSON de forma atómica: primero a un archivo temporal y luego
        se reemplaza. Así un corte de luz a mitad de la escritura no deja la
        configuración de KALIX truncada e ilegible. Devuelve True solo si se
        publicó la escritura y False si falló.
        """
        with self._write_lock:
            temporal = None
            try:
                try:
                    with open(self.config_file, "r", encoding="utf-8-sig") as f:
                        actual = json.load(f)
                    if not isinstance(actual, dict):
                        actual = {}
                except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
                    actual = {}
                actual, _ = self._fusionar_defaults(actual, self._default_config())
                self._aplicar_parche(actual, self._snapshot_guardado, self.config_data)
                for categoria, valores in (cambios or {}).items():
                    if not isinstance(actual.get(categoria), dict):
                        actual[categoria] = {}
                    actual[categoria].update(copy.deepcopy(valores))
                for categoria, valores in (reemplazos or {}).items():
                    actual[categoria] = copy.deepcopy(valores)
                with tempfile.NamedTemporaryFile(
                        mode="w", encoding="utf-8", delete=False,
                        dir=os.path.dirname(os.path.abspath(self.config_file)),
                        prefix=os.path.basename(self.config_file) + ".", suffix=".tmp") as f:
                    temporal = f.name
                    json.dump(actual, f, indent=4, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(temporal, self.config_file)
                self.config_data = actual
                self._snapshot_guardado = copy.deepcopy(actual)
                return True
            except Exception as e:
                print(f"[KALIX ERROR] No pude guardar la configuración: {e}")
                if temporal and os.path.exists(temporal):
                    try:
                        os.remove(temporal)
                    except Exception:
                        pass
                return False

    # ==========================================================
    # 🔎 ACCESO
    # ==========================================================
    def get(self, category, key, default=None):
        """
        Obtiene un valor. Ej: get('GUI', 'opacity')

        Si la clave no está ni en el archivo ni en los valores de fábrica,
        devuelve 'default'. Gracias a la fusión de arranque, en la práctica
        siempre hay un valor real detrás de cada clave conocida.
        """
        valor = self.config_data.get(category, {}).get(key)
        if valor is not None:
            return valor
        if default is not None:
            return default
        return self._default_config().get(category, {}).get(key)

    def set(self, category, key, value):
        """Actualiza un valor y devuelve si logró persistir el archivo."""
        with self._write_lock:
            if category not in self.config_data:
                self.config_data[category] = {}
            self.config_data[category][key] = value
            return self.save_config(cambios={category: {key: value}})

    def set_many(self, cambios):
        """
        Aplica varios cambios y guarda UNA sola vez.
        Útil en el Panel de Control, donde antes cada set() reescribía el
        archivo completo (más de 20 escrituras a disco por cada 'Guardar').
        Devuelve True solo si los cambios se publicaron en disco.

        cambios: {"GUI": {"opacity": 0.9}, "Voice": {"tts_rate": 10}}
        """
        with self._write_lock:
            for categoria, valores in cambios.items():
                if categoria not in self.config_data:
                    self.config_data[categoria] = {}
                self.config_data[categoria].update(valores)
            return self.save_config(cambios=cambios)

    def reset_category(self, category):
        """Restaura una categoría completa a sus valores de fábrica."""
        defaults = self._default_config()
        if category in defaults:
            with self._write_lock:
                self.config_data[category] = dict(defaults[category])
                return self.save_config(reemplazos={category: defaults[category]})
        return False

    def defaults(self, category=None, key=None):
        """
        Consulta los valores de fábrica SIN modificar nada.

        Lo usa el botón "Restablecer" del Panel de Control: allí los valores
        se vuelcan sobre los controles de la ventana, no sobre el archivo.
        Así el usuario ve el resultado y todavía puede echarse atrás con
        Cancelar, en lugar de que el archivo cambie a sus espaldas.
        """
        base = self._default_config()
        if category is None:
            return base
        if key is None:
            return base.get(category, {})
        return base.get(category, {}).get(key)
