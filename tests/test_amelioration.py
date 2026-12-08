"""Tests unitaires et d'intégration pour l'amélioration du prototype Text2UML (T0-T8).

Ne réalise aucun appel réseau ni appel réel à l'API Grok (utilise des faux LLM et des mocks).
Exécutable avec la commande : pytest tests/test_amelioration.py
"""
import json
import io
import urllib.error
import pytest
from pathlib import Path

from src.validation.schema_validator import validate_json_schema
from src.validation.schema_loop import extraire_json, executer_boucle_schema
from src.validation.coherence_checks import (
    verifier_coherence_classes,
    verifier_coherence_sequences,
    analyser_couverture_et_tracabilite,
    valider_modele_complet,
)
from src.generators import (
    generer_plantuml,
    generer_sql_ddl,
    generer_squelettes_java,
    generer_tous_artefacts,
)
from src.checks import verifier_sql, verifier_java, verifier_plantuml, verifier_tous_artefacts
from src.llm.model_cache import cache_file_for_inputs, load_json_cache, save_json_cache
from src.llm import llm_client


def test_cache_modele_reproduit_le_resultat_et_invalide_les_entrees_modifiees(tmp_path):
    inputs = {"prompt": "exigences ecommerce", "modele": "llama"}
    cache_path = cache_file_for_inputs(tmp_path, inputs)
    resultat = {"modele": {"classes": [{"name": "Commande"}]}, "iterations": 2}

    assert load_json_cache(cache_path) is None
    save_json_cache(cache_path, resultat)

    assert load_json_cache(cache_path) == resultat
    assert cache_file_for_inputs(tmp_path, inputs) == cache_path
    assert cache_file_for_inputs(tmp_path, {**inputs, "prompt": "exigences modifiées"}) != cache_path


def test_references_de_classes_couvrent_les_cinq_cas_et_sont_tracees():
    racine = Path(__file__).resolve().parents[1]
    catalogue = json.loads((racine / "references" / "catalog.json").read_text(encoding="utf-8"))
    exigences_par_cas = {
        "bibliotheque": racine / "requirements" / "bibliotheque.json",
        "ecommerce": racine / "requirements" / "cas" / "ecommerce.json",
        "hopital": racine / "requirements" / "cas" / "hopital.json",
        "covoiturage": racine / "requirements" / "cas" / "covoiturage.json",
        "cours_en_ligne": racine / "requirements" / "cas" / "cours_en_ligne.json",
    }

    assert set(catalogue["cases"]) == set(exigences_par_cas)
    for id_cas, requirement_path in exigences_par_cas.items():
        entree = catalogue["cases"][id_cas]["class"]
        modele = json.loads((racine / "references" / entree["file"]).read_text(encoding="utf-8"))
        valide, erreurs = validate_json_schema(modele, "class_model.schema.json")
        assert valide, f"{id_cas}: {erreurs}"
        assert verifier_coherence_classes(modele) == []

        ids_valides = {
            exigence["id"]
            for exigence in json.loads(requirement_path.read_text(encoding="utf-8"))
        }
        sources = []
        for classe in modele["classes"]:
            sources.extend(classe["source"])
            for attribut in classe["attributes"]:
                sources.extend(attribut["source"])
        for relation in modele["relations"]:
            sources.extend(relation["source"])
            assert relation["source_class"] in {c["name"] for c in modele["classes"]}
            assert relation["target_class"] in {c["name"] for c in modele["classes"]}
        assert sources
        assert set(sources) <= ids_valides
        assert entree["status"] in {"draft", "needs_clarification"}
        assert entree["approved_by"] is None

    assert catalogue["cases"]["cours_en_ligne"]["class"]["status"] == "needs_clarification"


def test_groq_json_validation_error_retries_without_json_mode(monkeypatch):
    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return b'{"choices":[{"message":{"content":"{\\"classes\\":[],\\"relations\\":[]}"}}]}'

    requetes = []

    def fake_urlopen(request, timeout):
        payload = json.loads(request.data.decode("utf-8"))
        requetes.append(payload)
        if len(requetes) == 1:
            corps = json.dumps({
                "error": {
                    "code": "json_validate_failed",
                    "message": "Failed to validate JSON. Please adjust your prompt.",
                    "failed_generation": "",
                }
            }).encode("utf-8")
            raise urllib.error.HTTPError(
                request.full_url,
                400,
                "Bad Request",
                {},
                io.BytesIO(corps),
            )
        return FakeResponse()

    monkeypatch.setattr(llm_client.config, "GROQ_API_KEY", "test-key-not-used")
    monkeypatch.setattr(llm_client.urllib.request, "urlopen", fake_urlopen)

    result = llm_client._appeler_api_grok_rest(
        [{"role": "user", "content": "Génère un modèle JSON."}],
        temperature=0.1,
    )

    assert json.loads(result) == {"classes": [], "relations": []}
    assert requetes[0]["response_format"] == {"type": "json_object"}
    assert "response_format" not in requetes[1]


