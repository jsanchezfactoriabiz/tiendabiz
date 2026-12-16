"""
Agente de compras de TiendaBIZ (modelo Gemini) como CLIENTE MCP.

Mismo bucle ReAct que modulo2_tools/agente_tools.py, pero aquí NO hay ninguna tool
escrita en el código: las descubre en el servidor MCP (modulo3_mcp/server.py) con
tools/list al arrancar. Es el mismo servidor que usa Claude Desktop (idea USB-C).

Quién hace qué:
    EL MODELO (Gemini)      -> DECIDE qué tool pedir y con qué argumentos (function_call).
    MI AGENTE (este código) -> PIDE PERMISO al humano y ENVÍA el tools/call al servidor.
    EL SERVIDOR TiendaBIZ   -> EJECUTA la tool contra la BD y devuelve el resultado.

Bloques:
    CONFIGURACIÓN -> crear_cliente(), parametros_servidor()
    DESCUBRIR     -> declaracion_desde_mcp()   : tool MCP -> declaración para Gemini
    PERMISO       -> SIN_PERMISO, pedir_permiso()
    LLM           -> llamar_modelo()           : Interactions API, store=False (+ 429)
    BUCLE ReAct   -> ejecutar_agente()
    TRAZA         -> imprimir_*()

Ejecutar desde cualquier carpeta (las rutas se calculan desde este fichero):
    python -m modulo4_cliente.agente_mcp
    python -m modulo4_cliente.agente_mcp "Compra 2 tazas de menos de 10 €"
"""

import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors
from mcp import Client, StdioServerParameters

# Raíz del proyecto, calculada desde este fichero: funciona lances el agente desde donde sea
RAIZ = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# CONFIGURACIÓN
# ---------------------------------------------------------------------------

def crear_cliente():
    """Carga el .env, comprueba la clave y devuelve (cliente Gemini, modelo)."""
    load_dotenv(RAIZ / ".env", override=True)
    clave = os.getenv("GEMINI_API_KEY")
    if not clave:
        sys.exit("❌ Falta GEMINI_API_KEY en el .env. Añádela y vuelve a ejecutar.")
    modelo = os.getenv("MODEL", "gemini-3.8-flash")
    return genai.Client(api_key=clave), modelo


def ruta_tienda_db():
    """La BD del .env si es una ruta absoluta; si no, RAIZ/tienda.db."""
    ruta = os.getenv("TIENDA_DB")
    if ruta and Path(ruta).is_absolute():
        return Path(ruta)
    return RAIZ / "tienda.db"


def parametros_servidor():
    """Cómo arrancar el servidor TiendaBIZ por stdio (igual que en Claude Desktop).

    Todo con rutas absolutas. El SDK MEZCLA este env con su entorno por defecto
    (solo variables seguras como PATH o HOME), no lo sustituye: basta con añadir
    las dos variables que necesita el servidor. GEMINI_API_KEY NO se le pasa:
    el servidor no habla con el modelo (mínimo privilegio).
    """
    python = RAIZ / ".venv" / "bin" / "python"
    if not python.exists():
        sys.exit(f"❌ No encuentro el Python del venv: {python}\n"
                 "   Crea el venv en la raíz del proyecto e instala requirements.txt.")
    return StdioServerParameters(
        command=str(python),
        args=["-m", "modulo3_mcp.server"],
        env={"PYTHONPATH": str(RAIZ), "TIENDA_DB": str(ruta_tienda_db())},
    )


# ---------------------------------------------------------------------------
# DESCUBRIR: tool MCP (tools/list) -> declaración para Gemini
# ---------------------------------------------------------------------------
# NINGUNA tool escrita a mano en este fichero. Esta función solo traduce: el
# nombre, la descripción y el inputSchema vienen del servidor, sin reescribirlos.

def declaracion_desde_mcp(tool):
    return {
        "type": "function",
        "name": tool.name,
        "description": tool.description,
        "parameters": tool.input_schema,  # tal cual lo publica el servidor
    }


