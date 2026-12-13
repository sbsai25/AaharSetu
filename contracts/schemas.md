# AaharSetu – shared contracts (v1.1, 5 Dec 2026)

Everyone codes against this file. **Change it only by pull request, and tell the group.**
The same shapes exist in code in `backend/app/schemas.py` (shared objects) and `backend/app/models.py` (database tables).

Conventions
- Weights are **grams** (`qty_g`), money is **rupees** as a number (`80.0`), dates are `YYYY-MM-DD`.
- Every request from the app sends the header `X-Demo-User: lakshmi` (no real login in the prototype).
- Every response from a pretend outside service includes `"mock": true`. The screen shows a MOCK badge for it.
- Kannada text fields end in `_kn`.

---

## 1. Objects

### Maker
```json
{ "id": 1, "handle": "lakshmi", "name": "Lakshmi", "language": "kn", "district": "Tumakuru",
  "phone": "+91 90000 00001", "address": "…", "fssai_no": null }
```
`fssai_no` is `null` until the registration step in the demo succeeds.

### Product
```json
{ "id": 1, "maker_id": 1, "name": "Chutney Pudi", "name_kn": "ಚಟ್ನಿ ಪುಡಿ", "code_prefix": "CP",
  "category": "dry_chutney_powder", "pack_size_g": 250, "current_price": 80.0,
  "shelf_life_days": 90, "shelf_life_basis": "category_default", "costing_inputs": { … } }
```

### Recipe  (one row per version; editing creates a new version)
```json
{ "id": 1, "product_id": 1, "version": 1, "yield_g": 1000, "confirmed": false,
  "ingredients": [
    { "name": "asafoetida (compounded hing)", "name_kn": "ಇಂಗು", "qty_g": 5,
      "sub_ingredients": ["asafoetida resin", "wheat flour", "gum arabic"],
      "confidence": 0.62, "allergen_status": null }
  ] }
```
- `confidence` (0–1): how sure the voice extraction was. Below **0.75** → highlight on the confirm card and ask her.
- `qty_g: null` means **she didn't say** → the agent must ask a follow-up question. Never guess.
- `allergen_status`:
  - `null` – not checked yet
  - `"known"` – found in the allergen database (P4)
  - `"unknown"` – **not** in the database → the final label is **blocked**
  - `"confirmed"` – she answered the allergen yes/no questions for it

### RuleFlag  (made by P4's rules engine)
```json
{ "rule_id": "FSSAI-LBL-ALLERGEN-01", "severity": "error", "message_en": "Hing contains wheat flour, so gluten must be declared.",
  "message_kn": "…", "citation": "FSS (Labelling & Display) Regulations 2020, …", "effective_from": "2022-07-01",
  "suggested_fix": "Add 'Contains: gluten (wheat)' to the label.", "rule_pack_version": "fssai_labelling_2020@1" }
```
`severity`: `"error"` (blocks the label) | `"warning"` | `"info"` | `"upcoming"` (a future rule, e.g. 1 July 2027).

### Label  (made by P4's label builder)
```json
{ "product_name": "Chutney Pudi", "ingredients_desc_order": ["roasted gram", "groundnut", "…"],
  "allergens": ["peanut", "gluten (wheat)"], "veg_mark": true, "net_qty": "250 g",
  "batch_no": "CP14-7KQ2", "mfg_date": "2026-12-09", "best_before": "2027-03-09",
  "mrp": 110.0, "unit_sale_price": "₹44.00 per 100 g", "fssai_no": null, "packer_address": "…",
  "nutrition_per_100g": { "energy_kcal": 0, "protein_g": 0, "…": 0, "basis": "estimated (IFCT)" },
  "flags": [ /* RuleFlag */ ] }
```

### CostBreakdown  (made by P4's costing engine)
```json
{ "ingredients": 46.5, "packaging": 6.0, "fuel": 4.0, "labour": 31.0, "wastage_pct": 8.0,
  "cost_per_pack": 92.0, "suggested_price": 110.0, "current_price": 80.0,
  "price_dates": { "groundnut": "2026-11-25" }, "stale_prices": [] }
```
`stale_prices`: ingredient names whose price is older than 30 days → remind her to update.

### IngredientPrice  *(new 3 Dec)*
```json
{ "id": 1, "maker_id": 1, "name": "groundnut", "price_per_kg": 140.0, "source": "maker", "as_of": "2026-11-25" }
```
`source`: `"maker"` (what she paid – used for costing) | `"reference"` (public data – used only for "price went up" alerts).

