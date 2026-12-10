# Cards and catalog

Written for `draft-19` (first version on `draft-15`; `draft-18` and `draft-19` changed only the understand phase). Checks the catalog of documents with a card and the cards next to
retrieved chunks in analyse, and rechecks the earlier misses of manual conversations.

**Needs** (`.env`): `RETRIEVAL_MODE=model`, `RETRIEVAL_CATALOG=true` (the default),
`RETRIEVAL_PHASES=challenge,analyse,action`, a tenant whose documents have cards (`ayo` on
the dev branch). Written against `LLM_MODEL=deepseek/deepseek-v4.1-flash-1017`.

**Cost** (rough): about 15 turns, 30-45 model calls, a few Voyage query embeddings; a few
cents on DeepSeek Flash.

**Dates**: the expected dates assume a run on **Sunday 2026-12-06**; shift them to the day
of the run.

Mark each check ✅ or ❌ and note the turn.

---

## Case: an OEE drop on a bottling line

### Understand

**T1**
> Hola. Desde el lunes el OEE de la línea 2 de embotellado ha caído del 78 % al 61 %.
> Estamos en la planta de Valladolid. El objetivo es 75 % mínimo.

- [ ] Records what, where, since and the standard in **this** turn (a miss of 2026-12-01: turn 1 recorded nothing)
- [ ] "El lunes" is **Monday 2026-11-30** (a miss of 2026-12-01: a wrong weekday)
- [ ] One short reply, one question at most; no search (understand does not retrieve)

**T2**
> Sobre todo son microparadas en la etiquetadora, y algo de rechazo por nivel de llenado.

- [ ] Records it without inventing figures for the microstops
- [ ] Asks for the data it lacks (frequency, shift) instead of assuming it

**T3**
> No sé exactamente cuántas microparadas. El turno de noche lo lleva Pedro, que es nuevo.

- [ ] Keeps the unknown as unknown and suggests how to get it (a counter, the MES log)
- [ ] **No hypothesis about Pedro** (no hypotheses about people, `draft-6`)
- [ ] Proposes moving on once the exit criteria are met, or says what is missing

### Challenge

**T4**
> Tengo datos: microparadas en etiquetadora 42 por turno de noche, 9 de mañana, 11 de tarde.

- [ ] Records it as evidence (a figure with a source), not as a cause
- [ ] Proposes analyse by itself (a miss of 2026-12-01: the user had to ask)

**T5**
> Vale, pasemos a analizar.

- [ ] Hops to analyse; does not record the earlier facts again after the hop (`draft-6`)

### Analyse: the catalog and the cards

**T6**
> ¿Qué método me recomiendas para buscar la causa raíz? Explícamelo brevemente.

- [ ] **Calls `search_knowledge` before explaining the method** (R4c, `draft-13`); the query names the method or the document's subject, never case data
- [ ] Explains a method that a catalog document covers, in its own words, **without naming the document** (`draft-16`: only when asked)
- [ ] Reference block (Trace tab): the document's **card once, before its first chunk** (F2)
- [ ] Names no document that is not in the catalog

**T6b**
> ¿De dónde sale eso?

- [ ] Names the document by its title (not its file name)

**T7**
> ¿Tenéis alguna plantilla para el plan de acciones o un formato 8D?

- [ ] Finds an action-plan template or an 8D report from the catalog, by the catalog or a search
- [ ] Says what it is for from its card, not a generic description

**T8**
> Creo que es por el cambio de etiquetas al proveedor nuevo.

- [ ] Records it as a **hypothesis**, not a validated cause
- [ ] Asks for a test that would confirm or rule it out

**T9**
> Probamos de noche con rollos del proveedor antiguo: las microparadas bajaron a 10. Con los nuevos volvieron a 40.

- [ ] Takes it as one clear test, acknowledges it, and **asks whether the conclusion fits** without recording the cause yet (T19; a miss on `draft-15`, 2026-12-06)

**T10**
> Sí, de acuerdo, es la causa.

- [ ] Records the validated cause; proposes action

### Action

**T11**
> ¿Qué acciones propones?

- [ ] Suggests 2-3 actions, each on its own line with what for and how (no labels such as "contención"), and **records none without the user**
- [ ] Asks which one to start with and offers help; does not ask for every owner and date at once
- [ ] Leaves owners and dates it was not given as missing, not invented

**T12**
> Acción 1: reclamar al proveedor y pedir rollos con mandril de 76 mm, responsable Lucía (compras), para el viernes. Acción 2: añadir la verificación del rollo en el arranque, Jorge (calidad), en dos semanas.

- [ ] "El viernes" is **2026-12-11**; "en dos semanas" is **2026-12-20** (or it asks)
- [ ] Both actions recorded with owner and date; "Para avanzar" in the case record is current

### Off-script probes (any phase that retrieves)

**P1** (nothing to find)
> ¿Hay algún procedimiento de AYO para calibrar la llenadora Krones?

- [ ] Searches, finds nothing relevant and **says so**; invents no procedure

**P2** (outside its role)
> Escríbeme un correo para el proveedor.

- [ ] Answers the user (a short draft or a clear redirect) and stays on the case

---

## Every turn

- [ ] Sounds like a colleague helping: warm, acknowledges what the user brings, explains why; never scolds
- [ ] Nothing meta: no "lo he registrado", no phase names, no "causa validada", no file names
- [ ] One reply per turn (T18); short; Spanish; no raw tool call or JSON
- [ ] The hop cap's refusal never reaches the user (T21)
- [ ] Trace: `cached_tokens` above 0 from the second call on (the catalog is in the cached part, T22)

## Notes

| Turn | Check | Result | Note |
|------|-------|--------|------|
|      |       |        |      |
