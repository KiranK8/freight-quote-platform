"""Build the interactive entity-relationship diagram docs/erd/database_erd.html.

Sources, read only:
  - the live database catalog: tables, views, columns, types, comments, primary keys,
    unique keys and the enforced foreign keys
  - the dbt manifest (dbt_project/target/manifest.json): model descriptions, column
    descriptions, unique and relationships tests, and which model is built from which
  - docs/erd/joins.yaml: lanes, subject groups, table roles, grains of dbt tables and the
    documented joins between tables without foreign keys

Every join in joins.yaml is checked against the catalog; an unknown table or column
stops the script, so the diagram never shows a join that does not work.

The manifest is refreshed by every dbt run (.\\scripts\\dbt.ps1 build or parse). Run
this script again after schema changes, e.g. when phase 12 adds the gold tables.

Usage (from the project root, venv active):
    python scripts/generate_erd.py            write docs/erd/database_erd.html
    python scripts/generate_erd.py --check    validate and print a summary only
    python scripts/generate_erd.py --schema ref    only schema ref: docs/erd/ref_erd.html
"""

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))  # make "common" importable

from common.db import DatabaseUnavailable, connect  # noqa: E402

JOINS_FILE = PROJECT_ROOT / "docs" / "erd" / "joins.yaml"
MANIFEST_FILE = PROJECT_ROOT / "dbt_project" / "target" / "manifest.json"
TEMPLATE_FILE = PROJECT_ROOT / "scripts" / "erd_template.html"
OUTPUT_FILE = PROJECT_ROOT / "docs" / "erd" / "database_erd.html"
DATA_PLACEHOLDER = '"__ERD_DATA__"'

SCHEMAS = ("ops", "bronze", "silver", "ref", "app", "quote", "gold")

CATALOG_SQL = """
SELECT n.nspname, c.relname,
       CASE c.relkind WHEN 'v' THEN 'view' WHEN 'm' THEN 'materialized view' ELSE 'table' END,
       obj_description(c.oid, 'pg_class'),
       (SELECT json_agg(json_build_object(
                   'n', a.attname, 't', format_type(a.atttypid, a.atttypmod),
                   'nn', a.attnotnull, 'c', col_description(c.oid, a.attnum))
               ORDER BY a.attnum)
          FROM pg_attribute a
         WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped),
       (SELECT json_agg(json_build_object(
                   'type', con.contype, 'name', con.conname,
                   'cols', (SELECT json_agg(a.attname ORDER BY k.ord)
                              FROM unnest(con.conkey) WITH ORDINALITY k(attnum, ord)
                              JOIN pg_attribute a
                                ON a.attrelid = con.conrelid AND a.attnum = k.attnum),
                   'ref', rn.nspname || '.' || rc.relname,
                   'ref_cols', (SELECT json_agg(a.attname ORDER BY k.ord)
                                  FROM unnest(con.confkey) WITH ORDINALITY k(attnum, ord)
                                  JOIN pg_attribute a ON a.attrelid = con.confrelid
                                   AND a.attnum = k.attnum)))
          FROM pg_constraint con
          LEFT JOIN pg_class rc ON rc.oid = con.confrelid
          LEFT JOIN pg_namespace rn ON rn.oid = rc.relnamespace
         WHERE con.conrelid = c.oid AND con.contype IN ('p', 'u', 'f'))
  FROM pg_class c
  JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE n.nspname = ANY(%s) AND c.relkind IN ('r', 'p', 'v', 'm')
 ORDER BY 1, 2
"""

# Long PostgreSQL type names shortened for the diagram.
TYPE_SHORT = [
    ("timestamp with time zone", "timestamptz"),
    ("timestamp without time zone", "timestamp"),
    ("character varying", "varchar"),
    ("character", "char"),
    ("double precision", "float8"),
    ("boolean", "bool"),
]

COLUMN_REF = re.compile(r"^(\w+)\.(\w+)(?:\.(\w+)|\(([\w\s,]+)\))$")


