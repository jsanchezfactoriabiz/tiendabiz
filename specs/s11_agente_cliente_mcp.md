# Spec S11 · Mi agente (modelo Gemini) como cliente MCP de TiendaBIZ (para Claude en VS Code)

> Especificación modelo entregada el lun 14 dic 2026 (S11, adelantada; prevista mar 22 dic). **Huecos rellenados el 14 dic** con las respuestas del alumno (A/B/C): H1 → B ✅ · H2 → B ✅ · H3 → C ❌ → B (H3 bis ✅) · H4 → B ✅ (refinado por el profesor: lista de las que NO piden permiso) · H5 → B ✅.
> Verificado el 14 dic: SDK `mcp` 2.x → clase `Client` (`from mcp import Client`), que acepta `StdioServerParameters` para lanzar un servidor local por `stdio`; el ciclo de vida es `async with` (sin `initialize()` a mano); `list_tools()` → `.tools` con `name`, `description`, `input_schema`; `call_tool(name, arguments)` → `content`, `structured_content`, `is_error` (snake_case).
> Copia el bloque entero en Claude en VS Code (carpeta `tiendabiz` abierta, venv activo). Guárdalo también en `specs/s11_agente_cliente_mcp.md` de tu repositorio.

```
Objetivo: un agente con el modelo Gemini que compra en TiendaBIZ usando SOLO las
tools que descubre en el servidor MCP (modulo3_mcp/server.py). Cero declaraciones
de tools escritas en el código del agente. server.py NO se toca (idea USB-C: el
mismo servidor que usa Claude Desktop).
No romper nada: pytest tests/ debe seguir con 16 passed.

Archivos nuevos:
- modulo4_cliente/__init__.py   (vacío)
- modulo4_cliente/agente_mcp.py

Stack:
- Python 3.12, python-dotenv.
- SDK mcp 2.x ya instalado: from mcp import Client, StdioServerParameters
  (comprobar el import exacto en el SDK instalado). NO usar ClientSession ni
  session.initialize() (forma antigua, anterior a la spec 2026-07-28).
  NO usar langchain-mcp-adapters.
- google-genai con la Interactions API (client.interactions.create), store=False.
  Modelo y clave como en modulo2_tools/agente_tools.py.
- Todo el agente es async (asyncio.run(main())).

PARTE A · Arrancar el servidor por stdio (H2: rutas absolutas, como en Claude Desktop)
- RAIZ = carpeta del proyecto, calculada desde este fichero:
    Path(__file__).resolve().parents[1]
  (así funciona lances el agente desde la carpeta que sea).
- StdioServerParameters con:
    command = RAIZ / ".venv" / "bin" / "python"   (ruta absoluta; si no existe,
              terminar con un mensaje claro que diga qué ruta falta)
    args    = ["-m", "modulo3_mcp.server"]
    env     = PYTHONPATH = RAIZ
              TIENDA_DB  = ruta absoluta de la BD (la del .env si es absoluta;
                           si no, RAIZ / "tienda.db")
  Comprobar en el SDK si env sustituye al entorno heredado; si lo sustituye,
  partir del entorno por defecto del SDK y añadir esas dos variables.
  NO pasar GEMINI_API_KEY al servidor: no la necesita (mínimo privilegio).
- Al arrancar, imprimir la ruta de TIENDA_DB que usará el servidor.
- El agente NO usa print para el protocolo: el stdio del servidor son tuberías
  propias del proceso hijo; la terminal del agente queda libre para la traza y
  para pedir permiso.

PARTE B · Descubrir las tools (H1: tools/list al arrancar)
- Dentro del async with Client(...): client.list_tools() -> lista de tools.
  NINGUNA tool escrita a mano en este fichero.
- Adaptador (una función pequeña), una declaración por tool MCP:
    tool.name         -> "name"
    tool.description  -> "description"
    tool.input_schema -> "parameters"   (tal cual, sin reescribirlo a mano)
    + "type": "function"
- Si el modelo responde 400 por alguna clave del esquema, imprimir la tool y la
  clave rechazada y eliminar SOLO esa clave en el adaptador (p. ej. "title").
  Nunca escribir esquemas a mano.

PARTE C · El bucle (el mismo que agente_tools.py, specs S2/S5)
- steps del modelo guardados tal cual (model_dump), call_id = id del
  function_call, max_pasos = 10, reintento único ante 429 tras 30 s, solo se
  captura google.genai.errors.APIError, comprobar la clave al arrancar.
- Al arrancar, carrito_id nuevo ("c-" + 8 hex) y el mismo prompt de sistema
  (system_instruction) de la S5, con el carrito_id real.
- Por cada function_call que pida el modelo:
    1. Permiso (PARTE D).
    2. Si hay permiso: result = await client.call_tool(name, arguments)
       <- el tools/call lo envía MI código, no el modelo.
    3. function_result:
         call_id  = id del function_call
         result   = los bloques de texto de result.content
                    ([{"type":"text","text": ...}])
         is_error = result.is_error  (solo si es true)

PARTE D · Permiso humano (H3, H4, H5)
- H3 · DÓNDE: en este código, entre recibir el function_call del modelo y enviar
  el tools/call. Ni en el prompt de sistema (no es seguridad) ni en el servidor
  (no tiene a quién preguntar y el mismo servidor lo usa Claude Desktop).
- H4 · CUÁLES (lista de permitidas, denegar por defecto):
    SIN_PERMISO = {"buscar_productos", "ver_producto", "ver_carrito"}
  Cualquier otra tool pide permiso, también una que el servidor añada mañana y
  este código no conozca. Comentar en el código que esta lista es una política
  de permisos (solo nombres), no una declaración de tools.
- Pregunta en la terminal del agente, mostrando nombre y argumentos:
    ¿Permitir crear_checkout({"carrito_id": "c-1a2b3c4d"})? [s/N]
  Solo "s" o "S" cuenta como sí; Enter o cualquier otra cosa = no.
- H5 · SI EL USUARIO DICE QUE NO:
    - NO se envía el tools/call (el servidor no recibe nada).
    - Se devuelve al modelo un function_result con el mismo call_id,
      is_error: true y
      result = [{"type":"text","text": json.dumps({"error":
        "El usuario ha denegado <name>. No lo repitas; pregúntale qué quiere cambiar."})}]
    - El bucle sigue: el modelo contesta al usuario.
  (Todo function_call necesita su function_result: si falta, la API responde 400.)

PARTE E · Traza en cada vuelta
- Vuelta 0: nombres de las tools descubiertas en tools/list y la declaración
  traducida completa de buscar_productos.
- En cada vuelta: (1) function_call recibido del modelo, (2) permiso: no hace
  falta / pedido -> respuesta, (3) tools/call enviado (name + arguments) o
  "NO ENVIADO (denegado)", (4) result.content e is_error, (5) function_result
  devuelto al modelo.
- Objetivo de prueba: "Compra 2 tazas de menos de 10 €" -> termina en
  crear_checkout (19,00 €) y el modelo pide confirmación del pago. No hay tool
  de pago.

Comentarios en el código: en cada bloque, quién decide (el modelo), quién pide
permiso y envía (mi agente) y quién ejecuta (el servidor TiendaBIZ).
```

