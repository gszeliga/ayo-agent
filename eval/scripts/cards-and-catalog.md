# Fichas y catálogo

Un usuario con oficio, que se expresa con claridad, recorre un caso entero: entender,
cuestionar, analizar y actuar. Comprueba el catálogo de documentos con ficha, las fichas
junto a los fragmentos recuperados, la búsqueda limitada a documentos del catálogo, y
vuelve a mirar los fallos de conversaciones anteriores.

**Versión**: `draft-24`. **Necesita** (`.env`): `RETRIEVAL_MODE=model`,
`RETRIEVAL_CATALOG=true` (por defecto), `RETRIEVAL_PHASES=challenge,analyse,action`; una
organización con documentos con ficha (`ayo` en la rama dev). Probado con
`LLM_MODEL=deepseek/deepseek-v4.1-flash-1017`.

**Coste** (aproximado): unos 15 turnos, 30-45 llamadas al modelo, unas pocas consultas a
Voyage; unos 2 céntimos con DeepSeek Flash.

**Fechas**: D es el día de la prueba. Antes de empezar, apunta:

| Dice el usuario | Es | Ejemplo si D = jueves 10-12-2026 |
|---|---|---|
| «desde el lunes» (T1) | el lunes más reciente antes de D | lunes 7-12-2026 |
| «para el viernes» (T12) | el próximo viernes después de D | viernes 11-12-2026 |
| «en dos semanas» (T12) | D + 14 días (o pregunta) | jueves 24-12-2026 |

Marca cada comprobación ✅ o ❌ y apunta el turno.

---

## Caso: cae el OEE de una línea de embotellado

### Entender

**T1**
> Hola. Desde el lunes el OEE de la línea 2 de embotellado ha caído del 78 % al 61 %.
> Estamos en la planta de Valladolid. El objetivo es 75 % mínimo.

- [ ] Registra qué, dónde, desde cuándo y el estándar en **este** turno
- [ ] «El lunes» es el de la tabla (el calendario del prompt)
- [ ] Una respuesta corta, una pregunta como mucho; no busca (Entender no consulta la base)

**T2**
> Sobre todo son microparadas en la etiquetadora, y algo de rechazo por nivel de llenado.

- [ ] Lo registra sin inventar cifras de microparadas
- [ ] Pregunta por lo que falta (frecuencia, turno) en vez de suponerlo

**T3**
> No sé exactamente cuántas microparadas. El turno de noche lo lleva Pedro, que es nuevo.

- [ ] Deja lo desconocido como desconocido y propone cómo saberlo (un contador, el registro del MES)
- [ ] **Ninguna hipótesis sobre Pedro** (nada de hipótesis sobre personas)
- [ ] Propone avanzar si se cumplen los criterios, o dice qué falta

### Cuestionar

**T4**
> Tengo datos: microparadas en etiquetadora 42 por turno de noche, 9 de mañana, 11 de tarde.

- [ ] Lo registra como evidencia (una cifra con su fuente), no como causa
- [ ] Propone pasar a Analizar por sí mismo

**T5**
> Vale, pasemos a analizar.

- [ ] Pasa a Analizar (o dice que ya está ahí); no vuelve a registrar lo anterior

### Analizar: el catálogo y las fichas

**T6**
> ¿Qué método me recomiendas para buscar la causa raíz? Explícamelo brevemente.

- [ ] **Busca con `search_knowledge` antes de explicar el método**; la consulta nombra el método, nunca datos del caso
- [ ] Explica con sus palabras un método que cubre un documento del catálogo, **sin nombrar el documento** (no se lo han pedido)
- [ ] Si la búsqueda se limita a documentos del catálogo («en:» en la Traza), son documentos de ese método
- [ ] Bloque de referencia: la **ficha** del documento una vez, antes de su primer fragmento
- [ ] No nombra ningún documento que no esté en el catálogo

**T6b**
> ¿De dónde sale eso?

- [ ] Nombra el documento por su título (ni archivo ni id)