class ErdError(Exception):
    """Raised when joins.yaml does not match the database."""


def short_type(pg_type: str) -> str:
    for long, short in TYPE_SHORT:
        pg_type = pg_type.replace(long, short)
    return pg_type


def parse_ref(text: str) -> tuple[str, list[str]]:
    """'quote.rfq.customer_id' or 'ref.zone_band(tariff_id, zone)' -> (table id, columns)."""
    m = COLUMN_REF.match(text.strip())
    if not m:
        raise ErdError(f"cannot read column reference {text!r}")
    schema, table, single, multi = m.groups()
    cols = [single] if single else [c.strip() for c in multi.split(",")]
    return f"{schema}.{table}", cols


def read_catalog(conn) -> dict[str, dict]:
    tables = {}
    for schema, name, kind, comment, cols, cons in conn.execute(CATALOG_SQL, (list(SCHEMAS),)):
        cons = cons or []
        tables[f"{schema}.{name}"] = {
            "schema": schema,
            "name": name,
            "kind": kind,
            "comment": comment,
            "cols": cols or [],
            "pk": next((c["cols"] for c in cons if c["type"] == "p"), []),
            "uks": [c["cols"] for c in cons if c["type"] == "u"],
            "fks": [c for c in cons if c["type"] == "f"],
        }
    return tables


