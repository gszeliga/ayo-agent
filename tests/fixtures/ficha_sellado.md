## Ficha de documento: Control de sellado (PRO\_014\_sellado.pdf)

Una ficha por cada documento que se sube a la base de conocimiento. Lo que se escribe aquí se convierte en el prompt que explica el documento al chatbot.

### 1. Datos básicos

| Campo                              | A rellenar                                  |
|------------------------------------|---------------------------------------------|
| Título del documento               | PRO-014 Control de sellado                  |
| Autor / organización               | Departamento de Calidad, planta de Burgos   |
| Fuente y año                       | Procedimiento interno, 2025                 |
| Tipo de documento                  | Procedimiento                               |
| Idioma original                    | Español                                     |
| Archivo en la base de conocimiento | PRO\_014\_sellado.md                        |
| Responsable de la ficha            | Lucía Ferrández Ortega                      |
| Fecha de la ficha                  | 14/11/2026                                  |
| Versión                            | [1.0]                                       |

### 2. Clasificación (etiquetas para el RAG)

| Campo                                          | A rellenar                                                        |
|------------------------------------------------|-------------------------------------------------------------------|
| Tema principal                                 | Control del sellado de bolsas en envasado                         |
| Etiquetas (5 a 8)                              | sellado, mordaza, temperatura, presión, fugas, sellado.           |
| Fase de resolución de problemas a la que ayuda | Analizar causas y proponer contramedidas                          |
| Nivel de profundidad                           | Intermedio                                                        |
| Sector o contexto de planta                    | Alimentación                                                      |

### 3. Qué contiene

Resume el contenido en pocas líneas y describe su estructura (secciones, pasos, tablas, gráficos, casos). Indica ideas clave y vocabulario propio que el chatbot deba usar.

Procedimiento que fija cómo comprobar el sellado de las bolsas al inicio de cada turno y qué hacer cuando una prueba de fugas falla.

**Estructura o apartados principales:**

1. Alcance: selladoras de las líneas 1 a 4.
2. Comprobación de arranque: temperatura de mordaza, presión y tiempo de sellado,
anotados en el registro del turno.
3. Prueba de fugas: muestra de cinco bolsas por hora.

**Ideas clave:**

- La temperatura de la mordaza se comprueba con termómetro de contacto, no con el display.
- Una bolsa con fuga detiene la línea hasta repetir la prueba.

**Vocabulario propio que el chatbot debe usar:**

- **Mordaza:** pieza caliente que cierra la bolsa.
- **Ventana de sellado**: rango de temperatura, presión y tiempo en el que el sellado es bueno.
- Prueba de fugas: inmersión de la bolsa en agua para ver burbujas.

### 4. Por qué es importante (visión de consultor experto)

Explica qué aporta este documento que otros no aportan, qué errores típicos ayuda a evitar y qué valor tiene para quien resuelve problemas en planta. Escribe desde tu experiencia, no desde el resumen del texto.

1. Da el estándar con el que comparar: sin él no se sabe si el sellado ha empeorado.
2. Separa la comprobación de arranque de la prueba de fugas, que se confunden a menudo.

### 5. Cómo debe usarlo el chatbot

| Pregunta                                             | A rellenar                                                       |
|------------------------------------------------------|------------------------------------------------------------------|
| ¿En qué situaciones debe recuperar este documento?   | Bolsas mal selladas, fugas o rechazo por sellado.                |
| ¿Cómo debe aplicarlo en la conversación?             | Como estándar con el que comparar los datos del usuario.         |
| Preguntas guía que puede hacer al usuario            | ¿Se hizo la comprobación de arranque? ¿Qué temperatura marcaba?  |
| Errores típicos que debe detectar y señalar          | Fiarse del display de temperatura.                               |
| ¿Con qué otros documentos de la base se complementa? | No aplica                                                        |

### 6. Límites y precauciones

| Pregunta                                                          | A rellenar                                         |
|-------------------------------------------------------------------|----------------------------------------------------|
| ¿Qué partes son ilustrativas y no deben usarse como datos reales? | Los valores del ejemplo de registro.               |
| ¿Qué no cubre el documento?                                       | Las selladoras de la línea 5.                      |
| ¿Está desactualizado o es específico de un contexto?              | Específico de la planta de Burgos.                 |
| ¿Hay problemas en la conversión a markdown?                       | [imágenes, tablas o fórmulas que se hayan perdido] |
| ¿Hay restricciones de uso o derechos de autor?                    | Uso interno.                                       |
| ¿Contiene datos confidenciales?                                   | No                                                 |

### 7. Revisión

| Campo                           | A rellenar                                       |
|---------------------------------|--------------------------------------------------|
| Revisado por                    | Andrés Quintana Vidal                            |
| Fecha de revisión               | 20/11/2026                                       |
| Prueba con el chatbot realizada | [sí / no; 2 o 3 preguntas de prueba y resultado] |
| Observaciones                   |                                                  |
