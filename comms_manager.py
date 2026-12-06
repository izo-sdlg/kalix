"""
KALIX - Mensajería Unificada (FASE 3.4)
=======================================
Un solo punto de entrada para toda la comunicación de KALIX, sin importar
por qué canal viaje: correo (Gmail), WhatsApp o SMS.

Filosofía de este módulo
------------------------
LEER es seguro: consultar la bandeja no cambia nada en el mundo.
ENVIAR es irreversible: un mensaje mandado no se puede recuperar.

Por eso todo envío pasa por preparar_envio(), que NO envía: devuelve un
borrador para que el usuario lo revise. El envío real solo ocurre cuando
kalix_neural confirma con confirmar_envio(). Así KALIX nunca manda un
mensaje por haber entendido mal una frase dictada al micrófono.
"""

import re
import threading
import time

import kalix_console  # noqa: F401
from kalix_confirmaciones import RevisionOrden


class CommsManager:
    """Centraliza correo y mensajería instantánea bajo una API común."""

    # Un envío pendiente caduca solo, para que un "sí" dicho diez minutos
    # después por otro motivo no dispare un mensaje olvidado.
    VALIDEZ_BORRADOR = 120  # segundos

    def __init__(self, google_agent=None, agenda_contactos=None):
        """
        google_agent: instancia ya autenticada de GoogleAgent (se reutiliza,
                    no se crea otra sesión OAuth).
        agenda_contactos: {"mamá": "+521555...", "jefe": "jefe@empresa.com"}
        """
        self.google = google_agent
        self.contactos = agenda_contactos or {}
        self._borrador = None
        self._bloqueo_borrador = threading.RLock()

    # ==========================================================
    # 📇 AGENDA DE CONTACTOS
    # ==========================================================
    def resolver_contacto(self, nombre):
        """
        Traduce un alias hablado ("mamá") a su dirección o número real.
        Si lo que llega ya es un correo o un número, se devuelve tal cual.
        """
        objetivo = (nombre or "").strip()
        if not objetivo:
            return None

        if "@" in objetivo or re.fullmatch(r"[+\d][\d\s\-()]{6,}", objetivo):
            return objetivo

        clave = objetivo.lower()
        if clave in self.contactos:
            return self.contactos[clave]

        # Coincidencia parcial: "manda un correo a juan" -> "juan pérez"
        for alias, destino in self.contactos.items():
            if clave in alias.lower() or alias.lower() in clave:
                return destino
        return None

    def agregar_contacto(self, alias, destino):
        """Registra un alias nuevo en la agenda en memoria."""
        self.contactos[alias.strip().lower()] = destino.strip()
        return f"Contacto '{alias}' guardado como {destino}."

    # ==========================================================
    # 📥 LECTURA (seguro, sin confirmación)
    # ==========================================================
    def resumen_bandeja(self, max_resultados=5):
        """Resumen de los correos sin leer."""
        if not self.google:
            return "No tengo conexión con Gmail configurada."
        return self.google.leer_correos_no_leidos(max_results=max_resultados)

    def buscar_mensajes(self, consulta, max_resultados=5):
        """Busca correos con la sintaxis de Gmail."""
        if not self.google:
            return "No tengo conexión con Gmail configurada."
        return self.google.buscar_correos(consulta, max_results=max_resultados)

    def contador_pendientes(self):
        """Número de correos sin leer, o None si no hay conexión."""
        if not self.google:
            return None
        return self.google.contar_no_leidos()

    # ==========================================================
    # 📤 ENVÍO EN DOS PASOS
    # ==========================================================
    def preparar_envio(self, canal, destino, mensaje, asunto=None):
        """
        Prepara un mensaje SIN enviarlo y devuelve (listo, texto_para_revisar).

        canal: "correo" | "whatsapp"
        """
        # Cada intento reemplaza al anterior, incluso si el nuevo no es válido.
        with self._bloqueo_borrador:
            self._borrador = None
        canal = (canal or "").lower().strip()
        if canal not in ("correo", "whatsapp"):
            return False, f"No sé enviar por el canal '{canal}'. Puedo usar correo o WhatsApp."

        if not mensaje or not mensaje.strip():
            return False, "El mensaje está vacío. ¿Qué quieres que diga?"

        resuelto = self.resolver_contacto(destino)
        if not resuelto:
            return False, (
                f"No tengo a '{destino}' en la agenda. "
                "Dime el correo o el número completo, o agrégalo a tus contactos."
            )

        # Validación por canal: un número no sirve para correo y viceversa.
        if canal == "correo" and "@" not in resuelto:
            return False, f"'{resuelto}' no es una dirección de correo válida."
        if canal == "whatsapp" and "@" in resuelto:
            return False, f"'{resuelto}' es un correo, no un número de WhatsApp."

        borrador = {
            "clave": object(),
            "canal": canal,
            "destino": resuelto,
            "asunto": (asunto or "Mensaje de KALIX").strip(),
            "mensaje": mensaje.strip(),
            "creado": time.time(),
        }
        with self._bloqueo_borrador:
            self._borrador = borrador

        etiqueta = "correo" if canal == "correo" else "WhatsApp"
        revision = [f"Voy a enviar este {etiqueta} a {resuelto}:"]
        if canal == "correo":
            revision.append(f"Asunto: {borrador['asunto']}")
        revision.append(f"Mensaje: {borrador['mensaje']}")
        revision.append("¿Lo confirmo? Di 'confirmar envío' para mandarlo.")

        return True, "\n".join(revision)

    def revision_pendiente(self):
        borrador = self._borrador
        if borrador is None:
            return None
        correo = borrador["canal"] == "correo"
        detalle = f"Para: {borrador['destino']}\n"
        if correo:
            detalle += f"Asunto: {borrador['asunto']}\n"
        return RevisionOrden(borrador["clave"], "envio", "Correo" if correo else "WhatsApp",
                             detalle + "\n" + borrador["mensaje"], borrador["creado"] + self.VALIDEZ_BORRADOR)

    def hay_borrador_pendiente(self):
        """¿Existe un borrador esperando confirmación y todavía vigente?"""
        with self._bloqueo_borrador:
            if self._borrador and time.time() - self._borrador["creado"] > self.VALIDEZ_BORRADOR:
                self._borrador = None
            return self._borrador is not None

    def _retirar_borrador(self, esperada):
        with self._bloqueo_borrador:
            if not self.hay_borrador_pendiente() or (esperada and esperada != self.revision_pendiente()):
                return None
            borrador, self._borrador = self._borrador, None
            return borrador

    def cancelar_envio(self, esperada=None):
        """Descarta el borrador pendiente."""
        borrador = self._retirar_borrador(esperada)
        if not borrador:
            return "No hay ningún mensaje pendiente de enviar."
        canal = borrador["canal"]
        return f"Envío de {canal} cancelado. No mandé nada."

    def confirmar_envio(self, esperada=None):
        """
        Ejecuta el envío del borrador. Solo debe llamarse tras una
        confirmación explícita y clara del usuario.
        """
        borrador = self._retirar_borrador(esperada)
        if not borrador:
            return "No hay ningún mensaje pendiente, o pasó demasiado tiempo y lo descarté."

        if borrador["canal"] == "correo":
            return self._enviar_correo(borrador)
        return self._enviar_whatsapp(borrador)

    # ==========================================================
    # 🚚 TRANSPORTES CONCRETOS
    # ==========================================================
    def _enviar_correo(self, borrador):
        if not self.google:
            return "No tengo conexión con Gmail configurada."
        return self.google.enviar_correo(
            destinatario=borrador["destino"],
            asunto=borrador["asunto"],
            cuerpo=borrador["mensaje"],
        )

    def _enviar_whatsapp(self, borrador):
        """
        Envía por WhatsApp Web usando pywhatkit.

        pywhatkit abre el navegador, escribe el mensaje y lo manda simulando
        teclado, así que se lanza en un hilo aparte: si no, bloquearía la GUI
        de KALIX durante los ~15 segundos que tarda en cargar WhatsApp Web.
        """
        try:
            import pywhatkit
        except ImportError:
            return "No tengo pywhatkit instalado, así que no puedo usar WhatsApp."

        numero = borrador["destino"].replace(" ", "").replace("-", "")
        if not numero.startswith("+"):
            return (
                f"El número {numero} necesita el código de país (ej. +52...). "
                "Actualízalo en tus contactos."
            )

        def despachar():
            try:
                pywhatkit.sendwhatmsg_instantly(
                    phone_no=numero,
                    message=borrador["mensaje"],
                    wait_time=15,
                    tab_close=True,
                    close_time=5,
                )
                print(f"[COMMS] ✅ WhatsApp enviado a {numero}.")
            except Exception as e:
                print(f"[COMMS] ❌ Fallo al enviar WhatsApp: {e}")

        threading.Thread(target=despachar, daemon=True).start()
        return (
            f"Abriendo WhatsApp Web para enviar el mensaje a {numero}. "
            "No toques el teclado durante unos segundos."
        )

    # ==========================================================
    # 🔎 ESTADO GENERAL
    # ==========================================================
    def estado(self):
        """Diagnóstico de qué canales están operativos."""
        canales = []
        if self.google and getattr(self.google, "gmail_service", None):
            canales.append("Gmail")
        try:
            import pywhatkit  # noqa: F401
            canales.append("WhatsApp")
        except ImportError:
            pass

        if not canales:
            return "No tengo ningún canal de mensajería disponible ahora mismo."
        return "Canales de mensajería activos: " + ", ".join(canales) + "."
