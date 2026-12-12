"""
KALIX - Radar de Red y Análisis de Exposición
=============================================
Escaneo de la red local propia y evaluación de riesgo de los puertos
abiertos en este equipo.

Alcance deliberado
------------------
Estas herramientas están pensadas para auditar TU PROPIA red y TU PROPIO
equipo: saber qué hay conectado a tu Wi-Fi y qué puertos estás exponiendo.
El escaneo de puertos se limita por defecto a localhost y a la subred
local; no es una herramienta de exploración de objetivos ajenos.
"""

import ipaddress
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor

from PyQt6.QtCore import QThread, pyqtSignal

import kalix_console  # noqa: F401


# =========================================================================
# 📡 CATÁLOGO DE PUERTOS Y SU RIESGO
# =========================================================================
# (puerto): (servicio, nivel_riesgo, por_qué_importa)
PUERTOS_CONOCIDOS = {
    21:   ("FTP", "alto", "transmite usuario y contraseña sin cifrar"),
    22:   ("SSH", "medio", "acceso remoto: solo seguro con clave, no con contraseña"),
    23:   ("Telnet", "critico", "todo viaja en texto plano; está obsoleto desde hace décadas"),
    25:   ("SMTP", "medio", "servidor de correo: puede usarse para enviar spam si está abierto"),
    53:   ("DNS", "bajo", "resolución de nombres"),
    80:   ("HTTP", "medio", "servidor web sin cifrado"),
    110:  ("POP3", "alto", "correo sin cifrar"),
    135:  ("RPC Windows", "alto", "objetivo histórico de gusanos; no debería salir a internet"),
    139:  ("NetBIOS", "alto", "compartición antigua de Windows; muy explotada"),
    143:  ("IMAP", "medio", "correo sin cifrar"),
    443:  ("HTTPS", "bajo", "servidor web cifrado"),
    445:  ("SMB", "critico", "compartición de archivos; el vector de WannaCry y similares"),
    1433: ("SQL Server", "alto", "base de datos expuesta"),
    3306: ("MySQL", "alto", "base de datos expuesta"),
    3389: ("Escritorio Remoto", "critico", "objetivo número uno de ataques de fuerza bruta"),
    5432: ("PostgreSQL", "alto", "base de datos expuesta"),
    5900: ("VNC", "critico", "control remoto de pantalla, a menudo sin contraseña"),
    6379: ("Redis", "critico", "sin autenticación por defecto"),
    8080: ("HTTP alternativo", "medio", "servidor web de desarrollo"),
    11434: ("Ollama", "bajo", "tu servidor de IA local"),
    27017: ("MongoDB", "alto", "base de datos, históricamente sin contraseña por defecto"),
}

# Puertos que se revisan en un escaneo rápido
PUERTOS_HABITUALES = sorted(PUERTOS_CONOCIDOS.keys())


