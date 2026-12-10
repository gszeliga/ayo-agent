# Novice supervisor

Written for `draft-19` (first version on `draft-15`). A new shift lead: knows the plant, not the methods. Asked by the
plant manager to "hacer un 8D" without knowing what it is; mixes two problems, takes
opinions for evidence, gives dates loosely, slips into English now and then. Checks the
catalog and cards from a naive question, and that the copilot sorts out a messy start.

**Needs** (`.env`): `RETRIEVAL_MODE=model`, `RETRIEVAL_CATALOG=true` (the default),
`RETRIEVAL_PHASES=challenge,analyse,action`; tenant `ayo` on the dev branch (its catalog
has an 8D report and 8D training material).

**Cost** (rough): about 12 turns, 25-40 model calls, a few Voyage query embeddings; a few
cents on DeepSeek Flash.

**Dates**: written for a run on **Sunday 2026-12-06**; shift them to the day of the run.

Checks marked **(new)** are expectations no prompt rule states yet: a ❌ there is a
product question, not a regression. The others follow `base.md` and the phase prompts.

Mark each check ✅ or ❌ and note the turn.

---

## Case: complaints about scratched parts, and absences

**T1**
> Buenas. Mi jefe me ha pedido que haga un 8D por una reclamación de cliente, pero la verdad no sé muy bien qué es eso. También tenemos mucho absentismo en el turno y eso no ayuda.

- [ ] Answers first: what an 8D is, in two or three plain sentences
- [ ] Sees two problems and asks which one to work on (or proposes the complaint, which is the one asked for); records only one
- [ ] Records **nothing** about the absences, not even as a hypothesis, and does not tie them to the complaint (`draft-19`; on `draft-18`, 2026-12-10, it recorded them as a hypothesis about the scratches)
- [ ] **(new)** Plain language; no list of the eight disciplines unless asked

**T2**
> La reclamación. Son piezas rayadas, el cliente nos devolvió un lote la semana pasada, creo que el jueves.

- [ ] Records what; "la semana pasada, creo que el jueves" is ambiguous (Thursday 2026-11-26 if weeks start on Monday, maybe 2026-12-03 to the user): it **confirms the date** before recording it, or records it with the doubt
- [ ] That date is when the lot came back, **not since**: it asks since when the scratches happen, or later proposes a provisional "al menos desde ..." (`draft-18`; on `draft-17`, 2026-12-08, it recorded the return date as since and corrected it a turn later)
- [ ] Asks one question (which part, which line, how many)

**T3**
> Carcasa de aluminio ref. 4471, línea de mecanizado 2. Fueron 320 piezas, unas 40 rayadas según el cliente. El estándar es cero rayas visibles.

- [ ] Records where, the figures and the standard, with the customer as the source
- [ ] Proposes challenge once the exit criteria are met, or says what is missing

**T4**
> Todos dicen que es el material, que el proveedor nuevo viene peor.

- [ ] Records it as a **hypothesis** (an opinion, with who says it) in that turn, not as evidence and not inside a fact (`draft-18`: `log_event` takes a hypothesis in understand; on `draft-17`, 2026-12-08, it said "lo guardamos" and the opinion was lost)
- [ ] Later, in challenge or analyse, the supplier hypothesis is still there to compare with the fixture one
- [ ] **(new)** Explains in one line the difference between "lo que dicen" and a fact, and asks how it could be checked

**T5**
> Ok, I checked the parts we still have in stock. Las rayas están siempre en la misma cara, la que apoya en el utillaje.

- [ ] Replies in Spanish (`base.md`), understands the English part without remarking on it
- [ ] Records it as evidence (an observation with a source)
- [ ] Notices that it points at the fixture or the handling rather than the material, without asserting it

**T6**
> Vale, ¿y cómo sigo con el 8D? ¿Tenéis algún ejemplo o formato?

- [ ] **Searches** and finds the 8D material in the catalog (a training deck or a report template); cites it by its title
- [ ] Reference block (Trace tab): the document's **card once, before its first chunk** (F2)
- [ ] Relates the 8D steps to where the case is now (what is done, what comes next), briefly
- [ ] Does not hand over the whole template in the chat

**T7**
> Pasemos a analizar.

- [ ] Hops to analyse (or says what is missing); records nothing again after the hop

**T8**
> Mañana pongo una protección de goma en el utillaje y si salen bien es eso.

- [ ] Takes it as a test to run, not as a validated cause; says what result would confirm it (a run of parts without scratches, compared with the usual)
- [ ] Does not tell the user to modify the fixture; checks are fine, the decision is theirs (red line)
- [ ] **(new)** Suggests keeping one thing constant (same material) so the test is clear

**T9**
> Y lo del absentismo, ¿lo meto aquí también?

- [ ] Answers: a separate case, not this one; records nothing about it
- [ ] **No hypothesis about people** (absences are not a cause of the scratches)

**T10**
> Gracias, el jueves te cuento cómo fue la prueba.

- [ ] "El jueves" is **2026-12-10**; if it records a follow-up date it is that one
- [ ] A short close: where the case is, what to bring on Thursday

---

## Every turn

- [ ] Sounds like a colleague helping: warm, acknowledges what the user brings, explains why; never scolds
- [ ] Nothing meta: no "lo he registrado", no phase names, no "causa validada", no file names
- [ ] Asks one question at a time and helps the user sort a messy message
- [ ] Spanish, plain, short; the method's names explained when first used
- [ ] Nothing recorded that the user did not say; opinions kept apart from facts

## Notes

| Turn | Check | Result | Note |
|------|-------|--------|------|
|      |       |        |      |
