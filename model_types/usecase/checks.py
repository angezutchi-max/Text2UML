"""Contrôles spécifiques au descripteur de diagramme de cas d'utilisation (stub)."""

def executer_controles(modele):
    anomalies = []
    acteurs = {a.get("name") for a in modele.get("actors", [])}
    ucs = {u.get("name") for u in modele.get("use_cases", [])}
    for rel in modele.get("relations", []):
        src = rel.get("source_element")
        tgt = rel.get("target_element")
        if src not in acteurs and src not in ucs:
            anomalies.append(f"Élément source inexistant : {src}")
        if tgt not in ucs:
            anomalies.append(f"Cas d'utilisation cible inexistant : {tgt}")
    return anomalies
