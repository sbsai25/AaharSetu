"""Voice: speech-to-text, and the spoken recipe conversation (P2's AaharSetuAgent).

The conversation: POST /voice/recipe (she speaks the recipe) -> the agent asks follow-up questions
-> POST /voice/recipe/answer (she answers, by voice or typed) or PUT /voice/recipe (edits on the card)
-> POST /voice/recipe/confirm (she says yes) -> saved as a new, confirmed recipe version.

One conversation per maker, kept in memory: a server restart means she starts the recipe again.
That's fine for a 2-minute conversation. The long-running plan (register, label, ...) is the agent
case in the database and does survive a restart.

AI memory (mentor's suggestion, 14 Dec): every step is saved as a VoiceTurn, like a chat history
(GET /voice/history), and P2's Gemini calls check saved answers first (bridge.ai_memory), so the
same question is never paid for twice. Each reply says how many Gemini calls it made (ai_calls)
and how many answers it reused from memory (ai_reused).
"""
import logging
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlmodel import Session, select

from app import bridge
from app.db import get_session
from app.deps import api_error, current_maker, own_product
from app.models import AiAnswer, Maker, Product, Recipe, VoiceTurn
from app.routers.core import latest_recipe
from app.schemas import Ingredient

log = logging.getLogger("aaharsetu.voice")
router = APIRouter(prefix="/voice", tags=["voice (P2)"])

_talks: dict[int, Any] = {}  # maker id -> P2's AaharSetuAgent


def forget_talks() -> None:
    """Demo reset: the next visitor must not see the last one's recipe conversation."""
    _talks.clear()


class Transcript(BaseModel):
    text: str
    language_code: Optional[str] = None
    duration_seconds: Optional[float] = None


class RecipeTalk(BaseModel):
    """What the recipe screen shows. `state`: listening ... needs_clarification | awaiting_confirmation | ready | error."""
    state: str
    transcript: str = ""
    recipe: dict = {}
    recipe_summary: dict = {}
    allergen_warnings: dict = {}
    clarification_questions: list[str] = []
    clarification_questions_kn: list[str] = []
    spoken_response: str = ""  # the Kannada read-back
    readback_url: Optional[str] = None  # GET this for the read-back audio
    tts_error: Optional[str] = None
    error: str = ""
    ai_calls: int = 0  # Gemini calls made for this step
    ai_reused: int = 0  # answers reused from memory instead (0 tokens)


class RecipeEdits(BaseModel):
    recipe: dict  # the whole recipe as shown on the card, with her edits


class ConfirmIn(BaseModel):
    product_id: Optional[int] = None  # default: her first product


# ---- helpers ----

def _p2_call(fn, *args):
    """Runs a P2 call, turning its errors into the API's error format."""
    try:
        return fn(*args)
    except bridge.VoiceUnavailable as err:
        raise api_error(503, "voice_unavailable", str(err))
    except ValueError as err:  # P2's ValueErrors: wrong step, empty input, missing API key, bad LLM JSON
        raise api_error(422, "voice_rejected", str(err))
    except Exception as err:  # noqa: BLE001  network, Sarvam, Gemini, ffmpeg
        log.exception("P2 call failed")
        raise api_error(502, "voice_failed", f"Speech service failed: {err}")


def _view(talk) -> RecipeTalk:
    s = talk.get_status()
    return RecipeTalk(
        state=s.get("state", ""), transcript=s.get("transcript") or "", recipe=s.get("recipe") or {},
        recipe_summary=s.get("recipe_summary") or {}, allergen_warnings=s.get("allergen_warnings") or {},
        clarification_questions=s.get("clarification_questions") or [],
        clarification_questions_kn=s.get("clarification_questions_kn") or [],
        spoken_response=s.get("spoken_response") or "",
        readback_url="/voice/recipe/readback" if s.get("audio_path") else None,
        tts_error=s.get("tts_error"), error=s.get("error") or "",
    )


def _save_turn(session: Session, maker: Maker, step: str, view: RecipeTalk, heard: str = "", mem=None) -> None:
    """One line of the chat history. A new POST /voice/recipe starts a new conversation (talk_no)."""
    last = session.exec(select(VoiceTurn).where(VoiceTurn.maker_id == maker.id)
                        .order_by(VoiceTurn.id.desc())).first()
    last_no = last.talk_no if last else 0
    session.add(VoiceTurn(
        maker_id=maker.id, talk_no=last_no + 1 if step == "start" or not last else last_no, step=step,
        heard=" ".join((heard or "").split()), agent_state=view.state, agent_said=view.spoken_response,
        questions_kn=view.clarification_questions_kn,
        ai_calls=mem["ai_calls"] if mem else 0, ai_reused=mem["ai_reused"] if mem else 0,
    ))
    session.commit()


