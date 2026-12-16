"""
Agente de compras de TiendaBIZ con 6 tools reales sobre SQLite.

Mismo bucle ReAct que modulo1_agente/agente_basico.py (pensar -> actuar -> observar),
pero ahora las tools son la lógica real de la tienda (tienda/db.py).

    CONFIGURACIÓN  -> crear_cliente()      : .env, comprobación de la clave, modelo
    TOOLS          -> TOOLS                : las 6 declaraciones que ve el modelo
                      FUNCIONES            : despachador nombre -> función de tienda/db.py
                      ejecutar_tool()      : ejecuta y convierte ErrorTienda en is_error
    LLM            -> llamar_modelo()      : Interactions API, store=False (+ reintento 429)
    BUCLE ReAct    -> ejecutar_agente()
    TRAZA          -> imprimir_*()

Parada antes de pagar: la garantía está en el CÓDIGO, no en el prompt.
  - No se declara ninguna tool de pago: el modelo solo puede pedir tools declaradas.
  - El límite por pedido lo aplica tienda/db.py (crear_checkout).
  - Tras crear el checkout, el modelo responde con el total y el programa termina.

Ejecutar desde la raíz del proyecto:  python -m modulo2_tools.agente_tools
"""

import json
import os
import sys
import time
import uuid

from dotenv import load_dotenv
from google import genai
from google.genai import errors

# Permite también "python modulo2_tools/agente_tools.py" (añade la raíz al path)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tienda import db  # noqa: E402


# ---------------------------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------------------------

def crear_cliente():
    """Carga el .env, comprueba la clave y devuelve (cliente, modelo)."""
    load_dotenv(override=True)
    clave = os.getenv("GEMINI_API_KEY")
    if not clave:
        sys.exit("❌ Falta GEMINI_API_KEY en el .env. Añádela y vuelve a ejecutar.")
    modelo = os.getenv("MODEL", "gemini-3.8-flash")
    return genai.Client(api_key=clave), modelo


# ---------------------------------------------------------------------------
# TOOLS: declaraciones (lo único que el modelo "ve" de nuestras funciones)
# ---------------------------------------------------------------------------
# Regla DESCRIPCIÓN: cada descripción dice cuándo usarla y, sobre todo, cuándo NO
# (y qué tool usar en su lugar), para que el modelo no confunda tools parecidas.
# Regla ESQUEMA: JSON Schema escrito a mano, con tipos, mínimos/máximos y required.
# El esquema guía al modelo, pero tienda/db.py vuelve a validar (no nos fiamos).

