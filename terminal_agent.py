"""
KALIX - Agente de Terminal
==========================
Ejecuta comandos de consola de Windows con una capa de seguridad por niveles.

El problema que resuelve
------------------------
Darle una terminal a un asistente por voz es peligroso por una razón concreta:
el reconocimiento de voz se equivoca. "borra el archivo temporal" puede
transcribirse mal, y un `del` mal entendido no tiene deshacer.

Por eso cada comando se clasifica antes de ejecutarse:

    SEGURO     - solo lee (dir, ipconfig, ping...). Se ejecuta al momento.
    NORMAL     - modifica cosas de forma reversible. Se ejecuta al momento.
    PELIGROSO  - destructivo o de sistema. Exige confirmación explícita.
    PROHIBIDO  - catastrófico e irreversible. No se ejecuta NUNCA, ni
                 confirmándolo: formatear discos, borrar C:\\, apagar
                 controladores de disco. Aquí no hay margen para un error
                 de transcripción.

El nivel de seguridad del Panel de Control ajusta la severidad:
    bajo     - PELIGROSO se ejecuta sin preguntar
    normal   - PELIGROSO pide confirmación (por defecto)
    estricto - solo se permiten comandos SEGUROS
"""

import os
import re
import subprocess
import threading
import time

import kalix_console  # noqa: F401
from kalix_confirmaciones import RevisionOrden


