"""Module de génération déterministe d'artefacts (PlantUML, SQL, Java)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from src.generators.plantuml_generator import generer_plantuml
from src.generators.sql_generator import generer_sql_ddl
from src.generators.java_generator import generer_squelettes_java


def generer_tous_artefacts(
    modele: Dict[str, Any],
    type_modele: str,
    sortie_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Génère tous les artefacts déterministes à partir d'un modèle validé et les écrit sur disque si sortie_dir est fourni."""
    artefacts: Dict[str, Any] = {}

    # 1. PlantUML (classes ou séquences)
    plantuml_code = generer_plantuml(modele, type_modele)
    artefacts["plantuml"] = plantuml_code

    # 2. SQL DDL et Java (pour les diagrammes de classes)
    if type_modele in ("class", "classes"):
        sql_ddl = generer_sql_ddl(modele)
        fichiers_java = generer_squelettes_java(modele)
        artefacts["sql_ddl"] = sql_ddl
        artefacts["java"] = fichiers_java
    else:
        artefacts["sql_ddl"] = None
        artefacts["java"] = {}

    if sortie_dir:
        sortie_dir = Path(sortie_dir)
        sortie_dir.mkdir(parents=True, exist_ok=True)

        # Écriture PlantUML
        (sortie_dir / "diagramme.puml").write_text(plantuml_code, encoding="utf-8")

        # Écriture SQL
        if artefacts["sql_ddl"]:
            (sortie_dir / "schema.sql").write_text(artefacts["sql_ddl"], encoding="utf-8")

        # Écriture Java
        if artefacts["java"]:
            java_dir = sortie_dir / "java" / "model"
            java_dir.mkdir(parents=True, exist_ok=True)
            for nom_f, contenu in artefacts["java"].items():
                (java_dir / nom_f).write_text(contenu, encoding="utf-8")

    return artefacts


__all__ = [
    "generer_plantuml",
    "generer_sql_ddl",
    "generer_squelettes_java",
    "generer_tous_artefacts",
]
