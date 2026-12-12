"""
KALIX - Modo Estudiante
=======================
Suite académica: parafrasear, resumir, explicar, cuestionarios, traducción y citas.

Cómo consigue el texto
----------------------
El material de estudio puede llegar por tres vías, y el módulo las intenta
en orden hasta que alguna dé resultado:

    1. Texto dictado o escrito directamente por el usuario.
    2. Un archivo local (PDF, DOCX, TXT) vía FileReader.
    3. Lo que haya en pantalla, leído por OCR vía VisionEngine.

Eso permite decir "parafrasea esto" mientras se mira un PDF abierto, sin
tener que copiar y pegar nada.
"""

import kalix_console  # noqa: F401
from kalix_lectura import es_error_archivo, es_error_visual


class StudentMode:
    """Motor académico de KALIX. Se apoya en el LLMRouter para el razonamiento."""

    # Longitud máxima de material que se manda a la IA de una vez.
    # Un PDF entero puede tener cientos de miles de caracteres: enviarlo
    # completo agota la ventana de contexto y dispara el costo por tokens.
    LIMITE_CARACTERES = 12000

    NIVELES = {
        "basico": "un estudiante de secundaria",
        "básico": "un estudiante de secundaria",
        "medio": "un estudiante universitario de primer año",
        "avanzado": "un estudiante de posgrado con base técnica sólida",
        "niño": "un niño de 10 años, con analogías simples y cotidianas",
        "nino": "un niño de 10 años, con analogías simples y cotidianas",
    }

    def __init__(self, brain, file_reader=None, vision_engine=None):
        """
        brain: LLMRouter (obligatorio, es quien razona)
        file_reader: FileReader para leer PDF/DOCX/TXT (opcional)
        vision_engine: VisionEngine para leer la pantalla por OCR (opcional)
        """
        self.brain = brain
        self.file_reader = file_reader
        self.vision = vision_engine
        self.activo = False
        self.ultimo_material = ""  # permite encadenar: resumir y luego preguntar sobre lo mismo

    # ==========================================================
    # 🎓 ESTADO DEL MODO
    # ==========================================================
    def activar(self):
        self.activo = True
        return (
            "Modo estudiante activado. Puedo parafrasear, resumir, explicarte temas, "
            "generar cuestionarios, resolver ejercicios paso a paso y armar citas."
        )

    def desactivar(self):
        self.activo = False
        self.ultimo_material = ""
        return "Modo estudiante desactivado."

    def alternar(self):
        return self.desactivar() if self.activo else self.activar()

    # ==========================================================
    # 📄 OBTENCIÓN DEL MATERIAL
    # ==========================================================
    def _recortar(self, texto):
        """Recorta el material largo por el límite, avisando del corte."""
        if len(texto) <= self.LIMITE_CARACTERES:
            return texto
        return (
            texto[: self.LIMITE_CARACTERES]
            + "\n\n[...material truncado: se procesó solo la primera parte...]"
        )

    def obtener_material(self, texto=None, archivo=None, desde_pantalla=False):
        """
        Consigue el material a trabajar. Devuelve (exito, texto_o_error).
        Si no se indica ninguna fuente, reutiliza el último material usado.
        """
        # 1. Texto directo
        if texto and texto.strip():
            material = texto.strip()
            self.ultimo_material = material
            return True, self._recortar(material)

        # 2. Archivo local
        if archivo:
            if not self.file_reader:
                return False, "No tengo el lector de archivos disponible."
            contenido = self.file_reader.extract_text(archivo)
            if es_error_archivo(contenido):
                return False, contenido
            if not str(contenido or "").strip():
                return False, "El archivo no contiene texto legible."
            self.ultimo_material = contenido
            return True, self._recortar(contenido)

        # 3. Lo que está en pantalla (OCR)
        if desde_pantalla:
            if not self.vision:
                return False, "No tengo el córtex visual disponible."
            contenido = self.vision.read_screen(1)
            if es_error_visual(contenido) or not str(contenido or "").strip():
                return False, "No logré leer texto en la pantalla."
            self.ultimo_material = contenido
            return True, self._recortar(contenido)

        # 4. Reutilizar lo último
        if self.ultimo_material:
            return True, self._recortar(self.ultimo_material)

        return False, "No me diste ningún material. Dime el texto, un archivo, o pídeme que lea la pantalla."

    def _consultar(self, instruccion, material="", tarea=None):
        """Envía la petición a la IA y conserva la respuesta académica íntegra."""
        prompt = instruccion if not material else f"{instruccion}\n\n---\nMATERIAL:\n{material}"
        try:
            argumentos = {"prompt": prompt}
            if tarea is not None:
                argumentos["tarea"] = tarea
            respuesta = self.brain.generate(**argumentos)
            # La preparación oral pertenece a VoiceEngine. Limpiar símbolos aquí
            # alteraba también fórmulas, identificadores y código de la consola.
            texto_limpio = str(respuesta or "").strip()
            return texto_limpio or "No recibí respuesta del motor de IA."
        except Exception as e:
            return f"No pude procesar la petición académica: {e}"

    # ==========================================================
    # ✍️ HERRAMIENTAS ACADÉMICAS
    # ==========================================================
    def parafrasear(self, texto=None, archivo=None, desde_pantalla=False, formalidad="académico"):
        """Reescribe el material con otras palabras, conservando el significado."""
        ok, material = self.obtener_material(texto, archivo, desde_pantalla)
        if not ok:
            return material

        instruccion = (
            f"Parafrasea el siguiente texto con un registro {formalidad}. "
            "Conserva íntegramente el significado y todos los datos, pero cambia la "
            "estructura de las frases y el vocabulario para que no sea una copia. "
            "No añadas información que no esté en el original ni comentarios tuyos. "
            "Devuelve únicamente el texto parafraseado."
        )
        return self._consultar(instruccion, material, tarea="reescritura")

    def resumir(self, texto=None, archivo=None, desde_pantalla=False, longitud="medio"):
        """Condensa el material. longitud: 'breve' | 'medio' | 'detallado'."""
        ok, material = self.obtener_material(texto, archivo, desde_pantalla)
        if not ok:
            return material

        extension = {
            "breve": "en 3 o 4 frases",
            "medio": "en un párrafo de unas 8 líneas",
            "detallado": "en varios párrafos, cubriendo cada sección importante",
        }.get(longitud, "en un párrafo de unas 8 líneas")

        instruccion = (
            f"Resume el siguiente material {extension}. "
            "Prioriza las ideas centrales, los datos concretos y las conclusiones. "
            "Escribe en prosa continua, sin viñetas ni markdown, para que se pueda leer en voz alta."
        )
        return self._consultar(instruccion, material,
                               tarea="resumen_breve" if longitud == "breve" else None)

    def explicar(self, tema, nivel="medio"):
        """Explica un concepto al nivel pedido."""
        tema_limpio = str(tema or "").strip()
        if not tema_limpio:
            return "No entendí qué tema quieres que explique."
        audiencia = self.NIVELES.get(str(nivel or "medio").strip().lower(), self.NIVELES["medio"])
        instruccion = (
            f"Explica '{tema_limpio}' como se lo explicarías a {audiencia}. "
            "Empieza por la idea central en una frase, luego desarrolla con un ejemplo "
            "concreto y cotidiano. Sin markdown ni viñetas: texto corrido para leer en voz alta."
        )
        return self._consultar(instruccion)

    def generar_cuestionario(self, texto=None, archivo=None, desde_pantalla=False, cantidad=5):
        """Crea preguntas de estudio con sus respuestas a partir del material."""
        ok, material = self.obtener_material(texto, archivo, desde_pantalla)
        if not ok:
            return material

        try:
            cantidad = max(1, min(int(cantidad), 20))
        except (TypeError, ValueError):
            cantidad = 5
        instruccion = (
            f"Genera {cantidad} preguntas de estudio sobre el siguiente material. "
            "Que evalúen comprensión real, no memorización literal. "
            "Formato exacto, sin markdown:\n"
            "1. [pregunta]\n   Respuesta: [respuesta breve]\n"
        )
        return self._consultar(instruccion, material)

    def resolver_paso_a_paso(self, problema):
        """Resuelve un ejercicio mostrando el razonamiento, no solo el resultado."""
        problema_limpio = str(problema or "").strip()
        if not problema_limpio:
            return "No entendí qué ejercicio quieres que resuelva."
        instruccion = (
            f"Resuelve este ejercicio paso a paso, explicando el porqué de cada paso "
            f"para que se entienda el método y no solo el resultado:\n\n{problema_limpio}\n\n"
            "Numera los pasos y termina con la respuesta final claramente señalada. "
            "Sin markdown."
        )
        return self._consultar(instruccion)

    def traducir(self, texto=None, idioma="inglés", archivo=None, desde_pantalla=False):
        """Traduce el material al idioma indicado."""
        ok, material = self.obtener_material(texto, archivo, desde_pantalla)
        if not ok:
            return material

        instruccion = (
            f"Traduce el siguiente texto al {idioma}. Mantén el tono y el registro del "
            "original. Devuelve únicamente la traducción, sin notas ni explicaciones."
        )
        return self._consultar(instruccion, material, tarea="traduccion")

    def generar_cita(self, datos, estilo="APA"):
        """
        Arma una cita bibliográfica a partir de datos sueltos dictados.
        datos: texto libre, ej. "libro Cien años de soledad, García Márquez, 1967, Sudamericana"
        """
        datos_limpios = str(datos or "").strip()
        if not datos_limpios:
            return "No me diste datos suficientes para armar la cita."
        instruccion = (
            f"Construye una referencia bibliográfica en formato {estilo} (7ma edición si es APA) "
            f"con estos datos:\n\n{datos_limpios}\n\n"
            "Si falta algún campo obligatorio, indícalo entre corchetes como [falta: editorial]. "
            "Devuelve solo la referencia formateada."
        )
        return self._consultar(instruccion, tarea="formato")

    def analizar_estructura(self, texto=None, archivo=None, desde_pantalla=False):
        """Mapea el esqueleto del documento: secciones, tesis y argumentos."""
        ok, material = self.obtener_material(texto, archivo, desde_pantalla)
        if not ok:
            return material

        instruccion = (
            "Analiza la estructura de este documento. Identifica: la tesis o idea principal, "
            "las secciones en que se organiza, los argumentos que sostienen la tesis y la "
            "conclusión. Sé conciso y no uses markdown."
        )
        return self._consultar(instruccion, material)
