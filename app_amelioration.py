"""Interface Streamlit enrichie (T11) pour la démonstration du prototype amélioré.

Fonctionnalités :
- Saisie ou sélection directe d'un jeu d'exigences (Bibliothèque, E-commerce...).
- Sélection du type de modèle (Classes, Séquence).
- Génération avec boucle de validation métamodèle (JSON Schema Draft 2020-12).
- Affichage du JSON validé avec traçabilité formelle.
- Visualisation du diagramme PlantUML.
- Matrice de traçabilité et contrôles de cohérence sémantique.
- Génération et vérification des artefacts dérivés : SQL (SQLite) et Java (javac).
- Téléchargement direct de tous les artefacts.
"""
from __future__ import annotations

import json
import streamlit as st

import config
from src.llm import charger_prompt_systeme, formater_exigences_prompt, generer_modele
from src.llm.model_cache import cache_file_for_inputs, load_json_cache, save_json_cache
from src.validation.schema_loop import extraire_json, executer_boucle_schema
from src.validation.coherence_checks import valider_modele_complet
from src.generators import generer_tous_artefacts
from src.checks import verifier_tous_artefacts, rendre_diagramme_png
from src.evaluation.evaluator import evaluer_contre_reference
from src.validation.schema_validator import validate_json_schema

IDS_CAS = {
    "Bibliothèque (Cas principal)": "bibliotheque",
    "E-commerce": "ecommerce",
    "Hôpital": "hopital",
    "Covoiturage": "covoiturage",
    "Cours en ligne (Incomplet)": "cours_en_ligne",
}

st.set_page_config(page_title="Text2UML - Génération Avancée", page_icon="📐", layout="wide")

st.markdown("""
<div style="background: linear-gradient(135deg, #1e3a8a, #2563eb); color: white; padding: 1.2rem 1.8rem; border-radius: 12px; margin-bottom: 1.5rem;">
    <h1 style="margin: 0; font-size: 1.8rem; color: #fff;">📐 Text2UML — Prototype Amélioré (INF4027)</h1>
    <p style="margin: 0.3rem 0 0 0; opacity: 0.9; font-size: 1.05rem;">
        Génération automatique de modèles UML traçables, validation formelle par JSON Schema et dérivation d'artefacts logiciels déterministes (PlantUML, SQL DDL, Java).
    </p>
</div>
""", unsafe_allow_html=True)

# Barre latérale : options et choix des cas d'exigences
with st.sidebar:
    st.header("⚙️ Configuration")
    type_modele_label = st.radio("Type de modèle cible", ["Diagramme de classes", "Diagramme de séquence"])
    type_modele = "class" if "classes" in type_modele_label else "sequence"

    st.subheader("📚 Charger un jeu d'exigences")
    options_cas = ["Saisie manuelle", "Bibliothèque (Cas principal)", "E-commerce", "Hôpital", "Covoiturage", "Cours en ligne (Incomplet)"]
    choix_cas = st.selectbox("Exemple prédéfini", options_cas)
    id_cas_selection = IDS_CAS.get(choix_cas, "demo")

    chemin_catalogue = config.REFERENCES_DIR / "catalog.json"
    catalogue_references = (
        json.loads(chemin_catalogue.read_text(encoding="utf-8"))
        if chemin_catalogue.exists()
        else {"cases": {}}
    )
    reference_selectionnee = (
        catalogue_references.get("cases", {})
        .get(id_cas_selection, {})
        .get("class")
    )
    sources_modele = ["Candidat LLM"]
    if (
        type_modele == "class"
        and reference_selectionnee
        and reference_selectionnee.get("status") == "approved"
        and reference_selectionnee.get("approved_by")
    ):
        sources_modele.append("Référence humaine approuvée")
    source_modele = st.selectbox("Source du modèle", sources_modele)

    mode_generation = st.selectbox(
        "Mode d'exécution",
        ["C3 (Complet : Schéma + Boucle de feedback + Contrôles)", "C2 (Structuré : 1 passe sans feedback)", "Simulation (Mock sans API)"]
    )

    st.info(f"Modèle LLM configuré : `{config.GROQ_MODEL}`\n\nTempérature : `{config.GROQ_TEMPERATURE}`")

