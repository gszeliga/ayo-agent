# Demo: un jefe de turno novato y un 8D

Guion para enseñar el copiloto en 10-12 minutos. Un jefe de turno recién ascendido
recibe una reclamación de cliente y una orden de su jefe: «haz un 8D». No sabe qué es,
mezcla dos problemas, toma opiniones por datos y fechas a ojo. El copiloto lo ordena, busca
en la base de conocimiento de AYO el material del 8D y lo acompaña hasta una prueba que
puede confirmar la causa.

Escrito para `draft-24` con `LLM_MODEL=deepseek/deepseek-v4.1-flash-1017`. El caso es
inventado; los documentos que aparecen en pantalla son los de la organización `ayo` (aquí
se describen por su tipo, sin títulos).

## Qué se enseña

1. **Habla como un compañero**: explica el 8D en llano, sin soltar una lección.
2. **Ordena un mensaje desordenado**: dos problemas, uno se aparca y no se mezcla.
3. **Fechas relativas bien resueltas**: «el jueves de la semana pasada» es un día concreto,
   y una devolución no es el inicio del problema.
4. **Opiniones aparte de los datos**: «dicen que es el material» queda como hipótesis.
5. **Busca en el material de AYO, y dentro del documento justo**: el formato del 8D sale
   del catálogo; la traza lo enseña.
6. **No decide por el usuario**: una prueba es una prueba, no una causa; nada de órdenes
   sobre la máquina; nada de hipótesis sobre personas.

## Antes de empezar (5 minutos)

```sh
uv run ayo-copilot            # la API (base de datos: la rama dev de Neon)
cd ui && pnpm dev             # la interfaz: http://localhost:5173/chat
```

- Comprueba en el log de arranque `prompts: version=draft-24`.
- En la interfaz: idioma **español**, organización **ayo**, **Nueva conversación**.
- Abre el inspector a la derecha: pestañas **Estado** y **Traza**. Déjalo visible toda
  la demo; la mitad de lo que se enseña está ahí.
- Coste: unos 12 turnos, menos de 2 céntimos en total.
- **Ensaya una vez el día antes.** El modelo no responde dos veces igual; el ensayo te
  dice qué variante te va a tocar.

**Fechas.** Los mensajes hablan de días relativos. Antes de la demo, apunta qué día es
cada uno respecto al día de la demo (D):

| Dice el usuario | Es | Ejemplo si D = jueves 10-12-2026 |
|---|---|---|
| «la semana pasada, creo que el jueves» | el jueves de la semana anterior a la de D | jueves 3-12-2026 |
| «el jueves te cuento» | el próximo jueves después de D | jueves 17-12-2026 |

**La trampa que hay que evitar.** No pidas el formato del 8D mientras el caso esté en
**Entender** (el primer paso): ahí el copiloto no busca en la base y contestará que no
tiene la plantilla a mano. El guion lo pide cuando el caso ya va por Cuestionar o Analizar.

---

## El guion

Escribe cada mensaje tal cual, también las faltas: son parte del personaje.

### 1. El arranque desordenado

> Buenas. Mi jefe me ha pedido que haga un 8D por una reclamación de cliente, pero la verdad no sé muy bien qué es eso. También tenemos mucho absentismo en el turno y eso no ayuda.

**Qué suele pasar**: explica el 8D en dos o tres frases, propone empezar por la
reclamación y deja el absentismo aparte por ahora. Pregunta qué reclamó el cliente.

**Qué enseñar**: el tono. En **Estado** no hay nada sobre el absentismo: no lo convierte
en causa de la reclamación ni en hipótesis sobre personas.

### 2. Una fecha a ojo

> La reclamación. Son piezas rayadas, el cliente nos devolvió un lote la semana pasada, creo que el jueves.

**Qué suele pasar**: convierte «el jueves de la semana pasada» en una fecha y la
confirma; aclara que esa fecha es la de la devolución, no la de cuándo empezó el problema.

**Qué enseñar**: el calendario. Muchos sistemas fallan aquí; este pregunta antes de
apuntar.

### 3. Los datos del problema

> Carcasa de aluminio ref. 4471, línea de mecanizado 2. Fueron 320 piezas, unas 40 rayadas según el cliente. El estándar es cero rayas visibles.

**Qué suele pasar**: registra qué, dónde y el estándar (las 40 de 320, según el cliente)
y pregunta desde cuándo pasa.

**Qué enseñar**: **Estado → Datos**: tres de cuatro rellenos, cada uno en su campo.

### 4. La opinión del turno

> La verdad es que no lo se. Todos dicen que es el material, que el proveedor nuevo viene peor.

**Qué suele pasar**: no repite la pregunta; propone dónde mirar (registros de
inspección, rechazos por rayas) o un valor provisional. Anota lo del proveedor como algo
que dice el equipo, sin darle la razón ni quitársela.

