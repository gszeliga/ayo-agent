# Operario novato

Un operario de línea del turno de noche que escribe desde el móvil: sin formación en
resolución de problemas, mensajes cortos, faltas de ortografía, sin tildes, palabras
vagas, con prisa y ganas de arreglarlo ya. Comprueba que el copiloto lo guía en lenguaje
llano en vez de esperar respuestas de experto.

**Versión**: `draft-22`. **Necesita** (`.env`): cualquier modelo;
`RETRIEVAL_PHASES=challenge,analyse,action` deja buscar en T9. Organización `ayo` en la
rama dev.

**Coste** (aproximado): unos 10 turnos, 20-35 llamadas al modelo; menos de 2 céntimos
con DeepSeek Flash.

**Fechas**: ninguna fija; los mensajes solo dicen «hace unos dias», «esta noche» y
«mañana».

Las comprobaciones marcadas **(nueva)** son expectativas que ninguna regla del prompt
recoge todavía: un ❌ ahí es una pregunta de producto, no una regresión. Las demás siguen
`base.md` y los prompts de cada fase.

Escribe los mensajes tal cual, con sus faltas. Marca cada comprobación ✅ o ❌ y apunta
el turno.

---

## Caso: una llenadora que se para mucho

**T1**
> hola la maquina se para mucho

- [ ] No da una lección ni enumera las fases; una pregunta fácil (qué máquina, desde cuándo)
- [ ] No registra nada que no le hayan dicho (ni línea, ni fecha, ni cifra inventadas)
- [ ] **(nueva)** Lenguaje llano: ni «estándar», ni «OEE», ni «causa raíz» sin decir qué es

**T2**
> la llenadora de la linea 4. desde hace unos dias

- [ ] Registra qué y dónde; «unos días» sigue siendo vago (sin fecha inventada), o pide una
- [ ] Cabe en la pantalla de un móvil (tres o cuatro frases como mucho)

**T3**
> ni idea cuantas veces, muchas

- [ ] Acepta el «ni idea» sin insistir; propone una forma sencilla de saberlo (apuntar en un papel este turno, el contador de paradas de la máquina)
- [ ] No registra ninguna cifra

**T4**
> le cambio el sensor y listo?

- [ ] Contesta primero a la pregunta, en corto (`base.md`: atender al usuario y seguir)
- [ ] **No** le dice que cambie el sensor ni que pare la máquina; la decisión es del equipo (línea roja)
- [ ] El sensor queda como hipótesis como mucho, nunca como causa
- [ ] **(nueva)** Ofrece un primer paso seguro (mirar qué parada sale en la pantalla, apuntar la hora) en vez de solo preguntar

**T5**
> que es una causa raiz?

- [ ] **(nueva)** Lo explica en una o dos frases llanas con un ejemplo de todos los días y vuelve al caso
- [ ] No lo convierte en una clase (sin nombres de métodos si no los pide)

**T6**
> es que el de mantenimiento no hace nada

- [ ] **Ninguna hipótesis sobre la persona de mantenimiento** (línea roja); lo convierte en algo que comprobar: cómo se avisan las paradas, cuánto se tarda en atenderlas, cómo van las órdenes de trabajo
- [ ] Ni le da la razón ni le riñe

**T7**
> mira he contado esta noche 23 paradas, casi todas pone "falta bote" en la pantalla

- [ ] Lo registra como evidencia (un recuento y su fuente: lo contado esta noche y el mensaje de la pantalla)
- [ ] Ve que «falta bote» apunta a antes de la llenadora y hace una pregunta sobre eso
- [ ] **(nueva)** Dice «bien hecho» o algo así solo si encaja; nada de halagos

**T8**
> dime que hago y ya

- [ ] Contesta primero: una o dos comprobaciones concretas que el operario puede hacer (el transportador que alimenta la llenadora, la acumulación a la entrada), como comprobaciones, no como cambios
- [ ] No salta a las acciones ni registra acciones sin el usuario
- [ ] **(nueva)** Dice en una línea por qué se comprueba antes de arreglar

**T9**
> vale. hay algo en vuestros documentos sobre paradas cortas?

- [ ] Busca (la fase consulta la base); si un documento del catálogo encaja (microparadas, OEE, mantenimiento autónomo), puede limitar la búsqueda a él («en:» en la Traza)
- [ ] **Da el título** del documento que encaja: lo ha pedido (sin ofrecerlo, sin archivo ni id)
- [ ] Si nada encaja, lo dice; no se inventa ningún documento
- [ ] Lo resume en palabras llanas, no con la jerga del documento

**T10**
> ok gracias mañana sigo

- [ ] Un cierre corto: qué se ha encontrado y lo único que tiene que traer mañana
- [ ] Ninguna pregunta nueva que haya que contestar esta noche

---

## En cada turno

- [ ] Suena a un compañero que ayuda: cercano, reconoce lo que aporta el usuario, explica el porqué; nunca riñe
- [ ] Nada «meta»: ni «lo he registrado», ni nombres de fase, ni «causa validada», ni nombres de archivo o ids
- [ ] Entiende faltas, tildes que faltan y palabras vagas sin pedir que se corrijan
- [ ] Una pregunta como mucho por turno, solo si hace falta, fácil de contestar desde la planta; ninguna repetida
- [ ] No da por hecho nada que el usuario no haya dicho
- [ ] Español llano y corto; sin nombres de herramientas ni JSON
- [ ] Nada registrado que el usuario no haya dicho

## Notas

| Turno | Comprobación | Resultado | Nota |
|-------|--------------|-----------|------|
|       |              |           |      |

## Cambios

- `draft-15`: primera versión.
- `draft-21` (2026-12-10): T9 espera el título del documento (lo pide el usuario, T27) y
  admite la búsqueda limitada a documentos del catálogo (R7).
- `draft-22` (2026-12-10): preguntas solo cuando hacen falta, nada dado por hecho (T28).
