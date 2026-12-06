"""
KALIX - Manipulación de la UI Nativa de Windows (FASE 7.2)
==========================================================
Control profundo de ventanas: listar, enfocar, mover, redimensionar,
minimizar, cerrar y organizar. También gestiona el portapapeles.

Se apoya en win32gui (pywin32), que habla directamente con la API de
Windows, en vez de simular clics a ciegas. La diferencia importa: mover una
ventana con la API es instantáneo y fiable; hacerlo arrastrando el ratón
depende de que nada se interponga.
"""

import kalix_console  # noqa: F401

try:
    import win32con
    import win32gui
    import win32process
    _WIN32_DISPONIBLE = True
except ImportError:
    _WIN32_DISPONIBLE = False


class NativeUI:
    """Control de ventanas y portapapeles a nivel de sistema operativo."""

    # Ventanas de sistema que nunca queremos listar ni tocar.
    TITULOS_IGNORADOS = {
        "Program Manager", "Windows Input Experience", "Setup",
        "Microsoft Text Input Application", "",
    }

    def __init__(self):
        self.disponible = _WIN32_DISPONIBLE
        if not self.disponible:
            print("[NATIVE UI] ⚠️ pywin32 no está instalado: el control de ventanas está desactivado.")

    # ==========================================================
    # 🔎 DESCUBRIMIENTO DE VENTANAS
    # ==========================================================
    def listar_ventanas(self, solo_visibles=True):
        """
        Devuelve [{'handle', 'titulo', 'pid', 'rect', 'minimizada'}, ...]
        de las ventanas abiertas con título.
        """
        if not self.disponible:
            return []

        ventanas = []

        def _callback(handle, _):
            if solo_visibles and not win32gui.IsWindowVisible(handle):
                return True

            titulo = win32gui.GetWindowText(handle)
            if titulo in self.TITULOS_IGNORADOS or not titulo.strip():
                return True

            try:
                rect = win32gui.GetWindowRect(handle)
                _, pid = win32process.GetWindowThreadProcessId(handle)
                ventanas.append({
                    "handle": handle,
                    "titulo": titulo,
                    "pid": pid,
                    "rect": rect,  # (izq, arriba, der, abajo)
                    "minimizada": win32gui.IsIconic(handle) == 1,
                })
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(_callback, None)
        except Exception as e:
            print(f"[NATIVE UI] ⚠️ Error al enumerar ventanas: {e}")

        return ventanas

    def _normalizar(self, texto):
        texto = str(texto).lower()
        for a, b in zip("áéíóúñ", "aeioun"):
            texto = texto.replace(a, b)
        return texto

    def buscar_ventana(self, consulta):
        """
        Busca una ventana por fragmentos de su título (búsqueda difusa).
        Devuelve la que mejor coincida, o None.
        """
        if not self.disponible:
            return None

        palabras = self._normalizar(consulta).split()
        if not palabras:
            return None

        mejor = None
        mejor_puntaje = 0

        for ventana in self.listar_ventanas():
            titulo = self._normalizar(ventana["titulo"])
            # Todas las palabras deben aparecer; entre las que cumplen,
            # gana la de título más corto (la coincidencia más específica).
            if all(palabra in titulo for palabra in palabras):
                puntaje = 100 - min(len(titulo), 99)
                if puntaje > mejor_puntaje:
                    mejor_puntaje = puntaje
                    mejor = ventana

        return mejor

    def ventana_activa(self):
        """Información de la ventana que tiene el foco ahora mismo."""
        if not self.disponible:
            return None
        try:
            handle = win32gui.GetForegroundWindow()
            if not handle:
                return None
            return {
                "handle": handle,
                "titulo": win32gui.GetWindowText(handle),
                "rect": win32gui.GetWindowRect(handle),
            }
        except Exception:
            return None

    # ==========================================================
    # 🎯 CONTROL DE VENTANAS
    # ==========================================================
    def enfocar_ventana(self, consulta):
        """
        Trae una ventana al frente y le da el foco.

        Windows bloquea SetForegroundWindow cuando lo llama un proceso que no
        está en primer plano (es una protección anti-robo de foco). El truco
        estándar es adjuntar temporalmente nuestro hilo de entrada al del
        proceso dueño de la ventana: así el sistema nos considera legitimados.
        """
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."

        ventana = self.buscar_ventana(consulta)
        if not ventana:
            return f"No encontré ninguna ventana que coincida con '{consulta}'."

        handle = ventana["handle"]
        try:
            if win32gui.IsIconic(handle):
                win32gui.ShowWindow(handle, win32con.SW_RESTORE)

            try:
                import win32api
                hilo_actual = win32api.GetCurrentThreadId()
                hilo_destino, _ = win32process.GetWindowThreadProcessId(handle)

                if hilo_actual != hilo_destino:
                    win32process.AttachThreadInput(hilo_destino, hilo_actual, True)
                    try:
                        win32gui.SetForegroundWindow(handle)
                    finally:
                        win32process.AttachThreadInput(hilo_destino, hilo_actual, False)
                else:
                    win32gui.SetForegroundWindow(handle)
            except Exception:
                # Plan B: al menos la traemos al frente aunque no reciba el foco.
                win32gui.BringWindowToTop(handle)

            return f"Ventana '{ventana['titulo']}' al frente."
        except Exception as e:
            return f"No pude enfocar esa ventana: {e}"

    def _accion_sobre_ventana(self, consulta, comando_show, descripcion):
        """Aplica un comando ShowWindow a la ventana encontrada."""
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."

        ventana = self.buscar_ventana(consulta)
        if not ventana:
            return f"No encontré ninguna ventana que coincida con '{consulta}'."

        try:
            win32gui.ShowWindow(ventana["handle"], comando_show)
            return f"Ventana '{ventana['titulo']}' {descripcion}."
        except Exception as e:
            return f"No pude {descripcion.rstrip('a')}r esa ventana: {e}"

    def minimizar_ventana(self, consulta):
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."
        return self._accion_sobre_ventana(consulta, win32con.SW_MINIMIZE, "minimizada")

    def maximizar_ventana(self, consulta):
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."
        return self._accion_sobre_ventana(consulta, win32con.SW_MAXIMIZE, "maximizada")

    def restaurar_ventana(self, consulta):
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."
        return self._accion_sobre_ventana(consulta, win32con.SW_RESTORE, "restaurada")

    def cerrar_ventana(self, consulta):
        """
        Cierra una ventana con WM_CLOSE, el mismo mensaje que envía el botón X.
        A diferencia de taskkill, esto le da a la aplicación la oportunidad de
        preguntar si quieres guardar los cambios: no se pierde trabajo.
        """
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."

        ventana = self.buscar_ventana(consulta)
        if not ventana:
            return f"No encontré ninguna ventana que coincida con '{consulta}'."

        try:
            win32gui.PostMessage(ventana["handle"], win32con.WM_CLOSE, 0, 0)
            return f"Cerrando '{ventana['titulo']}'."
        except Exception as e:
            return f"No pude cerrar esa ventana: {e}"

    def mover_ventana(self, consulta, x, y, ancho=None, alto=None):
        """Mueve y opcionalmente redimensiona una ventana."""
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."

        ventana = self.buscar_ventana(consulta)
        if not ventana:
            return f"No encontré ninguna ventana que coincida con '{consulta}'."

        try:
            izq, arriba, der, abajo = ventana["rect"]
            nuevo_ancho = int(ancho) if ancho else (der - izq)
            nuevo_alto = int(alto) if alto else (abajo - arriba)

            if win32gui.IsIconic(ventana["handle"]):
                win32gui.ShowWindow(ventana["handle"], win32con.SW_RESTORE)

            win32gui.MoveWindow(
                ventana["handle"], int(x), int(y), nuevo_ancho, nuevo_alto, True
            )
            return f"Ventana '{ventana['titulo']}' movida a ({int(x)}, {int(y)})."
        except Exception as e:
            return f"No pude mover esa ventana: {e}"

    def dividir_pantalla(self, consulta_izquierda, consulta_derecha):
        """
        Coloca dos ventanas lado a lado ocupando media pantalla cada una.
        Útil para estudiar: apuntes a un lado, material al otro.
        """
        if not self.disponible:
            return "El control de ventanas no está disponible (falta pywin32)."

        try:
            ancho_pantalla = win32gui.GetSystemMetrics(win32con.SM_CXSCREEN)
            alto_pantalla = win32gui.GetSystemMetrics(win32con.SM_CYSCREEN)
        except Exception:
            import ctypes
            usuario = ctypes.windll.user32
            ancho_pantalla = usuario.GetSystemMetrics(0)
            alto_pantalla = usuario.GetSystemMetrics(1)

        mitad = ancho_pantalla // 2
        # Restamos un margen inferior para no tapar la barra de tareas.
        alto_util = alto_pantalla - 48

        resultado_izq = self.mover_ventana(consulta_izquierda, 0, 0, mitad, alto_util)
        if not resultado_izq.startswith("Ventana '"):
            return resultado_izq
        resultado_der = self.mover_ventana(consulta_derecha, mitad, 0, mitad, alto_util)
        if not resultado_der.startswith("Ventana '"):
            return resultado_der
        return "Pantalla dividida: las dos ventanas están lado a lado."

    def minimizar_todo(self):
        """Muestra el escritorio minimizando todas las ventanas."""
        try:
            import win32com.client
            shell = win32com.client.Dispatch("Shell.Application")
            shell.MinimizeAll()
            return "Todas las ventanas minimizadas."
        except Exception:
            try:
                import pyautogui
                pyautogui.hotkey("win", "d")
                return "Mostrando el escritorio."
            except Exception as e:
                return f"No pude minimizar las ventanas: {e}"

    # ==========================================================
    # 📋 PORTAPAPELES
    # ==========================================================
    def leer_portapapeles(self):
        """Devuelve el contenido de texto del portapapeles."""
        try:
            import pyperclip
            contenido = pyperclip.paste()
            if not contenido or not contenido.strip():
                return "El portapapeles está vacío."
            return contenido
        except Exception as e:
            return f"No pude leer el portapapeles: {e}"

    def escribir_portapapeles(self, texto):
        """Copia un texto al portapapeles."""
        try:
            import pyperclip
            pyperclip.copy(str(texto))
            return "Texto copiado al portapapeles."
        except Exception as e:
            return f"No pude escribir en el portapapeles: {e}"

    # ==========================================================
    # 📊 REPORTES LEGIBLES
    # ==========================================================
    def resumen_ventanas(self, limite=10):
        """Lista las ventanas abiertas en formato legible para la consola."""
        ventanas = self.listar_ventanas()
        if not ventanas:
            return "No detecté ninguna ventana abierta."

        lineas = [f"Ventanas abiertas ({len(ventanas)}):"]
        for ventana in ventanas[:limite]:
            estado = " [minimizada]" if ventana["minimizada"] else ""
            titulo = ventana["titulo"][:60]
            lineas.append(f"  • {titulo}{estado}")

        if len(ventanas) > limite:
            lineas.append(f"  ...y {len(ventanas) - limite} más.")
        return "\n".join(lineas)