# ---------------------------------------------------------------------------
# PERMISO HUMANO: lo pide MI AGENTE, antes de enviar el tools/call
# ---------------------------------------------------------------------------
# Política de permisos (solo NOMBRES), NO una declaración de tools: las tools
# las sigue publicando el servidor. Lista de permitidas, denegar por defecto
# (como un firewall o CORS): cualquier tool que no esté aquí pide permiso,
# también una que el servidor añada mañana y este código no conozca.
SIN_PERMISO = {"buscar_productos", "ver_producto", "ver_carrito"}


async def pedir_permiso(nombre, argumentos):
    """Pregunta en la terminal del agente. Solo "s" o "S" es sí; Enter o lo demás = no.

    Aquí y no en el prompt de sistema (no es seguridad) ni en el servidor (no tiene
    a quién preguntar y lo usa también Claude Desktop).
    """
    pregunta = f"¿Permitir {nombre}({json.dumps(argumentos, ensure_ascii=False)})? [s/N] "
    # input() bloquea: se hace en un hilo para no parar el bucle de eventos del cliente MCP
    try:
        respuesta = await asyncio.to_thread(input, pregunta)
    except EOFError:  # sin terminal / entrada cerrada = no (denegar por defecto)
        print()
        return False
    return respuesta.strip() in ("s", "S")


def resultado_denegado(nombre):
    """function_result que recibe el modelo si el usuario dice que no."""
    texto = json.dumps(
        {"error": f"El usuario ha denegado {nombre}. No lo repitas; pregúntale qué quiere cambiar."},
        ensure_ascii=False,
    )
    return [{"type": "text", "text": texto}], True


# ---------------------------------------------------------------------------
# PROMPT DE SISTEMA (el mismo de la S5)
# ---------------------------------------------------------------------------
# Es una PETICIÓN al modelo, NO un control de seguridad: el permiso lo aplica el
# código (pedir_permiso) y el límite por pedido lo aplica el servidor.

def prompt_sistema(carrito_id):
    return (
        f"Eres el asistente de compras de TiendaBIZ. El carrito de este usuario es "
        f"{carrito_id}. Usa solo las tools disponibles. Nunca inventes precios ni SKU: "
        f"consúltalos con buscar_productos. Cuando el checkout esté creado, muestra el total "
        f"y detente pidiendo confirmación. Nunca confirmes un pago."
    )


# ---------------------------------------------------------------------------
# LLM: EL MODELO DECIDE
# ---------------------------------------------------------------------------

async def llamar_modelo(cliente, modelo, sistema, historial, tools):
    """PENSAR: envía el historial completo (store=False). Un único reintento ante 429."""
    for intento in range(2):
        try:
            # La llamada del SDK de Gemini es síncrona: en un hilo para no bloquear el cliente MCP
            return await asyncio.to_thread(
                cliente.interactions.create,
                model=modelo,
                system_instruction=sistema,
                input=historial,
                tools=tools,
                store=False,  # sin estado en Google: el historial es nuestro
            )
        except errors.APIError as error:  # solo errores de la API; el resto debe verse
            if error.code == 429 and intento == 0:
                print("⏳ 429 recibido: espero 30 s y reintento...")
                await asyncio.sleep(30)
                continue
            if error.code == 400:
                # Si es por una clave del esquema, se elimina SOLO esa clave en
                # declaracion_desde_mcp(). Nunca escribir el esquema a mano.
                print("❌ 400 del modelo. Si cita una clave del inputSchema, quítala en "
                      "declaracion_desde_mcp():")
                print(json.dumps(tools, indent=2, ensure_ascii=False))
            raise


# ---------------------------------------------------------------------------
# TRAZA
# ---------------------------------------------------------------------------

def imprimir_descubrimiento(tools):
    print("\n================ VUELTA 0 · tools/list ================")
    print("🔎 Tools descubiertas en el servidor:", ", ".join(t["name"] for t in tools))
    buscar = next((t for t in tools if t["name"] == "buscar_productos"), None)
    if buscar:
        print("\n📄 Declaración traducida de buscar_productos:")
        print(json.dumps(buscar, indent=2, ensure_ascii=False))


def imprimir_texto_modelo(steps):
    for step in steps:
        if step.get("type") == "text" and step.get("text"):
            print(f"\n💬 Texto del modelo: {step['text']}")


# ---------------------------------------------------------------------------
# BUCLE ReAct
# ---------------------------------------------------------------------------