class NetworkScanner(QThread):
    """
    Radar LAN de KALIX.
    Monitorea la red local (Ethernet o Wi-Fi) en segundo plano y alimenta
    el panel lateral de la GUI.
    """
    scan_results_signal = pyqtSignal(dict)

    INTERVALO = 15  # segundos entre barridos

    def __init__(self):
        super().__init__()
        self._is_running = True

    def get_local_ip(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("8.8.8.8", 80))
                return s.getsockname()[0]
        except Exception:
            return "Desconectado"

    def get_connection_info(self):
        """Detecta si la conexión es por cable o Wi-Fi, y obtiene el SSID."""
        try:
            result = subprocess.run(
                ['netsh', 'wlan', 'show', 'interfaces'],
                capture_output=True, text=True,
                encoding="oem", errors="replace",
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            salida = result.stdout or ""

            conectado = False
            for line in salida.splitlines():
                if ":" not in line:
                    continue
                clave, valor = line.split(":", 1)
                clave_l = clave.strip().lower()
                valor_s = valor.strip()
                if clave_l in ("name", "nombre"):
                    conectado = False
                elif clave_l in ("state", "estado"):
                    conectado = valor_s.lower() in ("connected", "conectado")
                elif conectado and clave_l == "ssid" and valor_s:
                    return f"Wi-Fi: {valor_s}"

            return "Ethernet (Cable)"
        except Exception:
            return "Red Local"

    def scan_network(self):
        """Lee la tabla ARP de Windows para encontrar dispositivos vecinos."""
        devices = []
        try:
            result = subprocess.run(
                ['arp', '-a'],
                capture_output=True, text=True,
                encoding="oem", errors="replace",
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            for line in (result.stdout or "").split('\n'):
                if "dinámico" in line.lower() or "dynamic" in line.lower():
                    parts = line.split()
                    if len(parts) >= 2:
                        ip, mac = parts[0], parts[1]
                        if not ip.startswith("224.") and not ip.startswith("255."):
                            devices.append({"ip": ip, "mac": mac})
        except Exception as e:
            print(f">>> [ERROR ESCÁNER]: {e}")

        return devices

    def run(self):
        time.sleep(3)

        while self._is_running:
            data = {
                "local_ip": self.get_local_ip(),
                "net_info": self.get_connection_info(),
                "devices": self.scan_network(),
            }
            self.scan_results_signal.emit(data)

            # Dormimos en tramos de 1s para que stop() responda al instante
            # en vez de tener que esperar los 15 segundos completos.
            for _ in range(self.INTERVALO):
                if not self._is_running:
                    break
                time.sleep(1)

    def stop(self):
        self._is_running = False
        self.quit()
        self.wait()


# =========================================================================
# 🔐 AUDITORÍA DE SEGURIDAD
# =========================================================================
class SecurityAuditor:
    """
    Escaneo de puertos y evaluación de exposición.
    Pensado para auditar el propio equipo y la propia red local.
    """

    TIMEOUT_PUERTO = 0.4   # segundos por intento de conexión
    MAX_HILOS = 100

    def __init__(self):
        self.ultimo_reporte = None

    # ------------------------------------------------------
    # Escaneo de puertos
    # ------------------------------------------------------
    def _puerto_abierto(self, host, puerto):
        """Un intento de conexión TCP. Devuelve el puerto si respondió."""
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.TIMEOUT_PUERTO)
                if sock.connect_ex((host, puerto)) == 0:
                    return puerto
        except Exception:
            pass
        return None

    def escanear_puertos(self, host="127.0.0.1", puertos=None):
        """
        Escanea puertos en paralelo y devuelve los abiertos, ordenados.

        Se usa un pool de hilos porque cada puerto cerrado consume el timeout
        completo: en serie, revisar 22 puertos tardaría casi 9 segundos; en
        paralelo, menos de uno.
        """
        objetivo = puertos or PUERTOS_HABITUALES
        abiertos = []

        try:
            with ThreadPoolExecutor(max_workers=min(self.MAX_HILOS, len(objetivo))) as pool:
                for resultado in pool.map(lambda p: self._puerto_abierto(host, p), objetivo):
                    if resultado is not None:
                        abiertos.append(resultado)
        except Exception as e:
            print(f"[AUDITOR] ⚠️ Error durante el escaneo: {e}")

        return sorted(abiertos)

    def _es_red_local(self, host):
        """Solo permitimos auditar localhost y direcciones de red privada."""
        try:
            if host in ("localhost", "127.0.0.1", "::1"):
                return True
            try:
                direccion = ipaddress.ip_address(host)
            except ValueError:
                direccion = ipaddress.ip_address(socket.gethostbyname(host))
            return direccion.is_private or direccion.is_loopback
        except Exception:
            return False

    # ------------------------------------------------------
    # Análisis de riesgo
    # ------------------------------------------------------
    def analizar_exposicion(self, host="127.0.0.1"):
        """
        Escanea el equipo y traduce los puertos abiertos a riesgo entendible.
        Devuelve un diccionario con el reporte completo.
        """
        if not self._es_red_local(host):
            return {
                "error": (
                    f"Solo audito equipos de tu red local. '{host}' es una dirección externa "
                    "y escanearla sin autorización del dueño no es algo que vaya a hacer."
                )
            }

        abiertos = self.escanear_puertos(host)

        hallazgos = []
        for puerto in abiertos:
            servicio, riesgo, motivo = PUERTOS_CONOCIDOS.get(
                puerto, (f"Desconocido", "bajo", "servicio no catalogado")
            )
            hallazgos.append({
                "puerto": puerto,
                "servicio": servicio,
                "riesgo": riesgo,
                "motivo": motivo,
            })

        orden = {"critico": 0, "alto": 1, "medio": 2, "bajo": 3}
        hallazgos.sort(key=lambda h: orden.get(h["riesgo"], 9))

        reporte = {
            "host": host,
            "fecha": time.strftime("%Y-%m-%d %H:%M:%S"),
            "puertos_abiertos": len(abiertos),
            "hallazgos": hallazgos,
            "criticos": sum(1 for h in hallazgos if h["riesgo"] == "critico"),
            "altos": sum(1 for h in hallazgos if h["riesgo"] == "alto"),
        }
        self.ultimo_reporte = reporte
        return reporte

    def reporte_legible(self, host="127.0.0.1", reporte=None):
        """Versión narrada del análisis, para leer en la consola o en voz alta."""
        if reporte is None:
            reporte = self.analizar_exposicion(host)

        if "error" in reporte:
            return reporte["error"]

        if not reporte["hallazgos"]:
            return (
                f"Analicé {host} y no encontré ningún puerto abierto de los que reviso. "
                "Tu superficie de exposición es mínima."
            )

        iconos = {"critico": "🔴", "alto": "🟠", "medio": "🟡", "bajo": "🟢"}
        lineas = [
            f"Auditoría de {host} — {reporte['puertos_abiertos']} puertos abiertos:",
            "",
        ]
        for hallazgo in reporte["hallazgos"]:
            icono = iconos.get(hallazgo["riesgo"], "⚪")
            lineas.append(
                f"  {icono} Puerto {hallazgo['puerto']} ({hallazgo['servicio']}) "
                f"— riesgo {hallazgo['riesgo']}: {hallazgo['motivo']}"
            )

        lineas.append("")
        if reporte["criticos"]:
            lineas.append(
                f"⚠️ Tienes {reporte['criticos']} servicio(s) de riesgo crítico expuestos. "
                "Si no los usas, ciérralos desde el Firewall de Windows."
            )
        elif reporte["altos"]:
            lineas.append(
                f"Hay {reporte['altos']} servicio(s) de riesgo alto. "
                "Revisa si de verdad necesitas tenerlos abiertos."
            )
        else:
            lineas.append("No hay nada crítico expuesto. Buen estado general.")

        return "\n".join(lineas)

    def resumen_hablado(self, host="127.0.0.1", reporte=None):
        """Versión corta y sin símbolos, apta para dictar por voz."""
        if reporte is None:
            reporte = self.analizar_exposicion(host)
        if "error" in reporte:
            return reporte["error"]

        if not reporte["hallazgos"]:
            return "No encontré puertos abiertos. Tu equipo está bien cerrado."

        partes = [f"Encontré {reporte['puertos_abiertos']} puertos abiertos."]
        if reporte["criticos"]:
            criticos = [h for h in reporte["hallazgos"] if h["riesgo"] == "critico"]
            nombres = ", ".join(h["servicio"] for h in criticos)
            partes.append(f"Atención: hay {reporte['criticos']} de riesgo crítico: {nombres}.")
        elif reporte["altos"]:
            partes.append(f"Hay {reporte['altos']} de riesgo alto, pero nada crítico.")
        else:
            partes.append("Ninguno es de riesgo alto ni crítico.")

        return " ".join(partes)

    def auditar_y_formatear(self, host="127.0.0.1"):
        """Realiza un único escaneo y devuelve (reporte_legible, resumen_hablado)."""
        reporte = self.analizar_exposicion(host)
        return (
            self.reporte_legible(host, reporte=reporte),
            self.resumen_hablado(host, reporte=reporte),
        )

    # ------------------------------------------------------
    # Descubrimiento de equipos en la LAN
    # ------------------------------------------------------
    def descubrir_equipos(self, base_ip=None, limite=254):
        """
        Barrido de la subred local buscando equipos vivos.
        Complementa la tabla ARP: encuentra también los que no han hablado
        recientemente con este equipo.
        """
        if base_ip is None:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.connect(("8.8.8.8", 80))
                    base_ip = s.getsockname()[0]
            except Exception:
                return []

        try:
            red = ipaddress.ip_network(f"{base_ip}/24", strict=False)
        except Exception:
            return []

        def _vivo(ip):
            # Probamos puertos comunes en vez de ICMP: el ping requiere
            # privilegios elevados para hacerse por socket puro, y muchos
            # equipos con Windows ignoran el ping por defecto pero responden
            # en sus puertos de servicio.
            for puerto in (445, 139, 80, 22, 443):
                try:
                    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                        sock.settimeout(0.25)
                        if sock.connect_ex((str(ip), puerto)) == 0:
                            return str(ip)
                except Exception:
                    continue
            return None

        anfitriones = list(red.hosts())[:limite]
        vivos = []
        try:
            with ThreadPoolExecutor(max_workers=self.MAX_HILOS) as pool:
                for resultado in pool.map(_vivo, anfitriones):
                    if resultado:
                        vivos.append(resultado)
        except Exception as e:
            print(f"[AUDITOR] ⚠️ Error en el barrido: {e}")

        return sorted(vivos, key=lambda ip: tuple(int(o) for o in ip.split(".")))
