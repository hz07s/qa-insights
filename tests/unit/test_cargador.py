"""Pruebas unitarias del cargador de metricas (no usan el SUT ni el navegador)."""

import sqlite3

import pytest

from qa_insights import cargar, conectar, exportar, leer_junit

pytestmark = [pytest.mark.modulo("metricas"), pytest.mark.tecnica("particiones")]


def junit(casos: str, timestamp: str = "2026-12-01T10:00:00") -> str:
    suite = f'<testsuite name="pytest" time="3.5" timestamp="{timestamp}">{casos}</testsuite>'
    return f'<?xml version="1.0" encoding="utf-8"?>\n<testsuites>{suite}</testsuites>'


def caso(nombre, cuerpo="", modulo="auth", tipo="e2e", archivo="tests.e2e.test_auth"):
    return f"""<testcase classname="{archivo}" name="{nombre}" time="0.5">
<properties><property name="modulo" value="{modulo}"/><property name="tecnica" value="flujo"/>
<property name="tipo" value="{tipo}"/></properties>{cuerpo}</testcase>"""


APROBADO = caso("test_ok")
FALLIDO = caso("test_mal", '<failure message="assert 1 == 2">trace</failure>')
ERROR = caso("test_err", '<error message="fixture rota">trace</error>')
XFAIL = caso("test_bug[1-x]", '<skipped type="pytest.xfail" message="BUG-001: algo"/>')
SKIP = caso("test_skip", '<skipped type="pytest.skip" message="sin Chrome"/>')


@pytest.fixture
def con(tmp_path) -> sqlite3.Connection:
    return conectar(tmp_path / "qa.db")


def escribir(tmp_path, contenido, nombre="junit.xml"):
    ruta = tmp_path / nombre
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


def test_mapea_cada_estado_de_junit(tmp_path):
    datos = leer_junit(escribir(tmp_path, junit(APROBADO + FALLIDO + ERROR + XFAIL + SKIP)))

    estados = {c["nombre"]: c["estado"] for c in datos["casos"]}
    assert estados == {
        "test_ok": "aprobado",
        "test_mal": "fallido",
        "test_err": "error",
        "test_bug[1-x]": "defecto_conocido",
        "test_skip": "omitido",
    }


def test_construye_nodeid_y_agrupa_parametrizados(tmp_path):
    (c,) = leer_junit(escribir(tmp_path, junit(XFAIL)))["casos"]

    assert c["nodeid"] == "tests/e2e/test_auth.py::test_bug[1-x]"
    assert c["funcion"] == "test_bug"
    assert (c["modulo"], c["tipo"], c["tecnica"]) == ("auth", "e2e", "flujo")


def test_tasa_de_aprobacion_excluye_omitidos(tmp_path, con):
    cargar(escribir(tmp_path, junit(APROBADO + FALLIDO + SKIP)), con, "local", "abc", "main")

    total, aprobados, fallidos, tasa = con.execute(
        "SELECT total, aprobados, fallidos, tasa_aprobacion_pct FROM v_resumen_ejecucion"
    ).fetchone()
    assert (total, aprobados, fallidos) == (3, 1, 1)
    assert tasa == 50.0  # 1 de 2 ejecutados; el omitido no cuenta


def test_cargar_el_mismo_xml_dos_veces_no_duplica(tmp_path, con):
    ruta = escribir(tmp_path, junit(APROBADO))

    assert cargar(ruta, con, "local", "abc", "main") is not None
    assert cargar(ruta, con, "local", "abc", "main") is None
    assert con.execute("SELECT COUNT(*) FROM resultado").fetchone()[0] == 1


def test_detecta_caso_inestable_entre_ejecuciones(tmp_path, con):
    """Aprobado -> fallido -> aprobado = 2 cambios: es flaky."""
    for i, cuerpo in enumerate(["", '<failure message="x"/>', ""]):
        xml = junit(caso("test_flaky", cuerpo), timestamp=f"2026-12-0{i + 1}T10:00:00")
        cargar(escribir(tmp_path, xml, f"r{i}.xml"), con, "ci", f"c{i}", "main")

    nodeid, cambios = con.execute("SELECT nodeid, cambios FROM v_casos_inestables").fetchone()
    assert nodeid.endswith("::test_flaky")
    assert cambios == 2


def test_un_defecto_conocido_no_cuenta_como_inestable(tmp_path, con):
    for i in range(2):
        xml = junit(XFAIL, timestamp=f"2026-12-0{i + 1}T10:00:00")
        cargar(escribir(tmp_path, xml, f"r{i}.xml"), con, "ci", f"c{i}", "main")

    assert con.execute("SELECT COUNT(*) FROM v_casos_inestables").fetchone()[0] == 0


def test_exporta_csv_con_bom_para_power_bi(tmp_path, con):
    cargar(escribir(tmp_path, junit(APROBADO)), con, "local", "abc", "main")

    archivos = exportar(con, tmp_path / "export")

    resumen = tmp_path / "export" / "v_resumen_ejecucion.csv"
    assert resumen in archivos
    assert resumen.read_bytes().startswith(b"\xef\xbb\xbf")
    assert resumen.read_text(encoding="utf-8-sig").splitlines()[0].startswith("ejecucion_id,")