def _with_counts(view: RecipeTalk, mem) -> RecipeTalk:
    view.ai_calls, view.ai_reused = mem["ai_calls"], mem["ai_reused"]
    return view


def _talk(maker: Maker):
    talk = _talks.get(maker.id)
    if talk is None:
        raise api_error(404, "no_recipe_talk", "Start with POST /voice/recipe.")
    return talk


def _read(audio: Optional[UploadFile]) -> tuple[bytes, str] | None:
    if audio is None:
        return None
    data = audio.file.read()
    if not data:
        raise api_error(422, "empty_audio", "The audio file is empty.")
    return data, Path(audio.filename or "").suffix


def _need_one(audio, transcript):
    if audio is None and not (transcript and transcript.strip()):
        raise api_error(422, "audio_or_transcript", "Send an audio file or a transcript.")


def _to_backend_ingredient(item: dict) -> Ingredient:
    """P2's ingredient (with quantity, unit, flags...) -> the shared Ingredient.

    The allergen check stays with the backend and P4: only her own "confirmed" answer is kept,
    anything else is left unchecked so runner.check_recipe looks it up (unknown still blocks the label).
    """
    qty = None if item.get("requires_confirmation") else item.get("qty_g")
    return Ingredient(
        name=bridge.known_name(item["name"], item.get("name_kn") or ""), name_kn=item.get("name_kn") or "", qty_g=qty,
        sub_ingredients=item.get("sub_ingredients") or [],
        confidence=item.get("confidence", 1.0),
        allergen_status="confirmed" if item.get("allergen_status") == "confirmed" else None,
    )


# ---- routes ----
# Plain `def`, not `async def`: FastAPI then runs each one in a background thread. Sarvam and Gemini can take
# many seconds, and with `async def` the whole server froze meanwhile, /health included, so Render restarted it.

@router.post("/stt", response_model=Transcript)
def speech_to_text(audio: UploadFile = File(...), lang: str = Form("kn"),
                         _maker: Maker = Depends(current_maker)):
    """Audio -> text (Sarvam, via P2). Any format ffmpeg reads: webm, ogg, m4a, wav."""
    data, suffix = _read(audio)
    return Transcript(**_p2_call(bridge.transcribe, data, suffix, lang))


