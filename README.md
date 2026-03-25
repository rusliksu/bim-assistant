# BIM Assistant

AI-powered assistant for querying BIM models using natural language. Parses IFC files into SQLite, then uses LLM to translate questions into SQL queries.

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)

## How it works

```
IFC file → parse & import → SQLite → user question → LLM generates SQL → execute → LLM formats answer
```

- **95,000+ elements** parsed from a real Revit model (walls, windows, doors, MEP, equipment)
- **Natural language queries**: "How many boilers?", "What are the walls made of?", "Equipment on floor 3"
- **Auto-retry**: if generated SQL fails, error is fed back to LLM for correction
- **Multi-provider**: supports OpenAI, DeepSeek, ProxyAPI — auto-detected by key format

## Quick Start

```bash
pip install -r requirements.txt

# 1. Parse IFC → SQLite
python parse_ifc.py model.ifc
python backend/import_to_sqlite.py

# 2. Run server
python server.py
# → http://localhost:8083
```

Bring your own API key (OpenAI, DeepSeek, or ProxyAPI) — entered in the web UI.

## Project Structure

| File | Description |
|------|-------------|
| `server.py` | FastAPI backend + embedded web UI |
| `parse_ifc.py` | IFC parser — extracts elements, storeys, spaces |
| `export_summary.py` | Export model summary to markdown |
| `export_full.py` | Full element export with materials and storeys |
| `export_ifc.py` | IFC metadata and structure explorer |

## Tech Stack

- **Backend**: FastAPI, SQLite, httpx
- **IFC Parsing**: ifcopenshell
- **LLM**: OpenAI-compatible API (gpt-4o-mini, deepseek-chat)
- **Frontend**: Vanilla JS, embedded in FastAPI

## License

MIT
