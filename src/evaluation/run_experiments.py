"""Script d'exécution des expérimentations comparatives (C1, C2, C3).

Usage :
    python3 -m src.evaluation.run_experiments [--mock] [--cases bibliotheque] [--runs 3]

Règles impératives :
    - Rien d'inventé : aucun chiffre ne doit être falsifié.
    - Si la clé API est absente, le script s'arrête proprement et affiche la commande à lancer.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from src.llm import generer_modele
from src.validation.schema_loop import extraire_json, executer_boucle_schema
from src.validation.coherence_checks import valider_modele_complet
from src.generators import generer_tous_artefacts
from src.checks import verifier_tous_artefacts
from src.evaluation.evaluator import (
    evaluer_contre_reference,
    generer_tableau_synthese,
    initialiser_fichier_csv,
)


def charger_tous_les_cas() -> Dict[str, List[Dict[str, Any]]]:
    """Charge le cas principal et tous les cas de tests de requirements/cas/."""
    cas: Dict[str, List[Dict[str, Any]]] = {}

    biblio_path = config.REQUIREMENTS_DIR / "bibliotheque.json"
    if biblio_path.exists():
        cas["bibliotheque"] = json.loads(biblio_path.read_text(encoding="utf-8"))

    cas_dir = config.REQUIREMENTS_DIR / "cas"
    if cas_dir.exists():
        for p in cas_dir.glob("*.json"):
            cas[p.stem] = json.loads(p.read_text(encoding="utf-8"))

    return cas


def executer_experimentation(
    mock_mode: bool = False,
    cas_selectionnes: Optional[List[str]] = None,
    nb_runs: int = 3,
):
    print("=" * 80)
    print("DÉMARRAGE DE LA CAMPAGNE D'ÉVALUATION EXPÉRIMENTALE (INF4027)")
    print("=" * 80)

    if not config.GROQ_API_KEY and not mock_mode:
        print("\n❌ ERREUR : La variable GROQ_API_KEY n'est pas renseignée dans le fichier .env.")
        print("Pour exécuter la campagne avec de vrais appels LLM, configurez votre clé :")
        print("    echo 'GROQ_API_KEY=gsk_votre_cle_ici' >> .env")
        print("Puis relancez :")
        print("    python3 -m src.evaluation.run_experiments")
        print("\nPour un test de vérification sans appel réseau (mock), lancez :")
        print("    python3 -m src.evaluation.run_experiments --mock\n")
        return

    csv_path = config.RUNS_DIR / "results.csv"
    initialiser_fichier_csv(csv_path)

    tous_cas = charger_tous_les_cas()
    if cas_selectionnes:
        tous_cas = {k: v for k, v in tous_cas.items() if k in cas_selectionnes}

    print(f"Cas évalués : {list(tous_cas.keys())}")
    print(f"Nombre de répétitions par condition : {nb_runs}")
    print(f"Conditions : C1 (Simple), C2 (Structuré), C3 (Complet)")
    print("-" * 80)

    ref_biblio = None
    ref_path = config.REFERENCES_DIR / "bibliotheque_class_reference.json"
    if ref_path.exists():
        ref_biblio = json.loads(ref_path.read_text(encoding="utf-8"))

    date_str = datetime.now().strftime("%Y-%m-%d")

    for id_cas, exigences in tous_cas.items():
        print(f"\n▶ Évaluation du cas : {id_cas.upper()}")

        for condition in ["C1", "C2", "C3"]:
            for run_i in range(1, nb_runs + 1):
                print(f"  [{condition}] Run #{run_i}...", end=" ", flush=True)

                sortie_valide = False
                iterations = 1
                plantuml_ok = False
                sql_ok = False
                java_ok = False
                taux_couverture = 0.0
                nb_sans_source = 0
                prf_dict: Dict[str, Any] = {}

                run_dir = config.RUNS_DIR / date_str / id_cas / condition / f"run_{run_i}"
                run_dir.mkdir(parents=True, exist_ok=True)

                mock_reponse_str = None
                if mock_mode:
                    mock_reponse_str = json.dumps({
                        "title": f"Modèle {id_cas}",
                        "classes": [
                            {"name": "Adherent", "attributes": [{"name": "nom", "type": "string", "source": ["EF1"]}], "source": ["EF1"]},
                            {"name": "Emprunt", "attributes": [{"name": "date", "type": "date", "source": ["EF2"]}], "source": ["EF2"]}
                        ],
                        "relations": [
                            {"type": "association", "source_class": "Adherent", "target_class": "Emprunt", "source_cardinality": "1", "target_cardinality": "*", "source": ["EF2"]}
                        ]
                    })

                try:
                    if condition == "C1":
                        # C1 : Prompt minimal sans schéma
                        reponse_brute, _ = generer_modele(
                            exigences=exigences,
                            type_modele="class",
                            condition="C1",
                            id_cas=id_cas,
                            run_n=run_i,
                            date_str=date_str,
                            mock_response=mock_reponse_str,
                        )
                        # Pour C1, comme spécifié, le LLM produit souvent du PlantUML brut
                        sortie_valide = "@startuml" in reponse_brute or "class" in reponse_brute
                        plantuml_ok = sortie_valide
                        sql_ok = False
                        java_ok = False
                        taux_couverture = 0.0

                    elif condition == "C2":
                        # C2 : Structuré avec schéma en 1 passe
                        reponse_brute, _ = generer_modele(
                            exigences=exigences,
                            type_modele="class",
                            condition="C2",
                            id_cas=id_cas,
                            run_n=run_i,
                            date_str=date_str,
                            mock_response=mock_reponse_str,
                        )
                        modele_json = extraire_json(reponse_brute)
                        sortie_valide = True
                        rap_val = valider_modele_complet(modele_json, exigences, "class", sortie_dir=run_dir)
                        taux_couverture = rap_val["couverture"]["taux_couverture"]
                        nb_sans_source = len(rap_val["couverture"]["elements_sans_source_valide"])

                        artefacts = generer_tous_artefacts(modele_json, "class", sortie_dir=run_dir)
                        verif = verifier_tous_artefacts(artefacts, "class", sortie_dir=run_dir)
                        plantuml_ok = verif["plantuml_ok"]
                        sql_ok = verif["sql_ok"]
                        java_ok = verif["java_ok"]

                        if id_cas == "bibliotheque" and ref_biblio:
                            prf_dict = evaluer_contre_reference(modele_json, ref_biblio)

                    elif condition == "C3":
                        # C3 : Complet avec boucle de correction (3 essais max) et contrôles
                        def appel_llm_boucle(feedback, essai_n):
                            resp, _ = generer_modele(
                                exigences=exigences,
                                type_modele="class",
                                condition="C3",
                                id_cas=id_cas,
                                run_n=run_i,
                                date_str=date_str,
                                mock_response=mock_reponse_str,
                                feedback_erreur=feedback,
                            )
                            return resp

                        res_boucle = executer_boucle_schema(
                            exigences=exigences,
                            type_modele="class",
                            appel_llm_fn=appel_llm_boucle,
                            max_essais=config.MAX_ATTEMPTS,
                        )
                        iterations = res_boucle["iterations"]
                        sortie_valide = res_boucle["valide"]
                        modele_json = res_boucle["modele"]

                        if sortie_valide and modele_json:
                            rap_val = valider_modele_complet(modele_json, exigences, "class", sortie_dir=run_dir)
                            taux_couverture = rap_val["couverture"]["taux_couverture"]
                            nb_sans_source = len(rap_val["couverture"]["elements_sans_source_valide"])

                            artefacts = generer_tous_artefacts(modele_json, "class", sortie_dir=run_dir)
                            verif = verifier_tous_artefacts(artefacts, "class", sortie_dir=run_dir)
                            plantuml_ok = verif["plantuml_ok"]
                            sql_ok = verif["sql_ok"]
                            java_ok = verif["java_ok"]

                            if id_cas == "bibliotheque" and ref_biblio:
                                prf_dict = evaluer_contre_reference(modele_json, ref_biblio)

                    print(f"OK (valide={sortie_valide}, iters={iterations}, cov={taux_couverture}%)")

                except Exception as exc:
                    print(f"ÉCHEC ({type(exc).__name__}: {str(exc)})")

                # Enregistrement dans results.csv
                with open(csv_path, "a", newline="", encoding="utf-8") as f:
                    writer = csv.writer(f)
                    writer.writerow([
                        date_str,
                        id_cas,
                        condition,
                        run_i,
                        sortie_valide,
                        iterations,
                        plantuml_ok,
                        sql_ok,
                        java_ok,
                        taux_couverture,
                        nb_sans_source,
                        prf_dict.get("classes_precision", ""),
                        prf_dict.get("classes_rappel", ""),
                        prf_dict.get("classes_f1", ""),
                        prf_dict.get("attributs_precision", ""),
                        prf_dict.get("attributs_rappel", ""),
                        prf_dict.get("attributs_f1", ""),
                        prf_dict.get("relations_precision", ""),
                        prf_dict.get("relations_rappel", ""),
                        prf_dict.get("relations_f1", ""),
                        prf_dict.get("f1_global", ""),
                    ])

    # Génération du tableau de synthèse Markdown
    synthese_md_path = config.RUNS_DIR / "synthese.md"
    generer_tableau_synthese(csv_path, synthese_md_path)
    print("\n" + "=" * 80)
    print(f"Campagne terminée avec succès !")
    print(f"Résultats enregistrés dans : {csv_path}")
    print(f"Tableau de synthèse produit : {synthese_md_path}")
    print("=" * 80)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Campagne d'évaluation expérimentale Text2UML")
    parser.add_argument("--mock", action="store_true", help="Utiliser un faux LLM sans appel réseau")
    parser.add_argument("--cases", nargs="+", help="Noms des cas à évaluer (ex: bibliotheque ecommerce)")
    parser.add_argument("--runs", type=int, default=3, help="Nombre de runs par cas et par condition")
    args = parser.parse_args()

    executer_experimentation(mock_mode=args.mock, cas_selectionnes=args.cases, nb_runs=args.runs)
