# EngDesign Platform

An engineering design reuse and optimisation app built with Streamlit. It provides project and component management, a content-addressed file vault, STEP CAD geometry extraction, geometric similarity search, and manufacturing-process comparisons.

## Features

- Track projects and component revisions, and review reuse analytics on the dashboard.
- Upload design artifacts, including STEP/STP, STL, DXF, PDF, images, spreadsheets, CSV, text, and DOCX files.
- Store uploaded files by SHA-256 hash in a local artifact vault.
- Extract geometry from STEP files and use it for similarity search and manufacturing analysis.
- Export recent component data as CSV.

## Requirements

- Python
- OpenCascade Python bindings (`cadquery-ocp`) for STEP geometry parsing

## Run locally

From the project directory, create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install the project packages and the CAD bindings, then launch Streamlit:

```powershell
python -m pip install -r requirements.txt
python -m pip install cadquery-ocp
streamlit run app.py
```

On macOS or Linux, activate the environment with `source .venv/bin/activate` instead.

## Local data

By default, the app creates a SQLite database at `data/platform.db` and stores uploaded artifacts under `storage/vault_data/`. These are local runtime data and are excluded from Git. Set the `DATABASE_URL` environment variable to use a different SQLAlchemy database URL.
