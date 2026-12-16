"""The one place the backend calls P2's and P4's code.

How the import works (decided 5 Dec): the repo root is added to sys.path here, so
`import person4_compliance.rules.allergens` works when the server runs from backend/.
Each function below uses the real one from the teammate's folder if it exists, and the
stand-in from app/fakes.py if it doesn't (or if it raises NotImplementedError).
GET /dev/modules shows which pieces are real and which are still fake.

If a teammate's module exists but crashes on import, the fake is used and the error is
logged and shown in /dev/modules, so one broken commit doesn't stop the demo server.

P4's functions take plain dicts in their own shapes (P4 changed the contract on 13 Dec),
so the P4 adapters below convert the backend's models into P4's shapes and P4's answers
back into the shared models. The stand-ins in fakes.py still take the backend's own
models, so when P4's code isn't loaded they are called with the original arguments.
"""
from __future__ import annotations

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
    "p4.allergens.lookup": ("person4_compliance.rules.allergens", "allergen_info", fakes.allergen_lookup),
    "p4.label_builder.build_label": ("person4_compliance.label.builder", "build_label", fakes.build_label),
    "p4.rules_engine.check_label": ("person4_compliance.rules.engine", "check_label", fakes.check_label),
    "p4.rules_engine.upcoming": ("person4_compliance.rules.engine", "upcoming", fakes.upcoming),
    "p4.costing.cost": ("person4_compliance.costing.engine", "calculate_cost", fakes.cost),
    # P4's market-readiness checklist; not used by the runner yet, so the stand-in is an empty list.
    "p4.checklist.market_readiness": ("person4_compliance.rules.checklist", "checklist_status", lambda *_: []),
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
        if err.name and (module_name == err.name or module_name.startswith(err.name + ".")):
            return fake, "fake", None  # the file just isn't there yet
        log.warning("%s failed to import: %s. Using the fake.", module_name, err)
        return fake, "fake", f"import failed: {err}"
    except Exception as err:  # noqa: BLE001  a teammate's module crashed while loading
        log.warning("%s failed to import: %r. Using the fake.", module_name, err)
        return fake, "fake", f"import failed: {err!r}"
    fn = getattr(module, attr, None)
    if not callable(fn):
        return fake, "fake", f"missing callable {attr}"
    return fn, "real", None


def _call(key: str, *args) -> Any:
    """For teammates whose function takes the same arguments as the stand-in."""
    fn, source, _ = _resolve(key)
    if source == "real":
        try:
            return fn(*args)
        except NotImplementedError:
            pass
    return _SPECS[key][2](*args)


def _real(key: str) -> Callable | None:
    """P4's function if it loaded, else None (the caller then uses the stand-in with its own arguments)."""
    fn, source, _ = _resolve(key)
    return fn if source == "real" else None


def _as(model: type[BaseModel], value: Any):
    """Real modules may return plain dicts; turn them into the shared shape."""
    return value if isinstance(value, model) else model.model_validate(value)


def _as_dict(obj) -> dict:
    """Backend models (SQLModel / pydantic) -> plain dicts, which is what P4's code takes."""
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    return dict(vars(obj))


