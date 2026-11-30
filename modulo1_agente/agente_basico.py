"""
Agente mínimo de TiendaBIZ, sin frameworks.

Arquitectura (cada pieza en su propia función):

    CONFIGURACIÓN  -> crear_cliente()          : .env, modelo y cliente de Gemini
    TOOLS          -> buscar_producto()        : la función real (nuestro código)
                      TOOLS                    : la declaración que ve el modelo
                      ejecutar_tool()          : despachador nombre -> función
                      observar()               : guarda el resultado en el historial
    LLM            -> llamar_modelo()          : una llamada a la Interactions API (+ reintento 429)
    ESTADO         -> historial (lista)        : todos los steps, porque store=False
    BUCLE ReAct    -> ejecutar_agente()        : pensar -> actuar -> observar -> repetir
    TRAZA          -> imprimir_*()             : ver qué entra y qué sale en cada vuelta
"""

import json
import os
import time

from dotenv import load_dotenv
from google import genai


# ---------------------------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------------------------

def crear_cliente():
    """Carga el .env y devuelve (cliente, modelo)."""
    # override=True: si la variable ya existe en la shell, manda la del .env
    load_dotenv(override=True)
    modelo = os.getenv("MODEL", "gemini-3.8-flash")
    cliente = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    return cliente, modelo


# ---------------------------------------------------------------------------
# TOOLS (las "manos" del agente: las ejecuta nuestro código, nunca el LLM)
# ---------------------------------------------------------------------------

# Catálogo en memoria: hace de "base de datos" de la tienda
CATALOGO = {
    "camiseta": {"nombre": "camiseta", "precio": 19.90, "moneda": "EUR"},
    "taza": {"nombre": "taza", "precio": 9.50, "moneda": "EUR"},
}


def buscar_producto(nombre):
    """Busca un producto en el catálogo y devuelve sus datos (o un error)."""
    producto = CATALOGO.get(nombre)
    if producto is None:
        return {"error": f"Producto '{nombre}' no encontrado"}
    return producto


# Declaración de la tool: es lo único que el modelo "ve" de nuestra función.
# Con esto decide si la llama y con qué argumentos (function calling).
TOOLS = [
    {
        "type": "function",
        "name": "buscar_producto",
        "description": "Busca un producto del catálogo de TiendaBIZ y devuelve su precio en euros.",
        "parameters": {
            "type": "object",
            "properties": {
                "nombre": {
                    "type": "string",
                    "enum": ["camiseta", "taza"],
                    "description": "Nombre del producto a buscar.",
                }
            },
            "required": ["nombre"],
        },
    }
]

# Mapa nombre -> función Python, para despachar lo que pida el modelo
FUNCIONES = {
    "buscar_producto": buscar_producto,
}


def ejecutar_tool(nombre, argumentos):
    """ACTUAR: ejecuta la función que pidió el modelo con sus argumentos."""
    funcion = FUNCIONES.get(nombre)
    if funcion is None:
        return {"error": f"Tool '{nombre}' no existe"}
    return funcion(**argumentos)


def observar(historial, llamada, resultado):
    """OBSERVAR: añade al historial el resultado de una tool como step function_result.

    El call_id enlaza este resultado con el function_call que lo pidió.
    El modelo lo "observa" al leer el historial en la siguiente llamada.
    """
    historial.append({
        "type": "function_result",
        "name": llamada["name"],
        "call_id": llamada["id"],
        "result": [{"type": "text", "text": json.dumps(resultado, ensure_ascii=False)}],
    })


# ---------------------------------------------------------------------------
# LLM (el "cerebro": entiende, decide y redacta; no ejecuta nada)
# ---------------------------------------------------------------------------

def llamar_modelo(cliente, modelo, historial):
    """PENSAR: envía todo el historial al modelo y devuelve la interacción.

    Si la API responde 429 (demasiadas peticiones), espera 30 s y reintenta una vez.
    """
    for intento in range(2):
        try:
            return cliente.interactions.create(
                model=modelo,
                input=historial,
                tools=TOOLS,
                store=False,  # sin estado: el servidor no guarda nada, el historial es nuestro
            )
        except Exception as error:
            # Según el cliente interno, el código HTTP viene en .code o en .status_code
            codigo = getattr(error, "code", None) or getattr(error, "status_code", None)
            if codigo == 429 and intento == 0:
                print("⏳ 429 recibido: espero 30 s y reintento...")
                time.sleep(30)
                continue
            raise


# ---------------------------------------------------------------------------
# TRAZA (para entender el bucle por dentro)
# ---------------------------------------------------------------------------

def imprimir_envio(modelo, historial):
    # Petición completa: las tools viajan en cada llamada junto al historial (store=False)
    peticion = {"model": modelo, "store": False, "tools": TOOLS, "input": historial}
    print("\n📤 (1) JSON enviado al modelo:")
    print(json.dumps(peticion, indent=2, ensure_ascii=False, default=str))


def imprimir_steps(steps):
    print("\n📥 (2) Steps recibidos del modelo:")
    print(json.dumps(steps, indent=2, ensure_ascii=False, default=str))


def imprimir_ejecucion(nombre, argumentos, resultado):
    print(f"\n🔧 (3) Ejecutada {nombre}({json.dumps(argumentos, ensure_ascii=False)})")
    print(f"     -> {json.dumps(resultado, ensure_ascii=False)}")


# ---------------------------------------------------------------------------
# BUCLE ReAct (el "coordinador": pensar -> actuar -> observar -> repetir)
# ---------------------------------------------------------------------------

def ejecutar_agente(objetivo, max_pasos=8):
    cliente, modelo = crear_cliente()

    # ESTADO: memoria corta del hilo. Con store=False hay que reenviarla entera cada vuelta.
    historial = [
        {"type": "user_input", "content": [{"type": "text", "text": objetivo}]}
    ]

    for paso in range(1, max_pasos + 1):
        print(f"\n================ VUELTA {paso} ================")

        # --- PENSAR: el modelo lee el historial y decide (responder o pedir una tool)
        imprimir_envio(modelo, historial)
        interaccion = llamar_modelo(cliente, modelo, historial)

        # Guardamos TODOS los steps del modelo tal cual (incluidos los thought,
        # cuya firma necesita el modelo para seguir razonando en la siguiente vuelta)
        steps = [step.model_dump(mode="json", by_alias=True, exclude_none=True)
                 for step in (interaccion.steps or [])]
        imprimir_steps(steps)
        historial.extend(steps)

        # ¿Pidió alguna tool? Si no, ha terminado: devolvemos su respuesta final
        llamadas = [s for s in steps if s.get("type") == "function_call"]
        if not llamadas:
            return interaccion.output_text

        # --- ACTUAR: ejecutamos cada function_call que pidió el modelo
        for llamada in llamadas:
            resultado = ejecutar_tool(llamada["name"], llamada.get("arguments", {}))
            imprimir_ejecucion(llamada["name"], llamada.get("arguments", {}), resultado)

            # --- OBSERVAR: el resultado entra en el historial para la siguiente vuelta
            observar(historial, llamada, resultado)

        # --- REPETIR: la siguiente vuelta el modelo "piensa" con lo observado

    # Salvaguarda: evita bucles infinitos (y gasto) si el modelo nunca termina
    return f"⚠️ Se alcanzó max_pasos={max_pasos} sin respuesta final."


# ---------------------------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    respuesta = ejecutar_agente("¿Cuánto cuestan 2 camisetas y 3 tazas?")
    print("\n✅ RESPUESTA FINAL:\n" + respuesta)
