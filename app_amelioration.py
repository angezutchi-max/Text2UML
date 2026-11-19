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
from pathlib import Path
import streamlit as st

import config
from src.llm import generer_modele
from src.validation.schema_loop import extraire_json, executer_boucle_schema
from src.validation.coherence_checks import valider_modele_complet
from src.generators import generer_tous_artefacts
from src.checks import verifier_tous_artefacts, rendre_diagramme_png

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

    id_cas = "demo"
    if "biblio" in choix_cas.lower():
        id_cas = "bibliotheque"
    elif "commerce" in choix_cas.lower():
        id_cas = "ecommerce"

    is_mock = "Simulation" in mode_generation
    condition = "C2" if "C2" in mode_generation else "C3"

    with st.spinner("Exécution du pipeline de génération et validation en cours..."):
        try:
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

            if condition == "C3" and not is_mock:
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
                st.stop()

            # Analyse de validation sémantique et couverture
            rap_val = valider_modele_complet(modele_valide, exigences_json, type_modele)

            # Génération des artefacts
            artefacts = generer_tous_artefacts(modele_valide, type_modele)

            # Vérification objective
            verif = verifier_tous_artefacts(artefacts, type_modele)

        except Exception as exc:
            st.error(f"Une erreur est survenue lors de l'exécution : {str(exc)}")
            st.stop()

    st.success(f"✅ Modèle généré et validé avec succès en {iterations} itération(s) !")

    # Métriques synthétiques
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Couverture des exigences", f"{rap_val['couverture']['taux_couverture']}%")
    m2.metric("Anomalies de cohérence", rap_val["nombre_anomalies_coherence"])
    m3.metric("Vérification SQL (SQLite)", "✅ OK" if verif["sql_ok"] else "❌ Échec")
    m4.metric("Compilation Java (javac)", "✅ OK" if verif["java_ok"] else "❌ Échec")

    # Onglets de présentation
    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "📊 PlantUML",
        "🧱 Modèle JSON Validé",
        "🔍 Matrice de Traçabilité",
        "🗄️ Schéma SQL (DDL)",
        "☕ Squelettes Java",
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
        st.subheader("Modèle JSON conforme au métamodèle")
        st.json(modele_valide)
        st.download_button(
            "⬇️ Télécharger modele.json",
            data=json.dumps(modele_valide, indent=2, ensure_ascii=False),
            file_name="modele.json",
            mime="application/json",
        )

    with tab3:
        st.subheader("Matrice de Traçabilité et Contrôles Sémantiques")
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
