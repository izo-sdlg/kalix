# Reparto de tareas y costos de KALIX

Actualizado el 22 de octubre de 2026. A petición del usuario, se retiraron de KALIX el tope mensual, el tipo de cambio, las reservas y el contador de gasto. La facturación y el límite se gestionan directamente en OpenAI Platform. Las claves y modelos existentes se conservan.

## Reparto efectivo de tareas

| Motor | Tareas | Cuándo se utiliza |
|---|---|---|
| Herramientas de KALIX | Abrir aplicaciones, volumen, archivos, macros, lectura/OCR y comandos ya reconocidos | Se ejecutan por los manejadores existentes, sin consultar a OpenAI por cada acción |
| Gemini | Saludos; traducción, paráfrasis, formato de referencias y resúmenes breves del modo estudiante | Operaciones conocidas, con prompt de hasta 6,000 caracteres y el ajuste de tareas sencillas activado |
| OpenAI GPT-6 Luna | Conversación general, explicar temas, resolver ejercicios, cuestionarios, análisis, planificación y programación | Principal para las tareas restantes; no asciende por sí solo a Sol ni Astra |
| OpenAI GPT-6 Luna | Razonamiento sobre capturas de pantalla | Visión bajo demanda; se envía una imagen acotada a 1024 × 1024 |
| Ollama | Consultas solicitadas en modo local y respaldo final | Usa el modelo local existente; no recibe imágenes con el modelo actual |

Los textos largos mantienen el cerebro principal aunque la operación sea traducción o paráfrasis. La selección de proveedor no consume otra llamada de IA. Si Gemini falla en una tarea sencilla, se intenta Ollama sin escalar automáticamente a OpenAI.

Si OpenAI responde que se agotaron los créditos o se alcanzó un límite de facturación, KALIX usa Gemini y después Ollama. Se dejan de probar llamadas a OpenAI durante 15 minutos; pasado ese tiempo puede comprobarse si recuperó acceso. No hay un registro monetario local ni consulta automática del saldo de tu cuenta.

## Controlar el gasto en OpenAI Platform

En el proyecto asociado a tu clave: **Settings → Limits → Spend → Edit spend limit**. Introduce el límite mensual en USD, activa **Enforce a hard limit** y guarda. También puedes poner alertas previas. Las alertas solas NO detienen las llamadas. La documentación indica que la aplicación del límite no es instantánea y puede existir un pequeño exceso mientras se propaga.

KALIX no ha modificado el límite de tu cuenta. El cambio local entra en vigor al reiniciar la aplicación; el ejecutable antiguo necesita volver a empaquetarse.

## Medidas que se conservan para moderar uso

- GPT-6 Luna sigue como modelo principal; los modelos más caros solo se usan si los seleccionas expresamente.
- La respuesta tiene un máximo de 2,048 tokens, incluyendo razonamiento; el historial reenviado conserva como máximo ocho mensajes.
- Se rechazan consultas de texto que exceden 64,000 bytes de contexto y se acotan las imágenes.
- No se reintenta una llamada de OpenAI que terminó en timeout y pudo haberse cobrado.
- No se activaron búsqueda web alojada, voz de OpenAI, generación de imágenes ni bucles de agentes. Su integración necesitaría considerar sus cargos propios.
- Gemini debe usar un proyecto gratuito si deseas evitar cargos de Google. KALIX no puede determinar el plan de facturación de Google a partir de la clave.

Estas medidas moderan el uso; el corte de gasto depende del límite que configures en Platform. La base histórica `openai_budget.sqlite3`, si existe, se conserva como archivo antiguo y ya no se consulta ni modifica.

## Simulaciones de Luna en soles

Tarifa Standard verificada durante esta integración: USD 0.10 entrada / USD 0.50 salida por millón de tokens. Supuesto de conversión SOLO para estas tablas: S/3.80 por USD, durante 30 días. No es una cotización bancaria ni un ajuste de KALIX.

La entrada incluye instrucciones, memoria e historial; la salida incluye razonamiento facturable. Una tarea de varias llamadas suma el consumo de todas ellas. No se descontaron ahorros por caché ni se añadieron impuestos, comisiones o herramientas alojadas.

| Perfil | Tokens entrada/salida por llamada | Consultas/día | Base mensual |
|---|---:|---:|---:|
| Corto | 500 / 150 | 20 | S/0.28 |
| Corto | 500 / 150 | 100 | S/1.42 |
| Corto | 500 / 150 | 300 | S/4.28 |
| Corto | 500 / 150 | 1,000 | S/14.25 |
| Normal | 2,000 / 500 | 20 | S/1.03 |
| Normal | 2,000 / 500 | 100 | S/5.13 |
| Normal | 2,000 / 500 | 300 | S/15.39 |
| Normal | 2,000 / 500 | 1,000 | S/51.30 |
| Intensivo | 20,000 / 1,500 | 20 | S/6.27 |
| Intensivo | 20,000 / 1,500 | 100 | S/31.35 |
| Intensivo | 20,000 / 1,500 | 300 | S/94.05 |
| Intensivo | 20,000 / 1,500 | 1,000 | S/313.50 |

## Comparación de modelos

100 consultas normales por día, con 2,000 tokens de entrada y 500 de salida, durante 30 días:

| Modelo | USD entrada/salida por millón | Base mensual |
|---|---:|---:|
| GPT-6 Luna | 0.10 / 0.50 | S/5.13 |
| GPT-6.1 Sol | 2.00 / 10.00 | S/102.60 |
| GPT-6 Astra | 10.00 / 50.00 | S/513.00 |

## Recalcular sin red ni cargos

La herramienta de simulación es independiente de KALIX y permite ajustar el supuesto de cambio para hacer números:

```powershell
venv/Scripts/python.exe herramientas/simular_costos_ia.py
venv/Scripts/python.exe herramientas/simular_costos_ia.py --modelo gpt-6.1-sol --usd-pen 3.90
```

## Fuentes

- [Límites de gasto: diferencia entre alertas y corte obligatorio](https://developers.openai.com/api/docs/guides/spend-limits)
- [GPT-6 Luna y su tarifa](https://developers.openai.com/api/docs/models/gpt-6-luna)
- [Precios de la API](https://developers.openai.com/api/docs/pricing)
- [Facturación de Gemini](https://ai.google.dev/gemini-api/docs/billing)