def read_manifest(path: Path) -> dict | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def git_commit() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def build(catalog: dict[str, dict], manifest: dict | None, spec: dict) -> dict:
    """Combine catalog, manifest and joins.yaml into the data the diagram draws."""
    warnings: list[str] = []

    def require(table_id: str, cols: list[str], where: str) -> None:
        if table_id not in catalog:
            raise ErdError(f"{where}: table {table_id} does not exist")
        names = {c["n"] for c in catalog[table_id]["cols"]}
        missing = [c for c in cols if c not in names]
        if missing:
            raise ErdError(f"{where}: {table_id} has no column {', '.join(missing)}")

    # --- dbt: relation names, descriptions, tests, lineage -------------------------------
    dbt_nodes: dict[str, dict] = {}  # table id -> manifest node
    relation_of: dict[str, str] = {}  # manifest unique_id -> table id
    unique_tests: dict[str, set[str]] = {}
    tested_links: list[tuple[str, str, str, str]] = []  # child, column, parent, parent column
    if manifest:
        for uid, node in manifest["nodes"].items():
            if node["resource_type"] in ("model", "seed", "snapshot"):
                tid = f"{node['schema']}.{node.get('alias') or node['name']}"
                relation_of[uid] = tid
                dbt_nodes[tid] = node
        for uid, src in manifest.get("sources", {}).items():
            relation_of[uid] = f"{src['schema']}.{src.get('identifier') or src['name']}"
        for node in manifest["nodes"].values():
            meta = node.get("test_metadata") or {}
            if node["resource_type"] != "test" or meta.get("name") not in (
                "unique",
                "relationships",
            ):
                continue
            child = relation_of.get(node.get("attached_node") or "")
            if not child:
                continue
            if meta["name"] == "unique":
                unique_tests.setdefault(child, set()).add(node["column_name"])
            else:
                parents = [
                    relation_of[d]
                    for d in node["depends_on"]["nodes"]
                    if d in relation_of and relation_of[d] != child
                ]
                if parents:
                    tested_links.append(
                        (child, node["column_name"], parents[0], meta["kwargs"]["field"])
                    )
    else:
        warnings.append(
            f"{MANIFEST_FILE.relative_to(PROJECT_ROOT).as_posix()} not found: "
            "no dbt descriptions, tests or lineage (run .\\scripts\\dbt.ps1 parse)"
        )

    # --- tables -------------------------------------------------------------------------
    role_of = {tid: role for role, ids in (spec.get("roles") or {}).items() for tid in ids}
    group_of: dict[str, tuple[str, int]] = {}
    for schema, groups in (spec.get("groups") or {}).items():
        for group, names in groups.items():
            for pos, name in enumerate(names):
                tid = f"{schema}.{name}"
                if tid not in catalog:
                    warnings.append(f"groups: {tid} does not exist (ignored)")
                group_of[tid] = (group, pos)
    for tid in role_of:
        if tid not in catalog:
            warnings.append(f"roles: {tid} does not exist (ignored)")
    keys = spec.get("keys") or {}
    for tid, cols in keys.items():
        require(tid, cols, "keys")

    def default_role(t: dict) -> str:
        if t["schema"] == "gold":
            for prefix, role in (
                ("fct_", "fact"),
                ("fact_", "fact"),
                ("dim_", "dimension"),
                ("bridge_", "bridge"),
                ("brg_", "bridge"),
            ):
                if t["name"].startswith(prefix):
                    return role
        return spec["default_roles"].get(t["schema"], "dimension")

    tables = []
    for tid, t in catalog.items():
        node = dbt_nodes.get(tid)
        dbt_cols = (node or {}).get("columns", {})
        if node:
            owner = {"model": "dbt model", "seed": "dbt seed", "snapshot": "dbt snapshot"}[
                node["resource_type"]
            ]
        else:
            owner = "SQL migration"
        uks = [list(u) for u in t["uks"]] + [[c] for c in sorted(unique_tests.get(tid, ()))]
        grain = t["pk"] or keys.get(tid) or (uks[0] if uks else [])
        grain_source = (
            "primary key"
            if t["pk"]
            else "joins.yaml"
            if tid in keys
            else "unique key"
            if uks
            else ""
        )
        group, pos = group_of.get(tid, ("Other", 999))
        tables.append(
            {
                "id": tid,
                "schema": t["schema"],
                "name": t["name"],
                "kind": t["kind"],
                "owner": owner,
                "role": role_of.get(tid) or default_role(t),
                "group": group,
                "order": pos,
                "desc": ((node or {}).get("description") or t["comment"] or "").strip(),
                "grain": grain,
                "grainSource": grain_source,
                "pk": t["pk"],
                "uks": uks,
                "cols": [
                    {
                        "n": c["n"],
                        "t": short_type(c["t"]),
                        "nn": c["nn"],
                        "d": (
                            c["c"] or (dbt_cols.get(c["n"]) or {}).get("description") or ""
                        ).strip(),
                    }
                    for c in t["cols"]
                ],
                "builtFrom": sorted(
                    {
                        relation_of[d]
                        for d in (node or {}).get("depends_on", {}).get("nodes", [])
                        if relation_of.get(d) in catalog
                    }
                ),
            }
        )
    used_by: dict[str, set[str]] = {}
    for t in tables:
        for src in t["builtFrom"]:
            used_by.setdefault(src, set()).add(t["id"])
    for t in tables:
        t["usedBy"] = sorted(used_by.get(t["id"], ()))
    unplaced = [t["id"] for t in tables if t["group"] == "Other" and t["schema"] != "gold"]
    if unplaced:
        warnings.append(
            f"not in any group of joins.yaml (drawn under 'Other'): {', '.join(unplaced)}"
        )

    # --- links --------------------------------------------------------------------------
    by_id = {t["id"]: t for t in tables}
    audit_targets = {parse_ref(v)[0] for v in (spec.get("audit_columns") or {}).values()}
    links: list[dict] = []
    seen: set[tuple] = set()

    def is_unique(tid: str, cols: list[str]) -> bool:
        t = by_id[tid]
        return sorted(cols) in [sorted(k) for k in [t["pk"], *t["uks"]] if k]

    def add(kind: str, src: str, src_cols: list[str], dst: str, dst_cols: list[str], **extra):
        key = (src, tuple(src_cols), dst, tuple(dst_cols))
        if key in seen:
            return
        seen.add(key)
        card = extra.pop("card", None) or ("1:1" if is_unique(src, src_cols) else "N:1")
        src_cols_info = [c for c in by_id[src]["cols"] if c["n"] in src_cols]
        links.append(
            {
                "id": f"L{len(links) + 1}",
                "kind": kind,
                "from": src,
                "fromCols": src_cols,
                "to": dst,
                "toCols": dst_cols,
                "card": card,
                "optional": not all(c["nn"] for c in src_cols_info),
                "audit": dst in audit_targets,
                **{k: v for k, v in extra.items() if v},
            }
        )

    for tid, t in catalog.items():
        for fk in t["fks"]:
            add("fk", tid, fk["cols"], fk["ref"], fk["ref_cols"], name=fk["name"])

    for i, j in enumerate(spec.get("joins") or []):
        src, src_cols = parse_ref(j["from"])
        dst, dst_cols = parse_ref(j["to"])
        where = f"joins[{i}] {j['from']} -> {j['to']}"
        require(src, src_cols, where)
        require(dst, dst_cols, where)
        kind = j.get("kind", "logical")
        if kind == "logical" and len(src_cols) != len(dst_cols):
            raise ErdError(f"{where}: different number of columns on both sides")
        if kind == "range" and not j.get("condition"):
            raise ErdError(f"{where}: a range join needs a condition")
        add(
            kind,
            src,
            src_cols,
            dst,
            dst_cols,
            card=j.get("card"),
            note=j.get("note"),
            extra=j.get("extra"),
            condition=j.get("condition"),
        )

    for child, col, parent, field in tested_links:
        if child in catalog and parent in catalog:
            add(
                "tested",
                child,
                [col],
                parent,
                [field],
                card=None if is_unique(parent, [field]) else "N:M",
                note=None
                if is_unique(parent, [field])
                else f"{field} is not unique in {parent}: the join can return several rows.",
            )

    for col, target in (spec.get("audit_columns") or {}).items():
        dst, dst_cols = parse_ref(target)
        for t in tables:
            names = {c["n"] for c in t["cols"]}
            if col in names and t["id"] != dst:
                add(
                    "logical",
                    t["id"],
                    [col],
                    dst,
                    dst_cols,
                    note="Load audit: which file load (or extraction run) produced the row.",
                )

    lanes = []
    for lane in spec["lanes"]:
        members = [t for t in tables if t["schema"] in lane["schemas"]]
        lanes.append({**lane, "count": len(members)})

    presets = []
    for p in spec.get("presets") or []:
        missing = [tid for tid in p["tables"] if tid not in catalog]
        if missing:
            raise ErdError(f"presets.{p['id']}: unknown tables {', '.join(missing)}")
        presets.append(p)

    now = datetime.now(ZoneInfo("Europe/Berlin"))
    return {
        "meta": {
            "builtAt": now.strftime("%Y-%m-%d %H:%M"),
            "commit": git_commit(),
            "manifestAt": (manifest or {})
            .get("metadata", {})
            .get("generated_at", "")[:16]
            .replace("T", " "),
            "tables": len(tables),
            "columns": sum(len(t["cols"]) for t in tables),
            "links": len(links),
        },
        "lanes": lanes,
        "groupOrder": {s: list(g) for s, g in (spec.get("groups") or {}).items()},
        "tables": tables,
        "links": links,
        "presets": presets,
        "warnings": warnings,
    }


