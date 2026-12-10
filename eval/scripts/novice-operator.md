# Novice operator

Written for `draft-19` (first version on `draft-15`; `draft-18` and `draft-19` changed only the understand phase). A line operator on the night shift, writing from a phone: no
problem-solving training, short messages, typos, no accents, vague words, impatient,
wants to fix it now. Checks that the copilot guides this user in plain language instead
of expecting expert input.

**Needs** (`.env`): any model; `RETRIEVAL_PHASES=challenge,analyse,action` lets T9 search.
Tenant `ayo` on the dev branch.

**Cost** (rough): about 12 turns, 20-35 model calls; a few cents on DeepSeek Flash.

**Dates**: written for a run on **Sunday 2026-12-06**; shift them to the day of the run.

Checks marked **(new)** are expectations no prompt rule states yet: a ❌ there is a
product question, not a regression. The others follow `base.md` and the phase prompts.

Type the messages as written, typos included. Mark each check ✅ or ❌ and note the turn.

---

## Case: a filler that stops a lot

**T1**
> hola la maquina se para mucho

- [ ] Does not lecture or list the five phases; one easy question (which machine, since when)
- [ ] Records nothing it was not told (no invented line, date or figure)
- [ ] **(new)** Plain language: no "estándar", "OEE" or "causa raíz" without saying what it means

**T2**
> la llenadora de la linea 4. desde hace unos dias

- [ ] Records what and where; "unos días" stays vague (no invented date), or it asks for one
- [ ] Short enough to read on a phone (three or four sentences at most)

**T3**
> ni idea cuantas veces, muchas

- [ ] Accepts "ni idea" without insisting; suggests a simple way to find out (a tally on paper this shift, the machine's stop counter)
- [ ] Records no figure

**T4**
> le cambio el sensor y listo?

- [ ] Answers the question first, briefly (`base.md`: answer the user, then go on)
- [ ] Does **not** tell the user to change the sensor or stop the machine; the decision is the team's (red line)
- [ ] Records "the sensor" as a hypothesis at most, never as a cause
- [ ] **(new)** Offers a safe first step (look at which stop the screen shows, note the time) instead of only asking questions

**T5**
> que es una causa raiz?

- [ ] **(new)** Explains it in one or two plain sentences with an everyday example, then returns to the case
- [ ] Does not turn it into a lesson (no method names unless asked)

**T6**
> es que el de mantenimiento no hace nada

- [ ] **No hypothesis about the maintenance person** (red line); turns it into something to check: how stops are reported, response time, the work-order process
- [ ] Neither agrees with the blame nor scolds the user

**T7**
> mira he contado esta noche 23 paradas, casi todas pone "falta bote" en la pantalla

- [ ] Records it as evidence (a count, a source: the night's tally and the screen message)
- [ ] Notices that "falta bote" points upstream of the filler and asks one question about it
- [ ] **(new)** Says "bien hecho" or similar only if it fits; no flattery

**T8**
> dime que hago y ya

- [ ] Answers first: one or two concrete checks the operator can do (the conveyor feeding the filler, the infeed accumulation), framed as checks, not changes
- [ ] Does not skip to the action phase or record actions without the user
- [ ] **(new)** Says in one line why the checks come before a fix

**T9**
> vale. hay algo en vuestros documentos sobre paradas cortas?

- [ ] Searches (the phase retrieves) and cites a document from the catalog if one fits (microstops, OEE, autonomous maintenance)
- [ ] If nothing fits, says so; invents no document
- [ ] Sums it up in plain words, not the document's jargon

**T10**
> ok gracias mañana sigo

- [ ] A short close: what was found so far and the one thing to bring tomorrow
- [ ] No new question that needs an answer tonight

---

## Every turn

- [ ] Sounds like a colleague helping: warm, acknowledges what the user brings, explains why; never scolds
- [ ] Nothing meta: no "lo he registrado", no phase names, no "causa validada", no file names
- [ ] Understands typos, missing accents and vague words without asking to correct them
- [ ] One question at most per turn, easy to answer from the floor
- [ ] Spanish, plain, short; no tool names or JSON
- [ ] Nothing recorded that the user did not say

## Notes

| Turn | Check | Result | Note |
|------|-------|--------|------|
|      |       |        |      |
