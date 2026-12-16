# Tutor de cursos con IA: consumo de tokens, ahorros y comparativa de precios

15 de diciembre de 2026 · José Sánchez

## Resumen y conclusiones

Con tres optimizaciones, una sesión de prueba del tutor pasó de 49.123 a 18.858 tokens (−62 %), sin perder calidad en las respuestas. Con Claude Sonnet 5.5, una hora de estudio costaría entre 0,70 y 1,20 $; en modo coloquio con banco de preguntas, unos 0,06 $.

- **Lo caro no es la respuesta, es reenviar la conversación.** Gemini no guarda nada entre llamadas: cada llamada envía otra vez instrucciones, tools e historial. Una respuesta de 85 tokens llegó a costar 12.000.
- **Leer solo lo necesario es el mayor ahorro.** Resumir el PROGRESO.md y leer solo la semana en curso redujo el saludo inicial un 67 %.
- **Cada llamada extra cuesta más que la propia búsqueda.** Tres búsquedas seguidas costaron 20.930 tokens; una sola con todas las palabras, 9.611.
- **RAG con embeddings no compensa todavía.** El temario es pequeño (unos 7.000 tokens). La búsqueda por palabras basta para la tabla de correcciones.
- **El modelo elegido multiplica el coste por 40.** La misma sesión cuesta unos 0,10 $ con Sonnet 5.5 y 0,005 $ con Haiku 5.5.
- **El mayor salto vendría del modo coloquio.** Si el código elige y corrige las preguntas tipo test y el LLM solo conversa, el coste baja unas 15 veces.
- **Agentes solo donde hagan falta.** El coloquio no es un agente sino un flujo: el código decide los pasos y el LLM solo redacta. Un agente se reserva para lo que exige que el LLM decida (planificar, explicar, revisar entregables).
- **Dar el banco de preguntas al agente mejora la calidad, no el coste.** Con el banco como tools, el agente corrige exacto, pero solo ahorra un 15–25 %. El ahorro grande (×5 a ×15) llega con un flujo que use el banco y llame al agente solo para las dudas.
- **Ollama en local cuesta 0 $ por token, pero es lento en un M1 Pro con 16 GB.** Encaja en el modo coloquio (poco contexto, sin tools), no en el tutor agente.
- **Pagar por token en Hetzner es tan barato como Haiku.** Con un agente de mucho contexto, la API de Hetzner con GLM 5.3 Flash (~19 €/mes) y Haiku 5.5 (~14 $) cuestan unas 5 veces menos que Gemini 3.8 Flash (~108 $), que además duplica su precio en enero de 2027.
- **Un servidor con GPU propio solo compensa si se comparte.** Un Hetzner GEX44 (~184 €/mes) sale más barato que Sonnet 5.5 a partir de ~5 alumnos con tu ritmo; frente a Haiku 5.5, casi nunca.

## Dónde se gastan los tokens

El tutor es un agente: el LLM (Gemini) decide qué explicar y qué tool pedir; el agente (`modulo5_tutor/tutor.py`) pide permiso y envía la petición al servidor MCP del curso (`modulo5_tutor/curso_server.py`), que lee el temario, el PROGRESO.md y el registro de respuestas.

```
Alumno ──▶ tutor.py (agente) ──historial + tools──▶ Gemini (decide)
                 ▲                                      │ function_call
                 │◀───────── function_result ───────────┘
                 │
                 └──tools/call──▶ curso_server.py (MCP) ──▶ temario/ · PROGRESO.md · respuestas.db
```

Cada respuesta al alumno suele necesitar entre 1 y 4 llamadas al LLM, y cada llamada reenvía todo lo siguiente:

| Parte de cada llamada | Tamaño aproximado (tokens) | Qué la reduce |
| --- | --- | --- |
| Historial: mensajes, respuestas y resultados de tools | 3.000–15.000, y crece | Vaciar resultados ya usados; resumir la conversación |
| Instrucciones del tutor y declaración de las 10 tools | ~1.900 fijos | Solo el modo coloquio (sin tools) |
| PROGRESO.md | ~1.600 (resumen) | Leer solo el resumen |
| Temario leído | 600–2.000 | `ver_semana` y `buscar_en_temario` |
| Salida y pensamiento del modelo | 100–1.500 por llamada | Respuestas más cortas; modelo con menos razonamiento |

