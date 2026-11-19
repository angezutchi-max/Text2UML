"""Générateur déterministe de diagrammes PlantUML (classes et séquences)."""
from __future__ import annotations

import re
from typing import Any, Dict
from src.generators.template_engine import render_template


def _nettoyer_plantuml_code(code: str) -> str:
    """Évite l'accumulation de lignes vides consécutives dans le code PlantUML généré."""
    lignes = []
    derniere_vide = False
    for ligne in code.splitlines():
        if not ligne.strip():
            if not derniere_vide:
                lignes.append("")
                derniere_vide = True
        else:
            lignes.append(ligne)
            derniere_vide = False
    return "\n".join(lignes).strip() + "\n"


def generer_plantuml(modele: Dict[str, Any], type_modele: str) -> str:
    """Produit le code PlantUML déterministe à partir du modèle validé."""
    if type_modele in ("class", "classes"):
        contexte = {
            "title": modele.get("title", "Diagramme de classes"),
            "classes": modele.get("classes", []),
            "relations": modele.get("relations", []),
        }
        brut = render_template("plantuml_class.puml.jinja2", contexte)
        return _nettoyer_plantuml_code(brut)

    elif type_modele in ("sequence", "sequences"):
        messages_tries = sorted(modele.get("messages", []), key=lambda m: m.get("ordre", 0))
        contexte = {
            "title": modele.get("title", "Diagramme de séquence"),
            "participants": modele.get("participants", []),
            "messages": messages_tries,
            "fragments": modele.get("fragments", []),
        }
        brut = render_template("plantuml_sequence.puml.jinja2", contexte)
        return _nettoyer_plantuml_code(brut)

    raise ValueError(f"Type de modèle non pris en charge pour PlantUML : {type_modele}")
