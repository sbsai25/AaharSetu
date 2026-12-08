"""Pretend ONDC seller app: accepts a product listing and returns a listing id."""
import hashlib


def list_product(listing: dict) -> dict:
    key = f"{listing.get('product_name')}|{listing.get('batch_code')}"
    return {"mock": True, "listing_id": f"MOCK-ONDC-{hashlib.sha256(key.encode()).hexdigest()[:8].upper()}"}
