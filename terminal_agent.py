"""
KALIX - Agente de Terminal (FASE 7.2)
=====================================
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
import time

import kalix_console  # noqa: F401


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
        (r'\bformat\s+[a-z]:', "formatear una unidad"),
        (r'\bdiskpart\b', "reparticionar discos"),
        (r'\bdel\b.*[a-z]:\\\\?\s*(/[sq]\s*)*$', "borrar la raíz de una unidad"),
        (r'\brmdir\s+/s\s+/q\s+[a-z]:\\?\s*$', "borrar la raíz de una unidad"),
        (r'\brm\s+-rf\s+/\s*$', "borrar la raíz del sistema"),
        (r'\bcipher\s+/w', "sobrescribir el espacio libre del disco"),
        (r'\bvssadmin\s+delete\s+shadows', "borrar las copias de seguridad de Windows"),
        (r'\bwbadmin\s+delete\b', "borrar las copias de seguridad de Windows"),
        (r':\(\)\{.*\};:', "fork bomb"),
        (r'\bshutdown\b.*\/f.*\/t\s*0', "apagado forzado inmediato sin margen"),
    ]

    def __init__(self, directorio_trabajo=None, nivel_seguridad="normal"):
        self.directorio = directorio_trabajo or os.getcwd()
        self.nivel_seguridad = nivel_seguridad
        self.historial = []
        self._pendiente = None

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

        # 1. Lo prohibido gana sobre todo lo demás
        for patron, motivo in self.PATRONES_PROHIBIDOS:
            if re.search(patron, minusculas):
                return "PROHIBIDO", motivo

        # 2. Encadenar comandos (&&, ||, |, ;) oculta intenciones:
        #    "dir && del *.*" parecería seguro si solo miráramos el primero.
        if re.search(r'&&|\|\||;|\|', minusculas):
            for patron, motivo in self.PATRONES_PELIGROSOS:
                if re.search(patron, minusculas):
                    return "PELIGROSO", f"{motivo} (dentro de comandos encadenados)"
            return "PELIGROSO", "varios comandos encadenados"

        # 3. Patrones destructivos
        for patron, motivo in self.PATRONES_PELIGROSOS:
            if re.search(patron, minusculas):
                return "PELIGROSO", motivo

        # 4. ¿El ejecutable base está en la lista de solo-lectura?
        base = re.split(r'[\s/\\]', minusculas.lstrip())[0].replace(".exe", "")
        if base in self.COMANDOS_SEGUROS:
            return "SEGURO", "comando de solo consulta"

        if base in self.INTERPRETES:
            return "NORMAL", f"'{base}' puede ejecutar código arbitrario"

        return "NORMAL", "comando no catalogado"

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
            self._pendiente = {"comando": comando, "timeout": timeout, "creado": time.time()}
            return "confirmar", (
                f"Ese comando va a {motivo}:\n\n    {comando}\n\n"
                "Di 'confirmar comando' si estás seguro."
            )

        return "ok", self._ejecutar_real(comando, timeout)

    def confirmar(self):
        """Ejecuta el comando peligroso que estaba esperando confirmación."""
        if not self._pendiente:
            return "No hay ningún comando pendiente de confirmación."

        if time.time() - self._pendiente["creado"] > self.VALIDEZ_CONFIRMACION:
            self._pendiente = None
            return "Pasó demasiado tiempo desde que lo pediste. Descarté el comando por seguridad."

        pendiente = self._pendiente
        self._pendiente = None  # se consume: nunca se ejecuta dos veces
        return self._ejecutar_real(pendiente["comando"], pendiente["timeout"])

    def cancelar(self):
        """Descarta el comando pendiente."""
        if not self._pendiente:
            return "No hay ningún comando pendiente."
        comando = self._pendiente["comando"]
        self._pendiente = None
        return f"Cancelado. No ejecuté: {comando}"

    def hay_pendiente(self):
        if not self._pendiente:
            return False
        if time.time() - self._pendiente["creado"] > self.VALIDEZ_CONFIRMACION:
            self._pendiente = None
            return False
        return True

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
                # La consola de Windows habla cp850/cp1252, no UTF-8: sin
                # errors="replace" un acento en la salida lanza excepción.
                encoding="utf-8",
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
            destino = os.path.abspath(os.path.expanduser(ruta.strip().strip('"')))
            if not os.path.isdir(destino):
                return f"La carpeta '{ruta}' no existe."
            self.directorio = destino
            return f"Directorio de trabajo: {destino}"
        except Exception as e:
            return f"No pude cambiar de directorio: {e}"

    def directorio_actual(self):
        return f"Estoy trabajando en: {self.directorio}"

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
