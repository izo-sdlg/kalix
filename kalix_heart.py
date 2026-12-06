import time
from datetime import datetime

import psutil
from PyQt6.QtCore import QThread, pyqtSignal

import kalix_console  # noqa: F401


class SystemMonitor(QThread):
    """
    El corazón de KALIX (FASE 7.3 - monitoreo del núcleo en tiempo real).

    Corre en su propio hilo (QThread) para no congelar la interfaz y vigila
    los signos vitales del equipo: CPU, RAM, disco, red, temperatura,
    tiempo encendido y los procesos que más recursos consumen.

    La señal conserva siempre las claves 'cpu' y 'ram' porque hay código de
    la GUI que las lee directamente; el resto de métricas se añaden encima.
    """

    update_signal = pyqtSignal(dict)
    # Señal separada para alertas puntuales (uso crítico de recursos)
    alerta_signal = pyqtSignal(str, str)  # (nivel, mensaje)

    # Umbrales a partir de los cuales se avisa
    UMBRAL_CPU = 92
    UMBRAL_RAM = 92
    UMBRAL_DISCO = 95

    # Cada cuántos ciclos se recalculan las métricas caras (disco, procesos).
    # CPU y RAM son baratas y se leen cada segundo; recorrer todos los
    # procesos del sistema cada segundo, en cambio, consumiría más CPU que
    # la que pretende medir.
    CICLOS_METRICAS_LENTAS = 5

    def __init__(self):
        super().__init__()
        self._is_running = True
        self._ciclo = 0
        self._cache_lentas = {}
        self._alertado = {"cpu": False, "ram": False, "disco": False}
        self._red_previa = None
        self._momento_previo = None

    # ==========================================================
    # 📊 MÉTRICAS
    # ==========================================================
    def _metricas_rapidas(self, intervalo_cpu=None):
        """CPU y RAM: baratas, se leen en cada ciclo."""
        memoria = psutil.virtual_memory()
        return {
            "cpu": psutil.cpu_percent(interval=intervalo_cpu),
            "ram": memoria.percent,
            "ram_usada_gb": round(memoria.used / 1024 ** 3, 1),
            "ram_total_gb": round(memoria.total / 1024 ** 3, 1),
        }

    def _velocidad_red(self):
        """
        Tráfico de red en KB/s.
        psutil solo da contadores acumulados desde el arranque, así que la
        velocidad se calcula como la diferencia entre dos lecturas dividida
        por el tiempo transcurrido entre ellas.
        """
        try:
            ahora = time.time()
            contadores = psutil.net_io_counters()

            if self._red_previa is None or self._momento_previo is None:
                self._red_previa = contadores
                self._momento_previo = ahora
                return {"red_subida_kbs": 0.0, "red_bajada_kbs": 0.0}

            transcurrido = max(ahora - self._momento_previo, 0.001)
            subida = (contadores.bytes_sent - self._red_previa.bytes_sent) / transcurrido / 1024
            bajada = (contadores.bytes_recv - self._red_previa.bytes_recv) / transcurrido / 1024

            self._red_previa = contadores
            self._momento_previo = ahora

            return {
                "red_subida_kbs": round(max(subida, 0), 1),
                "red_bajada_kbs": round(max(bajada, 0), 1),
            }
        except Exception:
            return {"red_subida_kbs": 0.0, "red_bajada_kbs": 0.0}

    def _temperatura_cpu(self):
        """
        Temperatura del procesador, si el sistema la expone.
        En Windows psutil casi nunca la ofrece (requiere drivers concretos),
        así que devolver None es el resultado normal, no un error.
        """
        try:
            lector = getattr(psutil, "sensors_temperatures", None)
            if lector is None:
                return None
            sensores = lector()
            for clave in ("coretemp", "k10temp", "acpitz", "cpu_thermal"):
                if clave in sensores and sensores[clave]:
                    return round(sensores[clave][0].current, 1)
            for lecturas in sensores.values():
                if lecturas:
                    return round(lecturas[0].current, 1)
        except Exception:
            pass
        return None

    def _tiempo_encendido(self):
        """Cuánto lleva encendido el equipo, en formato legible."""
        try:
            segundos = int(time.time() - psutil.boot_time())
            dias, resto = divmod(segundos, 86400)
            horas, resto = divmod(resto, 3600)
            minutos = resto // 60
            if dias:
                return f"{dias}d {horas}h {minutos}m"
            if horas:
                return f"{horas}h {minutos}m"
            return f"{minutos}m"
        except Exception:
            return "?"

    def _procesos_top(self, cantidad=3):
        """
        Los procesos que más CPU consumen ahora mismo.
        Se ignoran los del sistema inactivo, que siempre encabezan la lista
        sin aportar información útil.
        """
        try:
            procesos = []
            for proceso in psutil.process_iter(["name", "cpu_percent", "memory_percent"]):
                try:
                    info = proceso.info
                    nombre = info.get("name") or ""
                    if nombre.lower() in ("system idle process", "system", ""):
                        continue
                    procesos.append({
                        "nombre": nombre,
                        "cpu": round(info.get("cpu_percent") or 0, 1),
                        "ram": round(info.get("memory_percent") or 0, 1),
                    })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue

            procesos.sort(key=lambda p: p["cpu"], reverse=True)
            return procesos[:cantidad]
        except Exception:
            return []

    def _metricas_lentas(self):
        """Disco, temperatura, uptime y procesos: se recalculan cada N ciclos."""
        datos = {}
        try:
            disco = psutil.disk_usage("C:\\" if psutil.WINDOWS else "/")
            datos.update({
                "disco": disco.percent,
                "disco_libre_gb": round(disco.free / 1024 ** 3, 1),
            })
        except Exception:
            datos.update({"disco": 0, "disco_libre_gb": 0})

        datos["temperatura"] = self._temperatura_cpu()
        datos["uptime"] = self._tiempo_encendido()
        datos["top_procesos"] = self._procesos_top()

        try:
            bateria = psutil.sensors_battery()
            datos["bateria"] = round(bateria.percent) if bateria else None
            datos["cargando"] = bateria.power_plugged if bateria else None
        except Exception:
            datos["bateria"] = None
            datos["cargando"] = None

        return datos

    # ==========================================================
    # 🚨 ALERTAS
    # ==========================================================
    def _revisar_alertas(self, datos):
        """
        Avisa cuando un recurso se dispara, pero UNA sola vez por episodio:
        sin este control, una CPU al 95% durante un minuto emitiría 60
        alertas idénticas. La alerta se rearma cuando el valor vuelve a
        bajar del umbral menos 10 puntos (histéresis).
        """
        comprobaciones = [
            ("cpu", datos.get("cpu", 0), self.UMBRAL_CPU, "El procesador está al {valor}%"),
            ("ram", datos.get("ram", 0), self.UMBRAL_RAM, "La memoria RAM está al {valor}%"),
            ("disco", datos.get("disco", 0), self.UMBRAL_DISCO, "El disco está al {valor}% de capacidad"),
        ]

        for clave, valor, umbral, plantilla in comprobaciones:
            if valor is None:
                continue
            if valor >= umbral and not self._alertado[clave]:
                self._alertado[clave] = True
                self.alerta_signal.emit("alto", plantilla.format(valor=round(valor)))
            elif valor < umbral - 10 and self._alertado[clave]:
                self._alertado[clave] = False

    # ==========================================================
    # 🔁 BUCLE PRINCIPAL
    # ==========================================================
    def run(self):
        # La primera llamada a cpu_percent() siempre devuelve 0.0 porque no
        # tiene con qué comparar: la hacemos aquí para descartarla.
        psutil.cpu_percent(interval=None)

        while self._is_running:
            try:
                datos = self._metricas_rapidas()

                if self._ciclo % self.CICLOS_METRICAS_LENTAS == 0:
                    self._cache_lentas = self._metricas_lentas()
                datos.update(self._cache_lentas)
                datos.update(self._velocidad_red())
                datos["hora"] = datetime.now().strftime("%H:%M:%S")

                self._revisar_alertas(datos)
                self.update_signal.emit(datos)

                self._ciclo += 1
            except Exception as e:
                print(f"[KALIX HEART] ⚠️ Error al leer los signos vitales: {e}")

            time.sleep(1)

    def stop(self):
        """Detiene el hilo de forma segura al cerrar la aplicación."""
        self._is_running = False
        self.wait()

    # ==========================================================
    # 📋 REPORTE PUNTUAL (sin hilo)
    # ==========================================================
    @staticmethod
    def reporte_completo():
        """Instantánea del sistema en texto, para pedirla por voz."""
        try:
            monitor = SystemMonitor()
            # Un reporte puntual puede ser la primera lectura en este hilo.
            # Un intervalo explícito evita anunciar esa muestra inicial inválida.
            datos = monitor._metricas_rapidas(intervalo_cpu=0.1)
            datos.update(monitor._metricas_lentas())

            lineas = [
                f"CPU al {round(datos['cpu'])}%",
                f"RAM al {round(datos['ram'])}% ({datos['ram_usada_gb']} de {datos['ram_total_gb']} GB)",
                f"disco al {round(datos['disco'])}% con {datos['disco_libre_gb']} GB libres",
                f"encendido desde hace {datos['uptime']}",
            ]
            if datos.get("temperatura"):
                lineas.append(f"temperatura del procesador {datos['temperatura']} grados")
            if datos.get("bateria") is not None:
                estado = "cargando" if datos.get("cargando") else "en batería"
                lineas.append(f"batería al {datos['bateria']}% y {estado}")

            texto = "Estado del núcleo: " + ", ".join(lineas) + "."

            top = datos.get("top_procesos") or []
            if top and top[0]["cpu"] > 5:
                texto += f" Lo que más consume ahora es {top[0]['nombre']}, con {top[0]['cpu']}% de CPU."

            return texto
        except Exception as e:
            return f"No pude leer el estado del núcleo: {e}"
