## Ficha de documento para la base de conocimiento del copiloto

Una ficha por cada documento que se sube a la base de conocimiento. Lo que se escriba aquí se convierte en el prompt que explica el documento al chatbot, así que conviene redactarlo pensando en él: claro, concreto y útil para guiar a un usuario en la resolución de un problema de planta.

**Cómo rellenarla:** sustituye los textos entre corchetes. Si un apartado no aplica, escribe «No aplica» (no lo borres). Extensión orientativa: una página y media.

### 1. Datos básicos

| Campo                              | A rellenar                                                              |
|------------------------------------|-------------------------------------------------------------------------|
| Título del documento               | [título exacto]                                                         |
| Autor / organización               | [persona o entidad]                                                     |
| Fuente y año                       | [revista, libro, norma, informe interno…, año]                          |
| Tipo de documento                  | [artículo, libro, norma, procedimiento, informe, caso, plantilla, otro] |
| Idioma original                    | [idioma]                                                                |
| Archivo en la base de conocimiento | [nombre del archivo .md]                                                |
| Responsable de la ficha            | [consultor/a]                                                           |
| Fecha de la ficha                  | [dd/mm/aaaa]                                                            |
| Versión                            | [1.0]                                                                   |

### 2. Clasificación (etiquetas para el RAG)

| Campo                                          | A rellenar                                                                                                              |
|------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| Tema principal                                 | [metodología de resolución de problemas, calidad, mantenimiento, seguridad, logística, gestión de personas, normativa…] |
| Etiquetas (5 a 8)                              | [palabras clave que usaría un usuario al plantear el problema, separadas por comas]                                     |
| Fase de resolución de problemas a la que ayuda | [definir el problema, analizar causas, proponer contramedidas, planificar, seguir y aprender, todas]                    |
| Nivel de profundidad                           | [introductorio, intermedio, avanzado]                                                                                   |
| Sector o contexto de planta                    | [general, automoción, química, alimentación, otro]                                                                      |

### 3. Qué contiene

Resume el contenido en pocas líneas y describe su estructura (secciones, pasos, tablas, gráficos, casos). Indica ideas clave y vocabulario propio que el chatbot deba usar.

[Resumen de qué trata el documento]

**Estructura o apartados principales:**

[Lista de apartados, pasos o secciones, en el orden en que aparecen]

**Ideas clave:**

[Entre 3 y 7 ideas]

**Vocabulario propio que el chatbot debe usar:**

[Términos y su significado breve]

### 4. Por qué es importante (visión de consultor experto)

Explica qué aporta este documento que otros no aportan, qué errores típicos ayuda a evitar y qué valor tiene para quien resuelve problemas en planta. Escribe desde tu experiencia, no desde el resumen del texto.

[Entre 3 y 7 razones, cada una en una o dos frases]

### 5. Cómo debe usarlo el chatbot

| Pregunta                                             | A rellenar                                                                                         |
|------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| ¿En qué situaciones debe recuperar este documento?   | [tipos de problema o preguntas del usuario]                                                        |
| ¿Cómo debe aplicarlo en la conversación?             | [guiar paso a paso, hacer preguntas, ofrecer una plantilla, aportar un criterio, citar una norma…] |
| Preguntas guía que puede hacer al usuario            | [3 a 6 preguntas concretas]                                                                        |
| Errores típicos que debe detectar y señalar          | [lista breve]                                                                                      |
| ¿Con qué otros documentos de la base se complementa? | [títulos]                                                                                          |

### 6. Límites y precauciones

| Pregunta                                                          | A rellenar                                                                    |
|-------------------------------------------------------------------|-------------------------------------------------------------------------------|
| ¿Qué partes son ilustrativas y no deben usarse como datos reales? | [ejemplos, cifras, casos ficticios]                                           |
| ¿Qué no cubre el documento?                                       | [técnicas, sectores o situaciones fuera de alcance]                           |
| ¿Está desactualizado o es específico de un contexto?              | [año, país, normativa, empresa]                                               |
| ¿Hay problemas en la conversión a markdown?                       | [imágenes, tablas o fórmulas que se hayan perdido o salgan confusas]          |
| ¿Hay restricciones de uso o derechos de autor?                    | [citar siempre la fuente, no reproducir fragmentos largos, uso solo interno…] |
| ¿Contiene datos confidenciales?                                   | [sí / no; si sí, indicar cuáles]                                              |

### 7. Revisión

| Campo                           | A rellenar                                       |
|---------------------------------|--------------------------------------------------|
| Revisado por                    | [segundo consultor/a]                            |
| Fecha de revisión               | [dd/mm/aaaa]                                     |
| Prueba con el chatbot realizada | [sí / no; 2 o 3 preguntas de prueba y resultado] |
| Observaciones                   | [mejoras pendientes]                             |
