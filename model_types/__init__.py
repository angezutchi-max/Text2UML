"""Registre dynamique des types de modèles (architecture extensible).

Chaque sous-dossier de model_types/ constitue un descripteur modulaire :
- schema.json : métamodèle JSON Schema (Draft 2020-12)
- prompt.md : consigne système versionnée
- template.puml : gabarit déterministe PlantUML
- checks.py : fonctions de vérification sémantique
"""
from __future__ import annotations

import importlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

BASE_MODEL_TYPES_DIR = Path(__file__).resolve().parent


@dataclass
class ModelDescriptor:
    key: str
    dir_path: Path
    schema: Dict[str, Any]
    prompt: str
    template_puml: str
    checks_fn: Optional[Callable[[Dict[str, Any]], List[str]]] = None


_REGISTRY: Dict[str, ModelDescriptor] = {}


def decouvrir_types_modeles() -> Dict[str, ModelDescriptor]:
    """Scanne le répertoire model_types/ et enregistre automatiquement chaque descripteur."""
    global _REGISTRY
    _REGISTRY.clear()

    for item in BASE_MODEL_TYPES_DIR.iterdir():
        if item.is_dir() and not item.name.startswith("__") and not item.name.startswith("."):
            schema_file = item / "schema.json"
            prompt_file = item / "prompt.md"
            template_file = item / "template.puml"

            if schema_file.exists() and prompt_file.exists():
                schema_data = json.loads(schema_file.read_text(encoding="utf-8"))
                prompt_data = prompt_file.read_text(encoding="utf-8")
                template_data = template_file.read_text(encoding="utf-8") if template_file.exists() else ""

                checks_fn = None
                checks_py = item / "checks.py"
                if checks_py.exists():
                    try:
                        spec = importlib.util.spec_from_file_location(f"model_types.{item.name}.checks", str(checks_py))
                        mod = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(mod)
                        checks_fn = getattr(mod, "executer_controles", None)
                    except Exception:
                        checks_fn = None

                _REGISTRY[item.name] = ModelDescriptor(
                    key=item.name,
                    dir_path=item,
                    schema=schema_data,
                    prompt=prompt_data,
                    template_puml=template_data,
                    checks_fn=checks_fn,
                )

    return _REGISTRY


def obtenir_descripteur(nom_type: str) -> Optional[ModelDescriptor]:
    """Récupère un descripteur de modèle par son nom (ex: 'class', 'sequence', 'usecase')."""
    if not _REGISTRY:
        decouvrir_types_modeles()
    return _REGISTRY.get(nom_type)


# Initialisation au chargement du module
decouvrir_types_modeles()
