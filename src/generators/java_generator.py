"""Générateur déterministe de code Java (POJO orientés objet) à partir du modèle de classes."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from src.generators.template_engine import render_template

MAPPING_TYPES_JAVA = {
    "int": "Integer",
    "integer": "Integer",
    "long": "Long",
    "short": "Short",
    "byte": "Byte",
    "float": "Float",
    "double": "Double",
    "bool": "Boolean",
    "boolean": "Boolean",
    "string": "String",
    "str": "String",
    "text": "String",
    "date": "LocalDate",
    "datetime": "LocalDateTime",
    "time": "String",
}


def _type_uml_vers_java(type_uml: str, classes_connues: List[str]) -> str:
    t = type_uml.strip()
    if t in classes_connues:
        return t
    return MAPPING_TYPES_JAVA.get(t.lower(), "String")


def _vers_camel_case(nom: str) -> str:
    if not nom:
        return "element"
    return nom[0].lower() + nom[1:]


def generer_squelettes_java(modele: Dict[str, Any]) -> Dict[str, str]:
    """Génère un dictionnaire de fichiers Java : { 'NomClasse.java': contenu_code }."""
    classes = modele.get("classes", [])
    relations = modele.get("relations", [])
    classes_connues = [c.get("name", "") for c in classes]

    fichiers_java: Dict[str, str] = {}

    # Préparation des relations par classe
    parents_map: Dict[str, str] = {}
    interfaces_map: Dict[str, List[str]] = {c: [] for c in classes_connues}
    to_many_map: Dict[str, List[Dict[str, str]]] = {c: [] for c in classes_connues}
    to_one_map: Dict[str, List[Dict[str, str]]] = {c: [] for c in classes_connues}

    for rel in relations:
        src = rel.get("source_class") or rel.get("source")
        tgt = rel.get("target_class") or rel.get("target")
        type_rel = rel.get("type", "association")
        tc = str(rel.get("target_cardinality", "")).strip()

        if src not in classes_connues or tgt not in classes_connues:
            continue

        if type_rel in ("inheritance", "héritage"):
            parents_map[src] = tgt
        elif type_rel in ("realization", "réalisation"):
            interfaces_map[src].append(tgt)
        else:
            est_to_many = "*" in tc or "n" in tc
            nom_champ_de_base = _vers_camel_case(rel.get("name") or tgt)
            if est_to_many:
                nom_champ = nom_champ_de_base if nom_champ_de_base.endswith("s") else f"{nom_champ_de_base}s"
                to_many_map[src].append({
                    "target_class": tgt,
                    "field_name": nom_champ,
                    "capitalized_field_name": nom_champ[0].upper() + nom_champ[1:],
                })
            else:
                to_one_map[src].append({
                    "target_class": tgt,
                    "field_name": nom_champ_de_base,
                    "capitalized_field_name": nom_champ_de_base[0].upper() + nom_champ_de_base[1:],
                })

    # Génération de chaque fichier Java
    for cls in classes:
        nom_classe = cls.get("name")
        attrs_java = []
        for a in cls.get("attributes", []):
            nom_attr = _vers_camel_case(a.get("name"))
            if nom_attr == "id":
                continue  # 'id' est déjà géré en clé Long
            attrs_java.append({
                "name": nom_attr,
                "capitalized_name": nom_attr[0].upper() + nom_attr[1:],
                "java_type": _type_uml_vers_java(a.get("type", "string"), classes_connues),
            })

        cls_ctx = {
            "name": nom_classe,
            "parent": parents_map.get(nom_classe),
            "interfaces": interfaces_map.get(nom_classe, []),
            "attributes": attrs_java,
            "to_many_relations": to_many_map.get(nom_classe, []),
            "to_one_relations": to_one_map.get(nom_classe, []),
        }

        # Pour les énumérations simples
        if cls.get("kind") == "enumeration":
            code_enum = [
                "// Fichier généré automatiquement depuis le modèle validé - Ne pas modifier manuellement",
                "package model;",
                "",
                f"public enum {nom_classe} {{",
            ]
            constantes = [a.get("name") for a in cls.get("attributes", [])]
            code_enum.append("    " + ", ".join(constantes) + ";")
            code_enum.append("}\n")
            fichiers_java[f"{nom_classe}.java"] = "\n".join(code_enum)
        else:
            contexte = {"cls": cls_ctx}
            code_classe = render_template("java_class.java.jinja2", contexte)
            fichiers_java[f"{nom_classe}.java"] = code_classe

    return fichiers_java
