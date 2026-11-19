"""Vérification objective et déterministe des artefacts générés (PlantUML, SQL, Java).

- PlantUML : vérification syntaxique (plantuml -syntax) et rendu d'image si installé.
- SQL : exécution du script DDL sur une base de données SQLite en mémoire.
- Java : compilation des fichiers .java avec javac dans un dossier temporaire.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple


def verifier_sql(sql_content: str) -> Tuple[bool, Optional[str]]:
    """Exécute le script DDL SQL sur une base de données SQLite en mémoire."""
    if not sql_content or not sql_content.strip():
        return False, "Le contenu du script SQL est vide."

    conn = None
    try:
        conn = sqlite3.connect(":memory:")
        cursor = conn.cursor()
        cursor.executescript(sql_content)
        conn.commit()
        return True, None
    except Exception as exc:
        return False, f"Erreur d'exécution SQLite : {type(exc).__name__} - {str(exc)}"
    finally:
        if conn:
            conn.close()


def verifier_java(fichiers_java: Dict[str, str]) -> Tuple[bool, Optional[str]]:
    """Compile l'ensemble des fichiers Java avec javac dans un dossier temporaire isolé."""
    if not fichiers_java:
        return False, "Aucun fichier Java fourni pour la compilation."

    javac_bin = shutil.which("javac")
    if not javac_bin:
        return False, "javac n'est pas installé sur le système. Commande d'installation : sudo apt install -y default-jdk"

    with tempfile.TemporaryDirectory(prefix="text2uml_java_") as temp_dir:
        temp_path = Path(temp_dir)
        source_files: List[Path] = []

        # Création de l'arborescence package model/
        package_dir = temp_path / "model"
        package_dir.mkdir(parents=True, exist_ok=True)

        for nom_fichier, contenu in fichiers_java.items():
            f_path = package_dir / nom_fichier
            f_path.write_text(contenu, encoding="utf-8")
            source_files.append(f_path)

        cmd = [javac_bin, "-d", str(temp_path)] + [str(p) for p in source_files]
        try:
            result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
            if result.returncode == 0:
                return True, None
            else:
                return False, f"Erreur de compilation javac :\n{result.stderr.strip()}"
        except Exception as exc:
            return False, f"Exception lors de l'exécution de javac : {str(exc)}"


import config

def trouver_plantuml() -> Tuple[Optional[str], Optional[Path]]:
    """Identifie l'exécutable ou le jar PlantUML disponible."""
    plantuml_bin = shutil.which("plantuml") or config.PLANTUML_CMD
    jar_path = None
    candidats = [
        config.BASE_DIR / "plantuml.jar",
        Path("plantuml.jar"),
        config.BASE_DIR / "tools" / "plantuml.jar",
    ]
    if config.PLANTUML_JAR and Path(config.PLANTUML_JAR).exists():
        candidats.insert(0, Path(config.PLANTUML_JAR))

    for c in candidats:
        if c.exists():
            jar_path = c.resolve()
            break

    return plantuml_bin if plantuml_bin else None, jar_path


def rendre_diagramme_png(plantuml_code: str) -> Optional[bytes]:
    """Produit directement les octets PNG d'un diagramme PlantUML en local."""
    plantuml_bin, jar_path = trouver_plantuml()
    java_bin = shutil.which("java")

    if not plantuml_bin and not (java_bin and jar_path):
        return None

    cmd = [plantuml_bin, "-pipe"] if plantuml_bin else [java_bin, "-jar", str(jar_path), "-pipe"]
    try:
        proc = subprocess.run(cmd, input=plantuml_code.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=45)
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
    except Exception:
        pass
    return None


def verifier_plantuml(plantuml_code: str, sortie_dir: Optional[Path] = None) -> Tuple[bool, Optional[str]]:
    """Vérifie la syntaxe PlantUML avec l'option -syntax ou plantuml.jar si disponible."""
    if not plantuml_code or not plantuml_code.strip():
        return False, "Le code PlantUML est vide."

    plantuml_bin, jar_path = trouver_plantuml()
    java_bin = shutil.which("java")

    if not plantuml_bin and not (java_bin and jar_path):
        return (
            False,
            "PlantUML n'est pas installé localement. Commande d'installation : sudo apt install -y plantuml",
        )

    with tempfile.TemporaryDirectory(prefix="text2uml_puml_") as temp_dir:
        puml_file = Path(temp_dir) / "test.puml"
        puml_file.write_text(plantuml_code, encoding="utf-8")

        cmd = [plantuml_bin, "-syntax", str(puml_file)] if plantuml_bin else [java_bin, "-jar", str(jar_path), "-syntax", str(puml_file)]

        try:
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=30)
            if res.returncode == 0:
                # Production réelle de l'image si sortie_dir est fourni
                if sortie_dir:
                    render_cmd = (
                        [plantuml_bin, "-tpng", "-o", str(sortie_dir), str(puml_file)]
                        if plantuml_bin
                        else [java_bin, "-jar", str(jar_path), "-tpng", "-o", str(sortie_dir), str(puml_file)]
                    )
                    subprocess.run(render_cmd, timeout=30)
                return True, None
            else:
                msg = res.stderr.strip() or res.stdout.strip()
                return False, f"Erreur syntaxe PlantUML : {msg}"
        except Exception as exc:
            return False, f"Exception lors de la vérification PlantUML : {str(exc)}"


def verifier_tous_artefacts(
    artefacts: Dict[str, Any],
    type_modele: str,
    sortie_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Exécute les vérifications objectives sur tous les artefacts générés et enregistre le bilan."""
    # 1. Vérification PlantUML
    puml_ok, puml_err = verifier_plantuml(artefacts.get("plantuml", ""), sortie_dir)

    # 2. Vérification SQL
    if type_modele in ("class", "classes") and artefacts.get("sql_ddl"):
        sql_ok, sql_err = verifier_sql(artefacts["sql_ddl"])
    else:
        sql_ok, sql_err = True, "Non applicable (diagramme de séquence)"

    # 3. Vérification Java
    if type_modele in ("class", "classes") and artefacts.get("java"):
        java_ok, java_err = verifier_java(artefacts["java"])
    else:
        java_ok, java_err = True, "Non applicable (diagramme de séquence)"

    resultats = {
        "plantuml_ok": puml_ok,
        "plantuml_erreur": puml_err,
        "sql_ok": sql_ok,
        "sql_erreur": sql_err,
        "java_ok": java_ok,
        "java_erreur": java_err,
        "tous_ok": puml_ok and sql_ok and java_ok,
    }

    if sortie_dir:
        sortie_dir = Path(sortie_dir)
        sortie_dir.mkdir(parents=True, exist_ok=True)
        (sortie_dir / "verification_artefacts.json").write_text(
            json.dumps(resultats, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    return resultats
