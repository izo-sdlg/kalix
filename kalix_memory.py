import os
import uuid
import math
from datetime import datetime

import chromadb

import kalix_console  # noqa: F401
from kalix_paths import data_path


class MemoryBank:
    """Memoria a largo plazo sobre ChromaDB (vectores locales).

    Guarda hechos explícitos ("hecho") e historial automático ("conversacion"),
    priorizando los hechos al recuperar contexto.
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
    def remember(self, text, tipo="hecho", origen="usuario", metadatos_extra=None):
        """
        Guarda un recuerdo permanente en disco.
        tipo: "hecho" (dictado a propósito) | "conversacion" (historial automático)
        """
        if not text or not text.strip():
            return False, "No hay nada que recordar."

        memory_id = f"mem_{uuid.uuid4().hex[:12]}"
        meta = {
            "tipo": tipo,
            "origen": origen,
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        if isinstance(metadatos_extra, dict):
            for clave, valor in metadatos_extra.items():
                if valor is None:
                    continue
                if isinstance(valor, (str, int, float, bool)):
                    meta[str(clave)] = valor
                else:
                    meta[str(clave)] = str(valor)
        try:
            self.collection.add(
                documents=[text.strip()],
                ids=[memory_id],
                metadatas=[meta],
            )
            return True, "Recuerdo almacenado en la red neuronal."
        except Exception as e:
            return False, f"Error al guardar el recuerdo: {str(e)}"

    def guardar_conversacion(self, pregunta, respuesta, limite_respuesta=600, origen="chat"):
        """Archiva un turno pregunta/respuesta recortando respuestas muy largas."""
        if not pregunta or not respuesta:
            return False, "Turno vacío, no se archiva."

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
        return self.remember(texto, tipo="conversacion", origen=origen)

    def guardar_tarea_agente(self, peticion, respuesta, archivos=None, cwd=None, limite_respuesta=600):
        """
        Archiva una tarea ejecutada por el agente (crear/editar HTML, scripts,
        Word, etc.) junto con la carpeta y archivos tocados para poder
        retomarla o corregirla incluso en sesiones futuras.
        """
        if not peticion or not respuesta:
            return False, "Tarea vacía, no se archiva."

        respuesta_limpia = respuesta.strip()
        if len(respuesta_limpia) > limite_respuesta:
            respuesta_limpia = respuesta_limpia[:limite_respuesta] + "..."

        rutas = [str(r).strip() for r in (archivos or ()) if str(r).strip()]
        partes = [f"Nota de una tarea reciente del agente. Pedido: {peticion.strip()}"]
        if rutas:
            nombres = ", ".join(os.path.basename(r) for r in rutas[:5])
            partes.append(f"Archivos: {nombres} ({'; '.join(rutas[:5])})")
        if cwd:
            partes.append(f"Carpeta: {str(cwd).strip()}")
        partes.append(f"Resultado: {respuesta_limpia}")

        extra = {}
        if cwd:
            extra["cwd"] = str(cwd).strip()
        if rutas:
            extra["archivos"] = "|".join(rutas[:5])

        return self.remember(
            " ".join(partes),
            tipo="conversacion",
            origen="agente",
            metadatos_extra=extra,
        )

    # ==========================================================
    # 🔍 LECTURA
    # ==========================================================
    def recall(self, query, top_k=2, incluir_conversaciones=True):
        """
        Busca los recuerdos más parecidos a la consulta y los devuelve como
        un bloque de texto listo para inyectar en el prompt de la IA.
        """
        try:
            top_k = int(top_k)
        except (TypeError, ValueError):
            return ""
        if top_k <= 0 or not query or not str(query).strip():
            return ""
        try:
            total = self.collection.count()
            if total == 0:
                return ""

            # Pedimos de más para poder reordenar priorizando hechos.
            a_traer = min(max(top_k * 3, top_k), total)

            consulta_kwargs = {
                "query_texts": [query],
                "n_results": a_traer,
                "include": ["documents", "metadatas", "distances"],
            }
            if not incluir_conversaciones:
                consulta_kwargs["where"] = {"tipo": "hecho"}
            resultados = self.collection.query(**consulta_kwargs)

            documentos = (resultados.get("documents") or [[]])[0]
            if not documentos:
                return ""

            metadatos = (resultados.get("metadatas") or [[]])[0] or [{}] * len(documentos)
            distancias = (resultados.get("distances") or [[]])[0] or [1.0] * len(documentos)

            candidatos = []
            ahora = datetime.now()
            for documento, metadato, distancia in zip(documentos, metadatos, distancias):
                meta = metadato or {}
                tipo = meta.get("tipo", "hecho")
                if tipo == "conversacion" and not incluir_conversaciones:
                    continue
                try:
                    dist_num = float(distancia)
                except (TypeError, ValueError):
                    dist_num = 1.0
                if not math.isfinite(dist_num):
                    dist_num = 1.0

                # Los hechos explícitos ganan un margen de ventaja sobre el
                # historial de charla ante una similitud parecida, y los
                # recuerdos muy recientes (últimas 2 horas) reciben un ligero
                # impulso para no quedar sepultados por charlas antiguas.
                penalizacion = 0.15 if tipo == "conversacion" else 0.0
                fecha_str = str(meta.get("fecha") or "").strip()
                bono_reciente = 0.0
                if fecha_str:
                    try:
                        edad_seg = (ahora - datetime.strptime(fecha_str, "%Y-%m-%d %H:%M:%S")).total_seconds()
                        if 0 <= edad_seg <= 7200:
                            bono_reciente = 0.08
                    except ValueError:
                        pass

                etiqueta = f"({fecha_str[:16]}) {documento}" if fecha_str else documento
                candidatos.append((dist_num + penalizacion - bono_reciente, etiqueta))

            if not candidatos:
                return ""

            candidatos.sort(key=lambda par: par[0])
            elegidos = [documento for _, documento in candidatos[:top_k]]
            return " ".join(f"[{r}]" for r in elegidos)

        except Exception as e:
            print(f"[ERROR HIPOCAMPO - RECALL]: {e}")
            return ""

    def recientes(self, limite=5, origen=None, tipo=None):
        """
        Devuelve los recuerdos más recientes ordenados por fecha descendente.
        Útil para recuperar contexto inmediato aunque la consulta sea vaga
        ("corrige eso", "los fantasmas no se mueven") o tras reiniciar KALIX.
        """
        try:
            total = self.collection.count()
            if total == 0 or limite <= 0:
                return []

            datos = self.collection.get(include=["documents", "metadatas"])
            documentos = datos.get("documents") or []
            metadatos = datos.get("metadatas") or [{}] * len(documentos)
            elementos = []
            for documento, metadato in zip(documentos, metadatos):
                meta = metadato or {}
                if tipo and meta.get("tipo", "hecho") != tipo:
                    continue
                if origen and meta.get("origen", "") != origen:
                    continue
                archivos_raw = str(meta.get("archivos") or "").strip()
                archivos = [a for a in archivos_raw.split("|") if a] if archivos_raw else []
                elementos.append({
                    "texto": documento,
                    "tipo": meta.get("tipo", "hecho"),
                    "origen": meta.get("origen", ""),
                    "fecha": str(meta.get("fecha") or ""),
                    "cwd": str(meta.get("cwd") or ""),
                    "archivos": archivos,
                })
            elementos.sort(key=lambda item: item["fecha"], reverse=True)
            return elementos[:limite]
        except Exception as e:
            print(f"[ERROR HIPOCAMPO - RECIENTES]: {e}")
            return []

    def olvidar(self, query, top_k=1):
        """
        Borra los recuerdos más parecidos solo si superan el umbral de similitud.
        Devuelve (exito, mensaje_con_lo_que_se_borró) para que el usuario
        sepa exactamente qué se eliminó y pueda corregir si no era eso.
        """
        if not query or not query.strip():
            return False, "Indica qué recuerdo quieres olvidar."
        try:
            top_k = int(top_k)
        except (TypeError, ValueError):
            return False, "Indica un número válido de recuerdos a olvidar."
        if top_k <= 0:
            return False, "Indica un número válido de recuerdos a olvidar."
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
                if math.isfinite(distancia) and -1e-4 <= distancia <= self.MAX_DISTANCIA_OLVIDAR:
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