# Détermination des exigences initiales
exigences_defaut = ""
if choix_cas == "Bibliothèque (Cas principal)":
    p = config.REQUIREMENTS_DIR / "bibliotheque.json"
    if p.exists():
        exigences_defaut = p.read_text(encoding="utf-8")
elif choix_cas == "E-commerce":
    p = config.REQUIREMENTS_DIR / "cas" / "ecommerce.json"
    if p.exists():
        exigences_defaut = p.read_text(encoding="utf-8")
elif choix_cas == "Hôpital":
    p = config.REQUIREMENTS_DIR / "cas" / "hopital.json"
    if p.exists():
        exigences_defaut = p.read_text(encoding="utf-8")
elif choix_cas == "Covoiturage":
    p = config.REQUIREMENTS_DIR / "cas" / "covoiturage.json"
    if p.exists():
        exigences_defaut = p.read_text(encoding="utf-8")
elif choix_cas == "Cours en ligne (Incomplet)":
    p = config.REQUIREMENTS_DIR / "cas" / "cours_en_ligne.json"
    if p.exists():
        exigences_defaut = p.read_text(encoding="utf-8")

st.subheader("📝 Cahier des charges / Exigences formelles")
exigences_texte = st.text_area(
    "Exigences au format JSON ou texte :",
    value=exigences_defaut,
    height=200,
    help="Liste JSON contenant les objets [{'id': 'EF1', 'texte': '...'}]"
)

col_btn, _ = st.columns([2, 8])
forcer_nouvelle_generation = False
if source_modele == "Candidat LLM":
    forcer_nouvelle_generation = st.checkbox(
        "Forcer une nouvelle génération (ignorer le résultat mémorisé)",
        value=False,
    )
with col_btn:
    lancer_btn = st.button("🚀 Générer le modèle et les artefacts", type="primary", use_container_width=True)

