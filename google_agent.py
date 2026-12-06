import base64
import datetime
import os.path
import webbrowser  # <--- NUEVA LÍNEA: Para abrir pestañas del navegador
from email.message import EmailMessage

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

import kalix_console  # noqa: F401
from kalix_paths import data_path

# Permisos requeridos.
# FASE 3.4: se añadieron los de Gmail para la mensajería unificada.
# Ojo: al ampliar esta lista, el token.json anterior queda corto de permisos.
# authenticate() lo detecta y relanza el consentimiento automáticamente.
SCOPES = [
    'https://www.googleapis.com/auth/calendar',
    'https://www.googleapis.com/auth/drive.readonly',
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/gmail.send',
]

class GoogleAgent:
    """
    Agente Ecosistema Cloud de KALIX.
    Maneja autenticación OAuth 2.0 y operaciones con Google Calendar,
    Google Drive y Gmail.
    """
    def __init__(self, creds_file=None, token_file=None):
        self.creds_file = creds_file if creds_file is not None else data_path("credentials.json")
        self.token_file = token_file if token_file is not None else data_path("token.json")
        self.creds = None
        self.calendar_service = None
        self.drive_service = None
        self.gmail_service = None

        # Bandera para la GUI: hay credenciales, pero hace falta que el
        # usuario pase por la pantalla de consentimiento de Google.
        self.requiere_autorizacion = False

        # Solo autenticación SILENCIOSA al arrancar (ver authenticate()).
        self.authenticate()

    def _necesita_reautorizar(self):
        """
        ¿El token guardado cubre todos los permisos que KALIX pide hoy?

        Cuando se añade un scope nuevo (como Gmail), el token viejo sigue
        siendo técnicamente 'válido' pero las llamadas nuevas fallan con un
        403 confuso. Detectarlo aquí y volver a pedir consentimiento es mucho
        más claro que dejar que reviente en mitad de una consulta.
        """
        if not self.creds:
            return True
        try:
            return not self.creds.has_scopes(SCOPES)
        except Exception:
            return True

    def _leer_token(self):
        """
        Lee token.json conservando los permisos que hay DENTRO del archivo.

        Ojo con la firma de la librería: `from_authorized_user_file(ruta,
        scopes)` no comprueba nada contra el archivo, sino que SOBRESCRIBE
        `creds.scopes` con la lista que se le pasa. Llamándola con SCOPES,
        `_necesita_reautorizar()` acababa comparando la lista consigo misma
        y devolvía siempre False: la detección que existe justo para avisar
        de un token corto de permisos no detectaba nada.

        Se notaba así: un token de antes de la Fase 3.4 -con Calendar y
        Drive, sin Gmail- se daba por bueno, se intentaba renovar y el
        arranque escupía un `invalid_grant` sin explicar que lo que faltaba
        eran permisos.
        """
        return Credentials.from_authorized_user_file(self.token_file)

    def authenticate(self):
        """
        Autenticación SILENCIOSA: usa el token guardado y lo renueva si venció.

        Nunca abre el navegador. Esto es deliberado: la pantalla de
        consentimiento de Google bloquea el hilo hasta que el usuario la
        completa, y este método se llama al construir KALIX desde el hilo
        principal. Si abriera el navegador aquí, la ventana de KALIX se
        quedaría congelada, sin explicación, hasta que alguien autorizara.

        Cuando hace falta consentimiento interactivo se marca la bandera
        requiere_autorizacion y se sigue arrancando con normalidad: todo lo
        demás de KALIX funciona, solo Google queda en espera.
        """
        try:
            if os.path.exists(self.token_file):
                try:
                    self.creds = self._leer_token()
                except Exception as e:
                    print(f"[KALIX GOOGLE] ⚠️ token.json ilegible ({e}). Hará falta autorizar de nuevo.")
                    self.creds = None

            faltan_permisos = self._necesita_reautorizar()

            # Caso 1: hay token, es renovable y los permisos alcanzan -> renovamos
            if self.creds and not self.creds.valid and not faltan_permisos:
                if self.creds.expired and self.creds.refresh_token:
                    self.creds.refresh(Request())
                    self._guardar_token()

            # Caso 2: hace falta pasar por el navegador -> lo dejamos pendiente
            if not self.creds or not self.creds.valid or faltan_permisos:
                self.requiere_autorizacion = True
                if not os.path.exists(self.creds_file):
                    print(f"[KALIX GOOGLE] ⚠️ No se encontró {self.creds_file}. Sube tus credenciales primero.")
                elif faltan_permisos:
                    print(
                        "[KALIX GOOGLE] 🔐 Los permisos se ampliaron para incluir Gmail. "
                        "Conecta tu cuenta desde el Panel de Control o di 'conecta mi cuenta de Google'."
                    )
                else:
                    print("[KALIX GOOGLE] 🔐 Falta autorizar tu cuenta de Google.")
                return False

            self._construir_servicios()
            return True

        except Exception as e:
            print(f"[KALIX GOOGLE ERROR]: {str(e)}")
            self.requiere_autorizacion = True
            return False

    def reautorizar(self):
        """
        Autenticación INTERACTIVA: abre el navegador para el consentimiento.

        Bloquea hasta que el usuario autoriza, así que quien la llame debe
        hacerlo desde un hilo secundario (o aceptar la espera a propósito,
        como al pulsar un botón del Panel de Control).
        """
        if not os.path.exists(self.creds_file):
            return False, (
                f"No encuentro {self.creds_file}. Importa tus credenciales de Google "
                "desde el Panel de Control antes de conectar la cuenta."
            )

        try:
            flow = InstalledAppFlow.from_client_secrets_file(self.creds_file, SCOPES)
            self.creds = flow.run_local_server(port=0)
            self._guardar_token()
            self._construir_servicios()
            self.requiere_autorizacion = False
            return True, "Cuenta de Google conectada. Ya puedo usar tu Calendario, Drive y Gmail."
        except Exception as e:
            return False, f"No pude completar la autorización de Google: {e}"

    def _guardar_token(self):
        try:
            with open(self.token_file, "w") as token:
                token.write(self.creds.to_json())
        except Exception as e:
            print(f"[KALIX GOOGLE] ⚠️ No pude guardar el token: {e}")

    def _construir_servicios(self):
        """Instancia los clientes de las tres APIs con las credenciales ya válidas."""
        self.calendar_service = build('calendar', 'v3', credentials=self.creds)
        self.drive_service = build('drive', 'v3', credentials=self.creds)
        self.gmail_service = build('gmail', 'v1', credentials=self.creds)
        self.requiere_autorizacion = False
        print("[KALIX GOOGLE] ✅ Servicios de Google Cloud conectados correctamente.")

    def estado_conexion(self):
        """Diagnóstico legible para la GUI y para responder por voz."""
        if self.calendar_service and self.gmail_service:
            return "Conectado a Google: Calendario, Drive y Gmail disponibles."
        if self.requiere_autorizacion and os.path.exists(self.creds_file):
            return (
                "Tengo tus credenciales de Google pero falta que autorices el acceso. "
                "Dime 'conecta mi cuenta de Google' para abrir la ventana de permisos."
            )
        return "No hay ninguna cuenta de Google configurada todavía."

    # =========================================================================
    # 📅 SECCIÓN 1: GOOGLE CALENDAR
    # =========================================================================
    def get_upcoming_events(self, max_results=5):
        """
        Obtiene los próximos eventos agendados en el calendario principal.
        """
        if not self.calendar_service:
            return "No estoy conectado a Google Calendar. Revisa tus credenciales."

        try:
            # Obtener tiempo actual en UTC en formato ISO
            now = datetime.datetime.utcnow().isoformat() + 'Z'
            
            events_result = self.calendar_service.events().list(
                calendarId='primary', 
                timeMin=now,
                maxResults=max_results, 
                singleEvents=True,
                orderBy='startTime'
            ).execute()
            
            events = events_result.get('items', [])

            if not events:
                return "No tienes eventos o tareas pendientes agendadas próximamente."

            respuesta = "Tus próximos eventos en el calendario son:\n"
            for event in events:
                start = event['start'].get('dateTime', event['start'].get('date'))
                
                # Formatear la fecha/hora de forma legible
                try:
                    dt = datetime.datetime.fromisoformat(start.replace('Z', '+00:00'))
                    if 'dateTime' in event['start']:
                        hora_fmt = dt.astimezone().strftime("%A %d a las %I:%M %p")
                    else:
                        hora_fmt = dt.strftime("%A %d") + ", todo el día"
                except (ValueError, AttributeError):
                    # except desnudo, no: se tragaba también el Ctrl+C y el
                    # SystemExit del apagado de KALIX.
                    hora_fmt = start
                    
                summary = event.get('summary', 'Sin título')
                respuesta += f"• {summary} ({hora_fmt})\n"
                
            return respuesta.strip()

        except Exception as e:
            return f"Error al consultar el calendario: {str(e)}"

    def create_event(self, summary, start_time_iso, duration_minutes=60, description="Agendado por KALIX"):
        """
        Crea un nuevo evento en Google Calendar.
        `start_time_iso` debe ser un string datetime ISO. Ej: "2026-08-10T15:00:00"
        """
        if not self.calendar_service:
            return "No estoy conectado a Google Calendar."

        try:
            start_dt = datetime.datetime.fromisoformat(start_time_iso)

            # La hora que dicta el usuario es SU hora, no UTC. Antes se
            # mandaba tal cual con timeZone='UTC', así que "agéndamelo a las
            # tres" acababa en el calendario a las nueve de la mañana en
            # México (UTC-6) o a las cuatro de la tarde en España.
            #
            # astimezone() sobre una fecha sin zona la interpreta como local
            # y le pega el desfase real de este equipo. Con el desfase ya en
            # la cadena, Google no necesita que le digamos la zona.
            if start_dt.tzinfo is None:
                start_dt = start_dt.astimezone()
            end_dt = start_dt + datetime.timedelta(minutes=duration_minutes)

            event = {
                'summary': summary,
                'description': description,
                'start': {'dateTime': start_dt.isoformat()},
                'end': {'dateTime': end_dt.isoformat()},
            }

            self.calendar_service.events().insert(
                calendarId='primary', body=event
            ).execute()

            return f"Evento '{summary}' agendado con éxito para el {start_dt.strftime('%d/%m/%Y a las %I:%M %p')}."

        except Exception as e:
            return f"Error al crear el evento en Calendar: {str(e)}"

    # =========================================================================
    # ☁️ SECCIÓN 2: GOOGLE DRIVE
    # =========================================================================
    def search_drive_files(self, query_name, max_results=5):
        """
        Busca archivos en Google Drive por fragmentos de su nombre y los abre automáticamente.
        """
        if not self.drive_service:
            return "No estoy conectado a Google Drive."

        try:
            # Query en sintaxis de Google Drive API
            nombre_escapado = query_name.replace("\\", "\\\\").replace("'", "\\'")
            q_str = f"name contains '{nombre_escapado}' and trashed = false"
            
            results = self.drive_service.files().list(
                q=q_str,
                pageSize=max_results,
                fields="files(id, name, mimeType, webViewLink)" # Pedimos el link web explícitamente
            ).execute()
            
            files = results.get('files', [])

            if not files:
                return f"No encontré ningún archivo en tu Google Drive que coincida con '{query_name}'."

            respuesta = "Encontré y abrí los siguientes archivos de tu Drive:\n"
            
            # Recorremos todos los archivos encontrados
            for f in files:
                respuesta += f"• {f['name']}\n"
                
                # Extraemos el enlace y le decimos a Python que lo abra en tu navegador predeterminado
                link = f.get('webViewLink')
                if link:
                    webbrowser.open(link)
                
            return respuesta.strip()

        except Exception as e:
            return f"Error al buscar en Google Drive: {str(e)}"

    # =========================================================================
    # 📧 SECCIÓN 3: GMAIL (FASE 3.4 - Mensajería Unificada)
    # =========================================================================
    @staticmethod
    def _extraer_cabecera(mensaje, nombre):
        """Saca un campo (From, Subject, Date) de las cabeceras de un correo."""
        for cabecera in mensaje.get("payload", {}).get("headers", []):
            if cabecera.get("name", "").lower() == nombre.lower():
                return cabecera.get("value", "")
        return ""

    @staticmethod
    def _limpiar_remitente(remitente):
        """Convierte 'Ana Pérez <ana@mail.com>' en 'Ana Pérez', para dictarlo mejor."""
        if "<" in remitente:
            nombre = remitente.split("<")[0].strip().strip('"')
            if nombre:
                return nombre
            return remitente.split("<")[1].rstrip(">")
        return remitente

    def _remitente_y_asunto(self, detalle):
        remitente = self._limpiar_remitente(self._extraer_cabecera(detalle, "From"))
        asunto = self._extraer_cabecera(detalle, "Subject")
        return remitente or "Remitente desconocido", asunto or "(sin asunto)"

    def correos_recientes(self, max_results=5):
        """Cabeceras de INBOX en el orden de Gmail. None indica que falta autorización."""
        if not self.gmail_service or self.requiere_autorizacion:
            return None
        # Cada hilo necesita su propio transporte HTTP. El de voz puede estar en uso.
        try:
            with build("gmail", "v1", credentials=self.creds) as servicio:
                mensajes = servicio.users().messages()
                pagina = mensajes.list(userId="me", labelIds=["INBOX"], maxResults=max_results).execute()
                filas = []
                for referencia in pagina.get("messages", []):
                    try:
                        detalle = mensajes.get(userId="me", id=referencia["id"], format="metadata",
                                               metadataHeaders=["From", "Subject"]).execute()
                    except HttpError as exc:
                        if exc.resp.status == 404:  # Eliminado desde que se obtuvo la lista.
                            continue
                        raise
                    filas.append(self._remitente_y_asunto(detalle))
                return filas
        except RefreshError as exc:
            if exc.retryable:
                raise
            return None
        except HttpError as exc:
            if exc.resp.status == 401:
                return None
            raise

    def leer_correos_no_leidos(self, max_results=5):
        """
        Devuelve un resumen de los correos sin leer de la bandeja principal.
        Se ignoran las pestañas de Promociones y Social, que son las que
        inflan el contador sin aportar nada urgente.
        """
        if not self.gmail_service:
            return "No estoy conectado a Gmail. Revisa tus credenciales de Google."

        try:
            resultado = self.gmail_service.users().messages().list(
                userId="me",
                q="in:inbox is:unread category:primary",
                maxResults=max_results,
            ).execute()

            mensajes = resultado.get("messages", [])
            if not mensajes:
                return "No tienes correos sin leer en tu bandeja principal."

            cantidad = len(mensajes)
            etiqueta = "correo" if cantidad == 1 else "correos"
            lineas = [f"Te muestro {cantidad} {etiqueta} sin leer de tu bandeja principal:"]
            for referencia in mensajes:
                detalle = self.gmail_service.users().messages().get(
                    userId="me",
                    id=referencia["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject"],
                ).execute()

                remitente, asunto = self._remitente_y_asunto(detalle)
                lineas.append(f"• De {remitente}: {asunto}")

            if resultado.get("nextPageToken"):
                lineas.append("Hay más correos sin leer; este es un resumen.")

            return "\n".join(lineas)

        except Exception as e:
            return f"Error al consultar Gmail: {str(e)}"

    def buscar_correos(self, consulta, max_results=5):
        """Busca correos con la sintaxis nativa de Gmail (ej. 'from:banco factura')."""
        if not self.gmail_service:
            return "No estoy conectado a Gmail."

        try:
            resultado = self.gmail_service.users().messages().list(
                userId="me", q=consulta, maxResults=max_results
            ).execute()

            mensajes = resultado.get("messages", [])
            if not mensajes:
                return f"No encontré correos que coincidan con '{consulta}'."

            lineas = [f"Encontré {len(mensajes)} correos sobre '{consulta}':"]
            for referencia in mensajes:
                detalle = self.gmail_service.users().messages().get(
                    userId="me",
                    id=referencia["id"],
                    format="metadata",
                    metadataHeaders=["From", "Subject", "Date"],
                ).execute()

                remitente, asunto = self._remitente_y_asunto(detalle)
                lineas.append(f"• De {remitente}: {asunto}")

            return "\n".join(lineas)

        except Exception as e:
            return f"Error al buscar en Gmail: {str(e)}"

    def enviar_correo(self, destinatario, asunto, cuerpo):
        """
        Envía un correo desde la cuenta autenticada.

        Enviar un correo es IRREVERSIBLE: quien lo llama (kalix_neural) debe
        haber obtenido una confirmación explícita del usuario antes. Este
        método no pregunta nada, solo ejecuta.
        """
        if not self.gmail_service:
            return "No estoy conectado a Gmail."

        if not destinatario or "@" not in destinatario:
            return f"'{destinatario}' no parece una dirección de correo válida."

        try:
            mensaje = EmailMessage()
            mensaje.set_content(cuerpo)
            mensaje["To"] = destinatario
            mensaje["Subject"] = asunto

            codificado = base64.urlsafe_b64encode(mensaje.as_bytes()).decode()
            self.gmail_service.users().messages().send(
                userId="me", body={"raw": codificado}
            ).execute()

            return f"Correo enviado a {destinatario} con el asunto '{asunto}'."

        except Exception as e:
            return f"Error al enviar el correo: {str(e)}"

    def contar_no_leidos(self):
        """Solo el número de correos sin leer (consulta ligera, para el HUD)."""
        if not self.gmail_service:
            return None
        try:
            etiqueta = self.gmail_service.users().labels().get(
                userId="me", id="INBOX"
            ).execute()
            return etiqueta.get("messagesUnread", 0)
        except Exception:
            return None
