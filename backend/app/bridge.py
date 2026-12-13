"""The one place the backend calls P2's and P4's code.

How the import works (decided 5 Dec): the repo root is added to sys.path here, so
`import person4_compliance.allergens` works when the server runs from backend/.
Each function below uses the real one from the teammate's folder if it exists, and the
stand-in from app/fakes.py if it doesn't (or if it raises NotImplementedError).
GET /dev/modules shows which pieces are real and which are still fake.

If a teammate's module exists but crashes on import, the fake is used and the error is
logged and shown in /dev/modules, so one broken commit doesn't stop the demo server.
"""
import importlib
import logging
import os
import sys
import tempfile
from contextlib import contextmanager
from datetime import date
from functools import cache
from pathlib import Path
from typing import Any, Callable

from pydantic import BaseModel

from app import fakes
from app.fakes import VoiceUnavailable  # noqa: F401  (routers catch it from here)
from app.schemas import Action, AllergenInfo, CostBreakdown, Label, RuleFlag

log = logging.getLogger("aaharsetu.bridge")

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))  # appended, so nothing in the repo root can shadow backend's own modules

# name used in /dev/modules -> (module, function, fake)
_SPECS: dict[str, tuple[str, str, Callable]] = {
    "p4.allergens.lookup": ("person4_compliance.allergens", "lookup", fakes.allergen_lookup),
    "p4.label_builder.build_label": ("person4_compliance.label_builder", "build_label", fakes.build_label),
    "p4.rules_engine.check_label": ("person4_compliance.rules_engine", "check_label", fakes.check_label),
    "p4.rules_engine.upcoming": ("person4_compliance.rules_engine", "upcoming", fakes.upcoming),
    "p4.costing.cost": ("person4_compliance.costing", "cost", fakes.cost),
    "p2.state_machine.next_action": ("person2_ai.agent.state_machine", "next_action", fakes.next_action),
    # P2 built these instead of the contract's voice.asr.transcribe / extract_recipe: adapted below.
    "p2.voice.stt.transcribe_audio": ("person2_ai.voice.stt", "transcribe_audio", fakes.no_voice),
    "p2.agent.AaharSetuAgent": ("person2_ai.agent.agent", "AaharSetuAgent", fakes.no_voice),
}


@cache
def _resolve(key: str) -> tuple[Callable, str, str | None]:
    """Returns (function, "real" | "fake", error or None). Looked up once per server start."""
    module_name, attr, fake = _SPECS[key]
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as err:
        if err.name and module_name.startswith(err.name):  # the file just isn't there yet
            return fake, "fake", None
        log.warning("%s failed to import: %s. Using the fake.", module_name, err)
        return fake, "fake", f"import failed: {err}"
    except Exception as err:  # noqa: BLE001  a teammate's module crashed while loading
        log.warning("%s failed to import: %r. Using the fake.", module_name, err)
        return fake, "fake", f"import failed: {err!r}"
    fn = getattr(module, attr, None)
    if not callable(fn):
        return fake, "fake", None
    return fn, "real", None


def _call(key: str, *args) -> Any:
    fn, source, _ = _resolve(key)
    if source == "real":
        try:
            return fn(*args)
        except NotImplementedError:
            pass
    return _SPECS[key][2](*args)


def _as(model: type[BaseModel], value: Any):
    """Real modules may return plain dicts; turn them into the shared shape."""
    return value if isinstance(value, model) else model.model_validate(value)


def status() -> dict[str, dict]:
    out = {}
    for key, (module_name, attr, _) in _SPECS.items():
        _, source, error = _resolve(key)
        out[key] = {"source": source, "function": f"{module_name}.{attr}", "error": error}
    return out


# ---- the functions the rest of the backend uses ----

def allergen_lookup(ingredient_name: str) -> AllergenInfo:
    return _as(AllergenInfo, _call("p4.allergens.lookup", ingredient_name))


def build_label(maker, product, recipe, batch=None) -> Label:
    return _as(Label, _call("p4.label_builder.build_label", maker, product, recipe, batch))


def check_label(label: Label, on_date: date) -> list[RuleFlag]:
    return [_as(RuleFlag, f) for f in _call("p4.rules_engine.check_label", label, on_date)]


def upcoming(label: Label) -> list[RuleFlag]:
    return [_as(RuleFlag, f) for f in _call("p4.rules_engine.upcoming", label)]


def cost(product, recipe, prices, on_date: date) -> CostBreakdown:
    return _as(CostBreakdown, _call("p4.costing.cost", product, recipe, prices, on_date))


def next_action(case) -> Action:
    return _as(Action, _call("p2.state_machine.next_action", case))


# ---- P2 voice (adapters: P2's functions take a file path and "kn-IN") ----

def lang_code(lang: str) -> str:
    """"kn" -> "kn-IN" (what Sarvam wants). Already-full codes pass through."""
    return lang if "-" in lang else f"{lang}-IN"


@contextmanager
def audio_file(audio: bytes, suffix: str):
    """Saves uploaded audio to a temp file, because P2's code reads a path. Deleted afterwards."""
    fd, path = tempfile.mkstemp(suffix=suffix or ".webm")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(audio)
        yield path
    finally:
        try:
            os.remove(path)
        except OSError:
            pass


def transcribe(audio: bytes, suffix: str, lang: str = "kn") -> dict:
    """Audio -> {"text", "language_code", "duration_seconds"}. Raises VoiceUnavailable or P2's error."""
    with audio_file(audio, suffix) as path:
        out = _call("p2.voice.stt.transcribe_audio", path, lang_code(lang))
    return {"text": out.get("transcript", ""), "language_code": out.get("language_code"),
            "duration_seconds": out.get("duration_seconds")}


def new_recipe_agent():
    """A fresh P2 recipe conversation (AaharSetuAgent). Raises VoiceUnavailable if P2's code isn't there."""
    return _call("p2.agent.AaharSetuAgent")
