import os
import re
import subprocess
import webbrowser
from datetime import datetime
from urllib.parse import quote, quote_plus
import pywhatkit
import pyautogui
import time
import requests
from dotenv import load_dotenv

try:
    import winreg  # solo existe en Windows
except ImportError:
    winreg = None

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

load_dotenv()


# =====================================================================
# Navegador predeterminado
# =====================================================================
# El nombre del ejecutable no sirve para buscar la ventana: Edge se llama
# msedge.exe pero su título dice "Microsoft Edge", así que buscar "msedge"
# no encontraría nada. Por eso cada navegador conocido declara las tres
# cosas por separado.
#
#   clave  -> ProgId que Windows asocia a https
#   valor  -> (nombre para hablar, proceso para taskkill, fragmento del título)
NAVEGADORES_CONOCIDOS = {
    "chromehtml":    ("Google Chrome",   "chrome",  "chrome"),
    "msedgehtm":     ("Microsoft Edge",  "msedge",  "edge"),
    "firefoxurl":    ("Mozilla Firefox", "firefox", "firefox"),
    "operastable":   ("Opera",           "opera",   "opera"),
    "operagxstable": ("Opera GX",        "opera",   "opera"),
    "bravehtml":     ("Brave",           "brave",   "brave"),
    "vivaldihtm":    ("Vivaldi",         "vivaldi", "vivaldi"),
}

#: Lo que se responde cuando no se puede averiguar cuál es.
NAVEGADOR_DESCONOCIDO = {
    "nombre": "tu navegador predeterminado",
    "proceso": None,
    "ventana": None,
    "ruta": None,
}


def identificar_navegador(progid, ruta_exe=None):
    """
    Traduce un ProgId de Windows a nombre, proceso y fragmento de título.

    Función pura y separada de la lectura del registro para poder probarla
    sin depender de qué haya instalado en la máquina.

    Si el ProgId no está en la lista, se deduce del ejecutable: es lo mejor
    que se puede hacer con un navegador que no conocemos, y para la mayoría
    (el título suele contener el nombre del binario) funciona.
    """
    clave = (progid or "").lower()

    for conocido, (nombre, proceso, ventana) in NAVEGADORES_CONOCIDOS.items():
        # startswith y no ==: Firefox registra "FirefoxURL-308046B0AF4A39CB"
        # con un sufijo distinto por instalación.
        if clave.startswith(conocido):
            return {"nombre": nombre, "proceso": proceso,
                    "ventana": ventana, "ruta": ruta_exe}

    if ruta_exe:
        binario = os.path.splitext(os.path.basename(ruta_exe))[0]
        if binario:
            return {"nombre": binario.capitalize(), "proceso": binario,
                    "ventana": binario.lower(), "ruta": ruta_exe}

    return dict(NAVEGADOR_DESCONOCIDO)


