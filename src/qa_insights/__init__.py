"""qa-insights: carga resultados JUnit en SQLite y exporta metricas de calidad.

Uso:
    qa-insights cargar reports/junit.xml [--origen ci] [--commit SHA] [--rama main]
    qa-insights resumen
    qa-insights exportar            # CSV en data/export/ para Power BI
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sqlite3
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DB_POR_DEFECTO = RAIZ / "data" / "qa.db"
ESQUEMA = RAIZ / "db" / "schema.sql"
DEFECTOS = RAIZ / "docs" / "defectos.csv"
EXPORT = RAIZ / "data" / "export"


# ---------------------------------------------------------------- conexion
def conectar(db: Path = DB_POR_DEFECTO) -> sqlite3.Connection:
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(ESQUEMA.read_text(encoding="utf-8"))
    return con


# ------------------------------------------------------------- lectura JUnit
def _nodeid(classname: str, name: str) -> tuple[str, str]:
    """'tests.e2e.test_auth' + 'test_x[a]' -> ('tests/e2e/test_auth.py::test_x[a]', archivo)."""
    archivo = classname.replace(".", "/") + ".py"
    return f"{archivo}::{name}", archivo


def _estado(tc: ET.Element) -> tuple[str, str | None]:
    for etiqueta, estado in (("failure", "fallido"), ("error", "error")):
        nodo = tc.find(etiqueta)
        if nodo is not None:
            return estado, (nodo.get("message") or "")[:500]
    omitido = tc.find("skipped")
    if omitido is not None:
        if omitido.get("type") == "pytest.xfail":
            return "defecto_conocido", omitido.get("message")
        return "omitido", omitido.get("message")
    return "aprobado", None


def leer_junit(ruta: Path) -> dict:
    raiz = ET.parse(ruta).getroot()
    suite = raiz if raiz.tag == "testsuite" else raiz.find("testsuite")
    casos = []
    for tc in suite.iter("testcase"):
        props = {p.get("name"): p.get("value") for p in tc.iter("property")}
        nodeid, archivo = _nodeid(tc.get("classname", ""), tc.get("name", ""))
        estado, mensaje = _estado(tc)
        casos.append(
            {
                "nodeid": nodeid,
                "archivo": archivo,
                "nombre": tc.get("name"),
                "funcion": re.sub(r"\[.*\]$", "", tc.get("name", "")),
                "tipo": props.get("tipo", "otro"),
                "modulo": props.get("modulo", "sin_clasificar"),
                "tecnica": props.get("tecnica", "sin_clasificar"),
                "estado": estado,
                "duracion_s": float(tc.get("time", 0)),
                "mensaje": mensaje,
            }
        )
    return {
        "iniciada_en": suite.get("timestamp") or datetime.now().isoformat(timespec="seconds"),
        "duracion_s": float(suite.get("time", 0)),
        "casos": casos,
    }


# ------------------------------------------------------------------- carga
def _git(*args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", *args], cwd=RAIZ, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def cargar(ruta: Path, con: sqlite3.Connection, origen: str, commit: str | None, rama: str | None):
    datos = leer_junit(ruta)
    cur = con.execute(
        "INSERT OR IGNORE INTO ejecucion"
        " (iniciada_en, origen, commit_sha, rama, duracion_s, archivo) VALUES (?, ?, ?, ?, ?, ?)",
        (
            datos["iniciada_en"],
            origen,
            commit or _git("rev-parse", "--short", "HEAD"),
            rama or _git("rev-parse", "--abbrev-ref", "HEAD"),
            datos["duracion_s"],
            ruta.name,
        ),
    )
    if cur.rowcount == 0:
        print(f"Ya estaba cargada: {ruta} ({datos['iniciada_en']})")
        return None
    ejecucion_id = cur.lastrowid

    for c in datos["casos"]:
        con.execute(
            "INSERT INTO caso (nodeid, archivo, nombre, funcion, tipo, modulo, tecnica)"
            " VALUES (:nodeid, :archivo, :nombre, :funcion, :tipo, :modulo, :tecnica)"
            " ON CONFLICT (nodeid) DO UPDATE SET tipo = excluded.tipo,"
            " modulo = excluded.modulo, tecnica = excluded.tecnica",
            c,
        )
        caso_id = con.execute("SELECT id FROM caso WHERE nodeid = ?", (c["nodeid"],)).fetchone()[0]
        con.execute(
            "INSERT INTO resultado (ejecucion_id, caso_id, estado, duracion_s, mensaje)"
            " VALUES (?, ?, ?, ?, ?)",
            (ejecucion_id, caso_id, c["estado"], c["duracion_s"], c["mensaje"]),
        )
    sincronizar_defectos(con)
    con.commit()
    return ejecucion_id


def sincronizar_defectos(con: sqlite3.Connection, ruta: Path = DEFECTOS):
    if not ruta.exists():
        return
    with ruta.open(encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    con.executemany(
        "INSERT INTO defecto (id, titulo, modulo, severidad, prioridad, tipo, estado, caso,"
        " detectado_en) VALUES (:id, :titulo, :modulo, :severidad, :prioridad, :tipo, :estado,"
        " :caso, :detectado_en) ON CONFLICT (id) DO UPDATE SET titulo = excluded.titulo,"
        " severidad = excluded.severidad, prioridad = excluded.prioridad,"
        " estado = excluded.estado",
        filas,
    )


# --------------------------------------------------------------- reportes
def resumen(con: sqlite3.Connection) -> str:
    fila = con.execute(
        "SELECT * FROM v_resumen_ejecucion ORDER BY ejecucion_id DESC LIMIT 1"
    ).fetchone()
    if not fila:
        return "No hay ejecuciones cargadas."
    cols = [d[0] for d in con.execute("SELECT * FROM v_resumen_ejecucion LIMIT 0").description]
    r = dict(zip(cols, fila, strict=True))
    lineas = [
        f"Ejecucion #{r['ejecucion_id']} ({r['iniciada_en']}, {r['origen']}, {r['commit_sha']})",
        f"  {r['total']} casos: {r['aprobados']} aprobados, {r['fallidos']} fallidos, "
        f"{r['defectos_conocidos']} defectos conocidos, {r['omitidos']} omitidos",
        f"  Tasa de aprobacion: {r['tasa_aprobacion_pct']} %  |  Duracion: {r['duracion_s']} s",
        "",
        "Por modulo (historico):",
    ]
    for modulo, casos, _, fallas, conocidos, tasa in con.execute(
        "SELECT * FROM v_fallas_por_modulo ORDER BY tasa_falla_pct DESC, modulo"
    ):
        lineas.append(
            f"  {modulo:<15} {casos:>3} casos  {fallas:>3} fallas ({tasa} %)"
            f"  {conocidos:>3} defectos conocidos"
        )
    inestables = con.execute("SELECT COUNT(*) FROM v_casos_inestables").fetchone()[0]
    abiertos = con.execute("SELECT COUNT(*) FROM defecto WHERE estado = 'abierto'").fetchone()[0]
    lineas += ["", f"Casos inestables: {inestables}  |  Defectos abiertos: {abiertos}"]
    return "\n".join(lineas)


OBJETOS_EXPORTADOS = [
    "ejecucion", "caso", "resultado", "defecto",
    "v_resumen_ejecucion", "v_fallas_por_modulo", "v_casos_inestables",
    "v_casos_por_tecnica", "v_duracion_por_tipo",
]  # fmt: skip


def exportar(con: sqlite3.Connection, destino: Path = EXPORT) -> list[Path]:
    """Un CSV por tabla y vista. UTF-8 con BOM para que Power BI y Excel lean bien las tildes."""
    destino.mkdir(parents=True, exist_ok=True)
    archivos = []
    for objeto in OBJETOS_EXPORTADOS:
        cur = con.execute(f"SELECT * FROM {objeto}")  # nombres fijos, no entrada del usuario
        ruta = destino / f"{objeto}.csv"
        with ruta.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow([d[0] for d in cur.description])
            w.writerows(cur)
        archivos.append(ruta)
    return archivos


# --------------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="qa-insights", description=__doc__.splitlines()[0])
    p.add_argument("--db", type=Path, default=DB_POR_DEFECTO)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cargar", help="carga uno o mas JUnit XML")
    c.add_argument("xml", type=Path, nargs="+")
    c.add_argument(
        "--origen", choices=["local", "ci"], default=os.environ.get("QA_ORIGEN", "local")
    )
    c.add_argument("--commit")
    c.add_argument("--rama")
    sub.add_parser("resumen", help="muestra la ultima ejecucion y las fallas por modulo")
    sub.add_parser("exportar", help="exporta tablas y vistas a CSV para Power BI")
    args = p.parse_args(argv)

    con = conectar(args.db)
    if args.cmd == "cargar":
        for xml in args.xml:
            if cargar(xml, con, args.origen, args.commit, args.rama):
                print(f"Cargada: {xml}")
        print()
        print(resumen(con))
    elif args.cmd == "resumen":
        print(resumen(con))
    else:
        for ruta in exportar(con):
            print(ruta.relative_to(RAIZ))
