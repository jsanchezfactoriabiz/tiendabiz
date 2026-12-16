"""Tests de la lógica de la tienda. No llaman a Gemini: no gastan cuota."""

import pytest

from tienda import db
from tienda.db import ErrorTienda


@pytest.fixture(autouse=True)
def con():
    """BD nueva y aislada en memoria antes de cada test."""
    conexion = db.conectar(":memory:")
    yield conexion
    conexion.close()
    db._conexion = None


def test_buscar_filtra_por_texto_y_precio():
    # Regla: salida compacta (solo lo pedido, con sus 4 campos)
    resultado = db.buscar_productos("taza", precio_max=10)
    assert [p["sku"] for p in resultado] == ["TAZA-01"]
    assert set(resultado[0]) == {"sku", "nombre", "precio", "stock"}


def test_producto_agotado_da_error_util():
    # Regla: error útil (qué falló + dato concreto + qué hacer ahora)
    with pytest.raises(ErrorTienda) as error:
        db.anadir_al_carrito("c-test", "BOTE-01", 1)
    assert "stock 0" in str(error.value)
    assert "buscar_productos" in str(error.value)  # la parte de "qué hacer ahora"


def test_total_del_carrito():
    # Regla: escritura que devuelve el estado resultante (carrito con total_eur)
    carrito = db.anadir_al_carrito("c-test", "TAZA-01", 2)
    assert carrito["total_eur"] == 19.0


def test_checkout_idempotente(con):
    # Regla: idempotencia (misma idempotency_key -> mismo pedido, sin duplicados)
    db.anadir_al_carrito("c-test", "TAZA-01", 2)
    primero = db.crear_checkout("c-test", "clave-1")
    segundo = db.crear_checkout("c-test", "clave-1")
    assert primero["checkout_id"] == segundo["checkout_id"]
    assert con.execute("SELECT COUNT(*) FROM checkouts").fetchone()[0] == 1


def test_limite_por_pedido_en_codigo(con):
    # Regla: límite en el código, no en el prompt (si se supera, no se crea nada)
    db.anadir_al_carrito("c-test", "CAMI-01", 8)  # 8 x 19,90 = 159,20 €
    with pytest.raises(ErrorTienda) as error:
        db.crear_checkout("c-test", "clave-2")
    assert "supera el límite" in str(error.value)
    assert con.execute("SELECT COUNT(*) FROM checkouts").fetchone()[0] == 0


def test_quitar_es_idempotente():
    # Regla 6: idempotencia (fijar la cantidad final dos veces deja el mismo carrito)
    db.anadir_al_carrito("c-test", "TAZA-01", 5)
    db.quitar_del_carrito("c-test", "TAZA-01", 3)
    carrito = db.quitar_del_carrito("c-test", "TAZA-01", 3)
    assert carrito["lineas"][0]["cantidad"] == 3
    assert carrito["total_eur"] == 28.5


def test_quitar_sku_ausente_da_error_util():
    # Regla 4: error útil (dato concreto: el sku + qué hacer: ver_carrito)
    with pytest.raises(ErrorTienda) as error:
        db.quitar_del_carrito("c-test", "TAZA-02", 1)
    assert "TAZA-02" in str(error.value)
    assert "ver_carrito" in str(error.value)


def test_quitar_a_cero_elimina_la_linea():
    # Regla: lectura/escritura (escritura reversible: cantidad_final 0 elimina la línea)
    db.anadir_al_carrito("c-test", "TAZA-01", 2)
    carrito = db.quitar_del_carrito("c-test", "TAZA-01", 0)
    assert carrito["lineas"] == []
    assert carrito["total_eur"] == 0
