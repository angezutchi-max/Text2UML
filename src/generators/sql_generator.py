"""Générateur déterministe de schéma SQL DDL (SQLite / ANSI SQL) à partir du modèle de classes."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Set, Tuple
from src.generators.template_engine import render_template

MAPPING_TYPES_SQL = {
    "int": "INTEGER",
    "integer": "INTEGER",
    "long": "INTEGER",
    "short": "INTEGER",
    "byte": "INTEGER",
    "float": "REAL",
    "double": "REAL",
    "bool": "INTEGER",
    "boolean": "INTEGER",
    "string": "TEXT",
    "str": "TEXT",
    "text": "TEXT",
    "date": "TEXT",
    "datetime": "TEXT",
    "time": "TEXT",
}


def _type_uml_vers_sql(type_uml: str) -> str:
    t = type_uml.strip().lower()
    return MAPPING_TYPES_SQL.get(t, "TEXT")


def _vers_snake_case(nom: str) -> str:
    s = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", nom)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s).lower()


def generer_sql_ddl(modele: Dict[str, Any]) -> str:
    """Génère le script DDL SQL complet pour le modèle de classes validé."""
    classes = modele.get("classes", [])
    relations = modele.get("relations", [])

    tables_dict: Dict[str, Dict[str, Any]] = {}

    # 1. Création des tables de classes (hors énumérations pures)
    for cls in classes:
        if cls.get("kind") == "enumeration":
            continue
        nom_classe = cls.get("name")
        nom_table = _vers_snake_case(nom_classe)
        colonnes: List[Dict[str, Any]] = []

        for attr in cls.get("attributes", []):
            nom_col = _vers_snake_case(attr.get("name"))
            if nom_col == "id":
                continue  # 'id' est déjà la clé primaire générée
            sql_type = _type_uml_vers_sql(attr.get("type", "string"))
            colonnes.append({"name": nom_col, "type": sql_type, "not_null": False})

        tables_dict[nom_classe] = {
            "name": nom_table,
            "class_name": nom_classe,
            "columns": colonnes,
            "foreign_keys": [],
        }

    # 2. Analyse des relations pour les clés étrangères et tables de jointure
    join_tables: List[Dict[str, Any]] = []
    join_tables_vus: Set[Tuple[str, str]] = set()

    for rel in relations:
        src = rel.get("source_class") or rel.get("source")
        tgt = rel.get("target_class") or rel.get("target")
        type_rel = rel.get("type", "association")
        sc = str(rel.get("source_cardinality", "")).strip()
        tc = str(rel.get("target_cardinality", "")).strip()

        if src not in tables_dict or tgt not in tables_dict:
            continue

        src_table = tables_dict[src]["name"]
        tgt_table = tables_dict[tgt]["name"]

        # Héritage : la table enfant hérite de la clé primaire de la table parente
        if type_rel in ("inheritance", "héritage"):
            tables_dict[src]["foreign_keys"].append({
                "column": "id",
                "target_table": tgt_table,
            })
            continue

        est_src_many = "*" in sc or "n" in sc
        est_tgt_many = "*" in tc or "n" in tc

        # Cas plusieurs-à-plusieurs : table de jointure
        if est_src_many and est_tgt_many:
            paire = tuple(sorted([src_table, tgt_table]))
            if paire not in join_tables_vus:
                join_tables_vus.add(paire)
                nom_jt = f"{src_table}_{tgt_table}"
                join_tables.append({
                    "name": nom_jt,
                    "col1": f"{src_table}_id",
                    "col2": f"{tgt_table}_id",
                    "table1": src_table,
                    "table2": tgt_table,
                })
        # Cas 1-à-plusieurs (source=1, cible=many) : clé étrangère dans la table cible
        elif est_tgt_many and not est_src_many:
            col_fk = f"{src_table}_id"
            if not any(c["name"] == col_fk for c in tables_dict[tgt]["columns"]):
                tables_dict[tgt]["columns"].append({
                    "name": col_fk,
                    "type": "INTEGER",
                    "not_null": False,
                })
            tables_dict[tgt]["foreign_keys"].append({
                "column": col_fk,
                "target_table": src_table,
            })
        # Cas plusieurs-à-1 (source=many, cible=1) : clé étrangère dans la table source
        elif est_src_many and not est_tgt_many:
            col_fk = f"{tgt_table}_id"
            if not any(c["name"] == col_fk for c in tables_dict[src]["columns"]):
                tables_dict[src]["columns"].append({
                    "name": col_fk,
                    "type": "INTEGER",
                    "not_null": False,
                })
            tables_dict[src]["foreign_keys"].append({
                "column": col_fk,
                "target_table": tgt_table,
            })
        # Cas 1-à-1 ou association simple par défaut
        else:
            col_fk = f"{tgt_table}_id"
            if not any(c["name"] == col_fk for c in tables_dict[src]["columns"]):
                tables_dict[src]["columns"].append({
                    "name": col_fk,
                    "type": "INTEGER",
                    "not_null": False,
                })
            tables_dict[src]["foreign_keys"].append({
                "column": col_fk,
                "target_table": tgt_table,
            })

    contexte = {
        "tables": list(tables_dict.values()),
        "join_tables": join_tables,
    }
    return render_template("sql_ddl.sql.jinja2", contexte)