## Decisiones del alumno (14 dic)
- **H1 · De dónde salen las tools:** ✅ B, `tools/list` al arrancar. A = la S5 (rompe «cero tools»); C = leer `server.py` no sirve con un servidor remoto, y el cliente ve `tools/list`, no el código.
- **H2 · Cómo se lanza el servidor:** ✅ B, a la primera: Python del venv + `PYTHONPATH` + `TIENDA_DB`, todo absoluto (la config de Claude Desktop, pasada a Python). C no puede funcionar con `stdio`: el host arranca el proceso y habla por sus tuberías.
- **H3 · Dónde se pide permiso:** ❌ C (en el servidor) → corregido a B con `confirm()` antes de `fetch`. Parte buena de su idea: las **reglas de negocio** (límite de 100 €) sí van en el servidor. **H3 bis ✅** (con su traza delante: si deniega, el servidor no recibe nada).
- **H4 · Qué tools piden permiso:** ✅ B (las que cambian algo, regla de lectura/escritura de la S4). Refinado por el profesor: escribir la lista de las que **no** piden permiso y denegar por defecto (como un firewall o CORS), para que una tool nueva del servidor no entre sin preguntar.
- **H5 · Qué recibe el modelo si se deniega:** ✅ B, `function_result` con el mismo `call_id` e `is_error: true`.

## Entregable
1. Esta spec en `specs/s11_agente_cliente_mcp.md` del repositorio.
2. `pytest tests/` → 16 passed.
3. `grep` sin resultados de esquemas a mano en `agente_mcp.py` (cero tools en el código).
4. Traza de «Compra 2 tazas de menos de 10 €» → `crear_checkout` 19,00 € y parada pidiendo confirmación.
5. Prueba de «Denegar»: responder `n` a una tool y comprobar en la traza «NO ENVIADO» y la respuesta del modelo.
6. Fila «Permiso» de la tabla USB-C: **mi agente, en el código, antes de enviar el `tools/call` (solo para las tools que no son de lectura)**.
7. Experimento USB-C (opcional, se deshace después): añadir una tool nueva al servidor, relanzar el agente sin tocarlo y ver que aparece sola y que **pide permiso** (no está en `SIN_PERMISO`).