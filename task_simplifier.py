"""
KALIX - Simplificación Inteligente de Tareas (FASE 5.3)
=======================================================
Herramienta de accesibilidad cognitiva.

Una instrucción como "tengo que preparar la declaración de impuestos" es
abrumadora: no se sabe por dónde empezar. Este módulo la parte en pasos
concretos y luego actúa como guía, entregando UN paso a la vez.

Por qué un paso a la vez
------------------------
Leerle a alguien una lista de 12 pasos por voz es inútil: para cuando
termina el cuarto, ya olvidó el primero. La guía mantiene la posición
actual y responde a "siguiente", "repite" o "anterior", de modo que la
persona solo carga con un paso en la cabeza en cada momento.
"""

import json
import re

import kalix_console  # noqa: F401


class TaskSimplifier:
    """Descompone tareas complejas y guía su ejecución paso a paso."""

    MAX_PASOS = 15

    def __init__(self, brain, db=None):
        """
        brain: LLMRouter, hace la descomposición.
        db: KalixDatabase opcional, para dejar registro de las guías usadas.
        """
        self.brain = brain
        self.db = db

        # Estado de la guía activa
        self.tarea_actual = ""
        self.pasos = []
        self.indice = 0
        self.activa = False

    # ==========================================================
    # ✂️ DESCOMPOSICIÓN
    # ==========================================================
    def _parsear_pasos(self, respuesta):
        """
        Extrae los pasos de la respuesta de la IA.
        Se intenta JSON primero (que es lo que se pide) y, si el modelo
        contestó en prosa numerada, se recurre a una lectura por líneas.
        """
        # Intento 1: JSON limpio, posiblemente envuelto en un bloque markdown
        texto = respuesta.strip()
        bloque = re.search(r'```(?:json)?\s*(.*?)\s*```', texto, re.DOTALL)
        if bloque:
            texto = bloque.group(1).strip()

        try:
            datos = json.loads(texto)
            if isinstance(datos, list):
                pasos = [str(p).strip() for p in datos if str(p).strip()]
                if pasos:
                    return pasos[: self.MAX_PASOS]
        except (json.JSONDecodeError, ValueError):
            pass

        # Intento 2: líneas numeradas o con viñetas
        pasos = []
        for linea in respuesta.split("\n"):
            limpia = linea.strip()
            if not limpia:
                continue
            # "1. Hacer X" / "1) Hacer X" / "- Hacer X" / "• Hacer X"
            coincidencia = re.match(r'^\s*(?:\d+[\.\)]|[-•*])\s+(.*)', limpia)
            if coincidencia:
                paso = coincidencia.group(1).strip()
                if paso:
                    pasos.append(re.sub(r'[*#_`]', '', paso))

        return pasos[: self.MAX_PASOS]

    def simplificar(self, tarea, contexto=""):
        """
        Convierte una tarea compleja en una lista de pasos simples.
        Devuelve (exito, pasos_o_mensaje_de_error).
        """
        if not tarea or not tarea.strip():
            return False, "No entendí qué tarea quieres simplificar."

        extra = f"\n\nContexto adicional: {contexto}" if contexto else ""
        prompt = (
            "Descompón esta tarea en pasos simples, concretos y accionables, "
            "pensados para alguien que se siente abrumado y necesita saber exactamente "
            f"qué hacer primero.{extra}\n\n"
            f"TAREA: {tarea.strip()}\n\n"
            "Reglas:\n"
            "- Máximo 10 pasos.\n"
            "- Cada paso debe ser UNA sola acción, empezando con un verbo en infinitivo.\n"
            "- Nada de sub-pasos ni condicionales complicados.\n"
            "- Frases cortas, lenguaje cotidiano.\n\n"
            'Responde ÚNICAMENTE con un array JSON de strings. Ejemplo: '
            '["Reunir los recibos del año", "Abrir la página del SAT"]'
        )

        try:
            respuesta = self.brain.generate(prompt=prompt)
        except Exception as e:
            # FASE 8.2: el router lanza ErrorLLM con el motivo concreto (sin
            # clave, sin red, cuota agotada), así que el mensaje ya explica
            # qué pasó. Antes había además que mirar si el texto empezaba
            # por "[Error", porque los fallos llegaban disfrazados de
            # respuesta.
            return False, f"No pude procesar la tarea: {e}"

        if not respuesta:
            return False, "No pude contactar con la IA para descomponer la tarea."

        pasos = self._parsear_pasos(respuesta)
        if not pasos:
            return False, "No logré descomponer esa tarea en pasos claros. ¿Puedes describirla de otra forma?"

        return True, pasos

    # ==========================================================
    # 🧭 GUÍA PASO A PASO
    # ==========================================================
    def iniciar_guia(self, tarea, contexto=""):
        """Simplifica la tarea y arranca la guía interactiva."""
        exito, resultado = self.simplificar(tarea, contexto)
        if not exito:
            return False, resultado

        self.tarea_actual = tarea.strip()
        self.pasos = resultado
        self.indice = 0
        self.activa = True

        if self.db is not None:
            try:
                self.db.registrar_evento(
                    "TASK_SIMPLIFY",
                    f"{self.tarea_actual} -> {len(self.pasos)} pasos"
                )
            except Exception:
                pass

        mensaje = (
            f"Dividí '{self.tarea_actual}' en {len(self.pasos)} pasos. "
            f"Empecemos. Paso 1 de {len(self.pasos)}: {self.pasos[0]}"
        )
        return True, mensaje

    def siguiente_paso(self):
        """Avanza al siguiente paso de la guía."""
        if not self.activa:
            return "No hay ninguna tarea en curso. Pídeme que simplifique una."

        if self.indice >= len(self.pasos) - 1:
            tarea = self.tarea_actual
            self.finalizar()
            return f"Ese era el último paso. ¡Terminaste '{tarea}'! Buen trabajo."

        self.indice += 1
        return f"Paso {self.indice + 1} de {len(self.pasos)}: {self.pasos[self.indice]}"

    def paso_anterior(self):
        """Retrocede un paso."""
        if not self.activa:
            return "No hay ninguna tarea en curso."
        if self.indice == 0:
            return f"Ya estás en el primer paso: {self.pasos[0]}"

        self.indice -= 1
        return f"Volvemos al paso {self.indice + 1} de {len(self.pasos)}: {self.pasos[self.indice]}"

    def repetir_paso(self):
        """Vuelve a leer el paso actual."""
        if not self.activa:
            return "No hay ninguna tarea en curso."
        return f"Paso {self.indice + 1} de {len(self.pasos)}: {self.pasos[self.indice]}"

    def ver_todos_los_pasos(self):
        """Lista completa, para mostrarla en la consola visual (no para dictarla)."""
        if not self.activa:
            return "No hay ninguna tarea en curso."

        lineas = [f"Pasos para '{self.tarea_actual}':"]
        for numero, paso in enumerate(self.pasos, start=1):
            marca = "→" if numero == self.indice + 1 else " "
            lineas.append(f" {marca} {numero}. {paso}")
        return "\n".join(lineas)

    def progreso(self):
        """Resumen del avance, para reportarlo por voz."""
        if not self.activa:
            return "No hay ninguna tarea en curso."
        return (
            f"Vas por el paso {self.indice + 1} de {len(self.pasos)} "
            f"en '{self.tarea_actual}'. Falta{'n' if len(self.pasos) - self.indice - 1 != 1 else ''} "
            f"{len(self.pasos) - self.indice - 1}."
        )

    def finalizar(self):
        """Cierra la guía y limpia el estado."""
        self.activa = False
        self.pasos = []
        self.indice = 0
        self.tarea_actual = ""
        return "Guía cerrada."