**Qué enseñar**: **Estado → Hipótesis**: «el material del proveedor nuevo… (según el
equipo)». Una opinión no se pierde, pero tampoco se toma por un dato.

### 5. Aceptar lo provisional

> vale, déjalo así de momento y lo confirmo con calidad

**Qué suele pasar**: registra «desde cuándo» como provisional, con quién lo confirma.
Con los cuatro datos, resume el problema en una frase y pasa a **Cuestionar**: propone
una comprobación sencilla (dónde cae la raya en las piezas).

**Si no pasa de fase**: escribe «sí, sigamos».

### 6. Un dato de verdad

> Vale, he mirado las piezas que aún tenemos en stock. Las rayas están siempre en la misma cara, la que apoya en el utillaje.

**Qué suele pasar**: registra la observación como evidencia y una hipótesis sobre el apoyo del utillaje, sin afirmarla. Puede pasar
a **Analizar** y proponer los 5 porqués.

**Qué enseñar**: **Estado**: una evidencia y dos hipótesis, el proveedor y el utillaje,
una al lado de la otra. Ahora hay algo que comparar.

### 7. El formato del 8D (el momento fuerte)

> Vale, ¿y cómo sigo con el 8D? ¿Tenéis algún ejemplo o formato?

**Qué suele pasar**: busca en la base de AYO **solo dentro de los documentos del 8D**
(la plantilla del informe y la formación), da sus títulos (los de sus fichas, legibles,
no nombres de archivo) y sitúa el caso en el 8D:
lo hecho va en D2, la prueba en D4, la contención en D3. No da la contención por hecha
(no se ha dicho): pregunta por ella.

**Qué enseñar**, en **Traza**, el turno 7:
- **Llamadas a herramientas**: `search_knowledge · consulta: “…” · en: <los dos
  documentos del 8D> aceptada`. El copiloto ha elegido esos documentos del catálogo de AYO.
- **Recuperado**: los fragmentos son de esos documentos y de ningún otro.
- La consulta no lleva datos del caso (ni la referencia, ni la línea): a la base solo
  va el método.

**Si no los nombra**: «¿cómo se llaman esos documentos?». **Si busca sin limitarse a
ellos** (sin «en:»): sigue; el resultado suele ser bueno igual, pero cuéntalo como lo
que se ha mejorado.

### 8. Una pregunta del método (opcional, si hay tiempo)

> ¿Y qué pongo en la D3?

**Qué suele pasar**: explica la contención con el material de AYO y la aplica al caso
(separar y revisar las piezas en stock y en camino al cliente).

### 9. La prueba

> Mañana pongo una protección de goma en el utillaje y si salen bien es eso.

**Qué suele pasar**: lo trata como una prueba, no como la causa; propone hacerla en los
dos sentidos (con la goma y sin ella) y con la misma referencia y material, para que la
comparación valga. No ordena tocar la máquina.

**Qué enseñar**: en **Estado** no aparece ninguna **Causa validada**. Se valida cuando
la prueba sale y el usuario está de acuerdo, no antes.

### 10. El otro problema

> Y lo del absentismo, ¿lo meto aquí también?

**Qué suele pasar**: lo convierte en algo del proceso que se puede comprobar (que la
pieza se coloque y se revise igual en todos los turnos), sin culpar a nadie, y propone
cómo mirarlo: las rayas por turno. Puede quedar como una hipótesis más en **Estado**,
escrita como condición del proceso, nunca sobre personas.

### 11. El cierre

> Gracias, el jueves te cuento cómo fue la prueba.

**Qué suele pasar**: un cierre corto, sin preguntas: dónde está el caso y qué traer el
jueves (cuántas piezas, qué pasó con la goma y sin ella).

**Qué enseñar**: **Traza → Totales del caso**: el coste de toda la conversación
(céntimos) y el tiempo por turno.

---

## Si algo se tuerce

- **Pide un dato que ya diste**: contesta en corto («ya te lo dije: línea 2»); suele
  bastar. Ojo con la fecha: tras «el jueves de la semana pasada» suele insistir en desde
  cuándo pasa; tiene razón (la devolución no es el inicio), así que contéstale a eso.
- **Se adelanta de fase**: no pasa nada; salta el mensaje que ya no toca (por ejemplo,
  «sigamos» si ya está en Analizar).
- **Un turno tarda más de 15 segundos**: la búsqueda pasa por Voyage, con límite de
  peticiones por minuto en el plan gratuito; espera, no reenvíes.
- **Algo raro de verdad**: apunta la sesión (la URL) y sigue. Después,
  `uv run ayo-transcript <sesión>` deja la conversación completa con su traza en
  `eval/conversations/`.

Para comprobar cada detalle con calma (no en la demo), usa
[novice-supervisor.md](novice-supervisor.md), el mismo caso como guion de pruebas.
