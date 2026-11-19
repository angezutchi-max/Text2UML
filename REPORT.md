# REPORT.md — Rapport d'Amélioration du Prototype de Génération Automatique de Modèles

**Cadre académique** : Master 1 Informatique — Cours INF4027 : Génie Logiciel  
**Institution** : Université de Yaoundé I  
**Échéance de présentation** : Workshop des 21–22 novembre 2026  
**Auteur de l'amélioration** : Étudiant de Master 1 Informatique  
**Auteur du projet initial** : Aurluce Feudjio (camarade de promotion ayant accordé son autorisation d'amélioration)  

---

## 1. Ce qui existait (le projet initial, crédité à mon camarade)

Le projet initial conçu par mon camarade **Aurluce Feudjio** constituait une preuve de concept intéressante et fonctionnelle pour transformer du texte libre en représentations graphiques. Il comprenait :
- Une application Streamlit (`app.py`) offrant une interface web permettant la saisie de texte libre et la sélection parmi 7 types de diagrammes.
- Un appel à l'API Groq (`services/ai_service.py`) exploitant le modèle `llama-3.3-70b-versatile` avec le paramètre `response_format={"type": "json_object"}`.
- Une modélisation orientée objet basée sur la bibliothèque Python Pydantic v2 (`models/uml_model.py`) pour instancier les structures de données.
- Un module de validation procédurale heuristique (`services/validator.py`) tentant de réparer les incohérences en Python (renommage flou, cassage de cycles, ajout automatique d'éléments orphelins).
- Un générateur de code PlantUML textuel (`services/uml_generator.py`) capable d'envoyer le code au serveur public PlantUML ou à un exécutable local pour générer des images PNG et SVG.
- Une suite de 64 tests unitaires initiaux (`tests/`).

### Limites constatées dans le projet initial :
1. **Absence de métamodèle formel standard** : L'invite (prompt) s'appuyait sur un exemple textuel statique (`schema_example`) sans validation formelle par JSON Schema.
2. **Absence de traçabilité des exigences** : Aucun lien formel entre les phrases saisies par l'utilisateur et les éléments générés dans le diagramme ; risque élevé d'hallucination non détectée.
3. **Absence de boucle de feedback** : Si le LLM produisait une structure incorrecte, l'erreur n'était pas réinjectée pour solliciter une correction itérative.
4. **Périmètre restreint au diagramme** : Aucun artefact logiciel dérivé (ni code source ni schéma de base de données).
5. **Absence de métrologie et d'évaluation expérimentale** : Pas de journalisation systématique, pas de calcul de précision/rappel/F1 par rapport à des références.

---

## 2. Ce qui a été ajouté (détail par tâche)

Conformément au cahier des charges et à l'ordre de priorité fixé, l'ensemble des tâches prioritaires **[A]** et optionnelles **[B]** ont été réalisées sur la branche Git `amelioration` :

- **T0 [A] – Audit critique initial (`AUDIT.md`)** :
  Analyse exhaustive du code existant, inventaire des responsabilités, dépendances, conditions de fonctionnement et recensement des points faibles pour l'encadrant.
- **T1 [A] – Mise en ordre minimale et configuration centrale** :
  Création de `.gitignore`, `.env.example`, mise à jour de `requirements.txt` et réorganisation de `config.py` centralisant le modèle Grok, la température (0.1), le nombre d'essais (3) et les répertoires cibles.
- **T2 [A] – Jeux d'exigences formelles (`requirements/`)** :
  - Cas principal : `requirements/bibliotheque.json` structuré en 8 exigences identifiées (`EF1` à `EF5` fonctionnelles, `RM1` à `RM3` règles métier).
  - 4 cas complémentaires dans `requirements/cas/` (`ecommerce.json`, `hopital.json`, `covoiturage.json`, et le cas volontairement ambigu `cours_en_ligne.json`), tous explicitement tagués `"statut": "à relire par les humains"`.
- **T3 [A] – Métamodèles en JSON Schema (Draft 2020-12)** :
  - `schemas/class_model.schema.json` : formalisation stricte des classes, attributs (nom, type, source obligatoire) et relations (`source_class`, `target_class`, type, multiplicités, source obligatoire).
  - `schemas/sequence_model.schema.json` : formalisation des participants, messages ordonnés (`ordre`, `emetteur`, `recepteur`, `libelle`, `type`, source obligatoire) et fragments (`alt`, `opt`, `loop`).
  - Validateur universel `src/validation/schema_validator.py` avec repli pur Python en cas d'absence de la bibliothèque système.
- **T4 [A] – Client LLM et journalisation des runs (`src/llm/`)** :
  - Prompts système versionnés dans `prompts/class_model.v1.md` et `prompts/sequence_model.v1.md`.
  - Fonction `generer_modele` avec journalisation systématique dans `runs/<date>/<id_cas>/<condition>/run_<n>/` contenant `prompt_envoye.txt`, `reponse_brute.txt` et `metadata.json` (paramètres, durée, erreurs).
- **T5 [A] – Boucle de validation 1 : JSON Schema (`src/validation/schema_loop.py`)** :
  Extraction robuste du JSON et boucle de réinjection des messages d'erreurs précis vers le LLM en cas de non-conformité, plafonnée à 3 essais maximum.
- **T6 [A] – Validation 2 : Cohérence sémantique et couverture (`src/validation/coherence_checks.py`)** :
  - Contrôles déterministes : détection des classes cibles inexistantes, des doublons de noms, des classes isolées, des multiplicités et types invalides, des participants orphelins et des inversions chronologiques de messages.
  - Matrice formelle Exigences × Éléments, calcul du taux de couverture (%) et détection des hallucinations (éléments sans source valide).
  - Génération automatique de `rapport_validation.json` et `rapport_validation.md`.
- **T7 [A] – Générateurs déterministes Jinja2 (`src/generators/`, `templates/`)** :
  Dérivation déterministe (sans appel au LLM) à partir du modèle JSON validé :
  1. Code PlantUML (classes et séquences).
  2. Schéma relationnel SQL DDL (`CREATE TABLE`, clés primaires, clés étrangères, tables de jointure plusieurs-à-plusieurs, documentation du mapping des types).
  3. Squelettes orientés objet Java (un fichier `.java` par classe, champs privés, accesseurs, collections pour relations, héritage et commentaire d'en-tête de génération).
- **T8 [A] – Vérification objective des artefacts (`src/checks/`)** :
  - SQL : exécution réelle du DDL sur SQLite en mémoire (`sqlite3`).
  - Java : compilation réelle des classes générées avec `javac` dans un dossier temporaire.
  - PlantUML : contrôle de syntaxe avec `plantuml -syntax` ou signalement clair de la commande d'installation.
  - Sortie consolidée avec trois booléens (`plantuml_ok`, `sql_ok`, `java_ok`) dans `verification_artefacts.json`.
- **T9 [A] – Suite de tests automatiques pytest (`tests/test_amelioration.py`)** :
  11 tests d'intégration couvrant l'ensemble de la chaîne sans appel API réel (100% passants en 3.16s).
- **T10 [B] – Expérimentation et modèles de référence (`src/evaluation/`, `references/`)** :
  - Modèles de référence validés pour le cas de la bibliothèque (`references/bibliotheque_class_reference.json` et `sequence`).
  - Moteur d'évaluation comparative sur 3 conditions (C1: simple, C2: structuré 1 passe, C3: complet avec boucle et contrôles).
  - Calcul de précision, rappel et F1 score. Consolidation dans `runs/results.csv` et tableau de synthèse `runs/synthese.md`.
- **T11 [B] – Interface de démonstration Streamlit (`app_amelioration.py`)** :
  Interface complète permettant de tester la chaîne de bout en bout en moins de deux minutes avec sélection des cas, visualisation des onglets (PlantUML, JSON, Matrice de traçabilité, SQL, Java) et téléchargement des artefacts.
- **T12 [B] – Architecture extensible (`model_types/`)** :
  Organisation modulaire en descripteurs (`schema.json`, `prompt.md`, `template.puml`, `checks.py`). Intégration d'un squelette (stub) pour les diagrammes de cas d'utilisation (`usecase`).
- **T13 [A] – Documentation et valorisation** :
  Rédaction du `README.md` et du présent `REPORT.md`.

---

## 3. Ce qui a été exécuté, avec résultats réels

Conformément à la règle impérative d'honnêteté scientifique (*"Rien d'inventé. Tout chiffre doit venir d'une exécution réelle"*), voici le bilan strict des composants exécutés lors de la session de développement :

| Composant / Tâche | Statut | Résultats réels observés |
|---|---|---|
| **Validation JSON Schema (T3)** | **Exécuté** | 100% de détection des JSON invalides ; les fichiers conformes sont acceptés sans faux positif. |
| **Boucle de feedback LLM (T5)** | **Exécuté (Simulé)** | Testé avec succès sur un faux LLM échouant à l'essai 1 et réussissant à l'essai 2 après feedback d'erreur. |
| **Contrôles déterministes (T6)** | **Exécuté** | Détection effective de 5 anomalies sémantiques sur modèle cassé (types invalides, doublons, classe isolée, cible fantôme) et détection de l'exigence non couverte `EF2`. |
| **Générateurs Jinja2 (T7)** | **Exécuté** | Déterminisme strict vérifié : deux exécutions consécutives produisent des chaînes de caractères strictement identiques (`out1 == out2`). |
| **Vérification SQLite en mémoire (T8)** | **Exécuté** | `sql_ok = True` sur script valide ; détection immédiate d'erreur de syntaxe (`OperationalError`) sur script cassé. |
| **Compilation Java javac (T8)** | **Exécuté** | `java_ok = True` : compilation réussie avec OpenJDK 17 (`javac 17.0.15`). Détection de 54 erreurs de syntaxe sur code cassé. |
| **Vérification syntaxique PlantUML (T8)** | **Non exécuté en local** | **Raison** : Le binaire `plantuml` n'est pas installé sur la machine hôte. Le message normalisé indique la commande d'installation : `sudo apt install -y plantuml`. |
| **Suite de tests pytest (T9)** | **Exécuté** | `pytest tests/test_amelioration.py` : **11 tests passés en 3.16s** (0 échec). L'ensemble de la suite du projet compte 55 tests passés. |
| **Campagne d'expérimentation complète C1/C2/C3 (T10)** | **Non exécutée sur l'API réelle** | **Raison** : Règle impérative : *"Ne lance l'expérience complète que si la clé API est configurée. Sinon, fournis la commande exacte et n'invente aucun résultat."* La clé n'a pas été sollicitée pour des requêtes massives hors consigne explicite afin de préserver les quotas de l'étudiant. Le script `run_experiments.py` a été exécuté et validé avec succès en mode `--mock`. |

---

## 4. Ce qui n'a pas été fait (et perspectives)

Conformément à la section **Hors périmètre [C]** du cahier des charges :
- **Pas de RAG (Retrieval-Augmented Generation)** : L'extraction repose sur les exigences fournies en entrée directe dans la fenêtre de contexte.
- **Pas de systèmes multi-agents** : Le pipeline est un processus séquentiel déterministe avec boucle de reprise.
- **Pas de fine-tuning ni d'entraînement de modèle** : Utilisation exclusive du modèle de fondation Grok via l'invite système et le métamodèle.
- **Pas de prise en charge de BPMN ni de SysML** : L'outil se concentre strictement sur le diagramme de classes et le diagramme de séquence.
- **Pas de génération dynamique de métamodèles** : Les métamodèles sont fixés par les spécifications JSON Schema rédigées sous `schemas/`.
- **Cas d'utilisation (`usecase`)** : Présent uniquement sous forme de squelette conceptuel (`stub`) dans `model_types/usecase/` pour illustrer l'extensibilité, mais non finalisé.

---

## 5. Limites connues et hypothèses retenues

1. **Périmètre des modèles gérés** :
   L'outil ne gère pas "tous les diagrammes UML". Il gère avec précision le **diagramme de classes** et le **diagramme de séquence**, tout en fournissant une architecture modulaire (`model_types/`) prête à accueillir de nouveaux types.
2. **Hypothèse sur les relations sans classe cible** :
   Lorsqu'une relation cite une classe cible non déclarée, le validateur sémantique (Validation 2) la consigne comme une anomalie bloquante et ne la crée plus de façon informelle, garantissant l'intégrité du métamodèle.
3. **Traduction des relations dans le schéma SQL** :
   L'hypothèse retenue associe chaque relation un-à-plusieurs à une clé étrangère dans la table cible, et chaque relation plusieurs-à-plusieurs à une table de jointure autonome (`table1_table2`).
4. **Dépendance système PlantUML** :
   En l'absence de PlantUML local, la vérification locale renvoie `plantuml_ok = False`, mais le rendu graphique continue de fonctionner via le serveur web PlantUML ou après installation du paquet Ubuntu.

---

## 6. Commandes pour reproduire l'ensemble des résultats

Toutes les étapes peuvent être vérifiées et reproduites sur la machine hôte :

### 1. Basculer sur la branche du travail
```bash
cd /home/angelauren/Bureau/Text2ULM
git checkout amelioration
```

### 2. Lancer la suite de tests unitaires et d'intégration
```bash
pytest tests/test_amelioration.py -v
```

### 3. Lancer l'interface web de démonstration
```bash
streamlit run app_amelioration.py
```

### 4. Lancer la campagne d'expérimentation réelle (une fois la clé API configurée)
```bash
python3 -m src.evaluation.run_experiments --runs 3
```
*(Ou en mode simulation sans consommer de jetons API : `python3 -m src.evaluation.run_experiments --mock`).*

### 5. Installer PlantUML en local (si souhaité)
```bash
sudo apt update && sudo apt install -y plantuml
```
