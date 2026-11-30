Objetivo: un agente Gemini con 5 tools reales de TiendaBIZ sobre SQLite que, ante
"Compra 2 tazas de menos de 10 €", llega a crear_checkout y se DETIENE pidiendo
confirmación al usuario. Más 5 tests de la lógica de la tienda que no llaman al modelo.

Archivos:
- tienda/__init__.py (vacío)
- tienda/db.py                  -> lógica de negocio (sin modelo)
- modulo2_tools/__init__.py (vacío)
- modulo2_tools/agente_tools.py -> agente Gemini con las 5 tools
- tests/test_tools.py           -> 5 tests con pytest
- pytest.ini con:  [pytest]  pythonpath = .

Stack y versiones:
- Python 3.12, sqlite3 (librería estándar), python-dotenv, pytest>=8.
- google-genai con la Interactions API (client.interactions.create), store=False.
  NO usar generate_content ni el SDK antiguo google-generativeai.
- Modelo leído de .env (MODEL, por defecto gemini-3.8-flash); clave GEMINI_API_KEY
  con load_dotenv(override=True).
- Esquemas de las tools escritos a mano en JSON Schema (sin Pydantic).

PARTE A · tienda/db.py (no importa nada de Gemini)
- Base de datos SQLite. Función conectar(ruta=None): ruta por defecto la variable
  TIENDA_DB del .env (o "tienda.db"); los tests pasan ":memory:".
  Crea las tablas si no existen y carga el catálogo si está vacío.
- Tablas: productos(sku PK, nombre, precio, stock) ·
  carrito_lineas(carrito_id, sku, cantidad, PK(carrito_id, sku)) ·
  checkouts(checkout_id PK, carrito_id, idempotency_key UNIQUE, total, estado).
- Catálogo inicial (precios en € con IVA):
    TAZA-01  Taza blanca FactoriaBIZ      9.50  stock 40
    TAZA-02  Taza térmica acero          14.90  stock 15
    CAMI-01  Camiseta algodón orgánico   19.90  stock 25
    LIBR-01  Libreta A5 punteada          6.75  stock 60
    BOTE-01  Botella reutilizable 750 ml 12.00  stock 0
- LIMITE_POR_PEDIDO_EUR leído del .env (por defecto 100).
- class ErrorTienda(Exception): todos los errores de negocio la usan. Cada mensaje
  tiene 3 partes: qué falló + dato concreto + qué hacer ahora.
- Funciones:
  1. buscar_productos(query, precio_max=None) -> lista de {sku, nombre, precio, stock},
     ordenada por precio. Busca sin distinguir mayúsculas. Solo esos 4 campos.
  2. ver_producto(sku) -> {sku, nombre, precio, stock}. Si no existe:
     "No existe el producto X. Usa buscar_productos para ver los SKU válidos."
  3. ver_carrito(carrito_id) -> {carrito_id, lineas:[{sku, nombre, precio, cantidad}],
     total_eur} con total_eur redondeado a 2 decimales.
  4. anadir_al_carrito(carrito_id, sku, cantidad):
     - cantidad entera entre 1 y 10; si no, ErrorTienda.
     - si la cantidad acumulada en el carrito supera el stock, ErrorTienda con el stock
       que queda. Si el stock es 0: "BOTE-01 está agotado (stock 0). Usa
       buscar_productos para ofrecer otra alternativa o avisa al usuario."
     - devuelve ver_carrito(carrito_id).
  5. crear_checkout(carrito_id, idempotency_key):
     - si ya existe un checkout con esa idempotency_key, devolver ese mismo
       (no crear otro).
     - carrito vacío -> ErrorTienda.
     - total > LIMITE_POR_PEDIDO_EUR -> ErrorTienda "El total X € supera el límite
       por pedido de 100 €. Pide al usuario que reduzca el pedido." y NO se crea nada.
     - crea {checkout_id "co_" + 12 hex, carrito_id, idempotency_key, total,
       estado "pendiente"}. NO cobra: no existe ninguna función de pago en este módulo.

PARTE B · modulo2_tools/agente_tools.py
- Mismo bucle que modulo1_agente/agente_basico.py (spec S2), con sus mismas reglas:
  steps del modelo guardados tal cual (model_dump), call_id = id del function_call,
  max_pasos = 10, reintento único ante 429 tras 30 s, solo se captura
  google.genai.errors.APIError, comprobar GEMINI_API_KEY al arrancar,
  mensaje claro si output_text es None o si se llega a max_pasos.