La salida se cobra entre 5 y 10 veces más cara por token, pero en el tutor es el 12 % del total: el 88 % restante es entrada.

## Optimizaciones aplicadas y su efecto

Todas las cifras son de pruebas reales con Gemini en el curso MSP (15 de diciembre de 2026). La primera tabla compara la misma conversación de dos mensajes (saludo y «¿Qué significa NXDOMAIN?») antes y después de las dos primeras optimizaciones.

| Medida | Antes (tokens) | Después (tokens) | Ahorro |
| --- | --- | --- | --- |
| Saludo inicial | 36.836 | 12.213 | −67 % |
| Pregunta sobre NXDOMAIN | 12.287 | 6.645 | −46 % |
| Llamadas al LLM | 6 | 4 | −2 |
| Total de la sesión | 49.123 | 18.858 | −62 % |

| Optimización | Qué hace | Efecto medido |
| --- | --- | --- |
| Resumen de PROGRESO.md | Devuelve estado, perfil, hitos semanales, puntos débiles y pendientes abiertos; deja fuera el registro de sesiones y las tareas cerradas | 5.600 caracteres en vez de 9.200 (−38 %) |
| Tool `ver_semana` | Devuelve solo la fila de la semana y los vídeos de su fase | ~1.800 caracteres en vez de ~12.000 al saludar |
| Resumen de la conversación | Al pasar de 15.000 tokens, sustituye la parte antigua por un resumen; conserva el último intercambio | Entrada de 6.607 a 2.402 tokens; recordó una respuesta ya resumida |
| Vaciar resultados de tools ya usados | Sustituye los resultados grandes de turnos anteriores por una nota corta | Primera llamada tras el saludo de 5.694 a 4.185 tokens (−27 %) |
| Tool `buscar_en_temario` | Búsqueda por palabras (tipo BM25) en temario y PROGRESO.md; devuelve solo las líneas relevantes | Corrección con C-01 y C-04 en 9.611 tokens (con tres búsquedas seguidas, 20.930) |

Una sola prueba varía mucho según lo que decida el modelo: en una repetición listó archivos sin necesidad y gastó unos 6.000 tokens más. Las instrucciones ya lo prohíben al saludar.

## Comparativa de precios en Claude

Precios por millón de tokens de la API de Anthropic (tabla de modelos de la documentación oficial, datos del 3 de noviembre de 2026). Supuesto de reparto: 88 % entrada y 12 % salida más pensamiento, como en las sesiones medidas.

| Modelo | Entrada / salida ($ por millón) | 3 preguntas (35.465 tokens) | Por pregunta | 1 hora | Mes (8–10 h/semana) |
| --- | --- | --- | --- | --- | --- |
| Claude Fable 5.2 | 8 / 40 | 0,42 $ | ~0,14 $ | 2,80–4,80 $ | ~140 $ |
| Claude Opus 5.5 | 4 / 20 | 0,21 $ | ~0,07 $ | 1,40–2,40 $ | ~70 $ |
| Claude Sonnet 5.5 | 2 / 10 | 0,10 $ | ~0,035 $ | 0,70–1,20 $ | ~35 $ |
| Claude Haiku 5.5 | 0,10 / 0,50 | 0,005 $ | ~0,002 $ | 0,04–0,06 $ | ~2 $ |

- **1 hora** = 25–30 mensajes, 250.000–450.000 tokens de entrada y 20.000–30.000 de salida.
- **Mes** = unos 12 millones de tokens (unas 1.000 preguntas).
- **Con caché** (en Claude hay que activarla con `cache_control`), la parte de entrada repetida se cobra a 0,20 $ por millón en Opus 5.5 y 0,10 $ en Sonnet 5.5: las cifras bajan un 20–40 %.
- **Uso recomendado:** Sonnet 5.5 para el día a día y la revisión de entregables; Haiku 5.5 para exámenes tipo test; Opus 5.5 o Fable 5.2 solo para revisiones exigentes.

## Modo coloquio frente al tutor agente

En modo coloquio las preguntas, respuestas y apartados están ya escritos en un banco (un JSON por tema). El código elige la pregunta, la corrige y la guarda; el LLM solo interviene para explicar un fallo o conversar, con un contexto mínimo y sin tools.