# ============================================================================ #
# 1. Tests des métamodèles JSON Schema (T3)
# ============================================================================ #
def test_class_schema_valid():
    valid_class = {
        "title": "Gestion Bibliothèque",
        "classes": [
            {
                "name": "Adherent",
                "kind": "class",
                "attributes": [{"name": "id", "type": "int", "source": ["EF1"]}],
                "source": ["EF1"],
            }
        ],
        "relations": [
            {
                "type": "association",
                "source_class": "Adherent",
                "target_class": "Emprunt",
                "source_cardinality": "1",
                "target_cardinality": "*",
                "source": ["EF2"],
            }
        ],
    }
    valide, erreurs = validate_json_schema(valid_class, "class_model.schema.json")
    assert valide is True
    assert len(erreurs) == 0


def test_class_schema_missing_source():
    invalid_class = {
        "title": "Sans Source",
        "classes": [
            {
                "name": "Ouvrage",
                "attributes": [{"name": "isbn", "type": "string"}],  # Pas de source!
                "source": ["EF1"],
            }
        ],
        "relations": [],
    }
    valide, erreurs = validate_json_schema(invalid_class, "class_model.schema.json")
    assert valide is False
    assert any("source" in err for err in erreurs)


def test_sequence_schema_valid():
    valid_seq = {
        "title": "Scénario Emprunt",
        "participants": [
            {"name": "Adherent", "kind": "actor", "source": ["EF2"]},
            {"name": "Systeme", "kind": "boundary", "source": ["EF2"]},
        ],
        "messages": [
            {
                "ordre": 1,
                "emetteur": "Adherent",
                "recepteur": "Systeme",
                "libelle": "demanderEmprunt(exemplaireId)",
                "type": "sync",
                "source": ["EF2"],
            }
        ],
    }
    valide, erreurs = validate_json_schema(valid_seq, "sequence_model.schema.json")
    assert valide is True
    assert len(erreurs) == 0


def test_sequence_schema_invalid():
    invalid_seq = {
        "title": "Séquence Invalide",
        "participants": [{"name": "Adherent"}],  # Pas de source!
        "messages": [],
    }
    valide, erreurs = validate_json_schema(invalid_seq, "sequence_model.schema.json")
    assert valide is False
    assert any("source" in err for err in erreurs)


# ============================================================================ #
# 2. Tests de la boucle de validation 1 (T5)
# ============================================================================ #
def test_extraire_json():
    # Test avec blocs de code markdown
    texte_markdown = "Voici le résultat :\n```json\n{\"cle\": \"valeur\"}\n```\nFin."
    res = extraire_json(texte_markdown)
    assert res == {"cle": "valeur"}

    # Test avec texte brut autour
    texte_brut = "Analyse préliminaire... {\"total\": 42} merci."
    res2 = extraire_json(texte_brut)
    assert res2 == {"total": 42}


def test_boucle_feedback_correction():
    # Faux LLM qui échoue au premier essai (manque source) et réussit au 2e
    def mock_llm_corrector(feedback, essai):
        if essai == 1:
            return '{"title": "Erreur", "classes": [{"name": "A", "attributes": [{"name": "x", "type": "int"}], "source": ["E1"]}], "relations": []}'
        return '{"title": "Corrigé", "classes": [{"name": "A", "attributes": [{"name": "x", "type": "int", "source": ["E1"]}], "source": ["E1"]}], "relations": []}'

    res = executer_boucle_schema(
        exigences=[{"id": "E1", "texte": "Exigence 1"}],
        type_modele="class",
        appel_llm_fn=mock_llm_corrector,
        max_essais=3,
    )
    assert res["valide"] is True
    assert res["iterations"] == 2
    assert len(res["erreurs_par_iteration"][0]) > 0
    assert len(res["erreurs_par_iteration"][1]) == 0


# ============================================================================ #
# 3. Tests des contrôles de cohérence et couverture (T6)
# ============================================================================ #
def test_coherence_classes_anomalies():
    modele_defectueux = {
        "classes": [
            {"name": "Client", "attributes": [{"name": "age", "type": "type_invalide_xyz", "source": ["EF1"]}], "source": ["EF1"]},
            {"name": "client", "attributes": [], "source": ["EF1"]},  # Nom en double
            {"name": "Isolee", "attributes": [], "source": ["EF1"]},  # Classe isolée
        ],
        "relations": [
            {"type": "association", "source_class": "Client", "target_class": "Inconnue", "source": ["EF1"]}
        ],
    }
    anomalies = verifier_coherence_classes(modele_defectueux)
    assert any("en double" in a for a in anomalies)
    assert any("Inconnue" in a for a in anomalies)
    assert any("type non reconnu" in a for a in anomalies)
    assert any("isolée" in a for a in anomalies)


