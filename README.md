# 📐 Text2UML — Prototype Amélioré de Génération Automatique de Modèles

Projet développé dans le cadre du Master 1 Informatique (Université de Yaoundé I, cours INF4027 Génie Logiciel).  
Ce dépôt améliore le prototype initial créé par un camarade de promotion (Aurluce Feudjio) en intégrant les principes fondamentaux de l'Ingénierie Dirigée par les Modèles (IDM) : métamodélisation formelle, traçabilité des exigences, validation sémantique récursive et dérivation déterministe multi-artefacts (PlantUML, SQL DDL, Java).

---

## 🏛️ Schéma de l'Architecture Cible

```
+-------------------------------------------------------------------------------+
|                        Exigences Formelles (JSON)                             |
|               [{"id": "EF1", "texte": "..."}, {"id": "RM1", ...}]             |
+-------------------------------------------------------------------------------+
                                       │
                                       ▼
                     +-----------------------------------+
                     |         Prompt Versionné          |
                     |  (prompts/ ou model_types/)       |
                     +-----------------------------------+
                                       │
                                       ▼
                     +-----------------------------------+
                     |            LLM (Grok)             |
                     +-----------------------------------+
                                       │ (JSON brut)
                                       ▼
                     +───────────────────────────────────+
                     │ [Validation 1] Métamodèle JSON    │ <─── Erreur renvoyée au LLM
                     │ Schema (Draft 2020-12)            │      (boucle : 3 essais max)
                     +───────────────────────────────────+
                                       │ (Modèle JSON syntaxiquement valide)
                                       ▼
                     +───────────────────────────────────+
                     │ [Validation 2] Contrôles sémant.  │
                     │  - Cohérence (types, multiplicités)│
                     │  - Matrice Exigences x Éléments   │
                     │  - Détection hallucinations       │
                     +───────────────────────────────────+
                                       │ (Modèle validé)
                                       ▼
                +─────────────────────────────────────────────+
                │   Gabarits Déterministes Jinja2 (sans LLM)  │
                +─────────────────────────────────────────────+
                     │                 │                 │
                     ▼                 ▼                 ▼
             +───────────────+ +───────────────+ +───────────────+
             |   PlantUML    | |    SQL DDL    | |  Java (POJO)  |
             |  (Diagramme)  | |  (Relat./FK)  | |  (Squelettes) |
             +───────────────+ +───────────────+ +───────────────+
                     │                 │                 │
                     ▼                 ▼                 ▼
             +───────────────+ +───────────────+ +───────────────+
             | plantuml -syn | | Exécution sur | | Compilation   |
             | (Vérif. image)| | SQLite mémoire| |  avec javac   |
             +───────────────+ +───────────────+ +───────────────+
                                       │
                                       ▼
                     +───────────────────────────────────+
                     |  Journalisation complète runs/    |
                     |  + Évaluation comparative (C1/C2/C3)
                     +───────────────────────────────────+
```

---

## ⚙️ Installation

### Prérequis
- **Python** : Python 3.8 ou supérieur
- **Java** : JDK 11 ou supérieur (`javac` requis pour la vérification des squelettes Java)
- **PlantUML** *(optionnel mais recommandé pour le rendu local)* : `sudo apt install -y plantuml`

### Déploiement de l'environnement virtuel
```bash
# Cloner le dépôt et se placer à la racine
cd Text2ULM

# Installer les dépendances
pip install -r requirements.txt
```

---

## 🔑 Configuration de la clé API Groq

Copier le fichier d'exemple et renseigner votre clé :
```bash
cp .env.example .env
```
Éditer `.env` :
```ini
GROQ_API_KEY=gsk_votre_cle_groq_ici
GROQ_MODEL=llama-3.3-70b-versatile
GROQ_TEMPERATURE=0.1
MAX_ATTEMPTS=3
```

> **Sécurité** : Le fichier `.env` est exclu du contrôle de version par `.gitignore`. Ne commitez jamais votre clé API.

### Préparer une archive légère pour l'envoi
À la racine du projet, exécuter :
```bash
python3 create_zip.py
```
Le fichier `Text2UML.zip` contient les sources et les fichiers nécessaires, mais exclut les environnements virtuels, l'historique Git, les caches, les sorties générées, le fichier `.env` et le JAR PlantUML. Le destinataire peut installer les dépendances Python avec `pip install -r requirements.txt`, recopier `.env.example` en `.env` et renseigner sa propre clé. Pour le rendu local des diagrammes, installer PlantUML (`sudo apt install -y plantuml`) ainsi que Java.