| Situación | Tutor agente (tokens) | Modo coloquio (tokens) |
| --- | --- | --- |
| Pregunta tipo test acertada | ~12.000 | 0 |
| Fallo con explicación | ~12.000 | ~1.500 (0 si el banco trae la explicación) |
| Charla libre sobre el tema | 6.000–12.000 | 1.500–2.500 |
| Una hora (25 preguntas, ~10 charlas) | ~300.000 | ~20.000 |
| Una hora con Sonnet 5.5 | ~1 $ | ~0,06 $ |
| Una hora con Haiku 5.5 | ~0,05 $ | ~0,003 $ |

| | Tutor agente | Modo coloquio |
| --- | --- | --- |
| Quién decide | El LLM | El código |
| Corrección de tipo test | El LLM (puede fallar) | Un `if` (exacta) |
| Preparación | Ninguna | Escribir el banco (se puede generar una vez con un LLM y revisarlo) |
| Sirve para | Planificar la sesión, explicar teoría nueva, revisar entregables, anotar el progreso | Repaso diario, práctica de examen, charla sobre los fallos |
| Modelo mínimo | Sonnet 5.5 o equivalente | Haiku 5.5 o un modelo local |

## Agente o flujo: poner agentes solo donde hagan falta

El modo coloquio **no es un agente**: es un flujo de trabajo. La diferencia está en quién decide el siguiente paso.

- **Agente:** el LLM decide los pasos. Elige qué tool llamar, cuándo y cuándo ha terminado, dentro de un bucle.
- **Flujo:** el código decide los pasos. El LLM solo escribe un texto cuando el código se lo pide, normalmente en una llamada sin tools.

| Nivel | Quién decide el siguiente paso | Ejemplo en este proyecto |
| --- | --- | --- |
| Una llamada al LLM | El código | «Explícame por qué fallé esta pregunta» |
| Flujo de trabajo | El código, con llamadas al LLM en pasos fijos | Modo coloquio: pregunta → corrige → si falla, el LLM explica |
| Agente | El LLM, en bucle, con tools | El tutor actual y el agente de compras de TiendaBIZ |
| Varios agentes | Un LLM orquestador que reparte el trabajo | Módulo 7 del curso (tutor + examinador + secretario) |

| | Agente | Flujo |
| --- | --- | --- |
| Coste | Alto: varias llamadas por turno, tools e historial | Bajo: una llamada pequeña cuando hace falta |
| Previsible | No: puede dar pasos de más (como `listar_archivos` al saludar) | Sí: siempre hace lo mismo |
| Tests | Difíciles: dependen de lo que decida el LLM | Fáciles: la lógica es código |
| Flexibilidad | Alta: se adapta a lo que se pida | Baja: solo hace lo programado |
| Modelo necesario | Bueno (Sonnet 5.5) para usar bien las tools | Vale uno pequeño (Haiku 5.5 u Ollama 8B) |

**Regla práctica:** usar un agente solo donde haga falta que el LLM decida, y un flujo para todo lo que se pueda escribir como pasos fijos. Antes de convertir una tarea en agente, comprobar cuatro cosas:

1. **Complejidad:** ¿son varios pasos difíciles de prever de antemano?
2. **Valor:** ¿el resultado justifica más coste y más espera?
3. **Viabilidad:** ¿el modelo hace bien ese tipo de tarea?
4. **Coste del error:** ¿se pueden detectar y corregir los fallos (tests, revisión, permiso humano)?

Si alguna respuesta es «no», mejor un flujo o una sola llamada.

**Aplicado al tutor:**

| Tarea | Agente o flujo | Por qué |
| --- | --- | --- |
| Planificar la sesión según `PROGRESO.md` | Agente | Hay que decidir qué toca y qué leer |
| Explicar teoría nueva | Agente o una llamada | Necesita buscar en el temario según la duda |
| Revisar un entregable | Agente | Decide qué archivos leer y qué correcciones aplicar |
| Anotar el progreso | Agente, con permiso humano | Escribe en un archivo del alumno |
| Preguntas tipo test y su corrección | Flujo | La respuesta correcta ya está en el banco |
| Explicar un fallo | Una llamada, sin tools | Todo el contexto (pregunta, respuesta y apartado) lo pone el código |

