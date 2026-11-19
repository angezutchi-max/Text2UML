"""Validation JSON Schema (Draft 2020-12) pour les modèles de classes et de séquences.

Supporte la bibliothèque standard jsonschema avec un validateur de repli pur Python
si jsonschema n'est pas encore installé dans l'interpréteur courant.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import config


class SchemaValidationError(Exception):
    """Erreur de conformité avec le métamodèle JSON Schema."""

    def __init__(self, message: str, errors: List[str] | None = None) -> None:
        super().__init__(message)
        self.errors = errors or [message]


def load_schema(schema_name: str) -> Dict[str, Any]:
    """Charge un schéma JSON depuis le dossier schemas/."""
    schema_path = config.SCHEMAS_DIR / schema_name
    if not schema_path.exists():
        # Essai avec extension .schema.json
        if not schema_name.endswith(".schema.json"):
            schema_path = config.SCHEMAS_DIR / f"{schema_name}.schema.json"
    if not schema_path.exists():
        raise FileNotFoundError(f"Schéma introuvable : {schema_path}")

    with open(schema_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _validate_basic(instance: Any, schema: Dict[str, Any], path: str = "$") -> List[str]:
    """Validateur JSON Schema simplifié en pur Python."""
    errors: List[str] = []
    expected_type = schema.get("type")

    if expected_type == "object":
        if not isinstance(instance, dict):
            return [f"{path}: attendu un objet, reçu {type(instance).__name__}"]
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: champ obligatoire manquant '{req}'")
        props = schema.get("properties", {})
        if not schema.get("additionalProperties", True):
            for k in instance:
                if k not in props:
                    errors.append(f"{path}: propriété inconnue '{k}' non autorisée")
        for k, v in instance.items():
            if k in props:
                errors.extend(_validate_basic(v, props[k], f"{path}.{k}"))

    elif expected_type == "array":
        if not isinstance(instance, list):
            return [f"{path}: attendu un tableau, reçu {type(instance).__name__}"]
        min_items = schema.get("minItems")
        if min_items is not None and len(instance) < min_items:
            errors.append(f"{path}: au moins {min_items} élément(s) requis (actuel : {len(instance)})")
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(instance):
                errors.extend(_validate_basic(item, item_schema, f"{path}[{idx}]"))

    elif expected_type == "string":
        if not isinstance(instance, str):
            errors.append(f"{path}: attendu une chaîne de caractères, reçu {type(instance).__name__}")
        else:
            enum_vals = schema.get("enum")
            if enum_vals is not None and instance not in enum_vals:
                errors.append(f"{path}: valeur '{instance}' invalide. Valeurs permises : {enum_vals}")

    elif expected_type == "integer":
        if not isinstance(instance, int) or isinstance(instance, bool):
            errors.append(f"{path}: attendu un entier, reçu {type(instance).__name__}")
        else:
            minimum = schema.get("minimum")
            if minimum is not None and instance < minimum:
                errors.append(f"{path}: valeur {instance} inférieure au minimum {minimum}")

    return errors


def validate_json_schema(instance: Any, schema: Dict[str, Any] | str) -> Tuple[bool, List[str]]:
    """Valide une instance JSON par rapport à un schéma.
    
    Retourne (est_valide, liste_erreurs).
    """
    if isinstance(schema, str):
        schema_dict = load_schema(schema)
    else:
        schema_dict = schema

    # 1. Tentative avec jsonschema officiel si présent
    try:
        import jsonschema
        validator_cls = getattr(jsonschema, "Draft202012Validator", jsonschema.Draft7Validator)
        validator = validator_cls(schema_dict)
        errors = [f"{e.json_path or '$'}: {e.message}" for e in validator.iter_errors(instance)]
        return (len(errors) == 0, errors)
    except (ImportError, Exception):
        # 2. Repli pur Python autonome
        errors = _validate_basic(instance, schema_dict)
        return (len(errors) == 0, errors)