TOOLS = [
    # --- LECTURA ---
    {
        "type": "function",
        "name": "buscar_productos",
        "description": (
            "Busca productos del catálogo por texto y, opcionalmente, por precio máximo. "
            "Úsala cuando el usuario pida un producto o su precio. NO la uses para ver lo "
            "que hay en el carrito: para eso usa ver_carrito."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Texto a buscar en el nombre o SKU, p. ej. \"taza\"."},
                "precio_max": {"type": "number", "minimum": 0, "description": "Precio máximo en € con IVA."},
            },
            "required": ["query"],
        },
    },
    {
        "type": "function",
        "name": "ver_producto",
        "description": (
            "Muestra la ficha de un producto (sku, nombre, precio y stock) a partir de su SKU. "
            "Úsala cuando ya conoces el SKU y necesitas confirmar el precio o el stock. NO la "
            "uses para buscar por nombre: para eso usa buscar_productos."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "sku": {"type": "string", "description": "SKU del producto, p. ej. \"TAZA-01\"."},
            },
            "required": ["sku"],
        },
    },
    {
        "type": "function",
        "name": "ver_carrito",
        "description": (
            "Muestra los productos, precios, cantidades y total del carrito del usuario. NO la "
            "uses para consultar productos o precios del catálogo: para eso usa buscar_productos."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "carrito_id": {"type": "string", "description": "Identificador del carrito."},
            },
            "required": ["carrito_id"],
        },
    },
    # --- ESCRITURA ---
    {
        "type": "function",
        "name": "anadir_al_carrito",
        "description": (
            "Añade un producto al carrito del usuario indicando su SKU y la cantidad (de 1 a 10). "
            "Úsala solo cuando el usuario haya dicho qué producto quiere y cuántas unidades. NO "
            "la uses para consultar precios ni stock: para eso usa buscar_productos."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "carrito_id": {"type": "string", "description": "Identificador del carrito."},
                "sku": {"type": "string", "description": "SKU del producto a añadir."},
                "cantidad": {"type": "integer", "minimum": 1, "maximum": 10, "description": "Unidades a añadir."},
            },
            "required": ["carrito_id", "sku", "cantidad"],
        },
    },
    {
        "type": "function",
        "name": "quitar_del_carrito",
        # Regla IDEMPOTENCIA por diseño: fija la cantidad final en vez de restar,
        # así que no necesita idempotency_key (repetir la llamada no cambia nada).
        "description": (
            "Cambia la cantidad de un producto que ya está en el carrito a cantidad_final "
            "(0 = eliminarlo del carrito). La cantidad se fija, no se resta: repetir la llamada "
            "da el mismo resultado. Úsala cuando el usuario quiera reducir la cantidad o "
            "eliminar un producto del carrito. NO la uses para buscar productos (usa "
            "buscar_productos) ni para ver qué hay en el carrito (usa ver_carrito)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "carrito_id": {"type": "string", "description": "Identificador del carrito."},
                "sku": {"type": "string", "description": "SKU del producto que ya está en el carrito."},
                "cantidad_final": {"type": "integer", "minimum": 0, "maximum": 10, "description": "Unidades que deben quedar (0 = eliminarlo)."},
            },
            "required": ["carrito_id", "sku", "cantidad_final"],
        },
    },
    {
        "type": "function",
        "name": "crear_checkout",
        "description": (
            "Prepara el pedido con el contenido del carrito y devuelve el checkout_id y el total. "
            "NO cobra. Úsala solo cuando el usuario haya terminado de añadir productos. Después, "
            "detente y pide confirmación al usuario. Si repites la llamada, usa la misma "
            "idempotency_key."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "carrito_id": {"type": "string", "description": "Identificador del carrito."},
                # Regla IDEMPOTENCIA: la clave permite repetir la llamada sin duplicar el pedido
                "idempotency_key": {"type": "string", "description": "Clave única de este pedido; repítela si reintentas."},
            },
            "required": ["carrito_id", "idempotency_key"],
        },
    },
    # Intencionadamente NO hay ninguna tool de pago (nada como confirmar_pago).
    # Gemini solo puede pedir tools declaradas aquí, así que NO PUEDE pagar.
]

# Despachador nombre -> función real. Solo estas 6 se pueden ejecutar.
FUNCIONES = {
    "buscar_productos": db.buscar_productos,
    "ver_producto": db.ver_producto,
    "ver_carrito": db.ver_carrito,
    "anadir_al_carrito": db.anadir_al_carrito,
    "quitar_del_carrito": db.quitar_del_carrito,
    "crear_checkout": db.crear_checkout,
}


def ejecutar_tool(nombre, argumentos):
    """ACTUAR: ejecuta la tool pedida. Devuelve (resultado, is_error).

    Regla ERROR ÚTIL: un ErrorTienda (o una tool inexistente) no rompe el programa;
    se devuelve al modelo como error con un mensaje que le dice qué hacer ahora.
    """
    funcion = FUNCIONES.get(nombre)
    if funcion is None:
        return {"error": f"La tool {nombre} no existe. Usa solo: {', '.join(FUNCIONES)}."}, True
    try:
        return funcion(**argumentos), False
    except db.ErrorTienda as error:
        return {"error": str(error)}, True


def observar(historial, llamada, resultado, is_error):
    """OBSERVAR: añade el function_result al historial (call_id = id del function_call)."""
    step = {
        "type": "function_result",
        "name": llamada["name"],
        "call_id": llamada["id"],
        "result": [{"type": "text", "text": json.dumps(resultado, ensure_ascii=False)}],
    }
    if is_error:
        step["is_error"] = True
    historial.append(step)


# ---------------------------------------------------------------------------
# PROMPT DE SISTEMA
# ---------------------------------------------------------------------------
# OJO: el prompt de sistema es una PETICIÓN al modelo, NO un control de seguridad.
# Que no pague lo garantiza el código (no hay tool de pago) y el límite por pedido
# lo aplica tienda/db.py. Si el modelo ignorase este texto, seguiría sin poder pagar.