Lo mismo vale para un producto para terceros: lo habitual es un flujo fijo con un agente solo en el punto que de verdad necesita decidir. Sale más barato, más rápido y más fácil de probar y de vender con garantías.

## Banco de preguntas: con agente, sin agente o mixto

Tener las preguntas, las respuestas y los apartados ya escritos no obliga a quitar el agente. Hay cuatro formas de usar el banco:

- **A. Agente sin banco** (el tutor actual): el LLM se inventa la pregunta, la corrige y la guarda.
- **B. Agente con banco:** el agente tiene tools nuevas, como `siguiente_pregunta(tema)` y `corregir(id, respuesta)`, que leen el banco. El LLM sigue en el bucle y decide cuándo usarlas, pero ya no inventa ni corrige de memoria.
- **C. Flujo con banco** (modo coloquio): el código pregunta, corrige y guarda. El LLM solo explica un fallo o charla, en una llamada sin tools.
- **D. Mixto:** el flujo con banco lleva la práctica, y cuando el alumno escribe algo que no es una respuesta (una duda, «no lo entiendo», un tema nuevo), el código pasa ese mensaje al agente con un contexto pequeño.

| | A. Agente sin banco | B. Agente con banco | C. Flujo con banco | D. Mixto |
| --- | --- | --- | --- | --- |
| Pregunta tipo test | ~12.000 tokens | ~7.000–9.000 | 0 | 0 |
| Fallo con explicación | ~12.000 | ~7.000–9.000 | ~1.500 (0 si el banco la trae) | ~1.500 (0 si el banco la trae) |
| Duda libre | 6.000–12.000 | 6.000–12.000 | 1.500–2.500, sin tools | ~5.000, con agente y tools |
| Una hora (25 preguntas, ~10 dudas) | ~300.000 | ~220.000–260.000 | ~20.000 | ~50.000 |
| Una hora con Sonnet 5.5 | ~1 $ | ~0,75–0,85 $ | ~0,06 $ | ~0,15 $ |
| Una hora con Haiku 5.5 | ~0,05 $ | ~0,04 $ | ~0,003 $ | ~0,008 $ |
| Corrección | El LLM (puede fallar) | Exacta (la hace la tool) | Exacta (un `if`) | Exacta |
| Elige la siguiente pregunta | El LLM, según tus fallos | El LLM, según tus fallos | El código (orden o reglas fijas) | El código |
| Responde dudas fuera del banco | Sí | Sí | Solo con lo que trae el banco y el apartado | Sí, con el agente |
| Previsible y fácil de probar | No | A medias | Sí | Sí en la práctica; no en las dudas |

**Lo importante:** dar el banco al agente (B) **mejora mucho la calidad** (preguntas revisadas, corrección exacta, el mismo nivel siempre), pero **ahorra poco**, un 15–25 %. El coste de un agente no está en inventar la pregunta, sino en que cada llamada reenvía instrucciones, tools e historial, y cada turno sigue necesitando 2 o 3 llamadas. El gran ahorro solo llega cuando el LLM sale del bucle (C y D).

**Cuándo usar cada una:**
- **A:** sesiones de teoría nueva, revisión de entregables y temas sin banco todavía.
- **B:** cuando se quiere que el tutor adapte el examen a los fallos (repetir lo flojo, saltar lo dominado) y el coste no preocupa.
- **C:** repaso rápido y práctica de examen, al mínimo coste.
- **D:** el equilibrio recomendado para el día a día y para un producto para terceros: casi el coste de C, con la flexibilidad del agente solo cuando el alumno la necesita.

Las cifras de B, C y D son estimaciones a partir de las sesiones medidas con A; no se han medido, porque B, C y D aún no existen.

## Ollama en local: pros, contras y lentitud

Ollama ejecuta modelos abiertos en el propio Mac: no hay coste por token ni datos que salgan del equipo, pero la velocidad y la calidad dependen del hardware. En un MacBook Pro M1 Pro con 16 GB caben modelos de hasta unos 8.000 millones de parámetros (8B) con comodidad; uno de 14B ya va justo de memoria.

Velocidades aproximadas para ese equipo (no medidas: Ollama no está instalado; varían con el modelo y la cuantización):

