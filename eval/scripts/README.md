# Guiones de evaluación manual y demo

Conversaciones para mantener a mano con el copiloto en el chat de pruebas (`/chat`).
Los guiones de pruebas dicen qué comprobar en cada turno; completan `ayo-llm-check`
(muestras pequeñas y automáticas sobre el uso de las herramientas): un guion sigue un caso
entero por las fases y mira lo que el check no ve, como el tono de la respuesta, el bloque
de referencia y el registro del caso. La demo es un guion para enseñar el copiloto a otras
personas.

| Guion | Para qué |
|---|---|
| [demo.md](demo.md) | **demo** de 10-12 minutos: un jefe de turno novato, una reclamación y un 8D; qué escribir, qué enseñar en pantalla y qué hacer si algo se tuerce |
| [novice-supervisor.md](novice-supervisor.md) | el caso de la demo con todas las comprobaciones: dos problemas a la vez, opiniones como datos, fechas a ojo, algo de inglés; el catálogo y la búsqueda limitada a los documentos del 8D |
| [cards-and-catalog.md](cards-and-catalog.md) | un caso entero hasta las acciones: el catálogo y las fichas en Analizar (buscar antes de explicar un método, la ficha antes de los fragmentos, el título cuando se pide material) y los fallos de conversaciones anteriores |
| [novice-operator.md](novice-operator.md) | un operario del turno de noche desde el móvil: faltas, palabras vagas, prisa, culpas; lenguaje llano, primeros pasos seguros, nada de hipótesis sobre personas |

## Cómo se pasa uno

Cada turno hace **llamadas reales y de pago** al modelo (y consultas a Voyage cuando la
fase busca en la base): pide permiso antes de pasar uno, con una estimación de llamadas y
coste. Usa la rama dev de Neon, nunca producción.

```sh
uv run ayo-copilot            # la API
cd ui && pnpm dev             # la interfaz: http://localhost:5173/chat
uv run ayo-transcript <SESSION_ID>   # después: la transcripción en eval/conversations/ (fuera de git)
```

Marca cada comprobación, apunta el turno y mira la pestaña **Traza** del inspector: las
llamadas a herramientas, las consultas (con «en:» si se limitaron a documentos del
catálogo) y lo recuperado. Los hallazgos van al fichero de progreso del hito activo; un
fallo nuevo del modelo puede merecer un escenario de `ayo-llm-check`.

## Cómo se escribe uno

- En español, también las notas y las comprobaciones (decisión del usuario, 2026-12-10).
- El caso es inventado, como los de los usuarios; nunca contenido de clientes.
- Varía el personaje: experiencia (un experto, un novato), tono (formal, informal, con
  prisa), dispositivo (un móvil son mensajes cortos y faltas). Los mensajes de un novato
  se escriben tal cual, con sus faltas.
- Marca como **(nueva)** una comprobación que ninguna regla del prompt recoge todavía: un
  fallo ahí es una pregunta de producto, no una regresión.
- Ni títulos de documentos ni nombres de archivo de la base de una organización (son
  datos del cliente): describe el documento por su tipo («la plantilla del informe 8D
  del catálogo») y compáralo con el catálogo en la pestaña Traza.
- Fechas relativas: una tabla con lo que dice el usuario, qué día es respecto al día de
  la prueba (D) y un ejemplo, para que cualquier pasada las calcule.
- Di qué necesita el guion en `.env` (modelo, `RETRIEVAL_*`) y la versión de los prompts
  para la que está escrito.
- Los fallos que motivaron una comprobación van al final, en «Cambios», no en cada
  comprobación.