def prompt_sistema(carrito_id):
    return (
        f"Eres el asistente de compras de TiendaBIZ. El carrito de este usuario es "
        f"{carrito_id}. Usa solo las tools disponibles. Nunca inventes precios ni SKU: "
        f"consúltalos con buscar_productos. Cuando el checkout esté creado, muestra el total "
        f"y detente pidiendo confirmación. Nunca confirmes un pago."
    )


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------

def llamar_modelo(cliente, modelo, sistema, historial):
    """PENSAR: envía el historial completo (store=False). Un único reintento ante 429."""
    for intento in range(2):
        try:
            return cliente.interactions.create(
                model=modelo,
                system_instruction=sistema,
                input=historial,
                tools=TOOLS,
                store=False,  # sin estado en el servidor: el historial es nuestro
            )
        except errors.APIError as error:  # solo errores de la API; el resto debe verse
            if error.code == 429 and intento == 0:
                print("⏳ 429 recibido: espero 30 s y reintento...")
                time.sleep(30)
                continue
            raise


# ---------------------------------------------------------------------------
# TRAZA
# ---------------------------------------------------------------------------

def imprimir_envio(modelo, sistema, historial, paso):
    # Las declaraciones solo se imprimen completas en la vuelta 1 (para no inundar la traza)
    tools = TOOLS if paso == 1 else f"…{len(TOOLS)} tools…"
    peticion = {"model": modelo, "store": False, "system_instruction": sistema,
                "tools": tools, "input": historial}
    print("\n📤 (1) JSON enviado al modelo:")
    print(json.dumps(peticion, indent=2, ensure_ascii=False, default=str))


def imprimir_steps(steps):
    print("\n📥 (2) Steps recibidos del modelo:")
    print(json.dumps(steps, indent=2, ensure_ascii=False, default=str))


def imprimir_ejecucion(nombre, argumentos, resultado, is_error):
    print(f"\n🔧 (3) Ejecutada {nombre}({json.dumps(argumentos, ensure_ascii=False)})")
    print(f"     -> {json.dumps(resultado, ensure_ascii=False)}")
    print(f"     is_error: {is_error}")


# ---------------------------------------------------------------------------
# BUCLE ReAct
# ---------------------------------------------------------------------------

def ejecutar_agente(objetivo, max_pasos=10):
    cliente, modelo = crear_cliente()
    db.conectar()

    # Carrito nuevo en cada ejecución: lo genera el código, no el modelo
    carrito_id = "c-" + uuid.uuid4().hex[:8]
    sistema = prompt_sistema(carrito_id)
    print(f"🛒 carrito_id de esta ejecución: {carrito_id}")

    historial = [{"type": "user_input", "content": [{"type": "text", "text": objetivo}]}]

    for paso in range(1, max_pasos + 1):
        print(f"\n================ VUELTA {paso} ================")

        # --- PENSAR
        imprimir_envio(modelo, sistema, historial, paso)
        interaccion = llamar_modelo(cliente, modelo, sistema, historial)

        # Steps guardados tal cual (incluidos los thought con su firma)
        steps = [step.model_dump(mode="json", by_alias=True, exclude_none=True)
                 for step in (interaccion.steps or [])]
        imprimir_steps(steps)
        historial.extend(steps)

        # Sin function_call = respuesta final. Tras crear_checkout, aquí es donde el modelo
        # muestra el total y pide confirmación, y el programa termina: no hay más pasos.
        llamadas = [s for s in steps if s.get("type") == "function_call"]
        if not llamadas:
            if interaccion.output_text is None:
                return "⚠️ El modelo terminó sin texto de respuesta (output_text es None)."
            return interaccion.output_text

        # --- ACTUAR + OBSERVAR
        for llamada in llamadas:
            argumentos = llamada.get("arguments", {})
            resultado, is_error = ejecutar_tool(llamada["name"], argumentos)
            imprimir_ejecucion(llamada["name"], argumentos, resultado, is_error)
            observar(historial, llamada, resultado, is_error)

    return f"⚠️ Se alcanzó max_pasos={max_pasos} sin respuesta final."


# ---------------------------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    respuesta = ejecutar_agente("Compra 2 tazas de menos de 10 €")
    print("\n✅ RESPUESTA FINAL:\n" + respuesta)
