import os
import uuid
import math
from datetime import datetime

import chromadb

import kalix_console  # noqa: F401
from kalix_paths import data_path


class MemoryBank:
    """
    El Hipocampo de KALIX (FASE 5.1).

    Memoria a largo plazo sobre ChromaDB (vectores locales, sin nube).

    Guarda dos clases de recuerdo, etiquetadas con metadatos:

      - "hecho"        : lo que el usuario pidió recordar explícitamente
                         ("recuerda que mi cumpleaños es en marzo").
      - "conversacion" : el historial automático de lo que se ha hablado.

    La distinción importa al recuperar: un dato que el usuario dictó a
    propósito vale más que una frase suelta de una charla, así que recall()
    prioriza los hechos aunque una conversación se le parezca más.
    """

    # Para borrar se exige similitud coseno >= 0.75 (distancia <= 0.25).
    # Buscar un vecino siempre devuelve uno; eso no basta para destruirlo.
    MAX_DISTANCIA_OLVIDAR = 0.25

    def __init__(self, db_path=None):
        db_path = db_path if db_path is not None else data_path("kalix_brain")
        if not os.path.exists(db_path):
            os.makedirs(db_path)

        self.client = chromadb.PersistentClient(path=db_path)

        # Distancia coseno: la mejor para similitud semántica de texto.
        self.collection = self.client.get_or_create_collection(
            name="user_memories",
            metadata={"hnsw:space": "cosine"}
        )

    # ==========================================================
    # 💾 ESCRITURA
    # ==========================================================
    def remember(self, text, tipo="hecho", origen="usuario"):
        """
        Guarda un recuerdo permanente en disco.
        tipo: "hecho" (dictado a propósito) | "conversacion" (historial automático)
        """
        if not text or not text.strip():
            return False, "No hay nada que recordar."

        memory_id = f"mem_{uuid.uuid4().hex[:12]}"
        try:
            self.collection.add(
                documents=[text.strip()],
                ids=[memory_id],
                metadatas=[{
                    "tipo": tipo,
                    "origen": origen,
                    "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }],
            )
            return True, "Recuerdo almacenado en la red neuronal."
        except Exception as e:
            return False, f"Error al guardar el recuerdo: {str(e)}"

    def guardar_conversacion(self, pregunta, respuesta, limite_respuesta=600):
        """
        Archiva automáticamente un turno de conversación (FASE 5.1).

        Se guarda el par pregunta/respuesta como una sola unidad para que el
        contexto sobreviva: recuperar una respuesta suelta sin saber qué la
        provocó no sirve de nada.

        Las respuestas largas se recortan: un volcado de 5000 caracteres
        ensucia el espacio vectorial y hace que todo se le parezca a todo.
        """
        if not pregunta or not respuesta:
            return False, "Turno vacío, no se archiva."

        # Aquí había un filtro que descartaba lo que empezara por "[Error",
        # porque los fallos del router llegaban disfrazados de respuesta.
        # Desde la FASE 8.2 el router lanza una excepción, así que a esta
        # función ya solo llegan respuestas de verdad — y el filtro se
        # habría comido una legítima que empezara con esa palabra.

        respuesta_limpia = respuesta.strip()
        if len(respuesta_limpia) > limite_respuesta:
            respuesta_limpia = respuesta_limpia[:limite_respuesta] + "..."

        # El formato importa más de lo que parece: esto se le entrega al
        # modelo como contexto, y el modelo imita lo que ve. Con el formato
        # anterior ("El usuario preguntó: ... | KALIX respondió: ...") el
        # modelo entendía que las respuestas se firman, y empezaba las suyas
        # con "KALIX:" — que luego se oía en alto. Neutro y etiquetado como
        # nota, no como diálogo a completar.
        texto = (f"Nota de una charla anterior. Pregunta: {pregunta.strip()} "
                 f"Respuesta: {respuesta_limpia}")
        return self.remember(texto, tipo="conversacion", origen="chat")

    # ==========================================================
    # 🔍 LECTURA
    # ==========================================================
    def recall(self, query, top_k=2, incluir_conversaciones=True):
        """
        Busca los recuerdos más parecidos a la consulta y los devuelve como
        un bloque de texto listo para inyectar en el prompt de la IA.
        """
        try:
            total = self.collection.count()
            if total == 0:
                return ""

            # Pedimos de más para poder reordenar priorizando hechos.
            a_traer = min(max(top_k * 3, top_k), total)

            resultados = self.collection.query(
                query_texts=[query],
                n_results=a_traer,
                include=["documents", "metadatas", "distances"],
            )

            documentos = (resultados.get("documents") or [[]])[0]
            if not documentos:
                return ""

            metadatos = (resultados.get("metadatas") or [[]])[0] or [{}] * len(documentos)
            distancias = (resultados.get("distances") or [[]])[0] or [1.0] * len(documentos)

            candidatos = []
            for documento, metadato, distancia in zip(documentos, metadatos, distancias):
                tipo = (metadato or {}).get("tipo", "hecho")
                if tipo == "conversacion" and not incluir_conversaciones:
                    continue
                # Los hechos explícitos ganan un margen de ventaja sobre el
                # historial de charla ante una similitud parecida.
                penalizacion = 0.15 if tipo == "conversacion" else 0.0
                candidatos.append((distancia + penalizacion, documento))

            if not candidatos:
                return ""

            candidatos.sort(key=lambda par: par[0])
            elegidos = [documento for _, documento in candidatos[:top_k]]
            return " ".join(f"[{r}]" for r in elegidos)

        except Exception as e:
            print(f"[ERROR HIPOCAMPO - RECALL]: {e}")
            return ""

    def buscar(self, query, top_k=5):
        """Búsqueda legible para el usuario: devuelve una lista de recuerdos."""
        try:
            total = self.collection.count()
            if total == 0:
                return []

            resultados = self.collection.query(
                query_texts=[query],
                n_results=min(top_k, total),
                include=["documents", "metadatas"],
            )
            documentos = (resultados.get("documents") or [[]])[0]
            metadatos = (resultados.get("metadatas") or [[]])[0] or [{}] * len(documentos)

            return [
                {
                    "texto": documento,
                    "tipo": (metadato or {}).get("tipo", "hecho"),
                    "fecha": (metadato or {}).get("fecha", ""),
                }
                for documento, metadato in zip(documentos, metadatos)
            ]
        except Exception as e:
            print(f"[ERROR HIPOCAMPO - BUSCAR]: {e}")
            return []

    # ==========================================================
    # 🧹 MANTENIMIENTO
    # ==========================================================
    def olvidar(self, query, top_k=1):
        """
        Borra los recuerdos más parecidos solo si superan el umbral de similitud.
        Devuelve (exito, mensaje_con_lo_que_se_borró) para que el usuario
        sepa exactamente qué se eliminó y pueda corregir si no era eso.
        """
        if not query or not query.strip():
            return False, "Indica qué recuerdo quieres olvidar."
        try:
            total = self.collection.count()
            if total == 0:
                return False, "No tengo ningún recuerdo guardado todavía."

            resultados = self.collection.query(
                query_texts=[query],
                n_results=min(top_k, total),
                include=["documents", "distances"],
            )
            ids = (resultados.get("ids") or [[]])[0]
            documentos = (resultados.get("documents") or [[]])[0]
            distancias = (resultados.get("distances") or [[]])[0]
            coincidentes = []
            for identificador, documento, distancia in zip(ids, documentos, distancias):
                try:
                    distancia = float(distancia)
                except (TypeError, ValueError):
                    continue
                if math.isfinite(distancia) and 0 <= distancia <= self.MAX_DISTANCIA_OLVIDAR:
                    coincidentes.append((identificador, documento))

            if not coincidentes:
                return False, f"No encontré ningún recuerdo sobre '{query}'."

            self.collection.delete(ids=[identificador for identificador, _ in coincidentes])
            borrado = "; ".join(documento for _, documento in coincidentes)
            return True, f"Olvidé este recuerdo: {borrado}"
        except Exception as e:
            return False, f"Error al olvidar: {str(e)}"

    def limpiar_conversaciones(self):
        """
        Borra solo el historial automático de charla, conservando intactos
        los hechos que el usuario pidió recordar a propósito.
        """
        try:
            self.collection.delete(where={"tipo": "conversacion"})
            return True, "Historial de conversaciones borrado. Tus datos guardados siguen intactos."
        except Exception as e:
            return False, f"Error al limpiar el historial: {str(e)}"

    def estadisticas(self):
        """Resumen del estado de la memoria, para reportarlo por voz."""
        try:
            total = self.collection.count()
            if total == 0:
                return "Mi memoria a largo plazo está vacía."

            datos = self.collection.get(include=["metadatas"])
            metadatos = datos.get("metadatas") or []
            hechos = sum(1 for m in metadatos if (m or {}).get("tipo") != "conversacion")
            conversaciones = total - hechos

            return (
                f"Tengo {total} recuerdos: {hechos} datos que me pediste guardar "
                f"y {conversaciones} fragmentos de conversaciones pasadas."
            )
        except Exception as e:
            return f"No pude leer el estado de mi memoria: {e}"