def _flag_for_contract(flag: dict) -> dict:
    """P4's rule flag -> the contract's RuleFlag. P4's "block"/"critical" are our "error"."""
    severity = flag.get("severity", "warning")
    severity = {"block": "error", "critical": "error"}.get(severity, severity)
    return {
        "rule_id": flag.get("rule_id", "P4_RULE"),
        "severity": severity if severity in {"error", "warning", "info", "upcoming"} else "warning",
        "message_en": flag.get("message_en", ""),
        "message_kn": flag.get("message_kn", ""),
        "citation": flag.get("citation", "P4 prototype rule"),
        "effective_from": flag.get("effective_from") or date.today(),
        "suggested_fix": flag.get("suggested_fix", ""),
        "rule_pack_version": flag.get("review_status", "P4 prototype"),
    }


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
    p4_build = _real("p4.label_builder.build_label")
    if p4_build is None:
        return _as(Label, fakes.build_label(maker, product, recipe, batch))

    maker_d, product_d, recipe_d = _as_dict(maker), _as_dict(product), _as_dict(recipe)
    maker_d = {**maker_d, "consumer_care_phone": maker_d.get("consumer_care_phone") or maker_d.get("phone")}
    batch_d = _as_dict(batch) if batch is not None else {}
    p4_recipe = {**recipe_d, "product_name": product_d.get("name", ""), "pack_size_g": product_d.get("pack_size_g")}
    p4_batch = {**batch_d,
                "id": batch_d.get("code", batch_d.get("batch_no", batch_d.get("id"))),
                "made_on": batch_d.get("made_on", batch_d.get("mfg_date"))}
    price, pack = product_d.get("current_price"), product_d.get("pack_size_g")
    per_100g = round(price * 100 / pack, 2) if price and pack else None
    p4_extra = {"veg_mark": True, "mrp": price, "unit_sale_price": per_100g}  # P4 checks it as a number
    result = dict(p4_build(p4_recipe, maker_d, p4_batch, p4_extra))

    # P4's label is richer than the contract's Label; keep the extra fields, rename the rest.
    result["net_qty"] = f"{result.get('net_qty') or pack or ''} {result.get('net_qty_unit') or 'g'}"
    result["veg_mark"] = bool(result.get("veg_mark"))
    result["allergens"] = result.get("allergens_detected", [])
    result["packer_address"] = result.get("packer_address") or ""
    result["nutrition_per_100g"] = result.get("nutrition_per_100g") or {}
    result["unit_sale_price_per_100g"] = per_100g  # kept for P4's rules; the contract field is the printed text
    result["unit_sale_price"] = f"₹{per_100g:.2f} per 100 g" if per_100g else None
    return _as(Label, result)


def _label_for_p4(label: Label) -> dict:
    """The contract's label (with P4's extra fields kept) back into P4's shape: net_qty "100 g" -> 100 + unit,
    unit sale price as a number."""
    d = label.model_dump()
    qty, _, unit = str(d.get("net_qty") or "").partition(" ")
    d["net_qty"] = qty
    d["net_qty_unit"] = d.get("net_qty_unit") or unit or "g"
    d["unit_sale_price"] = d.get("unit_sale_price_per_100g")
    return d


# P4 checks a finished pack. The runner checks the label *template* before any batch exists;
# these fields are printed on each batch's label when she logs it (batch code, made on, best before).
_PER_BATCH_RULES = {"LABEL_BATCH", "LABEL_MANUFACTURE_DATE", "LABEL_EXPIRY_OR_BEST_BEFORE", "LM_MANUFACTURE_MONTH_YEAR"}


def _template_flag(flag: dict, is_template: bool) -> dict:
    """On a template (no batch yet), per-batch fields are info, not errors. Every other rule is unchanged."""
    if is_template and flag.get("rule_id") in _PER_BATCH_RULES:
        return {**flag, "severity": "info", "message_en": "Filled in for each batch: " + flag.get("message_en", "")}
    return flag


def check_label(label: Label, on_date: date) -> list[RuleFlag]:
    p4_check = _real("p4.rules_engine.check_label")
    if p4_check is None:
        return [_as(RuleFlag, f) for f in fakes.check_label(label, on_date)]
    is_template = not label.batch_no
    return [_as(RuleFlag, _template_flag(_flag_for_contract(f), is_template))
            for f in p4_check(_label_for_p4(label), on_date)]


def upcoming(label: Label) -> list[RuleFlag]:
    p4_upcoming = _real("p4.rules_engine.upcoming")
    if p4_upcoming is None:
        return [_as(RuleFlag, f) for f in fakes.upcoming(label)]
    return [_as(RuleFlag, _flag_for_contract(f)) for f in p4_upcoming(_label_for_p4(label))]


def _standard_name(name: str) -> str:
    """P4's one name for an ingredient ("Peanuts" -> "groundnut"), or the name itself if P4 doesn't know it."""
    lookup = _real("p4.allergens.lookup")
    known = lookup(name).get("canonical_name") if lookup and name else None
    return known or " ".join((name or "").lower().split())