class SystemController:
    DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

    #: Palabras con las que el usuario se refiere al navegador sin nombrarlo.
    ALIAS_NAVEGADOR = ("navegador", "browser")

    def __init__(self):
        self._navegador = None  # se resuelve la primera vez que hace falta

    # =================================================================
    # 🌐 NAVEGADOR PREDETERMINADO
    # =================================================================
    def navegador_predeterminado(self, refrescar=False):
        """
        Averigua cuál es el navegador por defecto de ESTE usuario.

        Windows guarda la asociación de https en el registro, en la rama
        del usuario y no en la de la máquina: dos personas en el mismo PC
        pueden tener navegadores distintos, y por eso no vale con buscar
        qué hay instalado.

        Devuelve siempre un diccionario utilizable, aunque no se pueda
        averiguar nada: quien llame no tiene que comprobar si es None.
        """
        if self._navegador is not None and not refrescar:
            return self._navegador

        self._navegador = self._leer_navegador_del_registro()
        return self._navegador

    def _leer_navegador_del_registro(self):
        if winreg is None:
            return dict(NAVEGADOR_DESCONOCIDO)

        try:
            ruta_asociacion = (r"Software\Microsoft\Windows\Shell\Associations"
                               r"\UrlAssociations\https\UserChoice")
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta_asociacion) as clave:
                progid = winreg.QueryValueEx(clave, "ProgId")[0]
        except OSError:
            return dict(NAVEGADOR_DESCONOCIDO)

        return identificar_navegador(progid, self._ruta_del_progid(progid))

    @staticmethod
    def _ruta_del_progid(progid):
        """Saca el ejecutable del comando que Windows asocia al ProgId."""
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,
                                rf"{progid}\shell\open\command") as clave:
                comando = winreg.QueryValueEx(clave, "")[0]
        except OSError:
            return None

        # El comando viene como:  "C:\...\opera.exe" -noautoupdate -- "%1"
        entrecomillado = re.match(r'\s*"([^"]+)"', comando)
        if entrecomillado:
            return entrecomillado.group(1)
        return comando.split()[0] if comando.split() else None

    def resolver_alias_navegador(self, texto):
        """
        Cambia "navegador" por algo que sirva para buscar la ventana.

        Permite que "cierra la ventana del navegador" funcione igual que
        "cierra la ventana de chrome", sin que el usuario tenga que saber
        ni recordar cuál tiene puesto por defecto.
        """
        if not texto:
            return texto

        minusculas = texto.lower()
        if not any(alias in minusculas for alias in self.ALIAS_NAVEGADOR):
            return texto

        navegador = self.navegador_predeterminado()
        if not navegador["ventana"]:
            return texto

        resultado = texto
        for alias in self.ALIAS_NAVEGADOR:
            resultado = re.sub(rf"\b{alias}\b", navegador["ventana"],
                               resultado, flags=re.IGNORECASE)
        return resultado.strip()

    def abrir_navegador(self):
        """Lanza el navegador predeterminado, sin abrir ninguna página."""
        navegador = self.navegador_predeterminado()
        try:
            if navegador["ruta"] and os.path.exists(navegador["ruta"]):
                os.startfile(navegador["ruta"])
            else:
                # Sin ruta fiable, que lo resuelva el propio sistema.
                webbrowser.open_new("about:blank")
            return f"Abriendo {navegador['nombre']}."
        except Exception as e:
            return f"No pude abrir el navegador: {e}"

    def obtener_hora_fecha(self):
        # No usamos locale.setlocale(): en Windows 'es_ES.UTF-8' no siempre
        # existe y strftime devuelve los nombres de día/mes con la codificación
        # rota (ej. "miÃ©rcoles"). Generamos los nombres en español a mano.
        ahora = datetime.now()
        hora_str = ahora.strftime("%I:%M %p")
        dia_semana = self.DIAS_ES[ahora.weekday()]
        mes = self.MESES_ES[ahora.month - 1]
        fecha_str = f"{dia_semana}, {ahora.day} de {mes} de {ahora.year}"
        return f"Son las {hora_str} del {fecha_str}."

    def _buscar_en_menu_inicio(self, nombre_app):
        directorios = [
            os.path.join(os.environ.get('APPDATA'), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get('PROGRAMDATA'), r"Microsoft\Windows\Start Menu\Programs")
        ]
        for directorio in directorios:
            if not os.path.exists(directorio): continue
            for root, dirs, files in os.walk(directorio):
                for file in files:
                    if file.lower().endswith(".lnk") and nombre_app in file.lower():
                        return os.path.join(root, file)
        return None

    def abrir_programa(self, nombre_programa):
        nombre = nombre_programa.lower().strip()
        try:
            # "abre el navegador" no nombra ningún programa concreto: hay que
            # mirar cuál tiene puesto el usuario. Va lo primero para que no lo
            # capture la búsqueda por nombre en el menú inicio.
            if any(alias in nombre for alias in self.ALIAS_NAVEGADOR):
                return self.abrir_navegador()

            if "bloc de notas" in nombre or "notepad" in nombre:
                os.startfile("notepad.exe")
                return "Ejecutando el Bloc de notas."
            elif "calculadora" in nombre:
                os.startfile("calc.exe")
                return "Calculadora en pantalla."
            elif "archivos" in nombre or "explorador" in nombre:
                os.startfile("explorer.exe")
                return "Abriendo el Explorador de Archivos."
            elif "opera" in nombre:
                os.startfile("opera.exe")
                return "Abriendo el navegador Opera."
            else:
                if "spotify" in nombre:
                    # El protocolo spotify: lo registra la propia app. Si no
                    # está instalada, os.startfile lanza OSError y seguimos
                    # buscándola en el menú inicio, igual que antes -- pero
                    # ahora nos enteramos de verdad: os.system("start ...")
                    # devolvía 0 aunque el protocolo no existiera.
                    try:
                        os.startfile("spotify:")
                        return "Iniciando Spotify."
                    except OSError:
                        pass

                ruta_encontrada = self._buscar_en_menu_inicio(nombre)
                if ruta_encontrada:
                    os.startfile(ruta_encontrada) 
                    return f"Aplicación '{nombre_programa}' ejecutada con éxito."
                else:
                    return f"No encontré '{nombre_programa}' en el sistema."
        except Exception as e:
            return f"[Error del Sistema]: {e}"

    def cerrar_programa(self, nombre_programa):
        nombre = nombre_programa.lower().strip()

        # "cierra el navegador": el proceso depende de cuál tenga el usuario.
        if any(alias in nombre for alias in self.ALIAS_NAVEGADOR):
            navegador = self.navegador_predeterminado()
            if not navegador["proceso"]:
                return "No pude averiguar cuál es tu navegador predeterminado."
            nombre_programa = navegador["nombre"]
            nombre = navegador["proceso"]

        procesos = {
            "bloc de notas": "notepad",
            "opera": "opera",
            "chrome": "chrome",
            "spotify": "spotify",
            "word": "winword",
            "excel": "excel"
        }
        proceso_exe = procesos.get(nombre, nombre.replace(" ", ""))

        # El nombre viene de una transcripción de voz. Con os.system iba a
        # parar dentro de una línea de shell, donde un "&" o un ">" dictados
        # por error dejan de ser texto y pasan a ser sintaxis. _run_oculto()
        # pasa una lista de argumentos: taskkill recibe el nombre entero como
        # un dato, se llame como se llame. Y de paso no parpadea la consola.
        if not proceso_exe:
            return "No entendí qué programa quieres cerrar."

        try:
            resultado = self._run_oculto(
                ["taskkill", "/F", "/IM", f"{proceso_exe}.exe", "/T"])
            if resultado.returncode == 0:
                return f"He cerrado {nombre_programa}."
            return f"No encontré ningún proceso activo llamado {nombre_programa}."
        except Exception:
            return f"Error al intentar cerrar {nombre_programa}."

    def reproducir_en_youtube(self, busqueda):
        try:
            pywhatkit.playonyt(busqueda)
            return f"Reproduciendo {busqueda} en YouTube."
        except Exception as e:
            return f"Lo siento, hubo un problema al intentar conectar con YouTube: {e}"

    def escribir_texto(self, texto):
        try:
            time.sleep(1) 
            pyautogui.write(texto, interval=0.03) 
            return "Texto ingresado correctamente."
        except Exception as e:
            return f"Error en el teclado virtual: {e}"

    def presionar_tecla(self, tecla):
        try:
            t = tecla.lower().strip()
            if "enter" in t or "intro" in t or "entrar" in t: target = "enter"
            elif "espacio" in t: target = "space"
            elif "borrar" in t or "retroceso" in t: target = "backspace"
            elif "escape" in t or "salir" in t: target = "esc"
            elif "tabulador" in t: target = "tab"
            else: target = t 

            pyautogui.press(target)
            return f"He presionado la tecla {target}."
        except Exception as e:
            return f"Error al presionar la tecla: {e}"

    # ==========================================
    # SPOTIFY LOCAL RÁPIDO (SIN CREDENCIALES WEB)
    # ==========================================
    @staticmethod
    def _esperar_ventana(fragmento_titulo, segundos=15, intervalo=0.4):
        """
        Espera a que una ventana con ese título esté ACTIVA. True si llegó.

        Se usa antes de simular teclas: escribir a ciegas tras un sleep fijo
        significa que, si la aplicación tarda un segundo de más, el texto y
        el Enter van a parar a la ventana que hubiera delante.

        Si pygetwindow no está disponible se cae a una espera corta: es el
        comportamiento de antes, y peor es no abrir Spotify.
        """
        try:
            import pygetwindow as gw
        except Exception:
            time.sleep(4)
            return True

        fragmento = fragmento_titulo.lower()
        limite = time.time() + segundos
        while time.time() < limite:
            try:
                activa = gw.getActiveWindow()
                titulo = (getattr(activa, "title", "") or "").lower()
                if fragmento in titulo:
                    # Un respiro extra: la ventana ya está delante pero la
                    # interfaz puede seguir montándose.
                    time.sleep(0.8)
                    return True
            except Exception:
                pass
            time.sleep(intervalo)
        return False

    def reproducir_en_spotify(self, busqueda):
        """Abre la app física de Spotify y realiza la búsqueda local."""
        try:
            # 1. Usamos tu escáner para encontrar la app física, ignorando a Opera
            ruta_spotify = self._buscar_en_menu_inicio("spotify")
            
            if ruta_spotify:
                os.startfile(ruta_spotify) # Hacemos "doble clic" virtual directo en la app
            else:
                return "No encontré la aplicación de Spotify instalada en la PC."

            # 2. Esperar a que Spotify esté DELANTE, no a que pasen 4 segundos.
            #
            # La espera fija era una apuesta: si el equipo tardaba más, los
            # pasos siguientes escribían la búsqueda y pulsaban Enter en la
            # ventana que hubiera delante -tu documento, tu chat, tu
            # terminal-. Ahora se comprueba de verdad, y si no aparece, se
            # dice en vez de teclear a ciegas.
            if not self._esperar_ventana("spotify", segundos=15):
                return ("Spotify está tardando en abrir. No escribí nada para "
                        "no teclear en la ventana equivocada; inténtalo otra vez "
                        "cuando esté en pantalla.")

            # 3. Activamos el atajo universal de Spotify para buscar: Ctrl + K
            pyautogui.hotkey('ctrl', 'k')
            time.sleep(0.5)
            
            # 4. Escribimos el nombre de la canción o artista que pediste
            pyautogui.write(busqueda, interval=0.05)
            time.sleep(1)
            
            # 5. Presionamos Enter para ir a los resultados y otro Enter para reproducir
            pyautogui.press('enter')
            time.sleep(1)
            pyautogui.press('tab')
            time.sleep(0.3)
            pyautogui.press('enter')
            
            return f"Buscando y reproduciendo '{busqueda}' en Spotify."
        except Exception as e:
            return f"Error al interactuar con Spotify: {e}"

    def ejecutar_atajo(self, accion):
            """Ejecuta combinaciones de teclas complejas (hotkeys)."""
            import pyautogui # Asegúrate de que esté importado al inicio de tu archivo
            
            # Diccionario maestro de atajos
            atajos = {
                "nueva pestaña": ["ctrl", "t"],
                "cerrar pestaña": ["ctrl", "w"],
                "cerrar ventana": ["alt", "f4"],
                "mostrar escritorio": ["win", "d"],
                "copiar": ["ctrl", "c"],
                "pegar": ["ctrl", "v"]
            }
            
            teclas = atajos.get(accion)
            if teclas:
                # El asterisco (*) desempaqueta la lista para presionar las teclas juntas
                pyautogui.hotkey(*teclas)
                return f"Combinación para {accion} ejecutada con éxito."
            else:
                return "No tengo esa combinación de teclas registrada en mi sistema."

    def activar_modo_trabajo(self):
        """
        Protocolo de Concentración:
        Cierra aplicaciones de ocio, abre VS Code y reproduce música lo-fi.
        """
        import time
        import pyautogui
        # <--- NUEVO: Ocultar todo antes de que el RPA empiece a teclear a ciegas --->
        pyautogui.hotkey('win', 'd') 
        time.sleep(1) # Le damos 1 segundo a Windows para reaccionar
        # 1. Lista de distracciones a neutralizar
        distracciones = [
            "discord.exe", 
            "steam.exe", 
            "EpicGamesLauncher.exe", 
            "WhatsApp.exe", 
            "Telegram.exe",
            # FIX #16: Spotify.exe se sacó de esta lista. Antes se cerraba aquí como
            # "distracción" y unos segundos más abajo el mismo método volvía a abrirlo
            # con reproducir_en_spotify() -- lógica contradictoria que además le restaba
            # tiempo de estabilización a la app antes de simular el Ctrl+K.
        ]
        for app in distracciones:
            # taskkill fuerza el cierre en Windows. Sin consola de por medio:
            # con os.system parpadeaba una ventana negra por cada aplicación.
            try:
                self._run_oculto(["taskkill", "/F", "/IM", app])
            except Exception:
                pass  # que no esté abierta no es un fallo
        # 2. Abrir el entorno de desarrollo (Visual Studio Code)
        try:
            # shell=True porque "code" es un .cmd y Windows no lo lanza sin
            # intérprete. El comando es una constante: aquí no entra texto
            # del usuario.
            subprocess.Popen("code .", shell=True,
                             creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception as e:
            print(f"[SISTEMA] ⚠️ No pude abrir el editor: {e}")
        # 3. Darle 3 segundos a Windows para estabilizarse antes de usar RPA
        time.sleep(3)
        # 4. Reproducir en Spotify (Ahora sí, sin que KALIX se presione a sí mismo)
        self.reproducir_en_spotify("lofi focus beats")
        return "Protocolo de trabajo activado. Entorno libre de distracciones."

    # ==========================================
    # 🔊 CONTROL DE VOLUMEN (pycaw)
    # ==========================================
    def controlar_volumen(self, accion, nivel=None):
        """Sube, baja, silencia o fija el volumen maestro del sistema (0-100)."""
        try:
            from pycaw.pycaw import AudioUtilities

            volumen = AudioUtilities.GetSpeakers().EndpointVolume

            if accion == "nivel" and nivel is not None:
                nivel = max(0, min(100, nivel))
                volumen.SetMasterVolumeLevelScalar(nivel / 100, None)
                volumen.SetMute(0, None)
                return f"Volumen ajustado al {nivel} por ciento."
            elif accion == "subir":
                actual = volumen.GetMasterVolumeLevelScalar()
                nuevo = min(1.0, actual + 0.1)
                volumen.SetMasterVolumeLevelScalar(nuevo, None)
                volumen.SetMute(0, None)
                return f"Volumen subido al {round(nuevo * 100)} por ciento."
            elif accion == "bajar":
                actual = volumen.GetMasterVolumeLevelScalar()
                nuevo = max(0.0, actual - 0.1)
                volumen.SetMasterVolumeLevelScalar(nuevo, None)
                return f"Volumen bajado al {round(nuevo * 100)} por ciento."
            elif accion == "silenciar":
                volumen.SetMute(1, None)
                return "Audio silenciado."
            elif accion == "activar":
                volumen.SetMute(0, None)
                return "Audio reactivado."
            else:
                return "No entendí qué hacer con el volumen."
        except Exception as e:
            return f"Error al controlar el volumen: {e}"

    # ==========================================
    # 🔆 CONTROL DE BRILLO (screen_brightness_control)
    # ==========================================
    def controlar_brillo(self, accion, nivel=None):
        """Sube, baja o fija el brillo de la pantalla principal (0-100)."""
        try:
            import screen_brightness_control as sbc

            if accion == "nivel" and nivel is not None:
                nivel = max(0, min(100, nivel))
                sbc.set_brightness(nivel)
                return f"Brillo ajustado al {nivel} por ciento."
            elif accion in ("subir", "bajar"):
                actual = sbc.get_brightness(display=0)[0]
                delta = 10 if accion == "subir" else -10
                nuevo = max(0, min(100, actual + delta))
                sbc.set_brightness(nuevo)
                verbo = "subido" if accion == "subir" else "bajado"
                return f"Brillo {verbo} al {nuevo} por ciento."
            else:
                return "No entendí qué hacer con el brillo."
        except Exception as e:
            return f"Error al controlar el brillo: {e}. Es posible que tu monitor no soporte control por software (común en monitores externos sin DDC/CI)."

    # ==========================================
    # 🌦️ REPORTE DEL CLIMA (wttr.in, sin API key)
    # ==========================================
    def obtener_clima(self, ciudad=None):
        """Consulta el clima actual. Sin ciudad, usa geolocalización por IP o DEFAULT_CITY del .env."""
        ciudad = (ciudad or os.getenv("DEFAULT_CITY", "")).strip()
        # Las ciudades dictadas llegan con acentos ("Japón", "Bogotá") y a
        # veces con la coma del país. Meterlas crudas en la URL es pedirle
        # el clima de una cadena que el servicio no reconoce; hay que
        # codificarlas. La coma se pasa a espacio porque wttr.in busca
        # mejor con "osaka japon" que con "osaka, japon".
        ciudad_url = quote(ciudad.replace(",", " ").strip().replace(" ", "+"),
                           safe="+")
        try:
            url = f"https://wttr.in/{ciudad_url}?format=%C|%t|%f|%h|%w&lang=es"
            res = requests.get(url, timeout=6)
            if res.status_code != 200 or "Unknown location" in res.text or "ERROR" in res.text.upper():
                return f"No pude encontrar el clima para '{ciudad}'." if ciudad else "No pude obtener el clima de tu ubicación actual."
            partes = res.text.strip().split("|")
            if len(partes) < 5:
                return "Recibí una respuesta inesperada del servicio de clima."
            condicion, temp, sensacion, humedad, viento = [p.strip() for p in partes]
            # wttr.in antepone una flecha Unicode de dirección (ej. "↖8km/h") al viento,
            # que el motor de voz no pronuncia bien: la quitamos, dejando solo el número.
            viento = re.sub(r'^[^\d\-]+', '', viento).strip()
            lugar = ciudad if ciudad else "tu ubicación actual"
            return f"El clima en {lugar}: {condicion}, {temp}, sensación térmica de {sensacion}. Humedad {humedad}, viento {viento}."
        except requests.exceptions.RequestException as e:
            return f"No pude conectar con el servicio de clima: {e}"

    # ==========================================
    # 🌐 BÚSQUEDA WEB / CONTROL DE NAVEGADOR
    # ==========================================
    def buscar_en_internet(self, query):
        """Abre el navegador predeterminado con resultados de búsqueda en Google."""
        try:
            query_limpia = query.strip()
            if not query_limpia:
                return "No entendí qué quieres que busque."
            # quote_plus y no replace(' ','+'): la consulta viene dictada y
            # puede traer acentos, "&", "#" o comillas. Sin codificar, unas
            # rompen la URL y otras -con el `start ""` de antes- rompían la
            # línea de shell entera.
            url = f"https://www.google.com/search?q={quote_plus(query_limpia)}"
            webbrowser.open(url)
            return f"Buscando '{query_limpia}' en Google."
        except Exception as e:
            return f"Error al abrir la búsqueda: {e}"

    def abrir_url(self, url):
        """Control directo de navegador: abre una URL exacta (agrega https:// si falta)."""
        try:
            url_limpia = url.strip()
            if not url_limpia:
                return "No entendí qué dirección abrir."
            if not url_limpia.startswith(("http://", "https://")):
                url_limpia = f"https://{url_limpia}"
            # webbrowser en vez de `start "" "..."`: una URL con comillas
            # cerraba la cadena y el resto se ejecutaba como comando.
            webbrowser.open(url_limpia)
            return f"Abriendo {url_limpia} en el navegador."
        except Exception as e:
            return f"Error al abrir la URL: {e}"

    # ==========================================
    # ⚙️ COMPUTER SETTINGS - CONTROL CONTEXTUAL (FASE 2)
    # Estado de energía, sesión, red y capturas.
    # Las acciones irreversibles (apagar/reiniciar) NO se ejecutan solas:
    # kalix_neural las pone en la cola de confirmación antes de llamarlas.
    # ==========================================
    def _run_oculto(self, comando_lista, timeout=15):
        """Ejecuta un comando de Windows sin abrir una ventana de consola visible."""
        return subprocess.run(
            comando_lista,
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def bloquear_pc(self):
        """Bloquea la sesión de Windows (equivale a Win+L). Reversible y seguro."""
        try:
            import ctypes
            ctypes.windll.user32.LockWorkStation()
            return "Sesión bloqueada."
        except Exception as e:
            return f"No pude bloquear la sesión: {e}"

    def suspender_pc(self):
        """Suspende el equipo (modo reposo)."""
        try:
            # El tercer parámetro en 'false' evita la hibernación forzada.
            self._run_oculto(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"], timeout=5)
            return "Suspendiendo el equipo."
        except Exception as e:
            return f"No pude suspender el equipo: {e}"

    def apagar_pc(self, segundos=30):
        """
        Programa el apagado con margen de gracia (30s por defecto) para que
        siempre se pueda cancelar con 'cancela el apagado'.
        """
        try:
            self._run_oculto(["shutdown", "/s", "/t", str(int(segundos))])
            return (
                f"Apagado programado en {int(segundos)} segundos. "
                "Dime 'cancela el apagado' si cambias de opinión."
            )
        except Exception as e:
            return f"No pude programar el apagado: {e}"

    def reiniciar_pc(self, segundos=30):
        """Programa el reinicio, también con margen de cancelación."""
        try:
            self._run_oculto(["shutdown", "/r", "/t", str(int(segundos))])
            return (
                f"Reinicio programado en {int(segundos)} segundos. "
                "Dime 'cancela el apagado' si cambias de opinión."
            )
        except Exception as e:
            return f"No pude programar el reinicio: {e}"

    def cancelar_apagado(self):
        """Aborta un apagado o reinicio programado."""
        try:
            resultado = self._run_oculto(["shutdown", "/a"])
            if resultado.returncode == 0:
                return "Apagado cancelado. El equipo sigue encendido."
            return "No había ningún apagado programado."
        except Exception as e:
            return f"No pude cancelar el apagado: {e}"

    def cerrar_sesion(self):
        """Cierra la sesión del usuario actual."""
        try:
            self._run_oculto(["shutdown", "/l"], timeout=5)
            return "Cerrando sesión."
        except Exception as e:
            return f"No pude cerrar la sesión: {e}"

    def estado_bateria(self):
        """Reporta el nivel de batería y si está conectado a la corriente."""
        try:
            import psutil
            bateria = psutil.sensors_battery()
            if bateria is None:
                return "Este equipo no tiene batería: funciona conectado a la corriente."

            porcentaje = round(bateria.percent)
            if bateria.power_plugged:
                estado = "conectado a la corriente"
                if porcentaje >= 99:
                    return f"Batería al {porcentaje} por ciento, {estado} y completamente cargada."
                return f"Batería al {porcentaje} por ciento, {estado} y cargando."

            # secsleft viene en segundos; -1/-2 significan "desconocido"
            if bateria.secsleft and bateria.secsleft > 0:
                horas, minutos = divmod(bateria.secsleft // 60, 60)
                restante = f" Te quedan cerca de {horas} horas y {minutos} minutos."
            else:
                restante = ""
            aviso = " Te recomiendo conectar el cargador." if porcentaje <= 20 else ""
            return f"Batería al {porcentaje} por ciento, desconectada.{restante}{aviso}"
        except Exception as e:
            return f"No pude leer el estado de la batería: {e}"

    def controlar_wifi(self, encender=True):
        """Activa o desactiva el adaptador Wi-Fi. Requiere permisos de administrador."""
        estado = "enabled" if encender else "disabled"
        verbo = "activado" if encender else "desactivado"
        # El nombre de la interfaz cambia según el idioma de Windows.
        for nombre_interfaz in ("Wi-Fi", "Wifi", "Conexión de red inalámbrica", "Wireless Network Connection"):
            try:
                resultado = self._run_oculto([
                    "netsh", "interface", "set", "interface",
                    f"name={nombre_interfaz}", f"admin={estado}",
                ])
                if resultado.returncode == 0:
                    return f"Wi-Fi {verbo}."
            except Exception:
                continue
        return (
            f"No pude {('activar' if encender else 'desactivar')} el Wi-Fi. "
            "Este comando necesita que KALIX se ejecute como administrador."
        )

    def capturar_pantalla(self, carpeta=None):
        """
        Guarda una captura de pantalla con marca de tiempo.
        Usa mss (ya presente para el módulo de visión), que es mucho más
        rápido que pyautogui.screenshot() en pantallas grandes.
        """
        try:
            import mss
            import mss.tools

            carpeta_destino = carpeta or os.path.join(os.path.expanduser("~"), "Pictures", "KALIX")
            os.makedirs(carpeta_destino, exist_ok=True)

            nombre = f"captura_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
            ruta = os.path.join(carpeta_destino, nombre)

            with mss.mss() as sct:
                imagen = sct.grab(sct.monitors[0])  # monitors[0] = todos los monitores juntos
                mss.tools.to_png(imagen.rgb, imagen.size, output=ruta)

            return f"Captura guardada como {nombre}.", ruta
        except Exception as e:
            return f"No pude capturar la pantalla: {e}", None

    def vaciar_papelera(self):
        """
        Vacía la papelera de reciclaje de forma PERMANENTE.
        Solo debe llamarse tras una confirmación explícita del usuario:
        lo que se borra aquí ya no se puede recuperar.
        """
        try:
            import ctypes
            # SHERB_NOCONFIRMATION | SHERB_NOPROGRESSUI | SHERB_NOSOUND
            banderas = 0x00000001 | 0x00000002 | 0x00000004
            resultado = ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, banderas)
            # S_OK = 0; 0x8000FE7 significa que ya estaba vacía
            if resultado == 0:
                return "Papelera de reciclaje vaciada."
            return "La papelera ya estaba vacía."
        except Exception as e:
            return f"No pude vaciar la papelera: {e}"

    def info_sistema(self):
        """Resumen legible del estado del equipo, para leerlo en voz alta."""
        try:
            import psutil
            cpu = psutil.cpu_percent(interval=0.5)
            ram = psutil.virtual_memory()
            disco = psutil.disk_usage(os.path.abspath(os.sep))

            partes = [
                f"Procesador al {round(cpu)} por ciento",
                f"memoria RAM al {round(ram.percent)} por ciento "
                f"({round(ram.used / 1024**3, 1)} de {round(ram.total / 1024**3, 1)} gigas)",
                f"disco al {round(disco.percent)} por ciento "
                f"con {round(disco.free / 1024**3, 1)} gigas libres",
            ]
            bateria = psutil.sensors_battery()
            if bateria is not None:
                enchufe = "conectada" if bateria.power_plugged else "desconectada"
                partes.append(f"batería al {round(bateria.percent)} por ciento y {enchufe}")

            return "Estado del sistema: " + ", ".join(partes) + "."
        except Exception as e:
            return f"No pude leer el estado del sistema: {e}"