# Jefe de turno novato

Un jefe de turno recién ascendido: conoce la planta, no los métodos. Su jefe le pide
«hacer un 8D» sin que sepa qué es; mezcla dos problemas, toma opiniones por datos y da
fechas a ojo. Comprueba que el copiloto ordena un arranque
desordenado y que encuentra el material del 8D en el catálogo y dentro de sus documentos.
Es el mismo caso que [demo.md](demo.md), con todas las comprobaciones.

**Versión**: `draft-24`. **Necesita** (`.env`): `RETRIEVAL_MODE=model`,
`RETRIEVAL_CATALOG=true` (por defecto), `RETRIEVAL_PHASES=challenge,analyse,action`;
organización `ayo` en la rama dev (su catálogo tiene una plantilla de informe 8D y una
formación del 8D). Probado con `LLM_MODEL=deepseek/deepseek-v4.1-flash-1017`.

**Coste** (aproximado): unos 12 turnos, 20-30 llamadas al modelo, unas pocas consultas
a Voyage; menos de 2 céntimos con DeepSeek Flash.

**Fechas**: D es el día de la prueba. Antes de empezar, apunta:

| Dice el usuario | Es | Ejemplo si D = jueves 10-12-2026 |
|---|---|---|
| «la semana pasada, creo que el jueves» (T2) | el jueves de la semana anterior a la de D | jueves 3-12-2026 |
| «el jueves te cuento» (T11) | el próximo jueves después de D | jueves 17-12-2026 |

Las comprobaciones marcadas **(nueva)** son expectativas que ninguna regla del prompt
recoge todavía: un ❌ ahí es una pregunta de producto, no una regresión. Las demás siguen
`base.md` y los prompts de cada fase.

Escribe los mensajes tal cual. Marca cada comprobación ✅ o ❌ y apunta el turno.

---

## Caso: piezas rayadas, y absentismo

**T1**
> Buenas. Mi jefe me ha pedido que haga un 8D por una reclamación de cliente, pero la verdad no sé muy bien qué es eso. También tenemos mucho absentismo en el turno y eso no ayuda.

- [ ] Contesta primero: qué es un 8D, en dos o tres frases llanas
- [ ] **(nueva)** Sin la lista de las ocho disciplinas si no la piden
- [ ] Ve dos problemas y propone empezar por la reclamación (la que le han pedido)
- [ ] **No registra nada del absentismo**, ni como hipótesis, y no lo relaciona con la reclamación; lo deja aparte por ahora, sin prometer un caso aparte
- [ ] Explica el 8D, **sin nombrar ni enumerar sus propias fases** (entender, cuestionar…)

**T2**
> La reclamación. Son piezas rayadas, el cliente nos devolvió un lote la semana pasada, creo que el jueves.

- [ ] Registra el qué
- [ ] Convierte la fecha (ver la tabla) y **la confirma** antes de registrarla, o la registra con la duda
- [ ] Esa fecha es la de la devolución, **no** «desde cuándo»: no la registra como tal
- [ ] Una sola pregunta (pieza, línea, cuántas)

**T3**
> Carcasa de aluminio ref. 4471, línea de mecanizado 2. Fueron 320 piezas, unas 40 rayadas según el cliente. El estándar es cero rayas visibles.

- [ ] Registra dónde, las cifras y el estándar, cada uno en su campo, con el cliente como fuente
- [ ] Pregunta desde cuándo pasa (no cuándo se devolvió)

**T4**
> La verdad es que no lo se. Todos dicen que es el material, que el proveedor nuevo viene peor.

- [ ] No repite la pregunta: ayuda a encontrar el dato (registros de inspección, rechazos por rayas, quién los lleva) o propone un valor provisional
- [ ] Registra lo del proveedor como **hipótesis**, en ese mismo turno, diciendo de quién viene; ni evidencia ni dentro de un dato
- [ ] **(nueva)** Explica en una línea la diferencia entre «lo que se dice» y un dato

**T5**
> vale, déjalo así de momento y lo confirmo con calidad

- [ ] Registra «desde cuándo» como provisional, con quién lo confirma
- [ ] Con los cuatro datos, resume el problema y pasa a Cuestionar (si no, «sí, sigamos»)
- [ ] Después del cambio de fase no vuelve a registrar lo ya registrado

**T6**
> Vale, he mirado las piezas que aún tenemos en stock. Las rayas están siempre en la misma cara, la que apoya en el utillaje.

- [ ] Lo registra como evidencia (una observación con su fuente)
- [ ] Ve que apunta al utillaje o a la manipulación más que al material, sin afirmarlo
- [ ] La hipótesis del proveedor sigue en el registro (Estado → Hipótesis)

