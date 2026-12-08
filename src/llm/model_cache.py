"""Cache locale des modèles produits par l'interface de démonstration."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Mapping, Optional


def cache_file_for_inputs(cache_dir: Path, inputs: Mapping[str, Any]) -> Path:
    """Construit un chemin stable à partir des entrées qui influencent la génération."""
    serialized = json.dumps(
        inputs,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
    return Path(cache_dir) / f"{digest}.json"


def load_json_cache(path: Path) -> Optional[Dict[str, Any]]:
    """Charge une entrée de cache ou renvoie None si elle n'existe pas."""
    if not path.exists():
        return None

    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Entrée de cache invalide : {path}")
    return data


def save_json_cache(path: Path, data: Mapping[str, Any]) -> None:
    """Enregistre le résultat localement pour reproduire une génération ultérieure."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