class TerminalAgent:
    """Consola controlada de KALIX, con clasificación de riesgo por comando."""

    TIMEOUT_DEFECTO = 30
    LIMITE_SALIDA = 4000  # caracteres; más que esto es ilegible por voz y por pantalla
    VALIDEZ_CONFIRMACION = 60  # segundos

    # Comandos que solo consultan: no cambian nada del sistema.
    #
    # Aquí NO entran los intérpretes ni los gestores de paquetes, aunque lo
    # habitual sea usarlos para consultar. La clasificación mira el primer
    # token, y para el primer token `python -V` y
    # `python -c "import shutil; shutil.rmtree('C:/')"` son el mismo
    # comando. Tenerlos en esta lista significaba que el nivel de seguridad
    # "estricto" -que promete ejecutar solo consultas- dejaba pasar
    # cualquier cosa envuelta en un intérprete, sin preguntar.
    #
    # Fuera de esta lista siguen funcionando: caen en NORMAL, que se ejecuta
    # sin confirmación en los niveles "bajo" y "normal". Lo único que cambia
    # es que "estricto" ya no los deja, que es lo que ese nivel promete.
    COMANDOS_SEGUROS = {
        "dir", "ls", "cd", "type", "cat", "echo", "whoami", "hostname",
        "ipconfig", "ping", "tracert", "nslookup", "netstat", "arp",
        "systeminfo", "tasklist", "ver", "date", "time", "vol", "tree",
        "where", "find", "findstr", "more", "getmac", "route", "chcp",
    }

    #: Ejecutan código arbitrario, aunque su uso normal sea inofensivo.
    #: Se listan para poder explicar POR QUÉ no son "seguros" cuando el
    #: nivel estricto los rechaza, en vez de soltar un "no catalogado".
    INTERPRETES = {
        "python", "python3", "py", "pip", "pip3", "node", "npm", "npx",
        "git", "code", "wmic", "powershell", "pwsh", "cscript", "wscript",
        "mshta", "rundll32", "regsvr32", "certutil", "curl", "bitsadmin",
        "set",
    }

    # Patrones destructivos: exigen confirmación explícita del usuario.
    PATRONES_PELIGROSOS = [
        (r'\bdel\b|\berase\b', "borrar archivos"),
        (r'\brmdir\b|\brd\b|\brm\b', "borrar carpetas"),
        (r'\btaskkill\b', "matar procesos"),
        (r'\bshutdown\b', "apagar o reiniciar el equipo"),
        (r'\breg\s+(add|delete)\b', "modificar el registro de Windows"),
        (r'\bnet\s+(user|localgroup)\b', "modificar cuentas de usuario"),
        (r'\bsc\s+(delete|stop|config)\b', "modificar servicios del sistema"),
        (r'\bicacls\b|\battrib\b', "cambiar permisos de archivos"),
        (r'\bmove\b|\bmv\b', "mover archivos"),
        (r'\bnetsh\b', "reconfigurar la red"),
        (r'\bbcdedit\b', "modificar el arranque de Windows"),
        (r'>\s*\S+', "sobrescribir un archivo con la salida"),
    ]

    # Nunca, bajo ninguna circunstancia. Ni con confirmación.
    PATRONES_PROHIBIDOS = [
        (r'\bformat(?:\.(?:com|exe))?\b[^\r\n&|;]*\s[a-z]:', "formatear una unidad"),
        (r'\bdiskpart(?:\.exe)?\b', "reparticionar discos"),
        (r'\b(?:del|erase)\b[^\r\n&|;]*\s[a-z]:[\\/]+(?:\*(?:\.\*)?)?(?:\s|$|[&|;])', "borrar la raíz de una unidad"),
        (r'\b(?:rmdir|rd)\b[^\r\n&|;]*\s[a-z]:[\\/]*(?:\s|$|[&|;])', "borrar la raíz de una unidad"),
        (r'\brm\b(?=[^\r\n&|;]*(?:-(?:rf|fr)\b|(?=-r\b).*-f\b|(?=-f\b).*-r\b))[^\r\n&|;]*\s/(?:\s|$|[&|;])', "borrar la raíz del sistema"),
        (r'\bcipher(?:\.exe)?\b[^\r\n&|;]*/w\b', "sobrescribir el espacio libre del disco"),
        (r'\bvssadmin(?:\.exe)?\s+delete\s+shadows', "borrar las copias de seguridad de Windows"),
        (r'\bwbadmin(?:\.exe)?\s+delete\b', "borrar las copias de seguridad de Windows"),
        (r':\(\)\{.*\};:', "fork bomb"),
        (r'\bshutdown(?:\.exe)?\b(?=[^\r\n&|;]*[/-]f\b)(?=[^\r\n&|;]*[/-]t[\s:]*0+(?!\d))', "apagado forzado inmediato sin margen"),
    ]

    def __init__(self, directorio_trabajo=None, nivel_seguridad="normal"):
        self.directorio = directorio_trabajo or os.getcwd()
        self.nivel_seguridad = nivel_seguridad
        self.historial = []
        self._pendiente = None
        self._bloqueo_pendiente = threading.Lock()

    # ==========================================================
    # 🔍 CLASIFICACIÓN DE RIESGO
    # ==========================================================
    def clasificar(self, comando):
        """
        Determina el riesgo de un comando.
        Devuelve (nivel, motivo): nivel en SEGURO|NORMAL|PELIGROSO|PROHIBIDO.
        """
        texto = (comando or "").strip()
        if not texto:
            return "PROHIBIDO", "comando vacío"

        minusculas = texto.lower()
        # En cmd.exe '^' escapa cualquier carácter y las comillas pueden partir tokens
        # (ej. for^mat C:, f"or"mat C:). Desofuscamos para que nunca evadan lo PROHIBIDO.
        desofuscado = re.sub(r'[\^"]', '', minusculas)

        # 1. Lo prohibido gana sobre todo lo demás
        for patron, motivo in self.PATRONES_PROHIBIDOS:
            if re.search(patron, minusculas) or re.search(patron, desofuscado):
                return "PROHIBIDO", motivo

        # 2. Encadenar comandos (&, &&, ||, |, ; o varias líneas) oculta intenciones:
        #    "dir && del *.*" parecería seguro si solo miráramos el primero.
        # No intentamos interpretar escapes/comillas de CMD: aun los literales
        # con estos caracteres requieren revisión y no pasan como consulta.
        if re.search(r'[&|;\r\n]', minusculas):
            for patron, motivo in self.PATRONES_PELIGROSOS:
                if re.search(patron, minusculas) or re.search(patron, desofuscado):
                    return "PELIGROSO", f"{motivo} (dentro de comandos encadenados)"
            return "PELIGROSO", "varios comandos encadenados"

        # 3. Patrones destructivos
        for patron, motivo in self.PATRONES_PELIGROSOS:
            if re.search(patron, minusculas) or re.search(patron, desofuscado):
                return "PELIGROSO", motivo

        if re.search(r'[<>^%!()]', texto):
            return "PELIGROSO", "sintaxis de shell, redirección o expansión que requiere revisión"

        # 4. Separar el ejecutable y sus parámetros. Los nombres simples
        # entre comillas y la extensión .exe/.com reciben la misma política.
        partes = re.match(r'^(?:"([^"/\\]+)"|([^\s/\\"]+))(.*)$', texto)
        if not partes:
            return "NORMAL", "comando no catalogado"
        base = (partes.group(1) or partes.group(2)).lower()
        if base.endswith((".exe", ".com")):
            base = base[:-4]
        argumentos = re.findall(r'"[^"]*"|\S+', partes.group(3))
        argumentos = [argumento.strip('"').lower() for argumento in argumentos]
        riesgo_parametros = self._clasificar_parametros(base, argumentos)
        if riesgo_parametros is not None:
            return riesgo_parametros
        if base in self.COMANDOS_SEGUROS:
            return "SEGURO", "comando de solo consulta"

        if base in self.INTERPRETES:
            return "NORMAL", f"'{base}' puede ejecutar código arbitrario"

        return "NORMAL", "comando no catalogado"

    @staticmethod
    def _clasificar_parametros(base, argumentos):
        """Solo formas explícitas de consulta de comandos que también modifican."""
        consulta = ("SEGURO", "comando de solo consulta")
        if base in ("date", "time"):
            if argumentos in (["/t"], ["/?"]):
                return consulta
            return "PELIGROSO", "cambiar la fecha o la hora del sistema (usa /t para consultar)"

        if base == "chcp":
            if not argumentos or argumentos == ["/?"]:
                return consulta
            return "PELIGROSO", "cambiar la página de códigos de la consola"

        if base == "route":
            if not argumentos or argumentos == ["/?"]:
                return consulta
            if any(a.startswith(("/f", "-f")) for a in argumentos):
                return "PELIGROSO", "vaciar la tabla de rutas de red"
            sin_opciones = [a for a in argumentos if a not in
                            ("/p", "-p", "/4", "-4", "/6", "-6")]
            if (sin_opciones and sin_opciones[0] == "print" and len(sin_opciones) <= 2
                    and (len(sin_opciones) == 1 or re.fullmatch(r'[0-9a-f:.?*]+', sin_opciones[1]))):
                return consulta
            return "PELIGROSO", "modificar rutas de red o usar parámetros que no son de consulta"

        if base == "arp":
            if not argumentos or argumentos == ["/?"]:
                return consulta
            if any(a.startswith(("-d", "/d", "-s", "/s")) for a in argumentos):
                return "PELIGROSO", "borrar o añadir entradas de la caché ARP"
            direccion = r'(?:\d{1,3}\.){3}\d{1,3}'
            i, objetivos, muestra = 0, 0, False
            while i < len(argumentos):
                argumento = argumentos[i]
                if argumento in ("-a", "-g", "-v"):
                    muestra = True
                elif argumento == "-n" and i + 1 < len(argumentos) and re.fullmatch(direccion, argumentos[i + 1]):
                    i += 1
                elif re.fullmatch(direccion, argumento) and objetivos == 0:
                    objetivos += 1
                else:
                    return "PELIGROSO", "usar parámetros ARP que no son de consulta"
                i += 1
            if muestra:
                return consulta
            return "PELIGROSO", "usar parámetros ARP que no son de consulta"

        if base == "ipconfig":
            if (not argumentos or argumentos == ["/?"]
                    or all(a in ("/all", "/allcompartments", "/displaydns") for a in argumentos)
                    or (len(argumentos) == 2 and argumentos[0] in ("/showclassid", "/showclassid6")
                        and not argumentos[1].startswith(("/", "-")))):
                return consulta
            return "PELIGROSO", "modificar DHCP/DNS o usar parámetros de red que no son de consulta"
        return None

    # ==========================================================
    # ▶️ EJECUCIÓN
    # ==========================================================
    def ejecutar(self, comando, timeout=None, forzar=False):
        """
        Punto de entrada principal.
        Devuelve (estado, mensaje) donde estado es:
            "ok"           - se ejecutó, mensaje trae la salida
            "confirmar"    - hace falta que el usuario confirme
            "bloqueado"    - no se permite ejecutarlo
        """
        comando = (comando or "").strip()
        nivel, motivo = self.clasificar(comando)

        if nivel == "PROHIBIDO":
            return "bloqueado", (
                f"No voy a ejecutar eso: implica {motivo}. "
                "Es irreversible y está fuera de lo que puedo hacer por voz."
            )

        if self.nivel_seguridad == "estricto" and nivel != "SEGURO":
            return "bloqueado", (
                f"Tu nivel de seguridad es 'estricto', así que solo ejecuto comandos de consulta. "
                f"Este implica {motivo}."
            )

        necesita_confirmacion = (
            nivel == "PELIGROSO"
            and self.nivel_seguridad != "bajo"
            and not forzar
        )

        if necesita_confirmacion:
            with self._bloqueo_pendiente:
                self._pendiente = {"clave": object(), "comando": comando, "timeout": timeout, "creado": time.time()}
            return "confirmar", (
                f"Ese comando va a {motivo}:\n\n    {comando}\n\n"
                "Di 'confirmar comando' si estás seguro."
            )

        return "ok", self._ejecutar_real(comando, timeout)

    def revision_pendiente(self):
        pendiente = self._pendiente
        if pendiente is None:
            return None
        detalle = f"Carpeta: {self.directorio}\n\n{pendiente['comando']}"
        return RevisionOrden(pendiente["clave"], "terminal", "Comando de terminal", detalle,
                             pendiente["creado"] + self.VALIDEZ_CONFIRMACION)

    def _retirar_pendiente(self, esperada):
        with self._bloqueo_pendiente:
            if esperada and esperada != self.revision_pendiente():
                return None
            pendiente, self._pendiente = self._pendiente, None
            return pendiente

    def confirmar(self, esperada=None):
        """Confirma el pendiente, respetando la política de seguridad actual."""
        pendiente = self._retirar_pendiente(esperada)
        if not pendiente:
            return "No hay ningún comando pendiente de confirmación."

        if time.time() - pendiente["creado"] > self.VALIDEZ_CONFIRMACION:
            return "Pasó demasiado tiempo desde que lo pediste. Descarté el comando por seguridad."

        _, mensaje = self.ejecutar(
            pendiente["comando"], timeout=pendiente["timeout"], forzar=True)
        return mensaje

    def cancelar(self, esperada=None):
        """Descarta el comando pendiente."""
        pendiente = self._retirar_pendiente(esperada)
        if not pendiente:
            return "No hay ningún comando pendiente."
        comando = pendiente["comando"]
        return f"Cancelado. No ejecuté: {comando}"

    def hay_pendiente(self):
        with self._bloqueo_pendiente:
            if self._pendiente and time.time() - self._pendiente["creado"] > self.VALIDEZ_CONFIRMACION:
                self._pendiente = None
            return self._pendiente is not None

    def _ejecutar_real(self, comando, timeout=None):
        """Lanza el comando de verdad y devuelve su salida ya formateada."""
        limite = timeout or self.TIMEOUT_DEFECTO
        try:
            resultado = subprocess.run(
                comando,
                shell=True,
                capture_output=True,
                text=True,
                timeout=limite,
                cwd=self.directorio,
                # La consola de Windows habla página OEM (cp850/cp437), no UTF-8.
                encoding="oem" if os.name == "nt" else "utf-8",
                errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW,
            )

            self.historial.append({
                "comando": comando,
                "codigo": resultado.returncode,
                "fecha": time.strftime("%H:%M:%S"),
            })

            salida = (resultado.stdout or "").strip()
            error = (resultado.stderr or "").strip()

            if resultado.returncode == 0:
                if not salida:
                    return "Comando ejecutado correctamente (sin salida)."
                return self._recortar(salida)

            detalle = error or salida or "sin detalles"
            return f"El comando terminó con error (código {resultado.returncode}):\n{self._recortar(detalle)}"

        except subprocess.TimeoutExpired:
            return f"El comando tardó más de {limite} segundos y lo detuve por seguridad."
        except Exception as e:
            return f"No pude ejecutar el comando: {e}"

    def _recortar(self, texto):
        """Evita volcar miles de líneas en la consola visual."""
        if len(texto) <= self.LIMITE_SALIDA:
            return texto
        recortado = texto[: self.LIMITE_SALIDA]
        return f"{recortado}\n\n[...salida recortada: {len(texto) - self.LIMITE_SALIDA} caracteres más...]"

    # ==========================================================
    # 📁 NAVEGACIÓN Y ESTADO
    # ==========================================================
    def cambiar_directorio(self, ruta):
        """Cambia el directorio de trabajo del agente."""
        try:
            ruta_limpia = os.path.expanduser(ruta.strip().strip('"'))
            destino = os.path.abspath(os.path.join(self.directorio, ruta_limpia))
            if not os.path.isdir(destino):
                return f"La carpeta '{ruta}' no existe."
            self.directorio = destino
            return f"Directorio de trabajo: {destino}"
        except Exception as e:
            return f"No pude cambiar de directorio: {e}"

    def ver_historial(self, ultimos=10):
        """Últimos comandos ejecutados, para auditoría."""
        if not self.historial:
            return "Todavía no he ejecutado ningún comando en esta sesión."
        lineas = ["Últimos comandos ejecutados:"]
        for entrada in self.historial[-ultimos:]:
            marca = "✓" if entrada["codigo"] == 0 else "✗"
            lineas.append(f"  {marca} [{entrada['fecha']}] {entrada['comando']}")
        return "\n".join(lineas)

    def actualizar_nivel_seguridad(self, nivel):
        """Sincroniza con el Panel de Control sin reiniciar KALIX."""
        if nivel in ("bajo", "normal", "estricto"):
            self.nivel_seguridad = nivel
            return True
        return False