def test_couverture_et_hallucinations():
    exigences = [{"id": "EF1", "texte": "Texte 1"}, {"id": "EF2", "texte": "Texte 2"}]
    modele = {
        "classes": [
            {"name": "A", "attributes": [], "source": ["EF1"]},
            {"name": "B", "attributes": [], "source": ["HALLUCINEE_99"]},  # Source inexistante
        ],
        "relations": [],
    }
    analyse = analyser_couverture_et_tracabilite(exigences, modele, "class")
    assert "EF2" in analyse["exigences_non_couvertes"]
    assert any("HALLUCINEE_99" in h for h in analyse["elements_sans_source_valide"])
    assert analyse["taux_couverture"] == 50.0


def test_coherence_sequences_anomalies():
    modele_seq = {
        "participants": [{"name": "Adherent", "source": ["EF1"]}],
        "messages": [
            {"ordre": 2, "emetteur": "Adherent", "recepteur": "Inconnu", "libelle": "msg1", "source": ["EF1"]},
            {"ordre": 1, "emetteur": "Adherent", "recepteur": "Adherent", "libelle": "msg2", "source": ["EF1"]},  # Chronologie inversée
        ],
        "fragments": [],
    }
    anomalies = verifier_coherence_sequences(modele_seq)
    assert any("Inconnu" in a for a in anomalies)
    assert any("Incohérence chronologique" in a for a in anomalies)


# ============================================================================ #
# 4. Tests des générateurs déterministes (T7)
# ============================================================================ #
def test_generateur_determinisme():
    modele = {
        "title": "Système Bibliothèque",
        "classes": [
            {"name": "Ouvrage", "attributes": [{"name": "titre", "type": "string", "source": ["EF1"]}], "source": ["EF1"]},
            {"name": "Exemplaire", "attributes": [{"name": "cote", "type": "string", "source": ["EF1"]}], "source": ["EF1"]},
        ],
        "relations": [
            {"type": "composition", "source_class": "Ouvrage", "target_class": "Exemplaire", "source_cardinality": "1", "target_cardinality": "*", "source": ["EF1"]}
        ],
    }
    # Double exécution pour tester le déterminisme strict
    res1 = generer_tous_artefacts(modele, "class")
    res2 = generer_tous_artefacts(modele, "class")

    assert res1["plantuml"] == res2["plantuml"]
    assert res1["sql_ddl"] == res2["sql_ddl"]
    assert res1["java"] == res2["java"]

    # Vérification du contenu
    assert "@startuml" in res1["plantuml"]
    assert "CREATE TABLE IF NOT EXISTS ouvrage" in res1["sql_ddl"]
    assert "CREATE TABLE IF NOT EXISTS exemplaire" in res1["sql_ddl"]
    assert "public class Ouvrage" in res1["java"]["Ouvrage.java"]
    assert "public class Exemplaire" in res1["java"]["Exemplaire.java"]


# ============================================================================ #
# 5. Tests de la vérification objective des artefacts (T8)
# ============================================================================ #
def test_verification_sql_et_java():
    modele = {
        "title": "Biblio Test",
        "classes": [
            {"name": "Auteur", "attributes": [{"name": "nom", "type": "string", "source": ["EF1"]}], "source": ["EF1"]},
            {"name": "Livre", "attributes": [{"name": "titre", "type": "string", "source": ["EF1"]}], "source": ["EF1"]},
        ],
        "relations": [
            {"type": "association", "source_class": "Auteur", "target_class": "Livre", "source_cardinality": "1", "target_cardinality": "*", "source": ["EF1"]}
        ],
    }
    artefacts = generer_tous_artefacts(modele, "class")

    # 1. Vérification SQL valide
    sql_ok, sql_err = verifier_sql(artefacts["sql_ddl"])
    assert sql_ok is True
    assert sql_err is None

    # 2. Vérification SQL cassé
    sql_ok_casse, sql_err_casse = verifier_sql("CREATE TABLE casse ( syntaxe incorrecte %%% );")
    assert sql_ok_casse is False
    assert "OperationalError" in sql_err_casse

    # 3. Vérification Java valide (compilation avec javac)
    java_ok, java_err = verifier_java(artefacts["java"])
    assert java_ok is True
    assert java_err is None

    # 4. Vérification Java cassé
    java_ok_casse, java_err_casse = verifier_java({"Casse.java": "public class Casse { erreur_syntaxe ! }"})
    assert java_ok_casse is False
    assert "javac" in java_err_casse