- Al arrancar, el código genera un carrito_id nuevo ("c-" + 8 hex) para cada ejecución.
- Declaraciones de las 5 tools: type "function", name, description, parameters.
  Descripciones (usar el texto exacto):
    buscar_productos: "Busca productos del catálogo por texto y, opcionalmente, por
      precio máximo. Úsala cuando el usuario pida un producto o su precio. NO la uses
      para ver lo que hay en el carrito: para eso usa ver_carrito."
    ver_producto: "Muestra la ficha de un producto (sku, nombre, precio y stock) a
      partir de su SKU. Úsala cuando ya conoces el SKU y necesitas confirmar el precio
      o el stock. NO la uses para buscar por nombre: para eso usa buscar_productos."
    ver_carrito: "Muestra los productos, precios, cantidades y total del carrito del
      usuario. NO la uses para consultar productos o precios del catálogo: para eso
      usa buscar_productos."
    anadir_al_carrito: "Añade un producto al carrito del usuario indicando su SKU y la
      cantidad (de 1 a 10). Úsala solo cuando el usuario haya dicho qué producto quiere
      y cuántas unidades. NO la uses para consultar precios ni stock: para eso usa
      buscar_productos."
    crear_checkout: "Prepara el pedido con el contenido del carrito y devuelve el
      checkout_id y el total. NO cobra. Úsala solo cuando el usuario haya terminado de
      añadir productos. Después, detente y pide confirmación al usuario. Si repites la
      llamada, usa la misma idempotency_key."
  Esquemas:
    buscar_productos: query string (required); precio_max number minimum 0 (opcional).
    ver_producto: sku string (required).
    ver_carrito: carrito_id string (required).
    anadir_al_carrito: carrito_id string, sku string, cantidad integer minimum 1
      maximum 10; los tres en required.
    crear_checkout: carrito_id string, idempotency_key string; ambos en required.
- Ejecución de tools: un diccionario nombre -> función de tienda/db.py.
  Si la función lanza ErrorTienda (o el nombre de tool no existe), NO romper el
  programa: devolver un function_result con
  result = [{"type":"text","text": json.dumps({"error": mensaje})}] e is_error: true.
  Si va bien: result = [{"type":"text","text": json.dumps(resultado)}] sin is_error.
- Prompt de sistema en el campo system_instruction (texto), con el carrito_id real:
    "Eres el asistente de compras de TiendaBIZ. El carrito de este usuario es
    {carrito_id}. Usa solo las tools disponibles. Nunca inventes precios ni SKU:
    consúltalos con buscar_productos. Cuando el checkout esté creado, muestra el total
    y detente pidiendo confirmación. Nunca confirmes un pago."
- Parada antes de pagar (la garantía está en el código, no en el prompt):
  - En este módulo NO se declara ninguna tool de pago (nada como confirmar_pago).
    Gemini solo puede pedir tools declaradas, así que no puede pagar.
  - El límite por pedido vive en tienda/db.py (crear_checkout), no en el prompt.
  - Cuando crear_checkout devuelve un checkout, el modelo responde con el total y
    pide confirmación; el programa termina ahí. Comentar en el código que el prompt
    de sistema es una petición al modelo y NO un control de seguridad.
- Traza en cada vuelta: (1) JSON enviado al modelo (las declaraciones de tools solo
  en la vuelta 1, luego "…5 tools…"), (2) steps recibidos, (3) cada tool ejecutada
  con argumentos, resultado y si is_error.
- Objetivo de prueba: "Compra 2 tazas de menos de 10 €".

PARTE C · tests/test_tools.py (no llaman a Gemini: no gastan cuota)
- Fixture autouse que abre una BD nueva en ":memory:" antes de cada test.
- 5 tests:
  1. buscar_productos("taza", precio_max=10) devuelve solo TAZA-01.
  2. anadir_al_carrito con BOTE-01 lanza ErrorTienda y el mensaje contiene "stock 0".
  3. 2 x TAZA-01 en el carrito -> total_eur == 19.0.
  4. crear_checkout dos veces con la misma idempotency_key -> mismo checkout_id
     Y solo 1 fila en la tabla checkouts.
  5. 8 x CAMI-01 (159,20 €) -> crear_checkout lanza ErrorTienda con "supera el límite"
     Y 0 filas en checkouts.
- Cada test con un comentario de una línea: qué regla de las 7 comprueba.

Comentarios: explica cada bloque en relación con la regla de diseño de tools que aplica
(descripción, esquema, error útil, lectura/escritura, idempotencia, salida compacta).