async def ejecutar_agente(objetivo, max_pasos=10):
    cliente_llm, modelo = crear_cliente()
    params = parametros_servidor()
    print(f"🗄️  TIENDA_DB que usará el servidor: {params.env['TIENDA_DB']}")

    # Carrito nuevo en cada ejecución: lo genera el código, no el modelo
    carrito_id = "c-" + uuid.uuid4().hex[:8]
    sistema = prompt_sistema(carrito_id)
    print(f"🛒 carrito_id de esta ejecución: {carrito_id}")

    # El SDK arranca el servidor como proceso hijo y habla por SUS tuberías stdin/stdout:
    # la terminal del agente queda libre para la traza y para pedir permiso.
    async with Client(params) as servidor:
        # --- DESCUBRIR: tools/list (lo envía mi agente; responde el servidor)
        tools = [declaracion_desde_mcp(t) for t in (await servidor.list_tools()).tools]
        imprimir_descubrimiento(tools)

        historial = [{"type": "user_input", "content": [{"type": "text", "text": objetivo}]}]

        for paso in range(1, max_pasos + 1):
            print(f"\n================ VUELTA {paso} ================")

            # --- PENSAR: decide EL MODELO
            interaccion = await llamar_modelo(cliente_llm, modelo, sistema, historial, tools)
            # Steps guardados tal cual (incluidos los thought con su firma)
            steps = [s.model_dump(mode="json", by_alias=True, exclude_none=True)
                     for s in (interaccion.steps or [])]
            historial.extend(steps)
            imprimir_texto_modelo(steps)

            llamadas = [s for s in steps if s.get("type") == "function_call"]
            if not llamadas:
                if interaccion.output_text is None:
                    return "⚠️ El modelo terminó sin texto de respuesta (output_text es None)."
                return interaccion.output_text

            for llamada in llamadas:
                nombre = llamada["name"]
                argumentos = llamada.get("arguments", {})
                print(f"\n📥 (1) function_call del modelo: {nombre}"
                      f"({json.dumps(argumentos, ensure_ascii=False)})  id={llamada['id']}")

                # --- PERMISO: lo pide MI AGENTE, entre el function_call y el tools/call
                if nombre in SIN_PERMISO:
                    print("🔓 (2) Permiso: no hace falta (solo lectura)")
                    permitido = True
                else:
                    permitido = await pedir_permiso(nombre, argumentos)
                    print(f"🔐 (2) Permiso pedido -> {'SÍ' if permitido else 'NO'}")

                if permitido:
                    # --- ACTUAR: el tools/call lo envía MI AGENTE; lo ejecuta EL SERVIDOR
                    print(f"📤 (3) tools/call enviado: {nombre}"
                          f"({json.dumps(argumentos, ensure_ascii=False)})")
                    resultado = await servidor.call_tool(nombre, argumentos)
                    contenido = [{"type": "text", "text": c.text}
                                 for c in resultado.content if c.type == "text"]
                    is_error = bool(resultado.is_error)
                else:
                    # Denegado: el servidor NO recibe nada
                    print("🚫 (3) tools/call NO ENVIADO (denegado)")
                    contenido, is_error = resultado_denegado(nombre)

                print(f"📦 (4) result.content: {json.dumps(contenido, ensure_ascii=False)}")
                print(f"     is_error: {is_error}")

                # --- OBSERVAR: todo function_call necesita su function_result (si no, 400)
                function_result = {
                    "type": "function_result",
                    "name": nombre,
                    "call_id": llamada["id"],
                    "result": contenido,
                }
                if is_error:
                    function_result["is_error"] = True
                historial.append(function_result)
                print("↩️  (5) function_result devuelto al modelo:")
                print(json.dumps(function_result, indent=2, ensure_ascii=False))

        return f"⚠️ Se alcanzó max_pasos={max_pasos} sin respuesta final."


# ---------------------------------------------------------------------------
# PUNTO DE ENTRADA
# ---------------------------------------------------------------------------

async def main():
    objetivo = " ".join(sys.argv[1:]) or "Compra 2 tazas de menos de 10 €"
    respuesta = await ejecutar_agente(objetivo)
    print("\n✅ RESPUESTA FINAL:\n" + respuesta)


if __name__ == "__main__":
    asyncio.run(main())