def known_name(name: str, name_kn: str = "") -> str:
    """The ingredient name to save: P4's standard one, so the label reads the same whatever Gemini called it
    ("Peanuts", "Kadalekayi" -> "groundnut"). If the English name is unknown, the Kannada one Gemini also sends
    is tried. Unknown in both -> unchanged, so it still blocks the label until she answers."""
    lookup = _real("p4.allergens.lookup")
    if lookup is None:
        return name
    return lookup(name).get("canonical_name") or lookup(name_kn).get("canonical_name") or name


def cost(product, recipe, prices, on_date: date) -> CostBreakdown:
    p4_cost = _real("p4.costing.cost")
    if p4_cost is None:
        return _as(CostBreakdown, fakes.cost(product, recipe, prices, on_date))

    product_d, recipe_d = _as_dict(product), _as_dict(recipe)
    mine = {p.name: p for p in prices if getattr(p.source, "value", p.source) == "maker"}
    # Gemini may say "Peanuts" where her price list says "groundnut": match on P4's standard name too.
    # Oldest first, so if two of her prices share a standard name the newest one is used.
    by_standard = {_standard_name(p.name): p for p in sorted(mine.values(), key=lambda p: p.as_of)}
    price_rows, missing = [], []
    for ingredient in recipe_d.get("ingredients", []):
        price = mine.get(ingredient.get("name")) or by_standard.get(_standard_name(ingredient.get("name")))
        if price is None:
            missing.append(ingredient.get("name"))  # no price of hers: never guess one, ask her
            continue
        price_rows.append({"name": ingredient.get("name"), "qty_g": ingredient.get("qty_g") or 0,
                           "price_per_kg": price.price_per_kg, "as_of": price.as_of.isoformat(), "source": "maker"})

    ci = product_d.get("costing_inputs") or {}
    yield_g = float(recipe_d.get("yield_g") or 0)
    pack_g = float(product_d.get("pack_size_g") or 1)
    packs = max(yield_g / pack_g, 1)
    raw = p4_cost({
        "pack_size_g": product_d.get("pack_size_g"),
        "batch_yield_g": recipe_d.get("yield_g"),
        "ingredients": price_rows,
        "packaging_total": (ci.get("packaging_per_pack", 0) + ci.get("label_and_sticker_per_pack", 0)) * yield_g / pack_g,
        "fuel_total": ci.get("fuel_per_kg_made", 0) * yield_g / 1000,
        "labour_total": ci.get("labour_hours_per_kg", 0) * ci.get("labour_rate_per_hour", 0) * yield_g / 1000,
        "wastage_pct": ci.get("wastage_pct", 0),
        "target_margin_pct": ci.get("target_margin_pct", 20),
        "current_price": product_d.get("current_price"),
    })

    # P4 works in batch totals; the contract shows each part per pack.
    dates = {r["name"]: date.fromisoformat(r["as_of"]) for r in price_rows}
    stale = [n for n, d in dates.items() if (on_date - d).days > 30]
    return CostBreakdown(
        ingredients=round(raw["ingredients_total"] / packs, 2),
        packaging=round(raw["packaging"] / packs, 2),
        fuel=round(raw["fuel"] / packs, 2),
        labour=round(raw["labour"] / packs, 2),
        wastage_pct=raw["wastage_pct"],
        cost_per_pack=raw["cost_per_pack"],
        suggested_price=raw["suggested_price"],
        current_price=product_d.get("current_price") or 0,
        price_dates=dates,
        stale_prices=missing + stale,  # the runner asks her to update every name listed here
    )


def market_readiness(maker, product, flags=None):
    """P4's checklist, as P4's own dicts (not in the contract yet). [] if P4's code isn't loaded."""
    product_d = dict(_as_dict(product))
    product_d["flags"] = flags or []
    product_d["label_checked"] = flags is not None
    return _call("p4.checklist.market_readiness", _as_dict(maker), product_d)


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


# ---- AI memory: never pay Gemini twice for the same question (mentor's suggestion, 14 Dec) ----
#
# P2's agent asks Gemini three things: extract the recipe from what she said, understand her answer
# to a question, understand her correction. Before each one we look in the AiAnswer table for the
# exact same question (same call, same words, same recipe state). Found: that saved answer is used,
# no Gemini call. Not found: Gemini is called and a good answer is saved for next time.
# P2's code is not changed: the three functions are wrapped where P2's agent looks them up.
# Off with AI_MEMORY=0. Only used inside `with ai_memory(session):` (the voice routes).

