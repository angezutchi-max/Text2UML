"""Boucle de validation 1 (JSON Schema) avec reprise et feedback au LLM."""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Callable, Dict, List, Optional, Tuple, Union

import config
from src.validation.schema_validator import validate_json_schema

logger = logging.getLogger(__name__)


def extraire_json(texte: str) -> Any:
    """Extrait un objet JSON depuis une réponse textuelle (avec ou sans balises markdown)."""
    if not texte or not texte.strip():
        raise ValueError("Réponse textuelle vide, impossible d'extraire du JSON.")

    propre = texte.strip()

    # Retirer les éventuels blocs de code markdown ```json ... ```
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", propre, re.IGNORECASE)
    if match:
        propre = match.group(1).strip()

    # Tentative directe
    try:
        return json.loads(propre)
    except json.JSONDecodeError:
        pass

    # Recherche du premier '{' et du dernier '}'
    debut = propre.find("{")
    fin = propre.rfind("}")
    if debut != -1 and fin != -1 and fin > debut:
        sous_chaine = propre[debut : fin + 1]
        try:
            return json.loads(sous_chaine)
        except json.JSONDecodeError as err:
            raise ValueError(f"JSON mal formé dans la réponse : {err}")

    raise ValueError("Aucun objet JSON valide détecté dans la réponse LLM.")


def executer_boucle_schema(
    exigences: Any,
    type_modele: str,
    appel_llm_fn: Callable[[Optional[str], int], str],
    max_essais: int = 3,
    schema_name: Optional[str] = None,
) -> Dict[str, Any]:
    """Exécute la boucle de validation schéma avec feedback vers le LLM en cas d'erreur.
    
    appel_llm_fn(feedback_erreur, numero_essai) -> reponse_brute_texte
    """
    if schema_name is None:
        schema_name = f"{type_modele}_model.schema.json"

    historique_erreurs: List[List[str]] = []
    historique_reponses: List[str] = []
    feedback_courant: Optional[str] = None
    modele_valide: Optional[Dict[str, Any]] = None

    for essai in range(1, max_essais + 1):
        reponse_brute = appel_llm_fn(feedback_courant, essai)
        historique_reponses.append(reponse_brute)

        # 1. Extraction JSON
        try:
            donnees_json = extraire_json(reponse_brute)
        except ValueError as e:
            err = [f"Erreur d'extraction JSON : {str(e)}"]
            historique_erreurs.append(err)
            feedback_courant = (
                f"La réponse n'est pas un JSON valide ({str(e)}). "
                "Réponds uniquement par un objet JSON valide sans texte additionnel."
            )
            continue

        # 2. Validation par rapport au métamodèle JSON Schema
        est_valide, erreurs = validate_json_schema(donnees_json, schema_name)
        if est_valide:
            modele_valide = donnees_json
            historique_erreurs.append([])
            return {
                "valide": True,
                "iterations": essai,
                "modele": modele_valide,
                "erreurs_par_iteration": historique_erreurs,
                "derniere_erreur": None,
                "reponse_brute_finale": reponse_brute,
            }

        # Échec de validation schéma
        historique_erreurs.append(erreurs)
        liste_erreurs_str = "\n".join(f"- {err}" for err in erreurs[:5])
        feedback_courant = (
            f"Le modèle JSON produit ne respecte pas le métamodèle JSON Schema ({len(erreurs)} erreur(s)) :\n"
            f"{liste_erreurs_str}\n"
            "Corrige impérativement ces champs (en particulier la présence du champ obligatoire 'source' sur chaque élément)."
        )

    return {
        "valide": False,
        "iterations": max_essais,
        "modele": None,
        "erreurs_par_iteration": historique_erreurs,
        "derniere_erreur": feedback_courant,
        "reponse_brute_finale": historique_reponses[-1] if historique_reponses else "",
    }