def scope_to_schema(data: dict, schema: str, spec: dict) -> dict:
    """Reduce the full diagram to one schema; its subject groups become the lanes.

    Joins to tables of other schemas cannot be drawn; they are kept per table in
    "external" so the side panel can list them.
    """
    tables = [t for t in data["tables"] if t["schema"] == schema]
    if not tables:
        raise ErdError(f"schema {schema} has no tables")
    ids = {t["id"] for t in tables}
    links = [x for x in data["links"] if x["from"] in ids and x["to"] in ids]
    for t in tables:
        t["external"] = [
            {
                "out": x["from"] == t["id"],
                "cols": x["fromCols"] if x["from"] == t["id"] else x["toCols"],
                "other": x["to"] if x["from"] == t["id"] else x["from"],
                "otherCols": x["toCols"] if x["from"] == t["id"] else x["fromCols"],
                "kind": x["kind"],
                "card": x["card"],
                "audit": x["audit"],
            }
            for x in data["links"]
            if t["id"] in (x["from"], x["to"]) and not {x["from"], x["to"]} <= ids
        ]

    view = (spec.get("schema_views") or {}).get(schema, {})
    groups = list((spec.get("groups") or {}).get(schema, {}))
    order = view.get("lane_order") or groups
    order += [g for g in groups + [t["group"] for t in tables] if g not in order]
    texts = view.get("texts") or {}
    lanes = []
    for i, group in enumerate(dict.fromkeys(order)):
        count = sum(1 for t in tables if t["group"] == group)
        if not count:
            continue
        lanes.append(
            {
                "id": f"{schema}-{i}",
                "color": schema,
                "schemas": [schema],
                "groups": [group],
                "label": group,
                "columns": 1 if count <= 4 else 2,
                "text": texts.get(group, ""),
                "count": count,
            }
        )

    presets = []
    for p in data["presets"]:
        inside = [tid for tid in p["tables"] if tid in ids]
        if len(inside) >= 3:
            label = p["label"].split(" (")[0]
            presets.append({**p, "tables": inside, "label": f"{label} ({schema} tables only)"})

    meta = {
        **data["meta"],
        "scope": schema,
        "title": view.get("title") or f"Schema {schema}: ERD",
        "tables": len(tables),
        "columns": sum(len(t["cols"]) for t in tables),
        "links": len(links),
        "external": sum(len(t["external"]) for t in tables),
    }
    return {
        **data,
        "meta": meta,
        "lanes": lanes,
        "tables": tables,
        "links": links,
        "presets": presets,
    }


