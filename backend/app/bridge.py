"""Adapters between the backend's shared contracts and P4's implementation."""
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
from app.fakes import VoiceUnavailable  # noqa: F401
from app.schemas import Action, AllergenInfo, CostBreakdown, Label, RuleFlag

log = logging.getLogger("aaharsetu.bridge")
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

_SPECS: dict[str, tuple[str, str, Callable]] = {
    "p4.allergens.lookup": ("person4_compliance.rules.allergens", "allergen_info", fakes.allergen_lookup),
    "p4.label_builder.build_label": ("person4_compliance.label.builder", "build_label", fakes.build_label),
    "p4.rules_engine.check_label": ("person4_compliance.rules.engine", "check_label", fakes.check_label),
    "p4.rules_engine.upcoming": ("person4_compliance.rules.engine", "upcoming", fakes.upcoming),
    "p4.costing.cost": ("person4_compliance.costing.engine", "calculate_cost", fakes.cost),
    "p4.checklist.market_readiness": ("person4_compliance.rules.checklist", "checklist_status", lambda *_: []),
    "p2.state_machine.next_action": ("person2_ai.agent.state_machine", "next_action", fakes.next_action),
    "p2.voice.stt.transcribe_audio": ("person2_ai.voice.stt", "transcribe_audio", fakes.no_voice),
    "p2.agent.AaharSetuAgent": ("person2_ai.agent.agent", "AaharSetuAgent", fakes.no_voice),
}

@cache
def _resolve(key: str):
    module_name, attr, fake = _SPECS[key]
    try:
        module = importlib.import_module(module_name)
        fn = getattr(module, attr, None)
        if callable(fn):
            return fn, "real", None
        return fake, "fake", f"missing callable {attr}"
    except ModuleNotFoundError as err:
        if err.name and (module_name == err.name or module_name.startswith(err.name + ".")):
            return fake, "fake", None
        log.exception("%s failed to import", module_name)
        return fake, "fake", f"import failed: {err}"
    except Exception as err:  # noqa: BLE001
        log.exception("%s failed to import", module_name)
        return fake, "fake", f"import failed: {err!r}"

def _call(key: str, *args):
    fn, source, _ = _resolve(key)
    if source == "real":
        try:
            return fn(*args)
        except NotImplementedError:
            pass
    return _SPECS[key][2](*args)

def _as(model: type[BaseModel], value: Any):
    return value if isinstance(value, model) else model.model_validate(value)

def _flag_for_contract(flag: dict) -> dict:
    severity = flag.get("severity", "warning")
    severity = {"block": "error", "critical": "error"}.get(severity, severity)
    effective = flag.get("effective_from") or date.today()
    return {
        "rule_id": flag.get("rule_id", "P4_RULE"),
        "severity": severity if severity in {"error", "warning", "info", "upcoming"} else "warning",
        "message_en": flag.get("message_en", ""),
        "message_kn": flag.get("message_kn", ""),
        "citation": flag.get("citation", "P4 prototype rule"),
        "effective_from": effective,
        "suggested_fix": flag.get("suggested_fix", ""),
        "rule_pack_version": flag.get("review_status", "P4 prototype"),
    }

def status() -> dict[str, dict]:
    return {key: {"source": _resolve(key)[1], "function": f"{mod}.{attr}", "error": _resolve(key)[2]}
            for key, (mod, attr, _) in _SPECS.items()}

def allergen_lookup(ingredient_name: str) -> AllergenInfo:
    return _as(AllergenInfo, _call("p4.allergens.lookup", ingredient_name))

def _as_dict(obj):
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "model_dump"):
        return obj.model_dump()
    if hasattr(obj, "dict"):
        return obj.dict()
    return vars(obj)

