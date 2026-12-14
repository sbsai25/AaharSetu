"""Load the demo data from seed/lakshmi.json.

Batch codes in the seed file are fixed on purpose: the sticker printed for the
real demo packet must still work after the database is reset.
"""
import json
from datetime import date, timedelta
from pathlib import Path

from sqlmodel import Session, SQLModel, select

from app.models import (AgentCase, Batch, BatchStatus, Channel, IngredientPrice, Maker, Order, PriceSource,
                        Product, Recipe)

SEED_FILE = Path(__file__).resolve().parent.parent / "seed" / "lakshmi.json"


def _d(value: str) -> date:
    return date.fromisoformat(value)


def load_seed(session: Session, path: Path = SEED_FILE) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))

    maker = Maker(**data["maker"])
    session.add(maker)
    session.flush()

    for p in data["products"]:
        product = Product(maker_id=maker.id, **{k: v for k, v in p.items() if k not in ("recipe", "batches")})
        session.add(product)
        session.flush()

        r = p["recipe"]
        session.add(Recipe(product_id=product.id, version=1, ingredients=r["ingredients"],
                           yield_g=r["yield_g"], confirmed=r.get("confirmed", False)))

        for b in p["batches"]:
            batch = Batch(product_id=product.id, batch_no=b["batch_no"], code=b["code"],
                          made_on=_d(b["made_on"]), packs=b["packs"],
                          best_before=_d(b["made_on"]) + timedelta(days=product.shelf_life_days),
                          status=BatchStatus(b.get("status", "active")))
            session.add(batch)
            session.flush()
            for o in b.get("orders", []):
                session.add(Order(batch_id=batch.id, buyer_name=o["buyer_name"], buyer_phone=o.get("buyer_phone"),
                                  channel=Channel(o["channel"]), packs=o["packs"], ordered_on=_d(o["ordered_on"])))

    for pr in data["prices"]:
        session.add(IngredientPrice(maker_id=maker.id, name=pr["name"], price_per_kg=pr["price_per_kg"],
                                    source=PriceSource(pr.get("source", "maker")), as_of=_d(pr["as_of"])))

    session.add(AgentCase(maker_id=maker.id, state="ONBOARDING", plan=[], history=[]))
    session.commit()


def is_empty(session: Session) -> bool:
    return session.exec(select(Maker)).first() is None


def reset(session: Session) -> None:
    """Delete everything and reload the seed (demo helper). Saved AI answers are kept (see models.AiAnswer)."""
    for table in reversed(SQLModel.metadata.sorted_tables):
        if table.name == "aianswer":
            continue
        session.execute(table.delete())
    session.commit()
    load_seed(session)