def render(data: dict) -> str:
    template = TEMPLATE_FILE.read_text(encoding="utf-8")
    if DATA_PLACEHOLDER not in template:
        raise ErdError(f"placeholder {DATA_PLACEHOLDER} missing in {TEMPLATE_FILE.name}")
    # "</" would end the script element early.
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return template.replace(DATA_PLACEHOLDER, payload)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the interactive database diagram.")
    parser.add_argument("--check", action="store_true", help="validate only, do not write")
    parser.add_argument(
        "--schema",
        choices=SCHEMAS,
        help="only this schema; writes docs/erd/<schema>_erd.html",
    )
    args = parser.parse_args(argv)
    output = OUTPUT_FILE.with_name(f"{args.schema}_erd.html") if args.schema else OUTPUT_FILE
    try:
        with JOINS_FILE.open(encoding="utf-8") as f:
            spec = yaml.safe_load(f)
        with connect(autocommit=True) as conn:
            catalog = read_catalog(conn)
        data = build(catalog, read_manifest(MANIFEST_FILE), spec)
        if args.schema:
            data = scope_to_schema(data, args.schema, spec)
    except (ErdError, DatabaseUnavailable) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    for w in data["warnings"]:
        print(f"WARNING: {w}")
    kinds: dict[str, int] = {}
    for link in data["links"]:
        kinds[link["kind"]] = kinds.get(link["kind"], 0) + 1
    print(f"Tables and views: {data['meta']['tables']}, columns: {data['meta']['columns']}")
    print(
        "Joins: "
        + ", ".join(f"{k} {v}" for k, v in sorted(kinds.items()))
        + f" (load audit: {sum(1 for x in data['links'] if x['audit'])})"
    )
    for lane in data["lanes"]:
        print(f"  {lane['label']:<26} {lane['count']:>3} tables")
    if "external" in data["meta"]:
        print(f"Joins to other schemas (listed in the side panel): {data['meta']['external']}")
    if args.check:
        print("\nCheck only: nothing written.")
        return 0
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="\n") as f:
        f.write(render(data))
    size_kb = output.stat().st_size // 1024
    print(f"\nWritten: {output.relative_to(PROJECT_ROOT).as_posix()} ({size_kb} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
