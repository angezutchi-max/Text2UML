"""Client LLM (Grok) et gestion de la journalisation des runs.

Appelle l'API Grok (via le SDK officiel groq ou via l'API REST directe),
gère automatiquement les réessais en cas de limite de débit (HTTP 429),
et journalise systématiquement chaque appel dans l'arborescence :
runs/<date>/<id_cas>/<condition>/run_<n>/
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import urllib.error
import urllib.request

import config

logger = logging.getLogger(__name__)

# Modèles officiellement disponibles sur Groq
MODELES_GROQ_VALIDES = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
    "mixtral-8x7b-32768",
    "gemma2-9b-it",
]


def charger_prompt_systeme(type_modele: str, version: str = "v1") -> str:
    """Charge le prompt système versionné depuis prompts/."""
    nom_fichier = f"{type_modele}_model.{version}.md"
    chemin = config.PROMPTS_DIR / nom_fichier
    if not chemin.exists():
        if type_modele in ("class", "classes"):
            chemin = config.PROMPTS_DIR / f"class_model.{version}.md"
        elif type_modele in ("sequence", "sequences"):
            chemin = config.PROMPTS_DIR / f"sequence_model.{version}.md"

    if not chemin.exists():
        raise FileNotFoundError(f"Fichier de prompt introuvable : {chemin}")

    return chemin.read_text(encoding="utf-8")


def formater_exigences_prompt(exigences: Union[List[Dict[str, Any]], str, Path]) -> str:
    """Met en forme les exigences pour le prompt utilisateur."""
    if isinstance(exigences, (str, Path)) and os.path.exists(str(exigences)):
        with open(str(exigences), "r", encoding="utf-8") as f:
            exigences_data = json.load(f)
    elif isinstance(exigences, str):
        try:
            exigences_data = json.loads(exigences)
        except Exception:
            return f"Exigences textuelles :\n\"\"\"\n{exigences}\n\"\"\""
    else:
        exigences_data = exigences

    lignes = ["Voici la liste formelle des exigences du système :"]
    for req in exigences_data:
        rid = req.get("id", "EX")
        texte = req.get("texte", req.get("text", ""))
        statut = req.get("statut")
        extra = f" [{statut}]" if statut else ""
        lignes.append(f"- [{rid}]{extra} : {texte}")
    lignes.append("\nProduis le modèle JSON complet conforme au métamodèle en respectant strictement la traçabilité.")
    return "\n".join(lignes)


def _appeler_api_grok_rest(messages: List[Dict[str, str]], temperature: float) -> str:
    """Appelle Groq en JSON strict et retente sans cette contrainte si sa validation échoue."""
    api_key = config.GROQ_API_KEY
    if not api_key:
        raise RuntimeError("GROQ_API_KEY manquante. Renseignez-la dans .env")

    modele = config.GROQ_MODEL
    url = "https://api.groq.com/openai/v1/chat/completions"
    payload_base = {
        "model": modele,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": min(config.GROQ_MAX_TOKENS, 4096),
    }

    max_retries = 3
    for mode_json in (True, False):
        payload = dict(payload_base)
        if mode_json:
            payload["response_format"] = {"type": "json_object"}
        else:
            logger.warning(
                "Groq n'a pas pu valider la génération JSON pour %s; nouvel essai sans mode JSON strict.",
                modele,
            )

        for tentative in range(1, max_retries + 1):
            data = json.dumps(payload).encode("utf-8")
            req = urllib.request.Request(
                url,
                data=data,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "Text2UML-Master1/1.0",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=config.GROQ_TIMEOUT) as resp:
                    res_json = json.loads(resp.read().decode("utf-8"))
                    return res_json["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as err:
                body_raw = err.read().decode("utf-8", errors="replace")
                try:
                    body_json = json.loads(body_raw)
                except json.JSONDecodeError:
                    body_json = {}
                if not isinstance(body_json, dict):
                    body_json = {}
                error_data = body_json.get("error", {})
                if not isinstance(error_data, dict):
                    error_data = {}
                err_msg = str(error_data.get("message") or body_raw or err)
                error_code = error_data.get("code") or body_json.get("code")

                if err.code == 429:
                    if tentative < max_retries:
                        delai = 3 * tentative + 1
                        logger.warning(
                            "Limite 429 atteinte sur %s, attente de %ss avant réessai (%s/%s)...",
                            modele,
                            delai,
                            tentative,
                            max_retries,
                        )
                        time.sleep(delai)
                        continue
                    raise RuntimeError(
                        f"Limite de requêtes Groq temporairement atteinte (HTTP 429 : Too Many Requests).\n"
                        f"Détail : {err_msg}\n"
                        "Veuillez patienter 10 à 20 secondes avant de relancer votre génération."
                    )

                json_validation_failed = (
                    err.code == 400
                    and (
                        error_code == "json_validate_failed"
                        or "Failed to validate JSON" in err_msg
                    )
                )
                if mode_json and json_validation_failed:
                    failed_generation = (
                        error_data.get("failed_generation")
                        or body_json.get("failed_generation")
                    )
                    if isinstance(failed_generation, str) and failed_generation.strip():
                        return failed_generation
                    break

                raise RuntimeError(f"Erreur API Groq (HTTP {err.code}) : {err_msg}")
        else:
            raise RuntimeError(
                f"Échec de l'appel LLM après {max_retries} tentatives en mode "
                f"{'JSON' if mode_json else 'standard'}."
            )

    raise RuntimeError("Échec de l'appel LLM après le repli sans mode JSON strict.")


def _appeler_llm(messages: List[Dict[str, str]], temperature: float) -> str:
    """Appelle le LLM Grok avec repli robuste."""
    return _appeler_api_grok_rest(messages, temperature)


def generer_modele(
    exigences: Union[List[Dict[str, Any]], str, Path],
    type_modele: str,
    condition: str = "C2",
    id_cas: str = "bibliotheque",
    run_n: int = 1,
    date_str: Optional[str] = None,
    mock_response: Optional[str] = None,
    feedback_erreur: Optional[str] = None,
) -> Tuple[str, Path]:
    """Génère un modèle brut en JSON à partir des exigences et journalise l'appel.
    
    Retourne (reponse_brute, chemin_du_dossier_de_run).
    """
    if date_str is None:
        date_str = datetime.now().strftime("%Y-%m-%d")

    # Préparation du dossier de journal
    run_dir = config.RUNS_DIR / date_str / id_cas / condition / f"run_{run_n}"
    run_dir.mkdir(parents=True, exist_ok=True)

    prompt_sys = charger_prompt_systeme(type_modele)
    prompt_user = formater_exigences_prompt(exigences)
    if feedback_erreur:
        prompt_user += f"\n\n[CORRECTION DEMANDÉE SUITE À ERREUR] :\n{feedback_erreur}\nCorrige ces erreurs et renvoie le JSON valide."

    messages = [
        {"role": "system", "content": prompt_sys},
        {"role": "user", "content": prompt_user},
    ]

    prompt_file = run_dir / "prompt_envoye.txt"
    prompt_file.write_text(f"--- SYSTEM ---\n{prompt_sys}\n\n--- USER ---\n{prompt_user}", encoding="utf-8")

    debut = time.time()
    erreur_msg: Optional[str] = None
    reponse_brute = ""

    try:
        if mock_response is not None:
            reponse_brute = mock_response
        else:
            reponse_brute = _appeler_llm(messages, temperature=config.GROQ_TEMPERATURE)
    except Exception as exc:
        erreur_msg = f"{type(exc).__name__}: {str(exc)}"
        reponse_brute = ""
    duree = time.time() - debut

    reponse_file = run_dir / "reponse_brute.txt"
    reponse_file.write_text(reponse_brute, encoding="utf-8")

    metadata = {
        "timestamp": datetime.now().isoformat(),
        "modele": config.GROQ_MODEL,
        "type_modele": type_modele,
        "condition": condition,
        "id_cas": id_cas,
        "run_n": run_n,
        "parametres": {
            "temperature": config.GROQ_TEMPERATURE,
            "max_tokens": config.GROQ_MAX_TOKENS,
            "timeout": config.GROQ_TIMEOUT,
        },
        "duree_secondes": round(duree, 3),
        "erreur": erreur_msg,
    }
    meta_file = run_dir / "metadata.json"
    meta_file.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    if erreur_msg and mock_response is None:
        raise RuntimeError(f"Échec de l'appel LLM ({erreur_msg}). Détails journalisés dans {run_dir}")

    return reponse_brute, run_dir
