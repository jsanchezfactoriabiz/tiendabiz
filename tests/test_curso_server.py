"""Tests del servidor MCP del tutor, vistos desde un cliente MCP en memoria (como S09).

No llaman a Gemini: no gastan cuota. Cada test usa un PROGRESO.md y un registro de
respuestas temporales: nunca toca los reales de modulo5_tutor/cursos/.
"""

import importlib
import json

import pytest
from mcp import Client

from modulo5_tutor import curso


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def servidor(tmp_path, monkeypatch):
    """Objeto mcp del servidor (curso mcp) con PROGRESO.md y respuestas.db temporales."""
    monkeypatch.setenv("CURSO", "mcp")
    ruta = str(tmp_path / "respuestas_test.db")
    monkeypatch.setenv("TUTOR_DB", ruta)
    progreso = tmp_path / "PROGRESO.md"
    progreso.write_text("# PROGRESO de prueba\n\nSesión 1.\n", encoding="utf-8")
    monkeypatch.setenv("PROGRESO_MD", str(progreso))
    server = importlib.import_module("modulo5_tutor.curso_server")
    conexion = curso.conectar(ruta)
    yield server.mcp
    conexion.close()
    curso._conexion = None


@pytest.fixture
async def cliente(servidor):
    async with Client(servidor) as c:
        yield c


def _json(resultado):
    return json.loads(resultado.content[0].text)


def _lista(resultado):
    """Las tools que devuelven listas llegan como un bloque de texto por elemento."""
    return [json.loads(c.text) for c in resultado.content]


# --- Descubrimiento ---------------------------------------------------------

@pytest.mark.anyio
async def test_lista_las_10_tools(cliente):
    nombres = {t.name for t in (await cliente.list_tools()).tools}
    assert nombres == {"listar_documentos", "ver_documento", "ver_semana", "buscar_en_temario",
                       "leer_progreso", "anotar_progreso",
                       "guardar_respuesta", "ver_respuestas", "listar_archivos", "leer_archivo"}


def test_hay_dos_cursos_con_su_configuracion():
    assert curso.cursos_disponibles() == ["mcp", "msp"]


def test_curso_inexistente_da_error_util(monkeypatch):
    monkeypatch.setenv("CURSO", "nope")
    with pytest.raises(curso.ErrorCurso, match="Cursos disponibles: mcp, msp"):
        curso.carpeta_curso()


# --- Temario ------------------------------------------------------------------

@pytest.mark.anyio
async def test_temario_mcp_tiene_10_documentos(cliente):
    docs = _lista(await cliente.call_tool("listar_documentos", {}))
    assert len(docs) == 10
    assert docs[3]["nombre"].startswith("03_servidores_mcp")
    assert docs[3]["titulo"].startswith("Módulo 3")


@pytest.mark.anyio
async def test_ver_documento_devuelve_el_temario_real(cliente):
    docs = _lista(await cliente.call_tool("listar_documentos", {}))
    doc = _json(await cliente.call_tool("ver_documento", {"nombre": docs[3]["nombre"]}))
    assert "MCP" in doc["contenido"]


@pytest.mark.anyio
async def test_documento_inexistente_es_error_util(cliente):
    resultado = await cliente.call_tool("ver_documento", {"nombre": "99_nada"})
    assert resultado.is_error
    assert "listar_documentos" in resultado.content[0].text


@pytest.mark.anyio
async def test_el_curso_msp_se_elige_con_la_variable_curso(cliente, monkeypatch):
    monkeypatch.setenv("CURSO", "msp")
    docs = _lista(await cliente.call_tool("listar_documentos", {}))
    nombres = [d["nombre"] for d in docs]
    assert "01_tabla_correcciones" in nombres and "02_F1_redes" in nombres
    tabla = _json(await cliente.call_tool("ver_documento", {"nombre": "01_tabla_correcciones"}))
    assert "C-14" in tabla["contenido"]


# --- Ver solo una semana (ahorro de tokens) -----------------------------------

@pytest.mark.anyio
async def test_ver_semana_msp_da_la_fila_y_los_videos_de_la_fase(cliente, monkeypatch):
    monkeypatch.setenv("CURSO", "msp")
    semana = _json(await cliente.call_tool("ver_semana", {"numero": 1}))["encontrado"][0]
    assert semana["documento"] == "02_F1_redes"
    assert semana["calendario"].splitlines()[1].startswith("1\tModelo OSI")
    assert any("professormesser.com" in v for v in semana["videos"])
    # mucho menos que el documento entero + la tabla de correcciones
    assert len(json.dumps(semana)) < 3000


