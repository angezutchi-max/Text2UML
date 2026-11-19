"""Module d'expérimentation et d'évaluation comparative (Conditions C1, C2, C3).

Calcule :
- Précision, Rappel, Score F1 sur les classes, attributs et relations par rapport au modèle de référence.
- Taux de couverture des exigences.
- Succès des vérifications objectives (plantuml_ok, sql_ok, java_ok).
- Enregistrement des mesures dans runs/results.csv et génération du tableau de synthèse runs/synthese.md.
"""
from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import config
from src.llm import generer_modele
from src.validation.schema_loop import extraire_json, executer_boucle_schema
from src.validation.coherence_checks import valider_modele_complet
from src.generators import generer_tous_artefacts
from src.checks import verifier_tous_artefacts

logger = logging.getLogger(__name__)


def calculer_metriques_prf1(elements_predits: Set[Any], elements_reference: Set[Any]) -> Tuple[float, float, float]:
    """Calcule précision, rappel et F1 score entre deux ensembles d'éléments."""
    if not elements_reference and not elements_predits:
        return 1.0, 1.0, 1.0
    if not elements_predits or not elements_reference:
        return 0.0, 0.0, 0.0

    vrais_positifs = len(elements_predits.intersection(elements_reference))
    precision = vrais_positifs / len(elements_predits) if elements_predits else 0.0
    rappel = vrais_positifs / len(elements_reference) if elements_reference else 0.0
    f1 = (2 * precision * rappel / (precision + rappel)) if (precision + rappel) > 0 else 0.0

    return round(precision, 3), round(rappel, 3), round(f1, 3)


def extraire_ensembles_modele(modele: Dict[str, Any]) -> Tuple[Set[str], Set[Tuple[str, str]], Set[Tuple[str, str, str]]]:
    """Extrait les ensembles normalisés de (classes, attributs, relations)."""
    classes_set: Set[str] = set()
    attributs_set: Set[Tuple[str, str]] = set()
    relations_set: Set[Tuple[str, str, str]] = set()

    for cls in modele.get("classes", []):
        nom_c = cls.get("name", "").strip().lower()
        if nom_c:
            classes_set.add(nom_c)
            for a in cls.get("attributes", []):
                nom_a = a.get("name", "").strip().lower()
                if nom_a:
                    attributs_set.add((nom_c, nom_a))

    for r in modele.get("relations", []):
        src = (r.get("source_class") or r.get("source") or "").strip().lower()
        tgt = (r.get("target_class") or r.get("target") or "").strip().lower()
        typ = (r.get("type") or "association").strip().lower()
        if src and tgt:
            relations_set.add((src, tgt, typ))

    return classes_set, attributs_set, relations_set


def evaluer_contre_reference(
    modele_predit: Dict[str, Any],
    modele_reference: Dict[str, Any],
) -> Dict[str, float]:
    """Compare le modèle généré au modèle de référence."""
    pred_c, pred_a, pred_r = extraire_ensembles_modele(modele_predit)
    ref_c, ref_a, ref_r = extraire_ensembles_modele(modele_reference)

    p_c, r_c, f1_c = calculer_metriques_prf1(pred_c, ref_c)
    p_a, r_a, f1_a = calculer_metriques_prf1(pred_a, ref_a)
    p_r, r_r, f1_r = calculer_metriques_prf1(pred_r, ref_r)

    f1_moyen = round((f1_c + f1_a + f1_r) / 3.0, 3)

    return {
        "classes_precision": p_c,
        "classes_rappel": r_c,
        "classes_f1": f1_c,
        "attributs_precision": p_a,
        "attributs_rappel": r_a,
        "attributs_f1": f1_a,
        "relations_precision": p_r,
        "relations_rappel": r_r,
        "relations_f1": f1_r,
        "f1_global": f1_moyen,
    }


def initialiser_fichier_csv(csv_path: Path):
    """Crée ou prépare l'en-tête du fichier results.csv."""
    champs = [
        "date",
        "id_cas",
        "condition",
        "run_n",
        "sortie_valide",
        "iterations",
        "plantuml_ok",
        "sql_ok",
        "java_ok",
        "taux_couverture",
        "nb_sans_source",
        "classes_p",
        "classes_r",
        "classes_f1",
        "attributs_p",
        "attributs_r",
        "attributs_f1",
        "relations_p",
        "relations_r",
        "relations_f1",
        "f1_global",
    ]
    if not csv_path.exists():
        csv_path.parent.mkdir(parents=True, exist_ok=True)
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(champs)


def generer_tableau_synthese(csv_path: Path, sortie_md: Path):
    """Génère runs/synthese.md à partir des résultats consolidés dans results.csv."""
    if not csv_path.exists():
        return

    lignes = []
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            lignes.append(r)

    if not lignes:
        return

    # Agrégation par condition (C1, C2, C3)
    par_cond: Dict[str, List[Dict[str, Any]]] = {}
    for l in lignes:
        c = l.get("condition", "inconnue")
        par_cond.setdefault(c, []).append(l)

    md = [
        "# Synthèse Comparative des Évaluations Expérimentales",
        "",
        "Ce tableau synthétise les résultats réels obtenus lors des exécutions enregistrées dans `runs/results.csv`.",
        "",
        "| Condition | Nb Exécutions | Sortie Valide (%) | Itérations Moy. | Couverture Moy. (%) | PlantUML OK (%) | SQL OK (%) | Java OK (%) | F1 Global Moy. |",
        "|---|---|---|---|---|---|---|---|---|",
    ]

    for c, items in sorted(par_cond.items()):
        total = len(items)
        valides = sum(1 for it in items if it.get("sortie_valide") in ("True", "true", "1"))
        pct_valide = round((valides / total) * 100, 1)

        def moy(cle: str) -> float:
            vals = [float(it[cle]) for it in items if it.get(cle) not in (None, "", "None")]
            return round(sum(vals) / len(vals), 2) if vals else 0.0

        puml_ok_count = sum(1 for it in items if it.get("plantuml_ok") in ("True", "true", "1"))
        sql_ok_count = sum(1 for it in items if it.get("sql_ok") in ("True", "true", "1"))
        java_ok_count = sum(1 for it in items if it.get("java_ok") in ("True", "true", "1"))

        md.append(
            f"| **{c}** | {total} | {pct_valide}% | {moy('iterations')} | "
            f"{moy('taux_couverture')}% | {round((puml_ok_count/total)*100, 1)}% | "
            f"{round((sql_ok_count/total)*100, 1)}% | {round((java_ok_count/total)*100, 1)}% | "
            f"{moy('f1_global')} |"
        )

    md.extend([
        "",
        "### Légende des conditions :",
        "- **C1 (simple)** : prompt minimal direct vers PlantUML, sans schéma ni validation.",
        "- **C2 (structuré)** : prompt structuré avec schéma JSON, en une passe, sans boucle de correction.",
        "- **C3 (complet)** : prompt structuré, boucle de correction (3 essais max) et contrôles sémantiques complets.",
    ])

    sortie_md.write_text("\n".join(md), encoding="utf-8")
