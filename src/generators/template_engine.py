"""Moteur de rendu de gabarits déterministes (Jinja2 avec repli autonome)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict

import config


def get_template_path(template_name: str) -> Path:
    p = config.TEMPLATES_DIR / template_name
    if not p.exists():
        raise FileNotFoundError(f"Gabarit introuvable : {p}")
    return p


def render_template(template_name: str, context: Dict[str, Any]) -> str:
    """Rend un gabarit Jinja2 situé dans templates/ avec le contexte fourni."""
    template_path = get_template_path(template_name)

    try:
        import jinja2
        env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(config.TEMPLATES_DIR)),
            autoescape=False,
            trim_blocks=False,
            lstrip_blocks=True,
        )
        template = env.get_template(template_name)
        return template.render(**context)
    except ImportError:
        pass

    content = template_path.read_text(encoding="utf-8")
    return _simple_fallback_render(template_name, context, content)


def _simple_fallback_render(template_name: str, context: Dict[str, Any], raw_template: str) -> str:
    """Générateur de repli déterministe en pur Python si Jinja2 n'est pas dans l'environnement."""
    if "plantuml_class" in template_name:
        lines = ["@startuml", "!pragma layout smetana", "skinparam classAttributeIconSize 0", "skinparam monochrome false", "skinparam nodesep 35", "skinparam ranksep 35", ""]
        for cls in context.get("classes", []):
            kind = cls.get("kind", "class")
            nom = cls.get("name", "")
            if kind == "enumeration":
                lines.append(f"enum {nom} {{")
                for a in cls.get("attributes", []):
                    lines.append(f"    {a.get('name')}")
                lines.append("}")
            elif kind == "interface":
                lines.append(f"interface {nom} {{")
                for a in cls.get("attributes", []):
                    lines.append(f"    {{field}} +{a.get('name')}: {a.get('type')}")
                lines.append("}")
            elif kind == "abstract":
                lines.append(f"abstract class {nom} {{")
                for a in cls.get("attributes", []):
                    lines.append(f"    {{field}} #{a.get('name')}: {a.get('type')}")
                lines.append("}")
            else:
                lines.append(f"class {nom} {{")
                for a in cls.get("attributes", []):
                    lines.append(f"    {{field}} -{a.get('name')}: {a.get('type')}")
                lines.append("}")
            lines.append("")

        for rel in context.get("relations", []):
            src = rel.get("source_class") or rel.get("source")
            tgt = rel.get("target_class") or rel.get("target")
            t = rel.get("type", "association")
            sc = rel.get("source_cardinality", "")
            tc = rel.get("target_cardinality", "")
            nom = f" : {rel['name']}" if rel.get("name") else ""
            if t in ("inheritance", "héritage"):
                lines.append(f"{tgt} <|-- {src}")
            elif t in ("realization", "réalisation"):
                lines.append(f"{tgt} <|.. {src}")
            elif t == "composition":
                c = f'"{tc}" ' if tc else ""
                lines.append(f"{src} *-- {c}{tgt}{nom}")
            elif t in ("aggregation", "agrégation"):
                c = f'"{tc}" ' if tc else ""
                lines.append(f"{src} o-- {c}{tgt}{nom}")
            else:
                sc_str = f'"{sc}" ' if sc else ""
                tc_str = f'"{tc}" ' if tc else ""
                lines.append(f"{src} {sc_str}--> {tc_str}{tgt}{nom}")

        lines.extend(["", "@enduml"])
        return "\n".join(lines)

    elif "plantuml_sequence" in template_name:
        lines = ["@startuml", "autonumber", ""]
        for p in context.get("participants", []):
            k = p.get("kind", "participant")
            n = p.get("name", "")
            lines.append(f'{k} "{n}" as {n}')
        lines.append("")
        for m in context.get("messages", []):
            e = m.get("emetteur", "")
            r = m.get("recepteur", "")
            l = m.get("libelle", "")
            t = m.get("type", "sync")
            fleche = "-->" if t == "return" else ("->>" if t == "async" else "->")
            lines.append(f"{e} {fleche} {r} : {l}")
        for frag in context.get("fragments", []):
            lines.append(f"{frag.get('type')} {frag.get('condition')}")
        if context.get("fragments"):
            lines.append("end")
        lines.extend(["", "@enduml"])
        return "\n".join(lines)

    elif "sql_ddl" in template_name:
        lines = [
            "-- Schéma SQL DDL déterministe",
            "-- Types : int -> INTEGER, string/date -> TEXT, float -> REAL",
            "PRAGMA foreign_keys = ON;",
            "",
        ]
        for t in context.get("tables", []):
            lines.append(f"CREATE TABLE IF NOT EXISTS {t['name']} (")
            lines.append("    id INTEGER PRIMARY KEY AUTOINCREMENT,")
            col_lines = []
            for c in t["columns"]:
                nn = " NOT NULL" if c.get("not_null") else ""
                col_lines.append(f"    {c['name']} {c['type']}{nn}")
            for fk in t.get("foreign_keys", []):
                col_lines.append(f"    FOREIGN KEY ({fk['column']}) REFERENCES {fk['target_table']}(id) ON DELETE CASCADE")
            lines.append(",\n".join(col_lines))
            lines.append(");\n")

        for jt in context.get("join_tables", []):
            lines.append(f"CREATE TABLE IF NOT EXISTS {jt['name']} (")
            lines.append(f"    {jt['col1']} INTEGER NOT NULL,")
            lines.append(f"    {jt['col2']} INTEGER NOT NULL,")
            lines.append(f"    PRIMARY KEY ({jt['col1']}, {jt['col2']}),")
            lines.append(f"    FOREIGN KEY ({jt['col1']}) REFERENCES {jt['table1']}(id) ON DELETE CASCADE,")
            lines.append(f"    FOREIGN KEY ({jt['col2']}) REFERENCES {jt['table2']}(id) ON DELETE CASCADE")
            lines.append(");\n")
        return "\n".join(lines)

    elif "java_class" in template_name:
        cls = context.get("cls", {})
        nom = cls.get("name", "Entite")
        parent = f" extends {cls['parent']}" if cls.get("parent") else ""
        interfaces = f" implements {', '.join(cls['interfaces'])}" if cls.get("interfaces") else ""

        lines = [
            "// ============================================================================",
            "// Fichier généré automatiquement depuis le modèle validé",
            "// Ne pas modifier manuellement",
            "// ============================================================================",
            "package model;",
            "",
            "import java.util.List;",
            "import java.util.ArrayList;",
            "import java.time.LocalDate;",
            "import java.time.LocalDateTime;",
            "",
            f"public class {nom}{parent}{interfaces} {{",
            "",
            "    private Long id;",
            "",
        ]

        # Attributs
        for attr in cls.get("attributes", []):
            lines.append(f"    private {attr['java_type']} {attr['name']};")

        # Relations to-many
        for rel in cls.get("to_many_relations", []):
            lines.append(f"    private List<{rel['target_class']}> {rel['field_name']} = new ArrayList<>();")

        # Relations to-one
        for rel in cls.get("to_one_relations", []):
            lines.append(f"    private {rel['target_class']} {rel['field_name']};")

        lines.extend([
            "",
            f"    public {nom}() {{",
            "    }",
            "",
            "    public Long getId() {",
            "        return id;",
            "    }",
            "",
            "    public void setId(Long id) {",
            "        this.id = id;",
            "    }",
            "",
        ])

        # Getters/Setters pour attributs
        for attr in cls.get("attributes", []):
            jt = attr["java_type"]
            n = attr["name"]
            cap = attr["capitalized_name"]
            lines.extend([
                f"    public {jt} get{cap}() {{",
                f"        return {n};",
                "    }",
                "",
                f"    public void set{cap}({jt} {n}) {{",
                f"        this.{n} = {n};",
                "    }",
                "",
            ])

        # Getters/Setters to-many
        for rel in cls.get("to_many_relations", []):
            tc = rel["target_class"]
            fn = rel["field_name"]
            cap = rel["capitalized_field_name"]
            lines.extend([
                f"    public List<{tc}> get{cap}() {{",
                f"        return {fn};",
                "    }",
                "",
                f"    public void set{cap}(List<{tc}> {fn}) {{",
                f"        this.{fn} = {fn};",
                "    }",
                "",
            ])

        # Getters/Setters to-one
        for rel in cls.get("to_one_relations", []):
            tc = rel["target_class"]
            fn = rel["field_name"]
            cap = rel["capitalized_field_name"]
            lines.extend([
                f"    public {tc} get{cap}() {{",
                f"        return {fn};",
                "    }",
                "",
                f"    public void set{cap}({tc} {fn}) {{",
                f"        this.{fn} = {fn};",
                "    }",
                "",
            ])

        lines.append("}\n")
        return "\n".join(lines)

    return raw_template