### Déployer la démo en ligne
Le dépôt public peut être hébergé sur [Streamlit Community Cloud](https://share.streamlit.io) :
1. Créer une application et sélectionner le dépôt `angezutchi-max/Text2UML`, la branche `amelioration` et le fichier `app_amelioration.py`.
2. Dans **Advanced settings → Secrets**, ajouter la clé Groq (ne pas la mettre dans Git) :
   ```toml
   GROQ_API_KEY = "votre_cle_groq"
   ```
3. Déployer l'application et partager son URL. Le serveur lit la clé depuis les secrets Streamlit; le professeur n'aura rien à installer ni à configurer.

Le fichier `packages.txt` installe Java et PlantUML sur l'hébergeur pour conserver les vérifications et le rendu des diagrammes.

---

## 🚀 Utilisation

### 1. Interface Web Interactive (Démonstration en moins de 2 minutes)
Pour lancer l'interface Streamlit enrichie avec visualisation des artefacts, matrice de traçabilité et téléchargement :
```bash
streamlit run app_amelioration.py
```
Pour reproduire le même modèle avec les mêmes exigences, l'interface réutilise le résultat local mémorisé. Cochez **« Forcer une nouvelle génération »** pour demander une nouvelle réponse au LLM. Le cache est enregistré sous `runs/ui_model_cache/` et est exclu de Git avec le reste de `runs/`.
*(L'interface initiale reste également accessible via `streamlit run app.py`).*
Si Groq renvoie une erreur `json_validate_failed`, le client récupère sa génération partielle lorsqu'elle est disponible ou retente sans mode JSON strict ; la boucle C3 vérifie ensuite le contenu et demande une correction si nécessaire.

Les références proposées pour les diagrammes de classes des cinq cas sont listées dans `references/catalog.json`. Dans l'interface, le mode **Candidat LLM** génère un modèle puis le compare uniquement à une référence approuvée ; le mode **Référence humaine approuvée** rend directement cette référence, sans appel API. Les fichiers sont des brouillons : relisez et corrigez le JSON ainsi que les hypothèses, puis indiquez `status: "approved"` et le nom du relecteur (`approved_by`) dans le catalogue. Le cas de cours en ligne reste bloqué tant que ses exigences ambiguës ne sont pas clarifiées. Les scores actuels mesurent seulement l'accord structurel et ne prouvent pas la justesse métier.

### 2. Exécution des Tests Automatiques
L'ensemble de la suite de tests unitaires et d'intégration (sans appel réseau ni consommation de crédits) se lance en une seule commande :
```bash
pytest
```
Ou pour exécuter spécifiquement la suite d'amélioration :
```bash
pytest tests/test_amelioration.py -v
```

### 3. Lancement de la Campagne d'Expérimentation et d'Évaluation (T10)
Pour comparer les conditions **C1** (simple), **C2** (structuré 1 passe) et **C3** (complet avec boucle de correction) :
```bash
# Exécution réelle (nécessite la clé API configurée dans .env) :
python3 -m src.evaluation.run_experiments

# Exécution en mode simulation (sans consommer de tokens API) :
python3 -m src.evaluation.run_experiments --mock
```
Les mesures sont automatiquement consolidées dans `runs/results.csv` et synthétisées dans `runs/synthese.md`.

---

## 📁 Arborescence du Projet

```
Text2ULM/
├── requirements/           # Jeux d'exigences formelles (JSON avec IDs EF1, EF2...)
│   ├── bibliotheque.json   # Cas principal : gestion de bibliothèque universitaire
│   └── cas/                # 4 cas variés (ecommerce, hopital, covoiturage, cours_en_ligne)
├── schemas/                # Métamodèles JSON Schema Draft 2020-12
│   ├── class_model.schema.json
│   └── sequence_model.schema.json
├── prompts/                # Prompts système versionnés (v1)
│   ├── class_model.v1.md
│   └── sequence_model.v1.md
├── templates/              # Gabarits déterministes Jinja2
│   ├── plantuml_class.puml.jinja2
│   ├── plantuml_sequence.puml.jinja2
│   ├── sql_ddl.sql.jinja2
│   └── java_class.java.jinja2
├── references/             # Modèles de référence validés pour le calcul de PRF1
│   ├── bibliotheque_class_reference.json
│   └── bibliotheque_sequence_reference.json
├── src/                    # Code source modulaire
│   ├── llm/                # Client Grok et journalisation systématique dans runs/
│   ├── validation/         # Validation JSON Schema, boucle de feedback et contrôles sémantiques
│   ├── generators/         # Moteurs déterministes PlantUML, SQL DDL et Java
│   ├── checks/             # Vérifications objectives (SQLite en mémoire, javac, plantuml)
│   └── evaluation/         # Moteur de comparaison C1/C2/C3 et métriques de benchmark
├── model_types/            # Architecture extensible à base de descripteurs modulaires
│   ├── class/              # Descripteur complet diagramme de classes
│   ├── sequence/           # Descripteur complet diagramme de séquence
│   └── usecase/            # Squelette (stub) démontrant l'extensibilité
├── tests/                  # Suite de tests automatisés pytest
│   └── test_amelioration.py
├── runs/                   # Journaux complets d'exécution et résultats CSV/MD
├── AUDIT.md                # Audit critique initial du prototype existant
├── REPORT.md               # Rapport scientifique complet pour le mémoire/chapitre
└── app_amelioration.py     # Interface utilisateur Streamlit
```
