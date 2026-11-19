"""Contrôles déterministes de cohérence sémantique et matrice de couverture des exigences.

Vérifie :
- Classes : existence des cibles de relations, unicité des noms, détection des classes isolées,
  validité des multiplicités et des types d'attributs.
- Séquences : référencement des participants, ordre chronologique cohérent des messages.
- Traçabilité et couverture : matrice exigences x éléments, exigences orphelines (non couvertes),
  et hallucinations potentielles (éléments sans source valide).
Génère rapport_validation.json et rapport_validation.md.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

TYPES_ATTRIBUTS_ACCEPTES = {
    "int", "integer", "string", "str", "float", "double", "bool", "boolean",
    "date", "datetime", "time", "text", "long", "short", "byte", "char",
    "void", "list", "dict", "set", "map"
}

MULTIPLICITES_ACCEPTEES = {
    "1", "0..1", "*", "0..*", "1..*", "0..n", "1..n", "n", "m", ""
}


def verifier_coherence_classes(modele: Dict[str, Any]) -> List[str]:
    """Exécute les contrôles déterministes sur un modèle de classes."""
    anomalies: List[str] = []
    classes = modele.get("classes", [])
    relations = modele.get("relations", [])

    noms_classes_connus: Set[str] = set()
    noms_vus_minuscules: Dict[str, str] = {}

    for cls in classes:
        nom = cls.get("name", "").strip()
        if not nom:
            anomalies.append("Une classe possède un nom vide.")
            continue
        nom_min = nom.lower()
        if nom_min in noms_vus_minuscules:
            anomalies.append(f"Nom de classe en double détecté : '{nom}' (déjà défini sous '{noms_vus_minuscules[nom_min]}').")
        else:
            noms_vus_minuscules[nom_min] = nom
            noms_classes_connus.add(nom)

        # Contrôle des attributs
        for attr in cls.get("attributes", []):
            nom_attr = attr.get("name", "")
            type_attr = str(attr.get("type", "")).strip().lower()
            if not nom_attr:
                anomalies.append(f"Classe '{nom}': un attribut n'a pas de nom.")
            if type_attr and type_attr not in TYPES_ATTRIBUTS_ACCEPTES and attr.get("type") not in noms_classes_connus:
                anomalies.append(f"Classe '{nom}', attribut '{nom_attr}': type non reconnu '{attr.get('type')}'.")

    # Contrôle des relations
    classes_reliees: Set[str] = set()
    for idx, rel in enumerate(relations):
        src = rel.get("source_class") or rel.get("source") or ""
        tgt = rel.get("target_class") or rel.get("target") or ""
        type_rel = rel.get("type", "")

        if not src or src not in noms_classes_connus:
            anomalies.append(f"Relation #{idx+1} ({type_rel}) : la classe source '{src}' n'existe pas dans le modèle.")
        else:
            classes_reliees.add(src)

        if not tgt or tgt not in noms_classes_connus:
            anomalies.append(f"Relation #{idx+1} ({type_rel}) : la classe cible '{tgt}' n'existe pas dans le modèle.")
        else:
            classes_reliees.add(tgt)

        # Multiplicités
        src_mult = str(rel.get("source_cardinality", "")).strip()
        tgt_mult = str(rel.get("target_cardinality", "")).strip()
        if src_mult and src_mult not in MULTIPLICITES_ACCEPTEES:
            anomalies.append(f"Relation #{idx+1} : multiplicité source invalide '{src_mult}'.")
        if tgt_mult and tgt_mult not in MULTIPLICITES_ACCEPTEES:
            anomalies.append(f"Relation #{idx+1} : multiplicité cible invalide '{tgt_mult}'.")

    # Classes isolées (non reliées et non énumération)
    if len(classes) > 1:
        for cls in classes:
            nom = cls.get("name", "")
            kind = cls.get("kind", "class")
            if nom not in classes_reliees and kind != "enumeration":
                anomalies.append(f"Classe isolée détectée : '{nom}' ne participe à aucune relation.")

    return anomalies


def verifier_coherence_sequences(modele: Dict[str, Any]) -> List[str]:
    """Exécute les contrôles déterministes sur un modèle de séquence."""
    anomalies: List[str] = []
    participants = modele.get("participants", [])
    messages = modele.get("messages", [])
    fragments = modele.get("fragments", [])

    noms_participants = {p.get("name", "").strip() for p in participants if p.get("name")}

    if not participants:
        anomalies.append("Aucun participant défini dans le diagramme de séquence.")

    ordres_vus: Set[int] = set()
    dernier_ordre = 0

    for idx, msg in enumerate(messages):
        ordre = msg.get("ordre")
        emetteur = msg.get("emetteur", "")
        recepteur = msg.get("recepteur", "")
        libelle = msg.get("libelle", "")

        if emetteur not in noms_participants:
            anomalies.append(f"Message #{idx+1} '{libelle}': émetteur non référencé '{emetteur}'.")
        if recepteur not in noms_participants:
            anomalies.append(f"Message #{idx+1} '{libelle}': récepteur non référencé '{recepteur}'.")

        if ordre is None:
            anomalies.append(f"Message #{idx+1} '{libelle}': ordre chronologique manquant.")
        else:
            if ordre in ordres_vus:
                anomalies.append(f"Ordre chronologique en double : ordre {ordre} sur le message '{libelle}'.")
            if ordre <= dernier_ordre:
                anomalies.append(f"Incohérence chronologique : l'ordre {ordre} arrive après {dernier_ordre}.")
            ordres_vus.add(ordre)
            dernier_ordre = max(dernier_ordre, ordre)

    # Vérification des fragments
    for frag in fragments:
        for o in frag.get("messages_ordres", []):
            if o not in ordres_vus:
                anomalies.append(f"Fragment '{frag.get('condition')}': fait référence à un ordre de message inexistant ({o}).")

    return anomalies


def analyser_couverture_et_tracabilite(
    exigences: List[Dict[str, Any]],
    modele: Dict[str, Any],
    type_modele: str,
) -> Dict[str, Any]:
    """Calcule la matrice exigences x éléments et détecte les manques ou hallucinations."""
    ids_exigences_fournies = {req.get("id") for req in exigences if req.get("id")}
    matrice: Dict[str, List[str]] = {req_id: [] for req_id in ids_exigences_fournies}
    elements_sans_source_valide: List[str] = []

    def traiter_element(nom_element: str, source_liste: Any):
        if not source_liste or not isinstance(source_liste, list) or len(source_liste) == 0:
            elements_sans_source_valide.append(f"{nom_element} (source absente ou vide)")
            return

        source_valide_trouvee = False
        for s in source_liste:
            s_str = str(s).strip()
            if s_str in matrice:
                matrice[s_str].append(nom_element)
                source_valide_trouvee = True
            else:
                elements_sans_source_valide.append(f"{nom_element} (source '{s_str}' inexistante dans le cahier des charges)")

        if not source_valide_trouvee and not any(nom_element in e for e in elements_sans_source_valide):
            elements_sans_source_valide.append(f"{nom_element} (aucune source valide)")

    if type_modele in ("class", "classes"):
        for cls in modele.get("classes", []):
            nom_c = cls.get("name", "ClasseInconnue")
            traiter_element(f"Classe '{nom_c}'", cls.get("source"))
            for attr in cls.get("attributes", []):
                traiter_element(f"Attribut '{nom_c}.{attr.get('name')}'", attr.get("source"))
            for meth in cls.get("methods", []):
                traiter_element(f"Méthode '{nom_c}.{meth.get('name')}()'", meth.get("source"))
        for rel in modele.get("relations", []):
            src = rel.get("source_class") or rel.get("source") or "?"
            tgt = rel.get("target_class") or rel.get("target") or "?"
            traiter_element(f"Relation '{src} -> {tgt}' ({rel.get('type')})", rel.get("source"))

    elif type_modele in ("sequence", "sequences"):
        for part in modele.get("participants", []):
            traiter_element(f"Participant '{part.get('name')}'", part.get("source"))
        for msg in modele.get("messages", []):
            traiter_element(f"Message #{msg.get('ordre')} '{msg.get('libelle')}'", msg.get("source"))
        for frag in modele.get("fragments", []):
            traiter_element(f"Fragment '{frag.get('type')}: {frag.get('condition')}'", frag.get("source"))

    exigences_non_couvertes = [rid for rid, elems in matrice.items() if len(elems) == 0]
    total_reqs = len(ids_exigences_fournies)
    couvertes = total_reqs - len(exigences_non_couvertes)
    taux_couverture = (couvertes / total_reqs) * 100.0 if total_reqs > 0 else 0.0

    return {
        "taux_couverture": round(taux_couverture, 1),
        "total_exigences": total_reqs,
        "exigences_couvertes": couvertes,
        "matrice": matrice,
        "exigences_non_couvertes": exigences_non_couvertes,
        "elements_sans_source_valide": elements_sans_source_valide,
    }


def valider_modele_complet(
    modele: Dict[str, Any],
    exigences: List[Dict[str, Any]],
    type_modele: str,
    sortie_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Exécute tous les contrôles déterministes et produit rapport_validation.json et .md."""
    if type_modele in ("class", "classes"):
        anomalies = verifier_coherence_classes(modele)
    elif type_modele in ("sequence", "sequences"):
        anomalies = verifier_coherence_sequences(modele)
    else:
        anomalies = [f"Type de modèle non pris en charge pour la validation sémantique : {type_modele}"]

    couverture = analyser_couverture_et_tracabilite(exigences, modele, type_modele)

    rapport_data = {
        "valide": len(anomalies) == 0 and len(couverture["elements_sans_source_valide"]) == 0,
        "type_modele": type_modele,
        "nombre_anomalies_coherence": len(anomalies),
        "anomalies_coherence": anomalies,
        "couverture": couverture,
    }

    # Génération du rapport Markdown
    md_lignes = [
        f"# Rapport de Validation et Couverture — {type_modele.upper()}",
        "",
        f"- **Statut global** : {'CONFORME' if rapport_data['valide'] else 'NON-CONFORME / ATTENTION'}",
        f"- **Taux de couverture des exigences** : {couverture['taux_couverture']}% ({couverture['exigences_couvertes']}/{couverture['total_exigences']})",
        f"- **Anomalies de cohérence** : {len(anomalies)}",
        f"- **Hallucinations potentielles (éléments sans source valide)** : {len(couverture['elements_sans_source_valide'])}",
        "",
        "## 1. Anomalies de cohérence",
    ]
    if anomalies:
        for a in anomalies:
            md_lignes.append(f"- ⚠️ {a}")
    else:
        md_lignes.append("- ✅ Aucune anomalie sémantique détectée.")

    md_lignes.extend([
        "",
        "## 2. Exigences non couvertes",
    ])
    if couverture["exigences_non_couvertes"]:
        for non_c in couverture["exigences_non_couvertes"]:
            md_lignes.append(f"- ❌ Exigence [{non_c}] n'est couverte par aucun élément du modèle.")
    else:
        md_lignes.append("- ✅ Toutes les exigences fournies sont couvertes par au moins un élément.")

    md_lignes.extend([
        "",
        "## 3. Éléments sans source valide (Hallucinations potentielles)",
    ])
    if couverture["elements_sans_source_valide"]:
        for hal in couverture["elements_sans_source_valide"]:
            md_lignes.append(f"- ⚠️ {hal}")
    else:
        md_lignes.append("- ✅ Tous les éléments sont rattachés à des exigences valides.")

    md_lignes.extend([
        "",
        "## 4. Matrice de Traçabilité (Exigences × Éléments)",
        "",
        "| ID Exigence | Éléments couvrants |",
        "|---|---|",
    ])
    for req_id, elems in couverture["matrice"].items():
        elems_str = ", ".join(elems) if elems else "*Aucun (Non couverte)*"
        md_lignes.append(f"| **{req_id}** | {elems_str} |")

    rapport_md = "\n".join(md_lignes)

    if sortie_dir:
        sortie_dir = Path(sortie_dir)
        sortie_dir.mkdir(parents=True, exist_ok=True)
        (sortie_dir / "rapport_validation.json").write_text(
            json.dumps(rapport_data, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (sortie_dir / "rapport_validation.md").write_text(rapport_md, encoding="utf-8")

    rapport_data["rapport_md"] = rapport_md
    return rapport_data