### Batch
```json
{ "id": 3, "product_id": 1, "batch_no": 13, "code": "CP13-R9WX", "made_on": "2026-11-20", "packs": 24,
  "best_before": "2027-02-18", "status": "active", "void_reason": null }
```
- `batch_no` is **assigned by the system** (next number for that product). She never says it.
- `code` is what's printed on the sticker and in the QR link. It can also be typed on the public page.
- `status`: `"active"` | `"recalled"` | `"void"` (logged by mistake; kept, never deleted).

### Order
```json
{ "id": 1, "batch_id": 3, "buyer_name": "…", "buyer_phone": "+91 …", "channel": "ondc", "packs": 2, "ordered_on": "2026-11-23" }
```
`channel`: `"ondc"` | `"whatsapp"` | `"retailer"` | `"fair"`. Fair buyers usually have no phone.

### OutboxMessage  *(new 3 Dec)*
```json
{ "id": 1, "idempotency_key": "recall:3:order:1", "batch_id": 3, "channel": "whatsapp",
  "to_name": "…", "to_phone": "+91 …", "text": "…", "status": "pending", "attempts": 0 }
```
`status`: `"pending"` | `"sent"` | `"failed"`. The same `idempotency_key` is never sent twice.

### AgentCase
```json
{ "id": 1, "maker_id": 1, "state": "ONBOARDING", "plan": ["register", "label", "cost", "batch", "list"],
  "pending_approval_id": null, "retries": 0, "inputs": { "packs": 24 },
  "history": [ { "at": "2026-12-09T10:01:00Z", "kind": "tool_call", "text": "Submitting FSSAI form", "ok": false } ] }
```
Saved to the database **after every step**, so it resumes after a crash.
`inputs` *(new 13 Dec)*: what she told the agent, set by `POST /agent/input`. Today only `packs`. It is cleared after the batch is logged, so each batch needs a fresh count.
States: `ONBOARDING → RECIPE_CAPTURED → RECIPE_CONFIRMED → REG_DRAFTED → REG_SUBMITTING → REGISTERED → LABEL_CHECKED → COSTED → BATCH_LOGGED → LISTING_DRAFTED → LISTED`, and from any later state `RECALL_DRAFTED → RECALL_SENT`.
History `kind`: `"plan"` | `"tool_call"` | `"retry"` | `"approval_requested"` | `"approved"` | `"rejected"` | `"message"`.

