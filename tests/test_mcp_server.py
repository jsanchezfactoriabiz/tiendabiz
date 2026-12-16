"""Tests del servidor MCP de TiendaBIZ vistos desde un CLIENTE MCP.

Es lo mismo que se ve en el MCP Inspector, pero comprobado automáticamente.
El cliente se conecta en memoria al objeto `mcp` de modulo3_mcp/server.py
(`mcp.Client(servidor)` del SDK 2.x): sin subprocesos ni red.
No llaman a Gemini: no gastan cuota.
"""

import importlib
import json

import pytest
from mcp import Client

from tienda import db

TOOLS_ESPERADAS = {
    "buscar_productos", "ver_producto", "ver_carrito",
    "anadir_al_carrito", "quitar_del_carrito", "crear_checkout",
}


@pytest.fixture
def anyio_backend():
    """Los tests async corren con asyncio (plugin de pytest que trae anyio)."""
    return "asyncio"


@pytest.fixture
def servidor(tmp_path, monkeypatch):
    """Objeto mcp del servidor, con una BD SQLite temporal nueva para cada test.

    server.py llama a db.conectar() al importarse. Para que nunca toque la
    tienda.db real: TIENDA_DB apunta a la BD temporal ANTES de importarlo y,
    como el módulo queda cacheado entre tests, se reconecta db a la BD de este test.
    db.conectar() crea las tablas y carga el mismo catálogo que usa test_tools.py.
    """
    ruta = str(tmp_path / "tienda_test.db")
    monkeypatch.setenv("TIENDA_DB", ruta)
    server = importlib.import_module("modulo3_mcp.server")
    conexion = db.conectar(ruta)
    yield server.mcp
    conexion.close()
    db._conexion = None  # tmp_path lo borra pytest


@pytest.fixture
async def cliente(servidor):
    async with Client(servidor) as c:
        yield c


def _texto(resultado):
    return " ".join(c.text for c in resultado.content if hasattr(c, "text"))


@pytest.mark.anyio
async def test_lista_las_6_tools_con_descripcion(cliente):
    tools = (await cliente.list_tools()).tools
    assert {t.name for t in tools} == TOOLS_ESPERADAS
    assert len(tools) == 6
    assert all(t.description and t.description.strip() for t in tools)


@pytest.mark.anyio
async def test_crear_checkout_solo_pide_carrito_id(cliente):
    # H2: la idempotency_key la calcula el servidor; el modelo no la ve
    tools = {t.name: t for t in (await cliente.list_tools()).tools}
    propiedades = tools["crear_checkout"].input_schema["properties"]
    assert set(propiedades) == {"carrito_id"}
    assert "idempotency_key" not in propiedades


@pytest.mark.anyio
async def test_anadir_al_carrito_limita_cantidad_en_el_esquema(cliente):
    tools = {t.name: t for t in (await cliente.list_tools()).tools}
    cantidad = tools["anadir_al_carrito"].input_schema["properties"]["cantidad"]
    assert cantidad["minimum"] == 1
    assert cantidad["maximum"] == 10


@pytest.mark.anyio
async def test_checkout_repetido_devuelve_el_mismo_pedido(cliente):
    anadido = await cliente.call_tool(
        "anadir_al_carrito", {"carrito_id": "c-test", "sku": "TAZA-01", "cantidad": 2}
    )
    assert not anadido.is_error

    primero = await cliente.call_tool("crear_checkout", {"carrito_id": "c-test"})
    segundo = await cliente.call_tool("crear_checkout", {"carrito_id": "c-test"})
    assert not primero.is_error and not segundo.is_error
    # Las tools que devuelven dict llegan como texto JSON en content[0]
    assert json.loads(_texto(primero))["checkout_id"] == json.loads(_texto(segundo))["checkout_id"]


@pytest.mark.anyio
async def test_error_de_negocio_es_resultado_con_is_error(cliente):
    # H2: no lanza excepción; devuelve un resultado con isError y el texto útil
    resultado = await cliente.call_tool("ver_producto", {"sku": "NOEXISTE"})
    assert resultado.is_error is True
    assert "NOEXISTE" in _texto(resultado)


@pytest.mark.anyio
async def test_resource_politica_de_envios(cliente):
    resultado = await cliente.read_resource("tienda://politicas/envios")
    assert "30 €" in resultado.contents[0].text


@pytest.mark.anyio
async def test_prompt_compra_guiada_usa_el_presupuesto(cliente):
    resultado = await cliente.get_prompt("compra_guiada", {"presupuesto": "20"})
    assert "20" in resultado.messages[0].content.text


@pytest.mark.anyio
async def test_busqueda_sin_resultados_sugiere_otro_termino(cliente):
    resultado = await cliente.call_tool("buscar_productos", {"query": "zzzz"})
    assert resultado.is_error is True
    texto = _texto(resultado)
    assert "zzzz" in texto
    assert "prueba otro término" in texto
