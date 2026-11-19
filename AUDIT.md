# Audit du projet existant (Text2UML)

Date de l'audit : 19 novembre 2026  
Projet : Text2UML — Prototype initial de génération de diagrammes UML à partir de texte  
Auteur initial : Aurluce Feudjio (camarade de promotion)  
Auditeur : Étudiant en Master 1 Informatique (INF4027 Génie Logiciel, Université de Yaoundé I)

---

## 1. Fonctionnement étape par étape du projet existant

Le projet actuel implémente un pipeline de transformation de texte en langage naturel vers un diagramme visuel PlantUML :

1. **Saisie utilisateur** : L'utilisateur accède à une interface web Streamlit (`app.py`), saisit une description textuelle libre d'un système logiciel, choisit un type de diagramme parmi 7 propositions (Classes, Cas d'utilisation, Séquence, Entité-Association, Activité, États, Composants), un niveau de détail (minimal, standard, détaillé) et une langue (français ou anglais).
2. **Construction du prompt** : Le module `services/diagram_types.py` fournit un gabarit textuel comportant un exemple JSON informel (stringifié) et des consignes en texte brut. `services/ai_service.py` assemble le prompt système et le prompt utilisateur.
3. **Appel au LLM** : L'API Groq est appelée via la bibliothèque officielle Python `groq` en interrogeant le modèle configuré (par défaut `llama-3.3-70b-versatile`) avec `temperature=0.1` et `response_format={"type": "json_object"}`.
4. **Extraction et parsing JSON** : La réponse brute du LLM est nettoyée via des expressions régulières pour isoler le bloc JSON (`extract_json`), puis convertie en dictionnaire Python (`json.loads`).
5. **Instanciation Pydantic** : Le dictionnaire est instancié dans une classe Pydantic définie dans `models/uml_model.py`.
6. **Validation et correction heuristique (Python)** : Le module `services/validator.py` applique des nettoyages ad-hoc (fusion des doublons, ajout automatique de classes orphelines, suppression de relations cycliques d'héritage).
7. **Génération du code PlantUML** : Le module `services/uml_generator.py` parcourt l'objet Pydantic et génère une chaîne textuelle au format PlantUML (`@startuml ... @enduml`).
8. **Rendu graphique** : Le code PlantUML est transformé en PNG/SVG soit par un binaire local PlantUML/JAR, soit par encodage d'URL vers le serveur public `https://www.plantuml.com/plantuml`.
9. **Affichage et stockage** : Le diagramme rendu et les fichiers sources (`.puml`, `.png`, `.svg`) sont présentés dans Streamlit et sauvegardés sous `outputs/`.

---

## 2. Inventaire des fichiers et de leur rôle

| Fichier / Dossier | Rôle et responsabilité |
|---|---|
| `app.py` | Interface utilisateur Streamlit (saisie, sélection du type, réglage du style, boutons de génération, historique de session). |
| `config.py` | Chargement des variables d'environnement (`.env`) : `GROQ_API_KEY`, modèle, timeouts, répertoires de sortie, options PlantUML. |
| `utils.py` | Fonctions utilitaires : nettoyage de texte (`clean_text`), suppression d'accents / normalisation (`fold`), slugification, normalisation des cardinalités. |
| `models/uml_model.py` | Modèles de données Pydantic v2 définissant la structure attendue pour chaque diagramme (ex. `UMLModel`, `SequenceModel`, `ERModel`). |
| `services/diagram_types.py` | Catalogue des 7 types de diagrammes avec métadonnées, exemples de prompts, règles textuelles et calcul de statistiques. |
| `services/ai_service.py` | Client Groq, composition des messages, appel LLM, extraction JSON, gestion des erreurs HTTP et retries. |
| `services/validator.py` | Nettoyage procédural heuristique des modèles Pydantic (résolution floue des noms, détection de cycles, suppressions d'éléments orphelins). |
| `services/uml_generator.py` | Moteur de génération de code PlantUML par concaténation de chaînes et gestion du rendu (moteur local ou serveur web PlantUML). |
| `outputs/` | Dossier recevant les artefacts générés (`.puml`, `.png`, `.svg`). |
| `tests/` | Suite de tests automatisés (64 tests unitaires prévus : `test_ai_service.py`, `test_app.py`, `test_generator.py`, `test_validator.py`, `conftest.py`). |
| `requirements.txt` | Liste des dépendances Python requises (`streamlit>=1.50`, `groq>=0.30`, `pydantic>=2.6`, `python-dotenv>=1.0`). |
| `README.md` | Guide d'installation et de prise en main rapide fourni par le créateur initial. |
| `.env` | Fichier local contenant la clé secrète Groq (`GROQ_API_KEY`) et le nom du modèle. |

---

## 3. Dépendances et environnement

### Dépendances déclarées dans `requirements.txt`
- `streamlit >= 1.50` : Framework d'interface web réactive
- `groq >= 0.30` : SDK Python d'inférence LLM pour Groq
- `pydantic >= 2.6` : Validation des données et typage statique
- `python-dotenv >= 1.0` : Chargement du fichier `.env`

### Dépendances système requises
- **Python** : Développé initialement sous Python 3.12 (présence d'un `.venv` et `venv` importés compilés en 3.12). L'environnement hôte actuel fonctionne sous Ubuntu 20.04 LTS avec Python 3.8.10.
- **Java / Javac** : OpenJDK 17 (`/usr/bin/java`, `/usr/bin/javac`) est installé sur la machine.
- **SQLite3** : Disponible en standard dans la bibliothèque Python (`sqlite3`).
- **PlantUML** : Binaire non installé en local ; le projet se rabat sur le service web externe PlantUML.

---

## 4. Mode de lancement initial

1. Configuration de l'environnement :
   ```bash
   cp .env.example .env
   # Renseigner GROQ_API_KEY=gsk_...
   ```
2. Installation des dépendances :
   ```bash
   pip install -r requirements.txt
   ```
3. Lancement de l'application :
   ```bash
   streamlit run app.py
   ```
4. Exécution de la suite de tests :
   ```bash
   pytest -q
   ```

---

## 5. Points faibles évidents et limites du projet existant

1. **Absence de métamodèle formel (JSON Schema)** :
   Le LLM est guidé par un exemple JSON statique codé en dur dans une chaîne Python (`schema_example`), et non par un schéma formel validé selon la spécification JSON Schema Draft 2020-12. Aucune validation de métamodèle n'est exécutée avant l'étape Pydantic.
2. **Absence totale de traçabilité des exigences** :
   Le texte utilisateur est envoyé en bloc au LLM. Aucun identifiant d'exigence (EF1, EF2...) n'est fourni ni demandé dans la sortie JSON. Il est impossible de vérifier mathématiquement ou logiquement quelle exigence est couverte par quelle classe ou quelle méthode.
3. **Pas de boucle de feedback / correction automatique avec le LLM** :
   En cas d'erreur de structure, le code Python existant tente de "réparer" silencieusement les données avec des heuristiques maison (`services/validator.py`), plutôt que de renvoyer l'erreur précise au LLM pour qu'il produise un modèle corrigé conforme au métamodèle.
4. **Absence de journalisation des runs** :
   Les requêtes, réponses brutes, hyperparamètres, prompts exacts et temps de latence ne sont consignés dans aucun journal structuré sous `runs/`. Aucune reproductibilité scientifique n'est possible.
5. **Périmètre réduit à PlantUML (pas de dérivation de code)** :
   Le modèle extrait ne sert qu'à produire un diagramme PlantUML. Aucun artefact logiciel déterministe (schéma relationnel SQL DDL, squelette Java orienté objet) n'est généré.
6. **Absence de vérification objective et déterministe des artefacts** :
   La validité syntaxique de PlantUML n'est pas vérifiée automatiquement en amont, aucun script SQL n'est testé sur un moteur en mémoire (SQLite), et aucun code Java n'est compilé avec `javac`.
7. **Absence d'évaluation empirique chiffrée** :
   Aucun benchmark n'évalue comparativement la qualité d'une invite naïve (C1), d'une invite structurée sans validation (C2) et du pipeline complet avec métamodèle et boucles de contrôle (C3).

---

## 6. État de fonctionnement à ce jour (bilan d'exécution)

- **Code source** : Le code Python est bien écrit, modulaire et soigné pour une application de démonstration.
- **Clé API Groq** : La clé est configurée dans le fichier `.env` local.
- **Java / Javac** : OpenJDK 17 est fonctionnel sur le système hôte.
- **Environnement virtuel initial** : Les dossiers `venv` et `.venv` présents dans le dépôt git ont été copiés depuis une autre machine (chemins absolus pointant vers `/home/aurluce/` et extensions C compilées pour Python 3.12, incompatibles avec l'interpréteur Python 3.8 du système).
- **Tests unitaires existants** : Ne peuvent pas être exécutés directement avec `python3.8` sans avoir installé `pytest` et `pydantic` pour l'interpréteur courant.

---

## Conclusion pour l'encadrant / professeur

Le projet initial constitue une bonne base de visualisation via LLM et Streamlit, mais il s'agit d'un simple assemblage d'outils ("prompt -> JSON tolérant -> PlantUML -> PNG"). Pour les exigences d'un travail de Master 1 en Génie Logiciel (INF4027), il manque les piliers de l'Ingénierie Dirigée par les Modèles (IDM) : un métamodèle rigoureux (JSON Schema), la traçabilité formelle des exigences, une boucle de validation/correction récursive, la dérivation d'artefacts multiples (PlantUML, SQL, Java) et une évaluation expérimentale rigoureuse.
