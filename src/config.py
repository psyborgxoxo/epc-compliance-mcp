import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
MODEL = "openai/gpt-oss-120b"
MAX_STEPS = 8

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = BASE_DIR / "manpower.db"
DEFAULT_OUTBOX_PATH = BASE_DIR / "dispatched_alerts_outbox.json"

SAUDIZATION_MIN_PCT = 30.0