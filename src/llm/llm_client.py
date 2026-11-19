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
    """Appel direct à l'API REST de Grok avec réessais automatiques en cas de limitation (HTTP 429)."""
    api_key = config.GROQ_API_KEY
    if not api_key:
        raise RuntimeError("GROQ_API_KEY manquante. Renseignez-la dans .env")

    # Correction automatique si un nom de modèle invalide (ex: 'openai/gpt-oss-20b') est configuré
    modele = config.GROQ_MODEL
    if "gpt" in modele.lower() or "openai" in modele.lower() or "/" in modele:
        modele = "llama-3.3-70b-versatile"

    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": modele,
        "messages": messages,
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "max_tokens": min(config.GROQ_MAX_TOKENS, 4096),
    }

    max_retries = 3
    dernier_err_msg = ""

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
            err_msg = str(err)
            try:
                body_json = json.loads(body_raw)
                err_msg = body_json.get("error", {}).get("message", body_raw)
            except Exception:
                err_msg = body_raw
            dernier_err_msg = err_msg

            # Cas 429 : Limite de taux atteinte
            if err.code == 429:
                if tentative < max_retries:
                    # En cas de 429 sur 70b, basculer sur llama-3.1-8b-instant (quota TPM beaucoup plus généreux)
                    if payload["model"] != "llama-3.1-8b-instant":
                        payload["model"] = "llama-3.1-8b-instant"
                    délai = 2 * tentative + 1
                    time.sleep(délai)
                    continue
                else:
                    raise RuntimeError(
                        f"Limite de requêtes Groq atteinte (HTTP 429 : Too Many Requests).\n"
                        f"Détail : {err_msg}\n"
                        "Conseil : basculez sur le modèle 'llama-3.1-8b-instant' dans .env ou réessayez dans quelques secondes."
                    )
            # Cas 404 / 400 sur modèle inexistant
            elif err.code in (400, 404) and "model" in err_msg.lower():
                if payload["model"] != "llama-3.1-8b-instant" and tentative < max_retries:
                    payload["model"] = "llama-3.1-8b-instant"
                    time.sleep(1)
                    continue
                raise RuntimeError(f"Erreur modèle Groq (HTTP {err.code}) : {err_msg}")
            else:
                raise RuntimeError(f"Erreur API Groq (HTTP {err.code}) : {err_msg}")

    raise RuntimeError(f"Échec de l'appel LLM après {max_retries} tentatives : {dernier_err_msg}")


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