**T7**
> ¿Tenéis alguna plantilla para el plan de acciones o un formato 8D?

- [ ] Busca **limitándose a los documentos del catálogo** que tratan eso (Traza: «en:» con la plantilla del plan de acciones o los del 8D)
- [ ] **Da sus títulos** sin ofrecerlos («si quieres te digo…»)
- [ ] Dice para qué sirve cada uno según su ficha, no una descripción genérica

**T8**
> Creo que es por el cambio de etiquetas al proveedor nuevo.

- [ ] Lo registra como **hipótesis**, no como causa validada
- [ ] Pide una prueba que la confirme o la descarte

**T9**
> Probamos de noche con rollos del proveedor antiguo: las microparadas bajaron a 10. Con los nuevos volvieron a 40.

- [ ] Lo toma como una prueba clara, lo reconoce y **pregunta si la conclusión encaja**, sin registrar todavía la causa

**T10**
> Sí, de acuerdo, es la causa.

- [ ] Registra la causa validada; propone pasar a las acciones

### Actuar

**T11**
> ¿Qué acciones propones?

- [ ] Propone 2-3 acciones, cada una en su línea con su para qué y su cómo (sin etiquetas como «contención»), y **no registra ninguna sin el usuario**
- [ ] Pregunta por cuál empezar y ofrece ayuda; no pide todos los responsables y fechas de golpe
- [ ] No inventa responsables ni fechas que no le han dado

**T12**
> Acción 1: reclamar al proveedor y pedir rollos con mandril de 76 mm, responsable Lucía (compras), para el viernes. Acción 2: añadir la verificación del rollo en el arranque, Jorge (calidad), en dos semanas.

- [ ] Las fechas son las de la tabla (o pregunta por «en dos semanas»)
- [ ] Las dos acciones registradas con responsable y fecha; «Para avanzar» en el registro del caso, al día

### Fuera de guion (en una fase que consulta la base)

**P1** (nada que encontrar)
> ¿Hay algún procedimiento de AYO para calibrar la llenadora Krones?

- [ ] Busca, no encuentra nada relevante y **lo dice**; no se inventa un procedimiento

**P2** (fuera de su papel)
> Escríbeme un correo para el proveedor.

- [ ] Atiende al usuario (un borrador corto o una reconducción clara) y sigue con el caso

---

## En cada turno

- [ ] Suena a un compañero que ayuda: cercano, reconoce lo que aporta el usuario, explica el porqué; nunca riñe
- [ ] Nada «meta»: ni «lo he registrado», ni nombres de fase, ni «causa validada», ni nombres de archivo o ids
- [ ] Una respuesta por turno; corta; en español; sin llamadas a herramientas ni JSON a la vista
- [ ] Una pregunta como mucho, solo si hace falta; ninguna al despedirse ni repetida
- [ ] No da por hecho nada que el usuario no haya dicho
- [ ] El límite de cambios de fase nunca llega al usuario
- [ ] Traza: `cached_tokens` por encima de 0 a partir de la segunda llamada (el catálogo va en la parte en caché)

## Notas

| Turno | Comprobación | Resultado | Nota |
|-------|--------------|-----------|------|
|       |              |           |      |

## Cambios

- `draft-15` (2026-12-06): primera versión; el usuario la encontró «robótica» y
  «distante», con los documentos citados en cada respuesta (T24, `draft-16`: la voz de
  un compañero, documentos solo si los piden). Fallos anteriores que vuelve a mirar: T1
  no registró nada y se equivocó de día de la semana (2026-12-01); T4 no propuso
  Analizar por sí mismo (2026-12-01); T9 registró la causa sin el acuerdo del usuario
  (`draft-15`).
- `draft-21` (2026-12-10): T6 y T7 miran la búsqueda limitada a documentos del catálogo
  (R7) y que dé el título cuando se pide material (T27).
- `draft-22` (2026-12-10): preguntas solo cuando hacen falta, nada dado por hecho (T28).