@pytest.mark.anyio
async def test_ver_semana_msp_9_no_confunde_la_nota_de_c01(cliente, monkeypatch):
    monkeypatch.setenv("CURSO", "msp")
    semana = _json(await cliente.call_tool("ver_semana", {"numero": 9}))["encontrado"]
    assert len(semana) == 1 and "\n9\tConceptos generales" in semana[0]["calendario"]


@pytest.mark.anyio
async def test_ver_semana_mcp_entiende_rangos(cliente):
    semana = _json(await cliente.call_tool("ver_semana", {"numero": 4}))["encontrado"][0]
    assert "Semanas 3–4" in semana["calendario"] and "Módulo 3" in semana["calendario"]


@pytest.mark.anyio
async def test_ver_semana_inexistente_es_error_util(cliente):
    resultado = await cliente.call_tool("ver_semana", {"numero": 50})
    assert resultado.is_error and "ver_documento" in resultado.content[0].text


# --- Búsqueda en el temario (la "R" de RAG) ------------------------------------

@pytest.mark.anyio
@pytest.mark.parametrize("consulta, esperado", [
    ("Security+ SY0-701", "C-01"),
    ("ISC2 CC gratis", "C-05"),
    ("escanear red Nmap", "C-12"),
    ("transporte SSE MCP", "C-14"),
])
async def test_buscar_en_temario_encuentra_la_correccion(cliente, monkeypatch, consulta, esperado):
    monkeypatch.setenv("CURSO", "msp")
    resultados = _lista(await cliente.call_tool("buscar_en_temario", {"texto": consulta}))
    assert resultados[0]["fuente"] == "01_tabla_correcciones"
    assert resultados[0]["texto"].startswith(esperado)
    assert "Corrección vigente" in resultados[0]["cabecera"]  # la fila llega con su cabecera


@pytest.mark.anyio
async def test_buscar_en_temario_tambien_busca_en_progreso(cliente, monkeypatch, tmp_path):
    monkeypatch.setenv("CURSO", "msp")
    (tmp_path / "PROGRESO.md").write_text(
        "Correcciones añadidas\nID\tDetectado\tCorrección\n"
        "C-22\tS1\tMac Apple Silicon: VirtualBox solo ARM64\n", encoding="utf-8")
    resultados = _lista(await cliente.call_tool("buscar_en_temario", {"texto": "Apple Silicon VirtualBox"}))
    assert resultados[0]["fuente"] == "PROGRESO.md" and resultados[0]["texto"].startswith("C-22")


@pytest.mark.anyio
async def test_buscar_en_temario_es_mucho_mas_barato_que_leer_la_tabla(cliente, monkeypatch):
    monkeypatch.setenv("CURSO", "msp")
    busqueda = await cliente.call_tool("buscar_en_temario", {"texto": "Security+ SY0-701", "max_resultados": 2})
    tabla = await cliente.call_tool("ver_documento", {"nombre": "01_tabla_correcciones"})
    assert sum(len(c.text) for c in busqueda.content) < len(tabla.content[0].text) / 4


@pytest.mark.anyio
async def test_buscar_sin_coincidencias_es_error_util(cliente, monkeypatch):
    monkeypatch.setenv("CURSO", "msp")
    resultado = await cliente.call_tool("buscar_en_temario", {"texto": "zzzqqq"})
    assert resultado.is_error and "ver_documento" in resultado.content[0].text


# --- PROGRESO.md --------------------------------------------------------------

PROGRESO_MSP = """PROGRESO — prueba

Estado actual
Semana\t1
Registro de sesiones
28/10\tS1 con muchísimo detalle
Pendientes abiertos
[x] Tarea ya hecha
[ ] Tarea abierta
"""


@pytest.fixture
def progreso_msp(tmp_path, monkeypatch):
    monkeypatch.setenv("CURSO", "msp")
    ruta = tmp_path / "PROGRESO.md"
    ruta.write_text(PROGRESO_MSP, encoding="utf-8")
    return ruta


@pytest.mark.anyio
async def test_progreso_msp_por_defecto_es_un_resumen(cliente, progreso_msp):
    r = _json(await cliente.call_tool("leer_progreso", {}))
    assert "Semana\t1" in r["contenido"] and "[ ] Tarea abierta" in r["contenido"]
    assert "muchísimo detalle" not in r["contenido"]   # Registro de sesiones fuera
    assert "Tarea ya hecha" not in r["contenido"]       # [x] fuera
    assert "Registro de sesiones" in r["otros_apartados"]