import copy  # noqa: E402
import contextvars  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402

# (module, function, kind). The agent imports extract_recipe into its own module, and imports the
# other two from their modules each time it calls them, so those are the places to wrap.
_AI_FUNCTIONS = [
    ("person2_ai.agent.agent", "extract_recipe", "extract"),
    ("person2_ai.llm.clarification", "interpret_clarification", "clarify"),
    ("person2_ai.llm.correction", "interpret_correction", "correct"),
]
_WRAPPED = "_aaharsetu_ai_memory"  # marks a function we already wrapped
_memory: contextvars.ContextVar[dict | None] = contextvars.ContextVar("ai_memory", default=None)


def ai_memory_on() -> bool:
    return os.getenv("AI_MEMORY", "1") != "0"


def _ai_key(kind: str, args: tuple, kwargs: dict) -> str:
    """Same call + same inputs -> same key. Extra spaces in what she said don't make a new question."""
    def norm(v):
        return " ".join(v.split()) if isinstance(v, str) else v
    inputs = {"args": [norm(a) for a in args], "kwargs": {k: norm(v) for k, v in kwargs.items()}}
    text = kind + "\n" + json.dumps(inputs, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _worth_saving(kind: str, result: Any) -> bool:
    """Only good answers are saved, so a failed or unsure answer is asked again next time."""
    if not isinstance(result, dict):
        return False
    if kind == "extract":
        return bool(result.get("ingredients"))
    return bool(result.get("success"))


def _heard(args: tuple, kwargs: dict) -> str:
    said = kwargs.get("transcript") or next((a for a in args if isinstance(a, str)), "")
    return " ".join(str(said).split())[:300]


def _remembering(fn: Callable, kind: str) -> Callable:
    from sqlmodel import select

    from app.models import AiAnswer, utcnow  # here, so bridge doesn't import the tables at start-up

    def wrapper(*args, **kwargs):
        mem = _memory.get()
        if mem is None or not ai_memory_on():
            return fn(*args, **kwargs)  # outside the voice routes (P2's own tests, scripts): unchanged
        session = mem["session"]
        key = _ai_key(kind, args, kwargs)
        saved = session.exec(select(AiAnswer).where(AiAnswer.key == key)).first()
        if saved is not None:
            saved.reused += 1
            saved.last_used_at = utcnow()
            session.add(saved)
            session.commit()
            mem["ai_reused"] += 1
            return copy.deepcopy(saved.result)  # a copy: the agent edits what it gets back

        mem["ai_calls"] += 1
        result = fn(*args, **kwargs)  # errors go up as before and nothing is saved
        if _worth_saving(kind, result):
            try:
                stored = json.loads(json.dumps(result, ensure_ascii=False, default=str))
                session.add(AiAnswer(key=key, kind=kind, heard=_heard(args, kwargs), result=stored))
                session.commit()
            except Exception as err:  # noqa: BLE001  saving is a bonus; never break her conversation for it
                session.rollback()
                log.warning("AI answer not saved: %r", err)
        return result

    setattr(wrapper, _WRAPPED, True)
    wrapper.__wrapped__ = fn
    return wrapper


def _install_ai_memory() -> None:
    """Wraps whatever function is there now (the real one, or a test's stand-in). Safe to call often."""
    for module_name, attr, kind in _AI_FUNCTIONS:
        try:
            module = importlib.import_module(module_name)
        except Exception:  # noqa: BLE001  P2's code not there: nothing to wrap
            continue
        fn = getattr(module, attr, None)
        if callable(fn) and not getattr(fn, _WRAPPED, False):
            setattr(module, attr, _remembering(fn, kind))


@contextmanager
def ai_memory(session):
    """Inside this block, P2's Gemini calls check saved answers first. Yields the counters:
    {"ai_calls": Gemini calls made, "ai_reused": answers served from memory}."""
    _install_ai_memory()
    mem = {"session": session, "ai_calls": 0, "ai_reused": 0}
    token = _memory.set(mem)
    try:
        yield mem
    finally:
        _memory.reset(token)
