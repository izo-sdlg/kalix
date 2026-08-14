import os
import re
import subprocess
from datetime import datetime
import pywhatkit
import pyautogui
import time
import requests
from dotenv import load_dotenv

import kalix_console  # noqa: F401  (blinda los print() con emoji en consolas cp1252)

load_dotenv()

class SystemController:
    DIAS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

    def __init__(self):
        pass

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
            if "bloc de notas" in nombre or "notepad" in nombre:
                os.system("start notepad")
                return "Ejecutando el Bloc de notas."
            elif "calculadora" in nombre:
                os.system("start calc")
                return "Calculadora en pantalla."
            elif "archivos" in nombre or "explorador" in nombre:
                os.system("start explorer")
                return "Abriendo el Explorador de Archivos."
            elif "opera" in nombre:
                os.system("start opera")
                return "Abriendo el navegador Opera."
            else:
                if "spotify" in nombre:
                    if os.system("start spotify:") == 0:
                        return "Iniciando Spotify."
                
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
        procesos = {
            "bloc de notas": "notepad",
            "opera": "opera",
            "chrome": "chrome",
            "spotify": "spotify",
            "word": "winword",
            "excel": "excel"
        }
        proceso_exe = procesos.get(nombre, nombre.replace(" ", ""))
        try:
            resultado = os.system(f"taskkill /F /IM {proceso_exe}.exe /T")
            if resultado == 0:
                return f"He cerrado {nombre_programa}."
            else:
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
    def reproducir_en_spotify(self, busqueda):
        """Abre la app física de Spotify y realiza la búsqueda local."""
        try:
            # 1. Usamos tu escáner para encontrar la app física, ignorando a Opera
            ruta_spotify = self._buscar_en_menu_inicio("spotify")
            
            if ruta_spotify:
                os.startfile(ruta_spotify) # Hacemos "doble clic" virtual directo en la app
            else:
                return "No encontré la aplicación de Spotify instalada en la PC."
            
            # 2. Esperamos 4 segundos a que la aplicación abra y cargue en tu pantalla
            # (Si tu PC tarda más en abrir Spotify, cámbialo a 5 o 6)
            time.sleep(4)
            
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
        import os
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
            # taskkill fuerza el cierre en Windows
            os.system(f"taskkill /f /im {app} >nul 2>&1")
        # 2. Abrir el entorno de desarrollo (Visual Studio Code)
        os.system("code .")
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
        ciudad_url = ciudad.replace(" ", "+")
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
            url = f"https://www.google.com/search?q={query_limpia.replace(' ', '+')}"
            os.system(f'start "" "{url}"')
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
            os.system(f'start "" "{url_limpia}"')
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