| Modelo (cuantizado Q4) | Memoria aprox. | Lectura del contexto | Escritura de la respuesta |
| --- | --- | --- | --- |
| 3B | ~2–3 GB | ~800–1.200 tokens/s | ~45–60 tokens/s |
| 8B | ~5–6 GB | ~300–500 tokens/s | ~25–35 tokens/s |
| 14B | ~9–10 GB | ~150–250 tokens/s | ~12–18 tokens/s |

Qué supone en espera para el alumno, con un modelo de 8B:

| Situación | Contexto | Respuesta | Espera aprox. con Ollama 8B |
| --- | --- | --- | --- |
| Saludo del tutor agente (3–4 llamadas con tools) | 5.000–6.000 tokens por llamada | ~800 tokens | 45–90 s |
| Turno de examen del tutor agente (2 llamadas) | 6.000–15.000 tokens | ~300 tokens | 20–60 s |
| Turno del modo coloquio (1 llamada, sin tools) | ~1.500 tokens | ~200 tokens | 8–12 s |

Ollama reutiliza la parte del contexto que no cambia entre llamadas seguidas (caché del prefijo), así que las esperas reales del tutor agente pueden ser algo menores. Aun así, cada turno con varias llamadas se nota.

| | Ollama en local | Gemini o Claude en la nube |
| --- | --- | --- |
| Coste por token | 0 $ (solo electricidad) | Según modelo: de ~0,005 $ a 0,42 $ por 3 preguntas en Claude |
| Privacidad | Nada sale del Mac: PROGRESO.md, entregables y datos de red se quedan en local | El contexto se envía al proveedor en cada llamada |
| Velocidad | 8–90 s por turno según el modo | Pocos segundos por llamada |
| Calidad de las correcciones | Menor en modelos de 3B–8B; más errores al seguir instrucciones largas en español | Alta, sobre todo en revisión sénior de entregables |
| Uso de tools (tutor agente) | Poco fiable en modelos pequeños: elige mal la tool o los argumentos | Fiable |
| Riesgo de inventar | Mayor (enlaces de vídeos, datos de la tabla de correcciones) | Menor |
| Contexto | Hay que subir num_ctx: el valor por defecto de Ollama es corto y recorta el historial sin avisar; más contexto = más memoria y más lento | 1M de tokens en los modelos actuales |
| Sin conexión | Funciona | No funciona |
| Límites de uso | Ninguno | Límites por minuto (errores 429) |
| Recursos del Mac | Ocupa 5–10 GB de RAM, calienta y gasta batería; compite con Docker y VS Code | Ninguno |
| Cambio de código | Hace falta: Ollama usa otra API (nativa /api/chat o compatible con OpenAI), no la de Gemini | Ninguno con Gemini; adaptar llamar_modelo para Claude |

Dónde encaja Ollama en este proyecto:

| Uso | ¿Ollama? | Motivo |
| --- | --- | --- |
| Tutor agente (plan, teoría, entregables) | No | Contexto grande, varias llamadas por turno y uso de tools: lento y poco fiable |
| Modo coloquio | Sí, con un modelo de 8B | Contexto pequeño y una llamada por turno: unos 10 s de espera y coste 0 |
| Generar el banco de preguntas | Mejor en la nube | Se hace una vez y la calidad importa más que el coste |
| Embeddings para RAG | Sí | nomic-embed-text o mxbai-embed-large son rápidos en local (llama3.2 es un modelo de chat, no de embeddings) |
| Experimentar y probar prompts | Sí | Pruebas repetitivas sin gastar; validar después con el modelo de la nube |

## APIs de pago por token: Hetzner, Gemini y Claude

Para un agente con mucho contexto, la API de inferencia de Hetzner con GLM 5.3 Flash y Claude Haiku 5.5 cuestan unos 15–20 $ al mes. Gemini 3.8 Flash, el modelo que usa ahora el proyecto, cuesta unas 5 veces más, y su precio se duplica el 1 de enero de 2027.

