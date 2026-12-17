"""Test environment: hermetic by default.

- No real Gemini / n8n calls, even if backend/.env has keys.
- The ML models in backend/ml/models are gitignored and may be missing (fresh clone, CI),
  so the default analyzer path in tests is the non-ML one. Tests that exercise the ML
  pipeline opt in explicitly (see test_ml_pipeline.py).
- Never touch the developer's real modguard.db.
"""
import os
import tempfile

os.environ["GEMINI_API_KEY"] = ""
os.environ["N8N_WEBHOOK_URL"] = ""
os.environ["ML_ENABLED"] = "false"
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")
