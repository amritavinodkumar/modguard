"""Loads the trained ML models (combined offensive + spam) and their dev-tuned thresholds.

Model files live in backend/ml/models/ (gitignored; produced by scripts/train_eval.py).
The approved thresholds live in backend/ml/thresholds.json, which IS tracked in Git, so a fresh
clone always has them (written by scripts/tune_thresholds.py). That file also records the SHA-256
of the model files the thresholds were tuned on: if the local models differ (e.g. retrained),
they still load, but a warning is logged and `thresholds_verified` is False.
If a model file or the thresholds file is missing, `load()` returns None and the analyzer keeps
working with its previous engines.

Each model gives a probability. Two thresholds per model split it into three bands:
    p >= high          -> "positive"   (confident OFFENSIVE / SPAM)
    p <= low           -> "negative"   (confident not offensive / not spam)
    low < p < high     -> "uncertain"  (sent to Gemini, or to human review)
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("modguard.ml")

OFFENSIVE_MODEL = "combined_offensive"
SPAM_MODEL = "spam"


@dataclass(frozen=True)
class Band:
    low: float
    high: float

    def of(self, p: float) -> str:
        if p >= self.high:
            return "positive"
        if p <= self.low:
            return "negative"
        return "uncertain"


class MLModels:
    def __init__(self, offensive, spam, offensive_band: Band, spam_band: Band, version: str = "",
                 thresholds_verified: bool = True):
        self.offensive, self.spam = offensive, spam
        self.offensive_band, self.spam_band = offensive_band, spam_band
        self.version = version
        self.thresholds_verified = thresholds_verified

    @staticmethod
    def _proba(model, texts: list[str], positive: str) -> list[float]:
        idx = list(model.classes_).index(positive)
        return [float(p[idx]) for p in model.predict_proba(texts)]

    def predict(self, texts: list[str]) -> list[dict]:
        from ml.text import normalise  # backend/ml/text.py: same normalisation as training

        norm = [normalise(t or "") for t in texts]
        p_off = self._proba(self.offensive, norm, "OFFENSIVE")
        p_spam = self._proba(self.spam, norm, "SPAM")
        return [{"p_offensive": o, "p_spam": s,
                 "offensive_band": self.offensive_band.of(o), "spam_band": self.spam_band.of(s)}
                for o, s in zip(p_off, p_spam)]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=4)
def load(models_dir: str, thresholds_path: str) -> MLModels | None:
    d = Path(models_dir)
    try:
        import joblib

        th = json.loads(Path(thresholds_path).read_text(encoding="utf-8"))
        files = {OFFENSIVE_MODEL: d / f"{OFFENSIVE_MODEL}.joblib", SPAM_MODEL: d / f"{SPAM_MODEL}.joblib"}
        expected = th.get("model_sha256", {})
        mismatched = [n for n, f in files.items() if expected.get(n) != sha256(f)]
        if mismatched:
            log.warning("ML thresholds were tuned on different model files (%s); re-run "
                        "scripts/tune_thresholds.py for these models.", ", ".join(mismatched))
        models = MLModels(
            offensive=joblib.load(files[OFFENSIVE_MODEL]),
            spam=joblib.load(files[SPAM_MODEL]),
            offensive_band=Band(**{k: th["offensive"][k] for k in ("low", "high")}),
            spam_band=Band(**{k: th["spam"][k] for k in ("low", "high")}),
            version=th.get("created", ""),
            thresholds_verified=not mismatched,
        )
        log.info("ML models loaded from %s", d)
        return models
    except Exception as exc:  # noqa: BLE001 - missing files, version mismatch, bad JSON
        log.warning("ML models unavailable (%s); analyzer continues without them.", type(exc).__name__)
        return None