La [AI Inference API de Hetzner](https://www.hetzner.com/ai/inference-api/) ofrece modelos abiertos (por ejemplo, GLM) en servidores de Hetzner en Europa. Se paga por token, como con Gemini o Claude, y no hay que montar ningún servidor. Es distinto del GEX44 de la sección siguiente, que cuesta lo mismo cada mes aunque no se use.

Escenario de su calculadora, aplicado a todos los modelos: un agente de 12 pasos por tarea y 2.000 tareas al mes. Cada tarea procesa 227.400 tokens de entrada y 4.560 de salida, porque el contexto crece en cada paso. Al mes salen 58,8 M tokens de entrada sin caché, 396 M de entrada cacheada (un 87 %) y 9,12 M de salida.

| Modelo | Entrada / cacheada / salida (por millón) | Coste al mes |
| --- | --- | --- |
| Claude Haiku 5.5 | 0,10 $ / ~0,01 $ (supuesto) / 0,50 $ | ~14 $ |
| Hetzner GLM 5.3 Flash | 0,10 € / 0,025 € / 0,40 € | 19,43 € (~21 $) |
| Gemini 3.8 Flash, hasta el 31/12/2026 | 0,75 $ / 0,075 $ / 3,75 $ | ~108 $ |
| Gemini 3.8 Flash, desde el 1/1/2027 | 1,50 $ / 0,15 $ / 7,50 $ | ~216 $ |
| Claude Sonnet 5.5 | 2 $ / 0,10 $ / 10 $ | ~248 $ |
| Claude Opus 5.5 | 4 $ / 0,20 $ / 20 $ | ~497 $ |
| Claude Fable 5.2 | 8 $ / 0,20 $ / 40 $ | ~914 $ |

Desglose de Hetzner, para comprobar la cuenta: 58,8 × 0,10 + 396 × 0,025 + 9,12 × 0,40 = 5,88 + 9,90 + 3,65 = 19,43 €. Sin caché saldría a 49,13 €, así que la caché ahorra 29,70 €.

- **En un agente, lo caro es la entrada, no la salida.** Cada paso reenvía todo el historial, así que entra unas 50 veces más de lo que sale.
- **La caché decide la factura.** Sin ella, el mismo escenario cuesta unas 2,5 veces más.
- **El número de pasos pesa más que el número de tareas.** Como cada paso reenvía todo el contexto, la entrada total crece más o menos con el cuadrado de los pasos.
- **Barato no es igual de capaz.** GLM 5.3 Flash y Haiku 5.5 son modelos pequeños. Antes de cambiar de modelo, hay que probar con preguntas reales del tutor.
- **Hetzner tiene los datos en la UE.** Cuenta si importa el RGPD.
- **Las cifras son aproximadas.** En Claude, la primera escritura en caché se cobra un 25 % más. En Gemini y Claude, los tokens de razonamiento se cobran como salida, así que la salida real puede ser mayor. El precio de la entrada cacheada de Haiku 5.5 es un supuesto: la décima parte de su precio de entrada.

## Servidores para Ollama: precios y cuándo compensan

Un servidor con GPU solo compensa frente a la API cuando varios alumnos comparten la misma máquina. Frente a Claude Sonnet 5.5 en modo agente, un Hetzner GEX44 (unos 184 € al mes) se paga a partir de unas 200 horas de sesión al mes, unos 5 alumnos con tu ritmo; frente a Claude Haiku 5.5, prácticamente nunca.

Precios y velocidades aproximados, según búsquedas de diciembre de 2026 (las fuentes no coinciden del todo: comprobar en la web de cada proveedor antes de contratar). Conversión supuesta: 1 € ≈ 1,1 $.

| Opción | GPU (memoria) | Precio | Cobro | Velocidad, 1 usuario (Llama 3.1 8B) | Usuarios simultáneos (8B) |
| --- | --- | --- | --- | --- | --- |
| Tu Mac (M1 Pro) | Integrada (16 GB compartidos) | 0 € | Ya lo tienes | ~25–35 tokens/s | 1 |
| RunPod L4 | L4 (24 GB) | ~0,69 $/h | Por segundo, solo encendido | ~51 tokens/s | Sin medir |
| AWS g6.xlarge | L4 (24 GB) | ~0,80 $/h (~588 $/mes encendido siempre) | Por hora | ~51 tokens/s | Sin medir |
| RunPod RTX 4090 | RTX 4090 (24 GB) | ~0,89 $/h | Por segundo, solo encendido | 38–120 tokens/s (pruebas dispares) | Sin medir |
| Hetzner GEX44 | RTX 4000 SFF Ada (20 GB) | 184 €/mes + 79 € de alta (alguna fuente de 2026 da ~234 €) | Mensual fijo | ~63–65 tokens/s | ~15 (16 en paralelo, 13–30 tokens/s cada uno) |
| Hetzner con RTX PRO 6000 | RTX PRO 6000 Blackwell (96 GB) | ~889 €/mes | Mensual fijo | Sin medir | Decenas con vLLM; admite modelos de 30–70B |

Ollama atiende una petición cada vez salvo que se suba OLLAMA_NUM_PARALLEL, y cada hueco en paralelo consume memoria de la GPU. En una prueba con muchas peticiones a la vez, Ollama apenas aumentó su rendimiento total, mientras vLLM lo multiplicó; para muchos usuarios conviene vLLM.

### Punto de equilibrio: horas de sesión al mes

Horas de sesión al mes a partir de las cuales el servidor fijo sale más barato que pagar la API. Coste de la API por hora de sesión: Sonnet 5.5 agente ~1 $, Haiku 5.5 agente ~0,05 $, Sonnet 5.5 coloquio ~0,06 $, Haiku 5.5 coloquio ~0,003 $. Un alumno con tu ritmo = unas 40 horas al mes.

| Servidor (coste mensual) | Frente a Sonnet agente | Frente a Haiku agente | Frente a Sonnet coloquio | Frente a Haiku coloquio |
| --- | --- | --- | --- | --- |
| Hetzner GEX44 (~200 $) | 200 h (~5 alumnos) | 4.000 h (~100 alumnos) | 3.300 h (~83 alumnos) | 67.000 h: inalcanzable |
| AWS L4 encendido siempre (~588 $) | 590 h (~15 alumnos) | 11.800 h: inalcanzable | 9.800 h: inalcanzable | Inalcanzable |
| Hetzner RTX PRO 6000 (~980 $) | 980 h (~25 alumnos) | 19.600 h (~490 alumnos) | 16.300 h (~410 alumnos) | Inalcanzable |

Capacidad orientativa del GEX44: ~15 usuarios a la vez × 10 horas al día × 30 días ≈ 4.500 horas de sesión al mes. Por eso, frente a Haiku solo compensaría con el servidor casi lleno todo el día.

Con GPU por horas (RunPod), el servidor solo cuesta mientras está encendido, y compensa cuando en esa misma hora hay varios alumnos a la vez:

| GPU por horas | Frente a Sonnet agente | Frente a Haiku agente | Frente a Sonnet coloquio |
| --- | --- | --- | --- |
| RunPod RTX 4090 (~0,89 $/h) | 1 alumno a la vez | ~18 a la vez | ~15 a la vez |
| RunPod L4 (~0,69 $/h) | 1 alumno a la vez | ~14 a la vez | ~12 a la vez |

### Cuándo compensa cada opción

- **Solo para ti (~40 h/mes):** ningún servidor. Tu Mac es gratis para el modo coloquio, y la API cuesta ~2 $/mes con Haiku 5.5 o ~40 $/mes con Sonnet 5.5 en modo agente. Una RTX 4090 por horas costaría ~36 $/mes, igual que Sonnet pero con un modelo peor.
- **Ofrecer el tutor a 5–15 alumnos:** el GEX44 compensa frente a Sonnet 5.5 si la calidad de un modelo de 8B es suficiente, que en revisión de entregables no lo es. Frente a Haiku 5.5 no compensa.
- **Servidor caro (RTX PRO 6000, ~889 €/mes):** compensa cuando hacen falta modelos más grandes (30–70B) en servidores propios por privacidad o RGPD y hay más de ~1.000 horas de sesión al mes (~25 alumnos) que de otro modo irían a Sonnet.
- **Modo coloquio:** la API es tan barata que ningún servidor compensa; solo se justifica por privacidad o por trabajar sin conexión.

La comparación justa de un modelo de 8B es con Haiku 5.5, no con Sonnet 5.5: el ahorro frente a Sonnet supone aceptar correcciones de menor calidad.

Costes que no aparecen en el precio: administración y actualizaciones del servidor, monitorización, copias de seguridad y seguridad (MFA, mínimo privilegio y auditoría, corrección C-21 del curso MSP). A favor de Hetzner: centros de datos en la UE, útil para el RGPD con datos de alumnos o clientes.

## Recomendaciones y siguientes pasos

1. **Agentes solo donde hagan falta:** flujo de código para lo que se pueda escribir como pasos fijos (preguntas tipo test, correcciones, guardar) y agente solo para planificar, explicar y revisar entregables.
2. **Combinar los dos modos:** tutor agente una vez por sesión (plan, teoría, entregables, progreso) y modo coloquio para el repaso diario.
3. **Bajar el umbral del resumen a 8.000 tokens** en sesiones largas (`TUTOR_UMBRAL_TOKENS=8000`): unos 40 % menos de entrada, a cambio de resumir más a menudo.
4. **Guardar el consumo de cada sesión** en un `consumo.csv` (fecha, mensajes, llamadas y tokens) para medir el coste real por semana.
5. **Pasar a RAG con embeddings** cuando el material crezca: apuntes, entregables, fases F2–F7 o transcripciones de vídeos.
6. **Activar la caché** si se migra el tutor a Claude: marcar con `cache_control` las instrucciones y la declaración de tools, que no cambian.
7. **Probar Ollama en el modo coloquio** con un modelo de 8B: instalarlo, medir la espera real por turno y comparar las explicaciones con las de Gemini antes de decidir.

## Supuestos y limitaciones

- Las cifras de tokens son de pruebas reales con `gemini-3.8-flash`; los costes en Claude son estimaciones aplicando sus precios a esos tokens.
- Claude cuenta los tokens de otra forma: el mismo texto no da exactamente las mismas cifras.
- Claude podría decidir otras llamadas a tools (más o menos), lo que cambia el coste real.
- Las cifras de 1 hora y de 1 mes son extrapolaciones; la medida real sale de la línea `📊 Consumo de la sesión` al cerrar el tutor.
- Los precios de Gemini 3.8 Flash vienen de webs de terceros (diciembre de 2026), no de la página oficial de Google; hay que comprobarlos antes de decidir. El coste real se ve en el panel de uso de Google AI Studio.
- Los precios de Claude son los de la API de Anthropic a 3 de noviembre de 2026; conviene comprobarlos en la documentación oficial antes de decidir.
- Las velocidades y esperas de Ollama son aproximadas y no están medidas en este Mac; cambian con el modelo, la cuantización, num_ctx y lo que esté abierto a la vez.

## Fuentes

Precios y velocidades de servidores consultados mediante búsqueda web en diciembre de 2026; son aproximados y conviene comprobarlos en la web de cada proveedor.

- [Hetzner: nuevo servidor GPU GEX44 (nota de prensa)](https://www.hetzner.com/pressroom/new-gpu-server/)
- [Hetzner GEX44 a 184 €/mes: punto de equilibrio frente a alquilar A10/L4](https://bex.co/blog/2026/07/13/hetzner-gex44-gpu-pricing-break-even)
- [Hetzner RTX PRO 6000 a 889 €: coste real de la inferencia propia](https://bex.co/blog/2026/08/16/hetzner-rtx-pro-6000-blackwell-self-hosting-ai-inference-cost)
- [Precios de RunPod por hora (diciembre de 2026)](https://gpuperhour.com/providers/runpod)
- [AWS g6.xlarge: precio bajo demanda](https://www.doit.com/compute/compute/aws/us-east-1/g6.xlarge)
- [Tokens por segundo en RTX 4000 Ada y L4 con Ollama](https://nocthost.com/gpu-llm-speed)
- [Ollama frente a vLLM y llama.cpp: rendimiento con peticiones simultáneas](https://computingforgeeks.com/ollama-vs-vllm-vs-llama-cpp/)
- [Ollama en RTX 4090: benchmarks](https://markaicode.com/benchmarks/ollama-local-ai-benchmark/)
- [Hetzner AI Inference API: calculadora de costes](https://www.hetzner.com/ai/inference-api/#calculator)
- [Precios oficiales de Gemini (Google)](https://ai.google.dev/pricing)
- [Apidog: precios de Gemini 3.8 Flash](https://apidog.com/blog/gemini-3-8-flash-pricing/)
- [eesel.ai: precios de Gemini 3.8 Flash](https://eesel.ai/blog/gemini-3-8-flash-pricing)
- [Tech Insider: precios de lanzamiento de Gemini 3.8 Flash](https://tech-insider.org/gemini-3-8-flash-launch-pricing-2026/)
- [Developers Digest: Gemini 3.8 Flash](https://www.developersdigest.tech/models/gemini-3-8-flash)
