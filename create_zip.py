"""Create a lightweight source archive suitable for sharing by email."""

import os
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "Text2UML.zip"
EXCLUDED_DIRS = {
    ".git",
    ".venv",
    ".vscode",
    ".idea",
    ".pytest_cache",
    "__pycache__",
    "env",
    "htmlcov",
    "venv",
}


def should_include(relative_path):
    parts = relative_path.parts
    name = relative_path.name

    if name == ARCHIVE.name or name == "plantuml.jar":
        return False
    if parts[:2] == (".streamlit", "secrets.toml"):
        return False
    if name.startswith(".env") and name != ".env.example":
        return False
    if relative_path.suffix in {".pyc", ".pyo", ".swp"}:
        return False
    if name in {".coverage", ".DS_Store"}:
        return False
    if parts[0] in {"outputs", "runs"}:
        return len(parts) == 1 or name == ".gitkeep"
    if len(parts) >= 2 and parts[:2] == ("tests", "_outputs"):
        return False
    return True


def create_archive():
    included_files = []
    with ZipFile(ARCHIVE, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for current_dir, directories, filenames in os.walk(ROOT):
            current_path = Path(current_dir)
            relative_dir = current_path.relative_to(ROOT)
            directories[:] = sorted(
                directory
                for directory in directories
                if directory not in EXCLUDED_DIRS
                and not (relative_dir.parts and relative_dir.parts[0] in {"outputs", "runs"})
            )

            for filename in sorted(filenames):
                path = current_path / filename
                relative_path = path.relative_to(ROOT)
                if should_include(relative_path):
                    archive.write(path, (Path(ROOT.name) / relative_path).as_posix())
                    included_files.append(relative_path)

    print(
        "Archive créée : {} ({} fichiers, {:.1f} Mo)".format(
            ARCHIVE, len(included_files), ARCHIVE.stat().st_size / (1024 * 1024)
        )
    )


if __name__ == "__main__":
    create_archive()
