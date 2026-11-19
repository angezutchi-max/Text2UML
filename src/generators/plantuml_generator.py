"""Générateur déterministe de diagrammes PlantUML (classes et séquences)."""
from __future__ import annotations

from typing import Any, Dict
from src.generators.template_engine import render_template


def generer_plantuml(modele: Dict[str, Any], type_modele: str) -> str:
    """Produit le code PlantUML déterministe à partir du modèle validé."""
    if type_modele in ("class", "classes"):
        contexte = {
            "title": modele.get("title", "Diagramme de classes"),
            "classes": modele.get("classes", []),
            "relations": modele.get("relations", []),
        }
        return render_template("plantuml_class.puml.jinja2", contexte)

    elif type_modele in ("sequence", "sequences"):
        # S'assurer que les messages sont triés par ordre croissant
        messages_tries = sorted(modele.get("messages", []), key=lambda m: m.get("ordre", 0))
        contexte = {
            "title": modele.get("title", "Diagramme de séquence"),
            "participants": modele.get("participants", []),
            "messages": messages_tries,
            "fragments": modele.get("fragments", []),
        }
        return render_template("plantuml_sequence.puml.jinja2", contexte)

    raise ValueError(f"Type de modèle non pris en charge pour PlantUML : {type_modele}")