### Approval
```json
{ "id": 1, "case_id": 1, "kind": "label", "payload": { … }, "status": "pending" }
```
`kind`: `"submission"` | `"label"` | `"price"` | `"listing"` | `"recall"`. `status`: `"pending"` | `"approved"` | `"changed"` | `"cancelled"`.
`"changed"` = she approved with edits; her edits are merged into `payload` (e.g. the price card's `new_price`).

### Action  *(new 5 Dec)* – what P2's `next_action` returns
```json
{ "tool": "log_batch", "args": { "packs": 24 }, "note": "she said she made 24 packs" }
```
`next_action` reads the pack count from `case.inputs["packs"]`. If it isn't there, return `log_batch` with no `packs`: the backend then asks her once and logs nothing (it never defaults to a number).
`case` is the database object (attribute access: `case.state`, `case.inputs`, `case.history`), not a dict. The backend handles the recall states (`RECALL_DRAFTED`, `RECALL_SENT`) and pending approvals itself: `next_action` is not called then.
`tool` is one of: `plan` · `check_recipe` · `draft_registration` · `submit_registration` · `build_label` · `cost` · `log_batch` · `draft_listing` · `publish_listing` · `done`.
The backend (`backend/app/runner.py`) runs the tool, writes the history, asks for approvals and saves the case. While an approval is pending, the backend waits and `next_action` is not called.

### AllergenInfo  *(new 5 Dec)* – what P4's `allergens.lookup` returns
```json
{ "status": "known", "allergens": ["gluten (wheat)"] }
```
`status`: `"known"` | `"unknown"`. `allergens: []` with `"known"` means it has none.

---

## 2. HTTP API (P3 builds, P1 calls)

Base URL in development: `http://localhost:8000`. Interactive docs: `http://localhost:8000/docs`.

| Method and path | What it does | Ready |
|---|---|---|
| `GET /health` | Server is up | Day 1 |
| `GET /me` | The current maker | Day 1 |
| `GET /products` · `GET /products/{id}` | Her products | Day 1 |
| `GET /products/{id}/recipe` | Latest recipe version | Day 1 |
| `PUT /products/{id}/recipe` | Save a new recipe version `{ingredients, yield_g}` | Day 1 |
| `GET /prices` · `PUT /prices/{name}` | Her ingredient prices `{price_per_kg}` (dated today) | Day 1 |
| `GET /batches?product_id=` | Batches, newest first | Day 1 |
| `POST /batches` | Log a batch `{product_id, packs, made_on?, confirm_duplicate?}`. **409** with `possible_duplicate` if one exists for the same product and day | Day 1 |
| `POST /batches/{id}/void` | Mark a mistaken batch void `{reason}`. **409** if it already has orders | Day 1 |
| `GET /batches/{id}/buyers` | Recall query: every recorded buyer of the batch, by channel | Day 1 |
| `GET /public/batch/{code}` | **No header needed.** What the QR page shows (no buyer data) | Day 1 |
| `POST /products/{id}/recipe/confirm` | She confirms the recipe card. **409** `missing_quantity` while any `qty_g` is null | Day 2 |
| `GET /agent/case` | The agent case and history (AgentLog polls this) | Day 2 |
| `POST /agent/step` | Run **one** agent step and save the case. Returns `{did, case}`; `did` is the tool run, or `wait_approval` / `use_decision` / `send_recall` (retrying recall messages) / `resume_plan` (recall finished, back to the plan) / `done`. Call again after each step and after she answers a card | Day 2 |
| `POST /agent/input` | What she told the agent `{packs}` (P1 sends it after P2 turns "24 packets" into a number). Stored in `case.inputs` for the next step. Without it, `log_batch` asks her and logs nothing | 13 Dec |
| `GET /approvals/{id}` · `POST /approvals/{id}` | Read / decide an approval `{decision: approved|changed|cancelled, payload?}`. `changed` needs `payload`. **409** `already_decided` | Day 2 |
| `POST /batches/{id}/recall` | She starts a recall `{reason}`. Returns the **recall approval card** (recipients, buyers with no phone, the message in Kannada + English). Nothing is sent yet. **409** `batch_recalled` / `batch_void` / `approval_pending` | 13 Dec |
| `GET /batches/{id}/recall` | The recall screen: every message with `status` sent / pending / failed, `counts`, and `not_reachable` buyers (no phone) | 13 Dec |
| `POST /batches/{id}/recall/retry` | "Try again" button: one more sending pass over pending messages | 13 Dec |
| `POST /voice/stt` | Multipart `audio` (+ `lang`, default `kn`) → `{text, language_code, duration_seconds}` (P2's Sarvam code) | 13 Dec |
| `POST /voice/recipe` | Start the spoken recipe talk: multipart `audio` **or** form field `transcript`. Returns `RecipeTalk` (state, recipe, `clarification_questions`, Kannada `spoken_response`, `readback_url`) | 13 Dec |
| `GET /voice/recipe` | The current recipe talk | 13 Dec |
| `POST /voice/recipe/answer` | Her answer to a question, or a spoken correction: `audio` or `transcript` | 13 Dec |
| `PUT /voice/recipe` | Edits typed on the recipe card `{recipe}` | 13 Dec |
| `POST /voice/recipe/confirm` | She says yes → saved as a new **confirmed** recipe version `{product_id?}`. **409** `missing_quantity` / `missing_yield` | 13 Dec |
| `GET /voice/recipe/readback` | The Kannada read-back as WAV | 13 Dec |
| `POST /dev/reset` | Wipe and reload the demo data | Day 1 |
| `GET /dev/modules` | Which P2/P4 functions are real and which are still the backend's fakes | Day 2 |

Errors always look like `{ "detail": { "code": "…", "message": "…" } }` (or FastAPI's default for validation errors).

---

## 3. Python interfaces between modules

P2 and P4 write these functions in their own folders; P3's routes and P2's agent call them. Keep the names and shapes.
File paths for P4 are a suggestion – P4 can rename them, but must update this list in the same pull request.

**How the backend imports your code (decided 5 Dec).** `backend/app/bridge.py` adds the repo root to `sys.path` and imports e.g. `person4_compliance.allergens`. Until your function exists (or while it raises `NotImplementedError`), the backend uses a fake from `backend/app/fakes.py` so the full path runs. Write plain functions with these names; no separate server is needed. Inside your folder use full imports (`from person2_ai.llm import prompts`), not `from llm import prompts`. You may return the shared models or plain dicts of the same shape.

**Use the shared shapes, don't redefine them.** `Ingredient`, `RuleFlag`, `Label`, `CostBreakdown` and `ChecklistItem` are in `backend/app/schemas.py`; database objects (Maker, Product, Recipe, Batch, AgentCase…) are in `backend/app/models.py`. If `person2_ai/schemas/` needs extra fields, add them there by extending these, not by copying them, so the two never drift apart.

**P4 – rules, label, costing** (`person4_compliance/`)
```python
person4_compliance.allergens.lookup(ingredient_name: str) -> AllergenInfo   # status "known"|"unknown", allergens[]
person4_compliance.label_builder.build_label(maker, product, recipe, batch=None) -> Label
person4_compliance.rules_engine.check_label(label: Label, on_date: date) -> list[RuleFlag]
person4_compliance.rules_engine.upcoming(label: Label) -> list[RuleFlag]    # rules with a future effective date
person4_compliance.costing.cost(product, recipe, prices: list[IngredientPrice], on_date: date) -> CostBreakdown
person4_compliance.checklist.market_readiness(maker, product) -> list[ChecklistItem]  # each "automated" | "guided"
# data files: person4_compliance/packs/*.yaml (rule packs), person4_compliance/allergens.yaml, ifct_subset.csv
```
An ingredient missing from `allergens.yaml` returns `"unknown"`, which must block the final label. Costing reads `product.costing_inputs` and the maker's `IngredientPrice` rows (see `backend/seed/lakshmi.json`). First test to write: Lakshmi's seeded recipe (hing with wheat flour) must produce a gluten flag.

**P2 – voice and agent** (`person2_ai/`, following the folders already in the repo)
```python
person2_ai.voice.asr.transcribe(audio: bytes, lang: str = "kn") -> Transcript              # {text, confidence}
person2_ai.llm.extraction.extract_recipe(text: str) -> RecipeDraft                       # ingredients[], missing[], questions_kn[]
person2_ai.voice.units.to_grams(qty: float, unit: str, ingredient: str) -> float | None  # new file; None = unknown unit → ask
person2_ai.agent.state_machine.next_action(case: AgentCase) -> Action                    # pure function, no LLM
```
**What P2 actually built (13 Dec), and how the backend uses it.** P2 wrote a recipe *conversation* agent rather than the functions above, so the backend adapts in `backend/app/bridge.py` and `backend/app/routers/voice.py`:
```python
person2_ai.voice.stt.transcribe_audio(audio_path: str, language_code="kn-IN") -> dict   # used by POST /voice/stt
person2_ai.agent.agent.AaharSetuAgent()   # one per maker; process_transcript/process_audio, process_clarification_*,
                                          # process_correction_*, submit_clarifications, correct_recipe, confirm_recipe, get_status
```
On confirm, the backend keeps only `name, name_kn, qty_g, sub_ingredients, confidence` and drops P2's `allergen_status` unless it is `"confirmed"`, so the backend + P4 allergen check still decides, and an unknown ingredient still blocks the label.
`next_action(case)` (the plan-level agent: register → label → cost → batch → list) **does not exist in P2's code**; the backend's table in `app/fakes.py` runs the plan. P2 to say whether they will provide it or the table stays.

`RecipeDraft.ingredients` is a list of `Ingredient`: `qty_g = None` when she didn't say an amount (the agent asks), and `confidence` below 0.75 is highlighted on the confirm card. Unit conversion uses a fixed table, never the LLM.

**P3 – connectors** (`backend/app/connectors`), all return `"mock": true`
```python
connectors.mock_foscos.submit(application: dict) -> dict   # application["attempt"] 1 raises ConnectorError(503); later {application_no, registration_no}
connectors.mock_ondc.list_product(listing: dict) -> dict   # {listing_id}          (built 5 Dec)
connectors.mock_lab.book(test: str) -> dict                # "shelf_life" | "nutrition" -> {slot, lab, booking_ref}   (built 13 Dec)
connectors.mock_whatsapp.send(message: OutboxMessage) -> dict  # {status: "sent", provider_id}; raises ConnectorError 400 (never works) or 504 (retry)   (built 13 Dec)
```
Recall sending lives in `backend/app/ledger/outbox.py`: rows are written first, then sent one by one (committed after each), max 3 attempts. In the batch 13 demo the shop's number is "not on WhatsApp" (failed) and Shalini's phone is off on the first try (pending, then sent on the next step): **5 sent, 1 pending, 1 failed**, then **6 sent, 1 failed**.
```
```
