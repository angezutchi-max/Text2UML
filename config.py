"""Configuration centrale chargée depuis .env (ou depuis l'environnement)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

# Chargement robuste du fichier .env
try:
    from dotenv import load_dotenv
    load_dotenv(BASE_DIR / ".env")
except ImportError:
    env_file = BASE_DIR / ".env"
    if env_file.exists():
        with open(env_file, "r", encoding="utf-8") as _f:
            for _line in _f:
                _line = _line.strip()
                if _line and not _line.startswith("#") and "=" in _line:
                    _k, _v = _line.split("=", 1)
                    os.environ.setdefault(_k.strip(), _v.strip().strip("'\""))


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


# Modèle et API Groq
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "").strip() or "llama-3.3-70b-versatile"
GROQ_TEMPERATURE = _float("GROQ_TEMPERATURE", 0.1)  # Température basse (0.0 à 0.2)
GROQ_MAX_TOKENS = _int("GROQ_MAX_TOKENS", 8192)
GROQ_TIMEOUT = _int("GROQ_TIMEOUT", 60)
MAX_ATTEMPTS = _int("MAX_ATTEMPTS", 3)  # Nombre d'essais de correction max
MAX_DESCRIPTION_CHARS = _int("MAX_DESCRIPTION_CHARS", 8000)

# Répertoires
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", BASE_DIR / "outputs"))
RUNS_DIR = Path(os.getenv("RUNS_DIR", BASE_DIR / "runs"))
SCHEMAS_DIR = BASE_DIR / "schemas"
PROMPTS_DIR = BASE_DIR / "prompts"
REQUIREMENTS_DIR = BASE_DIR / "requirements"
TEMPLATES_DIR = BASE_DIR / "templates"
REFERENCES_DIR = BASE_DIR / "references"

# PlantUML
PLANTUML_CMD = os.getenv("PLANTUML_CMD", "").strip()
PLANTUML_JAR = os.getenv("PLANTUML_JAR", "").strip()
PLANTUML_SERVER = os.getenv("PLANTUML_SERVER", "https://www.plantuml.com/plantuml").rstrip("/")
ALLOW_ONLINE_RENDER = os.getenv("ALLOW_ONLINE_RENDER", "true").strip().lower() in ("1", "true", "yes", "oui")
