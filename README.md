# EPC Manpower & Compliance Monitor (MCP v2)

An **MCP v2 Client–Server AI Agent** that monitors Iqama expiries, Aramco gate passes, ISO surveillance audits, and Qiwa/GOSI Saudization compliance—backed by SQLite batch deduplication to guarantee zero alert spam.

## Architecture
- **MCP v2 Server (`src/mcp_server.py`):** Exposes 5 compliance & dispatch tools over `stdio` JSON-RPC 2.0.
- **Dynamic Client (`src/agent.py`):** Discovers tools at runtime via `session.list_tools()` and maps schemas to Groq.
- **Deduplication Memory (`src/database.py`):** Uses `INSERT OR IGNORE` on `alert_history` so repeated scans never re-dispatch the same alert.

## Quick Start
```bash
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # Add your GROQ_API_KEY

# Run unit tests (zero LLM calls)
python -m pytest -v

# Run live compliance scan (run twice to verify zero-spam deduplication)
python -m src.agent