if lancer_btn:
    if not exigences_texte.strip():
        st.error("Veuillez saisir des exigences avant de lancer la génération.")
        st.stop()

    # Parsing des exigences
    try:
        exigences_json = json.loads(exigences_texte)
        if isinstance(exigences_json, dict):
            exigences_json = [exigences_json]
    except Exception:
        # Transformation du texte libre en format standardisé
        lignes = [l.strip() for l in exigences_texte.split("\n") if l.strip()]
        exigences_json = [{"id": f"EF{i+1}", "texte": l} for i, l in enumerate(lignes)]

    id_cas = id_cas_selection

    is_mock = "Simulation" in mode_generation
    utiliser_reference = source_modele == "Référence humaine approuvée"
    condition = "C2" if "C2" in mode_generation else "C3"
    reference_entree = None
    reference_modele = None
    erreurs_schema = []

    with st.spinner("Exécution du pipeline de génération et validation en cours..."):
        try:
            if type_modele == "class":
                reference_entree = (
                    catalogue_references.get("cases", {})
                    .get(id_cas, {})
                    .get("class")
                )
                if reference_entree:
                    reference_path = config.REFERENCES_DIR / reference_entree["file"]
                    reference_modele = json.loads(reference_path.read_text(encoding="utf-8"))
                    ref_valide, erreurs_ref = validate_json_schema(
                        reference_modele,
                        "class_model.schema.json",
                    )
                    if not ref_valide:
                        raise ValueError(
                            "La référence de comparaison ne respecte pas le métamodèle : "
                            + "; ".join(erreurs_ref)
                        )

            if utiliser_reference and (
                reference_entree is None
                or reference_entree.get("status") != "approved"
                or not reference_entree.get("approved_by")
            ):
                raise ValueError("Aucune référence humaine approuvée n'est disponible pour ce cas.")

            cache_path = None
            resultat_cache = None
            if not is_mock and not utiliser_reference:
                nom_schema = f"{type_modele}_model.schema.json"
                cache_inputs = {
                    "version": 1,
                    "exigences_prompt": formater_exigences_prompt(exigences_json),
                    "prompt_systeme": charger_prompt_systeme(type_modele),
                    "schema": (config.SCHEMAS_DIR / nom_schema).read_text(encoding="utf-8"),
                    "type_modele": type_modele,
                    "condition": condition,
                    "modele_llm": config.GROQ_MODEL,
                    "temperature": config.GROQ_TEMPERATURE,
                    "max_tokens": min(config.GROQ_MAX_TOKENS, 4096),
                    "max_attempts": config.MAX_ATTEMPTS if condition == "C3" else 1,
                }
                cache_path = cache_file_for_inputs(
                    config.RUNS_DIR / "ui_model_cache",
                    cache_inputs,
                )
                if not forcer_nouvelle_generation:
                    resultat_cache = load_json_cache(cache_path)

            mock_payload = None
            if is_mock:
                if type_modele == "class":
                    mock_payload = json.dumps({
                        "title": "Bibliothèque Universitaire",
                        "classes": [
                            {"name": "Adherent", "attributes": [{"name": "id", "type": "int", "source": ["EF1"]}, {"name": "nom", "type": "string", "source": ["EF1"]}], "source": ["EF1", "EF2"]},
                            {"name": "Ouvrage", "attributes": [{"name": "titre", "type": "string", "source": ["EF1"]}, {"name": "isbn", "type": "string", "source": ["EF1"]}], "source": ["EF1"]},
                            {"name": "Exemplaire", "attributes": [{"name": "cote", "type": "string", "source": ["EF2"]}], "source": ["EF2", "RM2"]},
                            {"name": "Emprunt", "attributes": [{"name": "dateRetour", "type": "date", "source": ["EF4"]}], "source": ["EF2", "EF4"]}
                        ],
                        "relations": [
                            {"type": "composition", "source_class": "Ouvrage", "target_class": "Exemplaire", "source_cardinality": "1", "target_cardinality": "*", "source": ["EF1"]},
                            {"type": "association", "source_class": "Adherent", "target_class": "Emprunt", "source_cardinality": "1", "target_cardinality": "*", "source": ["EF2"]},
                            {"type": "association", "source_class": "Emprunt", "target_class": "Exemplaire", "source_cardinality": "*", "target_cardinality": "1", "source": ["EF2"]}
                        ]
                    })
                else:
                    mock_payload = json.dumps({
                        "title": "Séquence Emprunt",
                        "participants": [
                            {"name": "Adherent", "kind": "actor", "source": ["EF2"]},
                            {"name": "Systeme", "kind": "boundary", "source": ["EF2"]}
                        ],
                        "messages": [
                            {"ordre": 1, "emetteur": "Adherent", "recepteur": "Systeme", "libelle": "rechercherOuvrage(titre)", "type": "sync", "source": ["EF1"]},
                            {"ordre": 2, "emetteur": "Systeme", "recepteur": "Adherent", "libelle": "afficherResultats()", "type": "return", "source": ["EF1"]}
                        ],
                        "fragments": []
                    })

            if utiliser_reference:
                modele_valide = reference_modele
                iterations = 0
            elif resultat_cache is not None:
                modele_valide = resultat_cache.get("modele")
                iterations = resultat_cache.get("iterations")
                if not isinstance(modele_valide, dict) or not isinstance(iterations, int) or iterations < 1:
                    raise ValueError(f"Résultat mémorisé invalide : {cache_path}")
                st.info("Résultat déjà généré pour ces exigences : le modèle mémorisé est réutilisé.")
            elif condition == "C3" and not is_mock:
                def call_fn(feedback, n):
                    resp, _ = generer_modele(
                        exigences=exigences_json,
                        type_modele=type_modele,
                        condition="C3",
                        id_cas=id_cas,
                        feedback_erreur=feedback,
                    )
                    return resp
                res_b = executer_boucle_schema(exigences_json, type_modele, call_fn)
                modele_valide = res_b["modele"]
                iterations = res_b["iterations"]
                if not res_b["valide"] and res_b["erreurs_par_iteration"]:
                    erreurs_schema = res_b["erreurs_par_iteration"][-1]
            else:
                resp, _ = generer_modele(
                    exigences=exigences_json,
                    type_modele=type_modele,
                    condition="C2",
                    id_cas=id_cas,
                    mock_response=mock_payload,
                )
                modele_valide = extraire_json(resp)
                iterations = 1

            if not modele_valide:
                st.error("Échec de la validation JSON Schema après les tentatives maximales.")
                if erreurs_schema:
                    with st.expander("Détails de l'échec de validation"):
                        st.code("\n".join(erreurs_schema), language="text")
                st.stop()

            if cache_path is not None and resultat_cache is None:
                save_json_cache(
                    cache_path,
                    {"modele": modele_valide, "iterations": iterations},
                )

            # Analyse de validation sémantique et couverture
            rap_val = valider_modele_complet(modele_valide, exigences_json, type_modele)

            # Génération des artefacts
            artefacts = generer_tous_artefacts(modele_valide, type_modele)

            # Vérification objective
            verif = verifier_tous_artefacts(artefacts, type_modele)

        except Exception as exc:
            st.error(f"Une erreur est survenue lors de l'exécution : {str(exc)}")
            st.stop()

    if utiliser_reference:
        st.success("✅ Artefacts générés à partir de la référence humaine approuvée, sans appel LLM.")
    else:
        st.caption(f"Candidat généré en {iterations} itération(s).")
        st.caption("Les contrôles automatiques ne remplacent pas la validation métier humaine.")

    exigences_non_couvertes = rap_val["couverture"]["exigences_non_couvertes"]
    if not rap_val["valide"] or exigences_non_couvertes:
        st.warning(
            "Le diagramme a été généré, mais les contrôles ont relevé des points à revoir. "
            "Ne le considérez pas comme un modèle complet ou validé."
        )
        with st.expander("Voir les anomalies et exigences non couvertes"):
            for anomalie in rap_val["anomalies_coherence"]:
                st.markdown(f"- {anomalie}")
            for identifiant in exigences_non_couvertes:
                st.markdown(f"- Exigence **{identifiant}** non couverte par le modèle.")
            for element in rap_val["couverture"]["elements_sans_source_valide"]:
                st.markdown(f"- Traçabilité invalide : {element}.")
    elif not utiliser_reference:
        st.success("✅ Aucun problème structurel ou de couverture détecté.")

    # Métriques synthétiques
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Couverture des exigences", f"{rap_val['couverture']['taux_couverture']}%")
    m2.metric("Anomalies de cohérence", rap_val["nombre_anomalies_coherence"])
    m3.metric("Vérification SQL (SQLite)", "✅ OK" if verif["sql_ok"] else "❌ Échec")
    m4.metric("Compilation Java (javac)", "✅ OK" if verif["java_ok"] else "❌ Échec")

    # Onglets de présentation
    tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
        "📊 PlantUML",
        "🧱 Modèle JSON",
        "🔍 Matrice de Traçabilité",
        "🗄️ Schéma SQL (DDL)",
        "☕ Squelettes Java",
        "📚 Référence et comparaison",
    ])

    with tab1:
        st.subheader("📊 Rendu Graphique du Diagramme")
        png_data = rendre_diagramme_png(artefacts["plantuml"])
        if png_data:
            st.image(png_data, caption="Diagramme généré avec succès", use_column_width=True)
            col_d1, col_d2 = st.columns(2)
            with col_d1:
                st.download_button(
                    "⬇️ Télécharger l'image PNG",
                    data=png_data,
                    file_name="diagramme.png",
                    mime="image/png",
                    use_container_width=True,
                )
            with col_d2:
                st.download_button(
                    "⬇️ Télécharger le code .puml",
                    data=artefacts["plantuml"],
                    file_name="diagramme.puml",
                    mime="text/plain",
                    use_container_width=True,
                )
        else:
            st.warning("Le rendu graphique n'a pas pu être généré. Voici le code source PlantUML :")
            st.download_button(
                "⬇️ Télécharger diagramme.puml",
                data=artefacts["plantuml"],
                file_name="diagramme.puml",
                mime="text/plain",
            )

        with st.expander("📝 Voir le code source PlantUML (.puml)", expanded=(png_data is None)):
            st.code(artefacts["plantuml"], language="plantuml")

    with tab2:
        st.subheader(
            "Modèle de référence approuvé" if utiliser_reference else "Modèle JSON candidat"
        )
        st.json(modele_valide)
        st.download_button(
            "⬇️ Télécharger modele.json",
            data=json.dumps(modele_valide, indent=2, ensure_ascii=False),
            file_name="modele.json",
            mime="application/json",
        )

    with tab3:
        st.subheader("Matrice de Traçabilité et Contrôles Sémantiques")
        couverture = rap_val["couverture"]
        st.caption(
            f"{couverture['exigences_couvertes']} exigence(s) couverte(s) sur "
            f"{couverture['total_exigences']} ; "
            f"{rap_val['nombre_anomalies_coherence']} anomalie(s) de cohérence."
        )
        lignes_matrice = []
        for identifiant, elements in couverture["matrice"].items():
            apercu = ", ".join(elements[:3]) or "Aucun élément associé"
            if len(elements) > 3:
                apercu += f" (+{len(elements) - 3} autres)"
            lignes_matrice.append({
                "Exigence": identifiant,
                "Statut": "Couverte" if elements else "Non couverte",
                "Éléments liés (aperçu)": apercu,
            })
        st.dataframe(
            lignes_matrice,
            use_container_width=True,
            hide_index=True,
            height=420,
        )
        with st.expander("Afficher le rapport détaillé"):
            st.markdown(rap_val["rapport_md"])

    with tab4:
        st.subheader("Schéma SQL DDL généré")
        if artefacts["sql_ddl"]:
            st.code(artefacts["sql_ddl"], language="sql")
            st.download_button(
                "⬇️ Télécharger schema.sql",
                data=artefacts["sql_ddl"],
                file_name="schema.sql",
                mime="text/plain",
            )
        else:
            st.info("Le schéma SQL n'est généré que pour les diagrammes de classes.")

    with tab5:
        st.subheader("Code source Java généré")
        if artefacts["java"]:
            for nom_f, code_j in artefacts["java"].items():
                with st.expander(f"📄 {nom_f}", expanded=False):
                    st.code(code_j, language="java")
                    st.download_button(
                        f"⬇️ Télécharger {nom_f}",
                        data=code_j,
                        file_name=nom_f,
                        mime="text/plain",
                        key=f"dl_{nom_f}",
                    )
        else:
            st.info("Les squelettes Java ne sont générés que pour les diagrammes de classes.")

    with tab6:
        st.subheader("Référence humaine du cas")
        if type_modele != "class":
            st.info("Le catalogue de référence couvre actuellement les diagrammes de classes.")
        elif reference_entree is None or reference_modele is None:
            st.info("Aucune référence de classes n'est enregistrée pour ce cas.")
        else:
            statut_reference = reference_entree.get("status", "draft")
            approbateur = reference_entree.get("approved_by")
            st.caption(f"État de la référence : `{statut_reference}`")
            hypotheses = reference_entree.get("assumptions", [])
            if hypotheses:
                st.markdown("**Hypothèses à relire :**")
                for hypothese in hypotheses:
                    st.markdown(f"- {hypothese}")

            with st.expander("Afficher le modèle de référence proposé"):
                st.json(reference_modele)

            if utiliser_reference:
                st.info(
                    "Les artefacts affichés proviennent directement de cette référence. "
                    "Aucun score de comparaison n'est calculé contre elle-même."
                )
            elif statut_reference == "approved" and approbateur:
                scores = evaluer_contre_reference(modele_valide, reference_modele)
                st.success(f"Comparaison avec la référence approuvée par {approbateur}.")
                mesures = st.columns(4)
                mesures[0].metric("F1 classes", f"{scores['classes_f1']:.1%}")
                mesures[1].metric("F1 attributs", f"{scores['attributs_f1']:.1%}")
                mesures[2].metric("F1 relations", f"{scores['relations_f1']:.1%}")
                mesures[3].metric("F1 global", f"{scores['f1_global']:.1%}")
                st.caption(
                    "Accord structurel indicatif : les scores ne vérifient pas le sens métier, "
                    "les types d'attributs ni les multiplicités."
                )
            elif statut_reference == "needs_clarification":
                st.warning(
                    "Ce cas est volontairement ambigu. Clarifiez d'abord les exigences ; "
                    "la proposition ne peut pas servir de référence de vérité."
                )
            else:
                st.warning(
                    "Cette référence est une proposition non approuvée. Aucun score n'est "
                    "présenté comme une mesure de justesse."
                )
                st.info(
                    "Après revue humaine, indiquez `status: approved` et le nom du relecteur "
                    "dans references/catalog.json pour activer la comparaison."
                )
