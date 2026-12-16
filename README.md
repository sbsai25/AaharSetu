# AaharSetu · ಆಹಾರಸೇತು

**A Kannada voice assistant that takes a home food maker from one spoken recipe to a checked label, a fair price and a traceable batch.**

[**Open the live app**](https://aaharsetu-app.onrender.com) · [API docs](https://aaharsetu-api.onrender.com/docs) · [Sample QR page](https://aaharsetu-app.onrender.com/b/CP13-R9WX)

Tech4Bharat 2026 · Problem Statement 6.3 · Prototype

> The app runs on free hosting, so the first load can take up to a minute. It opens in Kannada; use the **EN** button for English.

| It asks, never guesses | Finds hidden allergens | Shows the real cost | One QR per batch | Recall anyone can see |
|:---:|:---:|:---:|:---:|:---:|
| <img src="docs/screenshots/1-question.jpg" width="170" alt="The app asks in Kannada how much salt was used"> | <img src="docs/screenshots/2-label.jpg" width="170" alt="Label approval card declaring peanut and wheat/gluten"> | <img src="docs/screenshots/3-price.jpg" width="170" alt="Price card: cost 93.93, current price 80, suggested price 117.41 rupees"> | <img src="docs/screenshots/4-batch-qr.jpg" width="170" alt="Batch page with its QR code and sticker printing"> | <img src="docs/screenshots/5-recalled.jpg" width="170" alt="Public batch page warning that the batch is recalled"> |

<sub>Screens from the live app. The orange outlines were added for the demo recording.</sub>

## The problem

Lakshmi, our demo maker, makes chutney pudi at home and sells it to neighbours, shops and online buyers. She speaks Kannada. Food labels, allergen rules, costing and recalls are hard to manage alone, and much of the paperwork is in English.

## What it does

1. **Listens.** She says her recipe in Kannada. If she says "a little salt", the app asks how much.
2. **Reads it back.** Nothing is saved until she confirms the recipe card.
3. **Prepares her FSSAI registration** from her saved profile, for her approval.
4. **Builds and checks the label.** It declares allergens, including wheat in compounded hing. An ingredient it doesn't know blocks the label.
5. **Works out the true cost per pack** and suggests a price. She can enter her own.
6. **Logs the batch** with its own QR code and printable stickers.
7. **Drafts an ONDC listing.**
8. **Recalls a single batch.** It finds the recorded buyers, drafts the message and, once she approves, shows who was and wasn't reached. The same QR then warns everyone not to eat it.

## How it works

```mermaid
flowchart LR
    M["Maker<br/>(voice or text, Kannada)"] --> F["Web app<br/>React"]
    B["Buyer<br/>scans QR"] --> F
    F <--> A["Backend<br/>FastAPI, agent runner, batch ledger"]
    A <--> V["Voice and recipe agent<br/>Sarvam AI, Gemini"]
    A <--> R["Food rules and costing<br/>Python, YAML rule packs"]
    A <--> D[("SQLite")]
    A --> S["Simulated services<br/>FoSCoS, ONDC, WhatsApp"]
```

- **AI understands; rules decide.** Gemini turns speech into a structured recipe. Label checks, allergens and costing use fixed Python and YAML rules, each with its source.
- **She stays in control.** Registration, label, price, listing and recall each wait for her approval.
- **It handles failure.** The agent's progress is saved after each step, and failed registrations and messages can be retried.

| Part | Built with |
|---|---|
| Frontend | React 19, Vite |
| Backend | Python, FastAPI, SQLModel, SQLite |
| Speech | Sarvam AI (`saaras:v4` speech-to-text, `bulbul:v3` Kannada voice) |
| Recipe extraction | Gemini (`gemini-3.5-flash-lite`) |
| Hosting | Render (`render.yaml`) |

## Try it in three minutes

1. Open the [live app](https://aaharsetu-app.onrender.com) and say, upload or type a recipe in Kannada. To skip this, open **Workflow**, which starts from a saved recipe.
2. Follow the approval cards: registration, label, price, pack count and listing. The first registration attempt fails on purpose, to show the retry.
3. In **Batches & recall**, open batch `CP13-R9WX`, enter a reason and approve the recall.
4. Open the [sample QR page](https://aaharsetu-app.onrender.com/b/CP13-R9WX) again. It now shows the warning.

All visitors share one demo maker. The demo data resets when someone opens the app after 30 quiet minutes, or when you call `POST /dev/reset` in the [API docs](https://aaharsetu-api.onrender.com/docs).

## What is real and what is simulated

| Working in this prototype | Simulated or sample data |
|---|---|
| Kannada speech, recipe extraction and follow-up questions | FSSAI registration (FoSCoS). **The registration number is made up.** |
| Allergen and label checks | ONDC listing |
| Cost and price calculation | WhatsApp messages |
| Batch records, QR codes, stickers and public batch page | Lakshmi, her buyers, phone numbers and purchase prices |
| Buyer tracing, recall and retry steps | |

**Limits.** AaharSetu supports decisions; it does not certify legal compliance. The rules need review by a qualified food-law expert before any commercial use. Labels show no nutrition values: the app can calculate them, but the source data (ICMR-NIN's Indian Food Composition Tables 2017) needs written permission, so it is not included. There is no login in this prototype. See the [expert review checklist](person4_compliance/docs/expert_review_checklist.md) for open questions.

## Run it locally

You need Python 3.12, Node.js 20.19+ or 22.12+, and [ffmpeg](https://ffmpeg.org/) on your PATH for voice.

**Backend**

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # Windows: copy .env.example .env
uvicorn app.main:app --reload
```

Add `SARVAM_API_KEY` and `GEMINI_API_KEY` to `backend/.env` for voice. Everything after the recipe step works without keys, using the saved demo recipe. API docs: http://localhost:8000/docs

**Frontend**, in a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open http://localhost:5173.

**Tests**, from the project root with the backend environment active:

```bash
python -m pytest person2_ai
(cd backend && python -m pytest)
(cd person4_compliance && python -m pytest)
```

## Project structure

| Folder | What is inside |
|---|---|
| [`frontend/`](frontend) | Voice screen, approval cards, batches, stickers and public QR page |
| [`backend/`](backend) | API, agent runner, batch ledger, recall, simulated services and demo data |
| [`person2_ai/`](person2_ai) | Kannada speech, recipe extraction, units and follow-up questions |
| [`person4_compliance/`](person4_compliance) | Allergens, label rules, nutrition calculation and costing |
| [`contracts/schemas.md`](contracts/schemas.md) | Data formats shared by all four parts |

## Team

| Area | Member |
|---|---|
| Frontend | [sohan-2342](https://github.com/sohan-2342) |
| Voice and AI agent | [shriya-negali](https://github.com/shriya-negali) |
| Backend, integration and deployment | [sbsai25](https://github.com/sbsai25) |
| Food rules, labels and costing | [samana1110010](https://github.com/samana1110010) |