@router.post("/recipe", response_model=RecipeTalk)
def start_recipe(audio: Optional[UploadFile] = File(None), transcript: Optional[str] = Form(None),
                       maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """She speaks her recipe (audio) or it's typed (transcript). Starts a new conversation."""
    _need_one(audio, transcript)
    talk = _p2_call(bridge.new_recipe_agent)
    _talks[maker.id] = talk
    upload = _read(audio)
    with bridge.ai_memory(session) as mem:
        if upload:
            with bridge.audio_file(*upload) as path:
                _p2_call(talk.process_audio, path)
        else:
            _p2_call(talk.process_transcript, transcript)
    view = _with_counts(_view(talk), mem)
    _save_turn(session, maker, "start", view, view.transcript or transcript or "", mem)
    return view


@router.get("/recipe", response_model=RecipeTalk)
def recipe_status(maker: Maker = Depends(current_maker)):
    return _view(_talk(maker))


@router.post("/recipe/answer", response_model=RecipeTalk)
def answer(audio: Optional[UploadFile] = File(None), transcript: Optional[str] = Form(None),
                 maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """Her spoken or typed reply: an answer to the agent's question, or a correction on the read-back."""
    _need_one(audio, transcript)
    talk = _talk(maker)
    state = talk.get_status().get("state")
    if state == "needs_clarification":
        by_audio, by_text = talk.process_clarification_audio, talk.process_clarification_transcript
        said_key = "clarification_transcript"
    elif state == "awaiting_confirmation":
        by_audio, by_text = talk.process_correction_audio, talk.process_correction_transcript
        said_key = "correction_transcript"
    else:
        raise api_error(409, "voice_wrong_step", f"Nothing to answer: the recipe talk is '{state}'.")
    upload = _read(audio)
    with bridge.ai_memory(session) as mem:
        if upload:
            with bridge.audio_file(*upload) as path:
                _p2_call(by_audio, path)
        else:
            _p2_call(by_text, transcript)
    view = _with_counts(_view(talk), mem)
    memory = getattr(talk, "memory", None)
    heard = transcript or (memory.recall(said_key, "") if memory is not None else "")
    _save_turn(session, maker, "answer", view, heard, mem)
    return view


@router.put("/recipe", response_model=RecipeTalk)
def edit_recipe(body: RecipeEdits, maker: Maker = Depends(current_maker),
                session: Session = Depends(get_session)):
    """Edits typed on the recipe card. The agent re-checks them and may ask again."""
    talk = _talk(maker)
    state = talk.get_status().get("state")
    if state == "needs_clarification":
        _p2_call(talk.submit_clarifications, body.recipe)
    elif state == "awaiting_confirmation":
        _p2_call(talk.correct_recipe, body.recipe)
    else:
        raise api_error(409, "voice_wrong_step", f"The recipe can't be edited now: it is '{state}'.")
    view = _view(talk)
    _save_turn(session, maker, "edit", view, "(edited on the recipe card)")
    return view


@router.post("/recipe/confirm", response_model=Recipe)
def confirm(body: Optional[ConfirmIn] = None, maker: Maker = Depends(current_maker),
            session: Session = Depends(get_session)):
    """She says "yes, that's my recipe". Saved as a new confirmed version; the agent then re-checks allergens."""
    talk = _talk(maker)
    recipe = talk.get_status().get("recipe") or {}
    ingredients = [_to_backend_ingredient(i) for i in recipe.get("ingredients", [])]
    if not ingredients:
        raise api_error(409, "empty_recipe", "The recipe has no ingredients.")
    missing = [i.name for i in ingredients if i.qty_g is None]
    if missing:  # same rule as the confirm card: never save a guessed amount
        raise api_error(409, "missing_quantity", f"Ask her how much first: {', '.join(missing)}.", missing=missing)
    if not recipe.get("yield_g"):
        raise api_error(409, "missing_yield", "Ask her how much one batch makes (in kg or g).")

    if body and body.product_id is not None:
        product = own_product(session, maker, body.product_id)
    else:
        product = session.exec(select(Product).where(Product.maker_id == maker.id).order_by(Product.id)).first()
        if product is None:
            raise api_error(404, "product_not_found", "She has no product yet.")

    _p2_call(talk.confirm_recipe)
    previous = latest_recipe(session, product.id)
    saved = Recipe(product_id=product.id, version=(previous.version + 1) if previous else 1,
                   ingredients=[i.model_dump() for i in ingredients], yield_g=int(recipe["yield_g"]),
                   confirmed=True)
    session.add(saved)
    session.commit()
    session.refresh(saved)
    _save_turn(session, maker, "confirm", _view(talk), "(she said yes)")
    session.refresh(saved)
    return saved


@router.get("/recipe/readback")
def readback(maker: Maker = Depends(current_maker)):
    """The Kannada read-back as a WAV file (made by P2 with Sarvam TTS)."""
    path = _talk(maker).get_status().get("audio_path")
    if not path or not Path(path).is_file():
        raise api_error(404, "no_readback", "No read-back audio (TTS may have failed; see tts_error).")
    return FileResponse(path, media_type="audio/wav")


@router.get("/history")
def history(maker: Maker = Depends(current_maker), session: Session = Depends(get_session)):
    """Her recipe conversations, step by step, like a chat history, and what the AI memory saved.

    tokens: Gemini calls made vs answers reused from memory (each reuse is a call not paid for).
    """
    turns = session.exec(select(VoiceTurn).where(VoiceTurn.maker_id == maker.id).order_by(VoiceTurn.id)).all()
    talks: dict[int, list] = {}
    for t in turns:
        talks.setdefault(t.talk_no, []).append({
            "step": t.step, "heard": t.heard, "agent_state": t.agent_state, "agent_said": t.agent_said,
            "questions_kn": t.questions_kn, "ai_calls": t.ai_calls, "ai_reused": t.ai_reused, "at": t.at,
        })
    calls = sum(t.ai_calls for t in turns)
    reused = sum(t.ai_reused for t in turns)
    return {
        "conversations": [{"talk_no": n, "turns": ts} for n, ts in sorted(talks.items(), reverse=True)],
        "ai_memory": {
            "on": bridge.ai_memory_on(),
            "gemini_calls": calls,
            "answers_reused": reused,
            "calls_saved_pct": round(100 * reused / (calls + reused)) if calls + reused else 0,
            "answers_saved": len(session.exec(select(AiAnswer)).all()),  # shared by all makers
        },
    }