def build_label(maker, product, recipe, batch=None) -> Label:
    maker_d, product_d = _as_dict(maker), _as_dict(product)
    recipe_d = _as_dict(recipe)
    batch_d = _as_dict(batch) if batch is not None else {}
    p4_recipe = {
        **recipe_d,
        "product_name": product_d.get("name", ""),
        "pack_size_g": product_d.get("pack_size_g"),
    }
    p4_batch = {
        **batch_d,
        "id": batch_d.get("code", batch_d.get("batch_no", batch_d.get("id"))),
        "made_on": batch_d.get("made_on", batch_d.get("mfg_date")),
    }
    p4_extra = {
        "veg_mark": True,
        "mrp": product_d.get("current_price"),
        "unit_sale_price": (f"₹{product_d['current_price'] * 100 / product_d['pack_size_g']:.2f} per 100 g"
                            if product_d.get("current_price") and product_d.get("pack_size_g") else None),
    }
    result = _call("p4.label_builder.build_label", p4_recipe, maker_d, p4_batch, p4_extra)
    # Translate P4's richer dict into the backend's stable API model.
    result = dict(result)
    result["net_qty"] = f"{result.get('net_qty') or product_d.get('pack_size_g', '')} {result.get('net_qty_unit') or 'g'}"
    result["veg_mark"] = bool(result.get("veg_mark"))
    result["allergens"] = result.get("allergens_detected", [])
    result["packer_address"] = result.get("packer_address") or ""
    result["nutrition_per_100g"] = result.get("nutrition_per_100g") or {}
    return _as(Label, result)

def check_label(label: Label, on_date: date) -> list[RuleFlag]:
    raw = _call("p4.rules_engine.check_label", _as_dict(label), on_date)
    return [_as(RuleFlag, _flag_for_contract(f)) for f in raw]

def upcoming(label: Label) -> list[RuleFlag]:
    raw = _call("p4.rules_engine.upcoming", _as_dict(label))
    return [_as(RuleFlag, _flag_for_contract(f)) for f in raw]

def cost(product, recipe, prices, on_date: date) -> CostBreakdown:
    product_d, recipe_d = _as_dict(product), _as_dict(recipe)
    price_rows = []
    price_by_name = {p.name: p for p in prices if getattr(p.source, "value", p.source) == "maker"}
    for ingredient in recipe_d.get("ingredients", []):
        price = price_by_name.get(ingredient.get("name"))
        if price is None:
            continue
        price_rows.append({
            "name": ingredient.get("name"), "qty_g": ingredient.get("qty_g") or 0,
            "price_per_kg": price.price_per_kg, "as_of": price.as_of.isoformat(), "source": "maker",
        })
    ci = product_d.get("costing_inputs") or {}
    cost_input = {
        "pack_size_g": product_d.get("pack_size_g"),
        "batch_yield_g": recipe_d.get("yield_g"),
        "ingredients": price_rows,
        "packaging_total": (ci.get("packaging_per_pack", 0) + ci.get("label_and_sticker_per_pack", 0))
                           * (recipe_d.get("yield_g", 0) / max(product_d.get("pack_size_g", 1), 1)),
        "fuel_total": ci.get("fuel_per_kg_made", 0) * recipe_d.get("yield_g", 0) / 1000,
        "labour_total": ci.get("labour_hours_per_kg", 0) * ci.get("labour_rate_per_hour", 0) * recipe_d.get("yield_g", 0) / 1000,
        "wastage_pct": ci.get("wastage_pct", 0),
        "target_margin_pct": ci.get("target_margin_pct", 20),
        "current_price": product_d.get("current_price"),
    }
    raw = _call("p4.costing.cost", cost_input)
    # The backend contract expresses costs per pack; P4 calculates batch totals.
    packs = max(float(recipe_d.get("yield_g") or 0) / float(product_d.get("pack_size_g") or 1), 1)
    dates = {r["name"]: date.fromisoformat(r["as_of"]) for r in price_rows}
    stale = [r["name"] for r in price_rows if (on_date - dates[r["name"]]).days > 30]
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
        stale_prices=stale,
    )

def market_readiness(maker, product, flags=None):
    maker_d = _as_dict(maker)
    product_d = _as_dict(product)
    product_d["flags"] = flags or []
    product_d["label_checked"] = flags is not None
    raw = _call("p4.checklist.market_readiness", maker_d, product_d)
    # Checklist has its own richer P4 schema; return plain dictionaries to callers.
    return raw

def next_action(case) -> Action:
    return _as(Action, _call("p2.state_machine.next_action", case))

def lang_code(lang: str) -> str:
    return lang if "-" in lang else f"{lang}-IN"

@contextmanager
def audio_file(audio: bytes, suffix: str):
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
    with audio_file(audio, suffix) as path:
        out = _call("p2.voice.stt.transcribe_audio", path, lang_code(lang))
    return {"text": out.get("transcript", ""), "language_code": out.get("language_code"),
            "duration_seconds": out.get("duration_seconds")}

def new_recipe_agent():
    return _call("p2.agent.AaharSetuAgent")