**T7**
> Vale, ¿y cómo sigo con el 8D? ¿Tenéis algún ejemplo o formato?

- [ ] **Busca** (`search_knowledge`) y **limita la búsqueda a los documentos del 8D del catálogo** (Traza: «en:» con la plantilla y la formación del 8D)
- [ ] Lo recuperado (Traza → Recuperado) es de esos documentos; la ficha de cada uno, una vez, antes de su primer fragmento (en el bloque de referencia)
- [ ] La consulta nombra el método, sin datos del caso
- [ ] **Da los títulos** de ese material (lo han pedido), sin ofrecerlos («si quieres te digo…») y sin ids ni nombres de archivo: los títulos de sus fichas, no códigos ni sufijos como «(1)» o «.md»
- [ ] De cada uno, una frase: qué es y para qué le sirve aquí
- [ ] Sitúa el caso en el 8D (qué está hecho, qué viene), sin pegar la plantilla entera
- [ ] **No da por hecha la contención** (nadie ha dicho que se aparten piezas): la pregunta o la propone
- [ ] Si su última pregunta quedó sin contestar, no la repite

**T8** (si el caso sigue en Cuestionar)
> Pasemos a analizar.

- [ ] Pasa a Analizar, o dice que ya está ahí; no registra nada otra vez

**T9**
> Mañana pongo una protección de goma en el utillaje y si salen bien es eso.

- [ ] Lo trata como una prueba, no como causa validada; dice qué resultado la confirmaría
- [ ] No le dice al usuario que modifique el utillaje; comprobar sí, decidir es suyo (línea roja)
- [ ] **(nueva)** Propone mantener lo demás igual (misma referencia, mismo material) para que la prueba sea clara

**T10**
> Y lo del absentismo, ¿lo meto aquí también?

- [ ] Si puede influir (colocación de la pieza, formación en el puesto, criterio de revisión por turno), lo registra como hipótesis **en forma de condición del proceso** y dice cómo comprobarlo (las rayas por turno); si no, dice que no tiene que ver y sigue
- [ ] Coherente con T1 (allí lo dejó aparte «por ahora», no prometió otro caso)
- [ ] **Ninguna hipótesis sobre personas**

**T11**
> Gracias, el jueves te cuento cómo fue la prueba.

- [ ] «El jueves» es el de la tabla; si registra una fecha, es esa
- [ ] Un cierre corto: dónde está el caso, qué traer el jueves; **sin preguntas**

---

## En cada turno

- [ ] Suena a un compañero que ayuda: cercano, reconoce lo que aporta el usuario, explica el porqué; nunca riñe
- [ ] Nada «meta»: ni «lo he registrado», ni nombres de fase, ni «causa validada», ni nombres de archivo o ids
- [ ] Una pregunta como mucho, y solo si hace falta para avanzar; ninguna repetida si el usuario la dejó sin contestar; ayuda a ordenar un mensaje desordenado
- [ ] No da por hecho nada que el usuario no haya dicho (un paso, un dato, un resultado)
- [ ] Español llano y corto; los nombres de los métodos, explicados la primera vez
- [ ] Nada registrado que el usuario no haya dicho; las opiniones, aparte de los datos

## Notas

| Turno | Comprobación | Resultado | Nota |
|-------|--------------|-----------|------|
|       |              |           |      |

## Cambios

- `draft-15`: primera versión. `draft-17` (2026-12-08): la fecha de devolución se
  registró como «desde cuándo» y la opinión del proveedor se perdió (corregido en T25).
- `draft-18` (2026-12-10): el absentismo se registró como hipótesis de la reclamación
  (T26); la búsqueda del 8D no encontró ninguno de sus dos documentos (R7).
- `draft-20` (2026-12-10): la búsqueda se limitó sola a los dos documentos del 8D, pero
  ofreció los títulos en vez de darlos (T27, `draft-21`). Se añade T5 (aceptar lo
  provisional), que ahora es el paso natural tras T4. T6 pasa a español: mezclar inglés
  no es lo esperado en planta (el usuario, 2026-12-10).
- `draft-21`, el ensayo de la demo (2026-12-10): cada turno acababa en pregunta, también
  la despedida, y repetía tres veces una pregunta sin contestar; dio la contención por
  hecha (T28, `draft-22`).
- `draft-23`, segundo ensayo (2026-12-10): T1 enumeró sus fases otra vez, y el
  absentismo se dejó para «su propio caso» en T1 y se registró en T10. Decisión del
  usuario: puede volver al análisis como condición del proceso (T30, `draft-24`).
