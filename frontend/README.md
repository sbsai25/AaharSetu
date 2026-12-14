# AaharSetu maker workspace

The maker workspace is in `frontend/`. It opens in Kannada and shares the FastAPI recipe, approval, batch, and recall APIs. Use the header language button to switch to English.

## Run on Windows

Open CMD in the project folder. In the first window:

```bat
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In a second CMD window, from the project folder:

```bat
cd frontend
npm ci
npm run dev
```

Open [the workspace](http://localhost:5173). Node.js 20.19+ or 22.12+ is needed for Vite. Both windows stay open during the test. The backend creates Lakshmi’s local demo database on first launch. Keep P4’s standalone test requirements in a separate virtual environment.

Vite proxies `/api` requests to `http://127.0.0.1:8000`. Set `AAHARSETU_BACKEND_URL` in `frontend/.env.local` to override the proxy target. A production frontend can serve `dist/` with a matching same-origin `/api` proxy and an HTML fallback for `/b/:code` and `/batch`. To point a build directly at a configured HTTPS backend, set the build-time `VITE_AAHARSETU_API_BASE`. Keep the supplied demo backend on a trusted local connection because it treats callers as the demo maker.

## Voice and the avatar

Keep `GEMINI_API_KEY` and `SARVAM_API_KEY` in the backend’s environment or the project-root `.env`, and make both `ffmpeg -version` and `ffprobe -version` work in the backend window. Microphone access needs localhost or HTTPS. From a phone on local HTTP, use file upload or typed text until HTTPS is configured.

Choose **Start voice conversation** for hands-free Kannada turns. After you speak and pause, the browser closes the microphone and submits that clip. If the backend sends a spoken follow-up, the assistant plays it, then listens again. End the conversation anytime, or use **Record recipe** or **Upload audio** to preview a clip before sending. The hands-free session ends for recipe review, an extended silence, or when you leave the screen. Confirming a recipe and applying workflow approvals still require the maker's tap.

The on-screen **AI assistant** is a glowing circle. It stays calm while listening, glows turmeric during Kannada playback, shows a bright **Tap the card** prompt when a decision is waiting, and turns red during a recall. The prompt focuses the actual approval card. The earlier reference portrait was generated for this project with OpenAI image generation.

## Core Kannada voice test

Use the shared backend from the target branch and a fresh demo database for this test. Check that `GET /dev/modules` shows the three P2 modules as `real` with no import errors. This check shows that the adapters load. Speech still depends on working Sarvam and Gemini configuration and an FFmpeg executable on the backend process's PATH.

| Step | Request | Check |
| --- | --- | --- |
| Capture | `POST /voice/recipe`, multipart `audio` | Send a short Kannada recipe clip with a missing quantity. Look for the Kannada transcript, ingredient names, and a clarification question. |
| Answer | `POST /voice/recipe/answer`, multipart `audio` or `transcript` | Fill the missing amount and batch yield if requested. Expect `state: "awaiting_confirmation"` and an empty question list. |
| Review audio | `GET /voice/recipe/readback`, advertised by `readback_url` | Check the backend returns WAV and the browser can play and stop it. `spoken_response` is the caption. If audio is unavailable, check `tts_error`. |
| Confirm | `POST /voice/recipe/confirm`, optional JSON `{"product_id": 1}` | Only the maker's tap saves. Expect `confirmed: true`, numeric `qty_g` and `yield_g`, and a new version. |
| Verify | `GET /products/1/recipe` for the seeded product | Compare the saved recipe ID, version, ingredients, and yield with the confirm response. The first new recipe over seed version 1 is version 2. |

Use `audio` or `transcript` per turn. The two turn endpoints return `RecipeTalk` with `state`, `transcript`, `recipe`, `clarification_questions`, `clarification_questions_kn`, `spoken_response`, `readback_url`, `tts_error` and `error`. Keep its `ingredients[].name`, `name_kn`, normalized `qty_g`, `sub_ingredients`, `confidence`, and recipe `yield_g`. The backend owns allergen status. The maker workspace sends `X-Demo-User: lakshmi` on its API calls. The public batch page uses the headerless route. The local demo needs no login.

The browser owns the microphone and playback states. In Kannada it shows `clarification_questions_kn`, the same wording used in the spoken reply. It displays server states `needs_clarification`, `awaiting_confirmation`, and `ready` as answer, review, and saved states. Workflow approvals come from `GET /agent/case` and `GET /approvals/{id}`; recording or speaking never records approval. Validate this core flow before enabling live avatar video in a demo.

## Handoff across the four components

| Owner | Frontend integration |
| --- | --- |
| P1 | The React workspace, approval cards, Kannada voice controls, batch ledger and public QR page live in `frontend/`. |
| P2 | The frontend sends audio or text to the recipe dialogue and plays only the backend-generated read-back. |
| P3 | The current maker, saved recipe, case, approvals, ledger and recall all use the supplied HTTP API. Continue actions follow committed backend steps and stop at an approval, missing input, a reported issue, or a batch ready to review. Applying an approval runs one step. |
| P4 | The UI displays backend label flags, citations, pricing breakdowns and blocked states. It preserves unset allergen status on saved recipes until the backend checks it. |

## Walk through the product on the phone screens

1. Confirm a Kannada recipe, then select **Open workflow**. To rehearse the later steps before voice credentials are ready, open **Workflow** and start with the confirmed seeded recipe.
2. Prepare the registration, review its card, and record your decision. **Apply recorded decision** advances the case. Use **Submit demo registration** and, after the scripted first failure, **Retry demo registration**.
3. Review the label's declared allergens and rule flags. A backend label block stays visible and pauses the journey.
4. Review the per-pack cost and confirm or edit the suggested price.
5. Confirm the number of packs and log the batch. **Open batch QR** opens the matching ledger record, where you can download its QR and check the public `/b/:code` page.
6. Prepare, approve and publish the demo listing.
7. Select seeded batch `CP13-R9WX` in **Batches & recall**. Trace the recorded buyers, add a reason, approve the draft, and apply the recall. Check the public warning and the Kannada sent, pending, and failed message statuses. Reload to verify progress persisted.

FoSCoS, ONDC and WhatsApp use the supplied demo connectors. The QR page is public and displays batch facts and recall status. To scan from a second device, open the workspace using a hostname or network address that device can reach before saving the QR. Treat the demo backend as a local test system.

The seed rehearsal displays ₹95.83 cost per pack, ₹119.79 suggested price, and ₹80 current price, with curry leaves flagged as stale. The template shows batch number, manufacture date, and best-before as informational until the batch is logged.

[Synthetic Kannada recipe and answer clips](../demo/rehearsal/README.md) can be used to warm the exact-file offline cache and rehearse the full voice flow.

For the request formats and module diagnostics, open [the API docs](http://localhost:8000/docs) and check `GET /dev/modules`.
