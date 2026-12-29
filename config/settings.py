# config/settings.py
from pathlib import Path
import os
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
VAULT_DIR = BASE_DIR / "storage" / "vault_data"

# Ensure local directories exist on startup
DATA_DIR.mkdir(parents=True, exist_ok=True)
VAULT_DIR.mkdir(parents=True, exist_ok=True)

# Defaults to SQLite locally; override with PostgreSQL URL in .env for production
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    f"sqlite:///{(DATA_DIR / 'platform.db').as_posix()}"
)

# Supported upload extensions mapped to logical artifact types
ALLOWED_ARTIFACT_EXTENSIONS = {
    ".step": "cad_step",
    ".stp": "cad_step",
    ".stl": "cad_stl",
    ".fcstd": "cad_freecad",
    ".dxf": "sketch_dxf",
    ".pdf": "drawing_pdf",
    ".png": "sketch_image",
    ".jpg": "sketch_image",
    ".jpeg": "sketch_image",
    ".xlsx": "bom_excel",
    ".xls": "bom_excel",
    ".csv": "bom_excel",
    ".txt": "spec_doc",
    ".docx": "spec_doc",
}

MAX_UPLOAD_SIZE_MB = 200