@pytest.mark.anyio
async def test_progreso_msp_apartado_y_todo(cliente, progreso_msp):
    r = _json(await cliente.call_tool("leer_progreso", {"apartado": "Registro de sesiones"}))
    assert r["contenido"] == "28/10\tS1 con muchísimo detalle"
    todo = _json(await cliente.call_tool("leer_progreso", {"apartado": "todo"}))
    assert todo["contenido"] == PROGRESO_MSP


@pytest.mark.anyio
async def test_progreso_msp_resumen_incluye_las_notas_del_tutor(cliente, progreso_msp):
    await cliente.call_tool("anotar_progreso", {"texto": "S3 hecha."})
    r = _json(await cliente.call_tool("leer_progreso", {}))
    assert "S3 hecha." in r["contenido"]


@pytest.mark.anyio
async def test_progreso_apartado_inexistente_es_error_util(cliente, progreso_msp):
    resultado = await cliente.call_tool("leer_progreso", {"apartado": "Nada"})
    assert resultado.is_error and "Disponibles" in resultado.content[0].text

@pytest.mark.anyio
async def test_leer_progreso(cliente):
    assert "Sesión 1" in _json(await cliente.call_tool("leer_progreso", {}))["contenido"]


@pytest.mark.anyio
async def test_anotar_progreso_solo_anade(cliente, tmp_path):
    await cliente.call_tool("anotar_progreso", {"texto": "S2 aprobada."})
    texto = (tmp_path / "PROGRESO.md").read_text(encoding="utf-8")
    assert texto.startswith("# PROGRESO de prueba\n\nSesión 1.")  # lo anterior intacto
    assert "### Nota del tutor" in texto and texto.rstrip().endswith("S2 aprobada.")


@pytest.mark.anyio
async def test_sin_progreso_es_error_util(cliente, tmp_path, monkeypatch):
    monkeypatch.setenv("PROGRESO_MD", str(tmp_path / "no_existe.md"))
    resultado = await cliente.call_tool("leer_progreso", {})
    assert resultado.is_error and "Pide al alumno" in resultado.content[0].text


# --- Respuestas de examen -----------------------------------------------------

@pytest.mark.anyio
async def test_guardar_y_ver_respuestas_por_tema(cliente):
    base = {"pregunta": "¿Capa de TCP?", "comentario": "Transporte."}
    await cliente.call_tool("guardar_respuesta", {**base, "tema": "S1-OSI", "respuesta": "4", "correcta": True})
    r = _json(await cliente.call_tool("guardar_respuesta",
                                      {**base, "tema": "S1-OSI", "respuesta": "3", "correcta": False}))
    assert r == {"tema": "S1-OSI", "respondidas": 2, "correctas": 1, "porcentaje": 50}

    todo = _json(await cliente.call_tool("ver_respuestas", {}))
    assert todo["ultimos_fallos"][0]["respuesta"] == "3"


@pytest.mark.anyio
async def test_prompt_examen_por_tema(cliente):
    prompt = await cliente.get_prompt("examen", {"tema": "S1-OSI"})
    texto = prompt.messages[0].content.text
    assert "S1-OSI" in texto and "guardar_respuesta" in texto


# --- Archivos del alumno: solo lectura y con límites --------------------------

@pytest.mark.anyio
async def test_leer_archivo_del_proyecto(cliente):
    archivo = _json(await cliente.call_tool("leer_archivo", {"ruta": "tienda/db.py"}))
    assert "def conectar" in archivo["contenido"]


@pytest.mark.anyio
@pytest.mark.parametrize("ruta", [".env", "../../etc/passwd", "/etc/passwd", ".git/config", "tienda.db"])
async def test_leer_archivo_bloquea_lo_sensible(cliente, ruta):
    resultado = await cliente.call_tool("leer_archivo", {"ruta": ruta})
    assert resultado.is_error


@pytest.mark.anyio
async def test_listar_archivos_no_muestra_ocultos(cliente):
    rutas = [c.text for c in (await cliente.call_tool("listar_archivos", {})).content]  # str: texto tal cual
    assert "tienda/db.py" in rutas
    assert not any(r.startswith(".") or "/." in r or r.endswith(".db") for r in rutas)
