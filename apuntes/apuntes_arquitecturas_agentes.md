# Apuntes · Arquitecturas de agentes de IA

> Curso Agentes · Sesión 2 (Sem. 1 · L) · 3 nov 2026
> Contexto: complemento del vídeo *The Agent Loop* (The Curious Architect)

---

## 0. La base: el bucle del agente

- Todo agente repite el mismo ciclo: **pensar → actuar → observar**.
- El modelo **no ejecuta nada**: solo pide «llama a X con estos argumentos». **Mi código** ejecuta la función y le devuelve el resultado.
- El modelo **no tiene memoria propia**: solo sabe lo que hay en el historial que le reenvío. Por eso el JSON enviado **crece en cada vuelta**.
- El bucle termina cuando el modelo ya no pide funciones (devuelve texto) o al llegar a `max_pasos`.

| Vuelta | Envío | Gemini devuelve | Mi código hace |
|---|---|---|---|
| 1 | Pregunta + declaración de la tool | `function_call` (con `id`) | Ejecuta `buscar_producto` |
| 2 | Todo lo anterior + steps del modelo + `function_result` (`call_id` = `id`) | `output_text` | Fin |

---

## 1. Patrones de un solo agente

| Arquitectura | Cómo funciona | Cuándo usarla | Uso |
|---|---|---|---|
| **ReAct / bucle de tool calling** | Piensa → llama a una tool → observa → repite | Tareas cortas con pocas tools | ⭐ La base de todo; integrado en las APIs |
| **Plan-and-Execute** | Primero un plan completo, después lo ejecuta paso a paso (a veces con un modelo más barato) | Tareas largas y previsibles | Muy usado; ahorra coste |
| **Reflexión / evaluador-optimizador** | Un paso genera y otro critica y pide correcciones, en bucle | Cuando la calidad importa (código, textos) | Complemento habitual |
| **Router** | Clasifica la petición y la manda al flujo o agente adecuado | Atención al cliente, muchos temas | Muy usado en producción |
| **CodeAct** | El modelo escribe código que se ejecuta en un sandbox, en lugar de JSON | Análisis de datos, muchas tools | En crecimiento |

---

## 2. Patrones multiagente (semana 8)

| Arquitectura | Cómo funciona |
|---|---|
| **Supervisor / orquestador-workers** | Un agente planifica y reparte el trabajo entre subagentes especializados. ⭐ El más usado. Es el de TiendaBIZ: buscador → comparador → aprobación → comprador |
| **Pipeline (secuencial)** | La salida de un agente es la entrada del siguiente |
| **Paralelo (fan-out / fan-in)** | Varios agentes trabajan a la vez y otro junta los resultados |
| **Handoff** | Un agente pasa la conversación completa a otro (ventas → soporte) |
| **Jerárquica** | Supervisores de supervisores; solo para sistemas grandes |

---

## 3. Tendencias recientes (2025–2026)

- **Deep agents / agentes de horizonte largo**: bucle ReAct + plan explícito (lista de tareas) + subagentes con su propio contexto limpio + memoria en ficheros. Así funcionan Claude Code y los agentes de investigación.
- **Protocolos en lugar de integraciones a medida**:
  - **MCP** = agente ↔ tools (semanas 3–5)
  - **A2A** = agente ↔ agente (semana 8)
- **Human-in-the-loop como pieza de diseño**: pausa con aprobación humana (`interrupt`) antes de cualquier acción crítica, como pagar.

---

## 4. Regla para proponérselo a un cliente

1. **Empezar por lo más simple**: un solo agente con buenas tools, o un flujo fijo si la tarea es predecible.
2. Pasar a varios agentes **solo si hay un motivo claro**: contexto que se llena, permisos distintos o trabajo en paralelo.
3. En TiendaBIZ el motivo es la **seguridad**: solo el agente comprador puede pagar (mínimo privilegio).

---

## 5. Pregunta para el quiz de S3

> ¿Con qué arquitectura se corresponde mi `agente_basico.py` y por qué?

_Mi respuesta:_

Es **ReAct** (Reason + Act) porque:

- **Piensa:** en cada vuelta llamo al modelo con todo el historial y él decide si necesita una tool.
- **Actúa:** si devuelve un `function_call`, mi código ejecuta `buscar_producto`.
- **Observa:** añado el `function_result` con el mismo `call_id` al historial.
- **Repite:** vuelvo a llamar al modelo hasta que ya no pide funciones (entonces devuelve `output_text`) o hasta que llego a `max_pasos`.

**No es Plan-and-Execute**, porque no hay un plan previo: el modelo decide paso a paso. **Tampoco es multiagente**: hay un solo modelo y no hay router, ni crítico, ni subagentes.

> **Notas de la revisión**
> 1. **Precisión del nombre:** se escribe **ReAct**. «React» es la librería de JavaScript. Los nombres importan: en una spec, Claude en VS Code copiaría «React» tal cual.
> 2. **El porqué se apoya en el código, no en la definición:** hay que decir qué partes de `agente_basico.py` demuestran el patrón.
> 3. **Lo que más puntúa es descartar las alternativas**, porque demuestra que distingo las arquitecturas y no solo me sé una.

---

## Fuentes

- [Agent architecture patterns 2026 – FutureAGI](https://futureagi.com/blog/agent-architecture-patterns-2026/)
- [LLM agent architectures: core components – FutureAGI](https://futureagi.com/blog/llm-agent-architectures-core-components/)
- [AI Agent Patterns — The 9-Tool Toolbox](https://innamul.substack.com/p/ai-agent-patterns-the-9-tool-toolbox)
- [AI agent design patterns 2026 – AIAgentRank](https://aiagentrank.io/blog/ai-agent-design-patterns-2026)
- [AI agent architecture – systemprompt.io](https://systemprompt.io/guides/ai-agent-architecture)
- [The Agent Loop – vídeo de la sesión](https://www.youtube.com/watch?v=OIOHOefgNT4)
