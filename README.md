# AaharSetu

A Kannada voice assistant that takes a home food maker from one spoken recipe to a legal, correctly priced, traceable product: FSSAI form filled for her, a checked label, true cost per pack, a QR code on every batch, and a recall anyone can see by scanning.

Tech4Bharat 2026 · Problem Statement 6.3 · prototype round. Team plan: `AaharSetu – Team Plan.pdf`.
**Everyone reads [`contracts/schemas.md`](contracts/schemas.md) first.**

## Who owns what

| Folder | Owner |
|---|---|
| `frontend/` | P1 – phone screens, approval card, agent panel, public QR page |
| `person2_ai/` | P2 – Kannada speech, recipe extraction, units, agent steps |
| `backend/` (API, database, batch ledger, recall, mock connectors, seed data), deployment | P3 – server, data, mocks, integration |
| `person4_compliance/` | P4 – label rules, allergens, label builder, costing, checklist |
| `contracts/schemas.md` | Everyone – change only by pull request |

The functions each folder must provide, and their exact names, are in `contracts/schemas.md` section 3.

## Run the backend

Needs Python 3.11 or newer, and **ffmpeg** on the PATH for voice (Windows: `winget install ffmpeg`).

```bash
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate        Mac/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your keys (SARVAM_API_KEY, GEMINI_API_KEY for voice)
uvicorn app.main:app --reload
```

- API docs to try every endpoint: http://localhost:8000/docs
- The database (`backend/aaharsetu.db`) is created and filled with Lakshmi's demo data on first start.
- Reset the demo data at any time: `POST /dev/reset` (button in the docs page).
- Tests: `pytest` (from `backend/`).
- Run the whole agent path: in `/docs`, call `POST /agent/step` repeatedly; when the case has a `pending_approval_id`, answer it with `POST /approvals/{id}`. `tests/test_agent_path.py` does the same.
- `GET /dev/modules` shows which P2/P4 functions are real and which are still fakes (`app/fakes.py`). After pulling a teammate's work, restart the server: `--reload` only watches `backend/`.

Every request uses the header `X-Demo-User: lakshmi` (there is no real login in the prototype; it defaults to `lakshmi` if missing).

### For P1 (frontend)

- API base `http://localhost:8000`; try every call at `/docs`. Send `X-Demo-User: lakshmi`.
- Public QR page route: `/b/:code` → `GET /public/batch/{code}` (no header). Try `CP13-R9WX`.
- Recall (batch 13 has id 3): `POST /batches/3/recall` `{"reason": "..."}` → approval card → `POST /approvals/{id}` `{"decision": "approved"}` → `POST /agent/step` sends → `GET /batches/3/recall` shows each message sent / pending / failed. Undo with `POST /dev/reset`.
- Voice recipe: `POST /voice/recipe` → answer questions with `POST /voice/recipe/answer` → `POST /voice/recipe/confirm`. Needs P2's code merged and the API keys; otherwise it answers 503 `voice_unavailable`.

## Demo data

`backend/seed/lakshmi.json`: Lakshmi (made-up persona, fake phone numbers), Chutney Pudi (250 g, sells at ₹80), recipe with compounded hing (contains wheat flour), batches 11–13, and 8 recorded buyers of batch 13 across ONDC, WhatsApp, a shop and a fair.
Prices and costing inputs are **illustrative** until replaced with interview data.
The seeded batch codes are fixed, so a sticker printed for the demo packet (`CP13-R9WX`) keeps working after a reset.

## Working together

- One branch per person (`p1-screens`, `p2-voice`, …). Open a pull request; P3 reviews and merges.
- Every evening P3 merges to `main` and runs the whole demo. Breakages go in the team chat.
- Never commit `.env` or API keys.

## Mocks (pretend services, clearly labelled)

FoSCoS (FSSAI portal), ONDC seller app, testing-lab booking, WhatsApp sending, label printer (PDF). Every mock response includes `"mock": true`.
