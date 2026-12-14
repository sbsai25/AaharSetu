"""Live voice check: real Kannada audio through the running backend, step by step.

Run by whoever holds the Sarvam and Gemini keys (P2). The keys stay on their machine:
this script only talks to the local backend, which reads them from the environment.

  1. Put the keys in backend/.env (copy backend/.env.example; git ignores it. A repo-root .env works too):
       SARVAM_API_KEY=...
       GEMINI_API_KEY=...
     then start the backend:
       cd backend
       .venv\\Scripts\\python -m uvicorn app.main:app --port 8000
  2. In a second terminal (any Python with httpx):
       python scripts/voice_check.py recipe.wav
       python scripts/voice_check.py recipe.wav --answer salt.wav       (her spoken answer to the question)
       python scripts/voice_check.py recipe.wav --answer "ಎರಡು ಚಮಚ ಉಪ್ಪು"  (or a typed one)
       Add --no-confirm to stop before the recipe is saved.

It prints PASS / FAIL for each step with the time it took, saves the Kannada read-back as
readback.wav, and writes voice_check_report.json (no keys in it) to send to P3.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import httpx

sys.stdout.reconfigure(encoding="utf-8")  # Kannada in the Windows console

AUDIO = {".wav": "audio/wav", ".webm": "audio/webm", ".ogg": "audio/ogg", ".m4a": "audio/mp4", ".mp3": "audio/mpeg"}
report: list[dict] = []


def step(name: str, ok: bool, seconds: float, detail: str = "", data=None) -> bool:
    print(f"{'PASS' if ok else 'FAIL'}  {name:<34} {seconds:5.1f} s  {detail}")
    report.append({"step": name, "ok": ok, "seconds": round(seconds, 2), "detail": detail, "data": data})
    return ok


def send(client: httpx.Client, path: str, value: str):
    """POST audio (if value is a file) or a typed transcript to a voice route."""
    file = Path(value)
    if file.is_file():
        with file.open("rb") as f:
            return client.post(path, files={"audio": (file.name, f, AUDIO.get(file.suffix.lower(), "audio/wav"))})
    return client.post(path, data={"transcript": value})


def timed(fn, *args, **kwargs):
    start = time.perf_counter()
    response = fn(*args, **kwargs)
    return response, time.perf_counter() - start


def show_talk(talk: dict) -> None:
    print(f"      state: {talk['state']}")
    if talk.get("transcript"):
        print(f"      heard: {talk['transcript']}")
    for i in (talk.get("recipe") or {}).get("ingredients", []):
        print(f"      - {i.get('name')}: {i.get('qty_g')} g{'  (needs confirming)' if i.get('requires_confirmation') else ''}")
    for q in talk.get("clarification_questions") or []:
        print(f"      ? {q.get('question_kn') or q.get('question') or q if isinstance(q, dict) else q}")
    if talk.get("error"):
        print(f"      error: {talk['error']}")
    if "ai_calls" in talk:  # the backend's AI memory: answers reused cost no Gemini tokens
        reused = talk.get("ai_reused", 0)
        print(f"      Gemini calls: {talk['ai_calls']}, reused from memory: {reused}"
              f"{'  (no tokens used)' if reused and not talk['ai_calls'] else ''}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("recipe", help="audio file of her recipe (wav, webm, ogg, m4a) or a typed transcript")
    ap.add_argument("--answer", action="append", default=[],
                    help="her answer to a follow-up question: audio file or text (repeat for several)")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--user", default="lakshmi", help="X-Demo-User")
    ap.add_argument("--no-confirm", action="store_true", help="do not save the recipe at the end")
    args = ap.parse_args()

    client = httpx.Client(base_url=args.url, headers={"X-Demo-User": args.user}, timeout=120)
    try:
        client.get("/health").raise_for_status()
    except httpx.HTTPError as err:
        print(f"Backend not reachable at {args.url}: {err}. Start it first (see the top of this file).")
        return 2

    modules = client.get("/dev/modules").json()
    voice = {k: v for k, v in modules.items() if k.startswith("p2.")}
    fake = [k for k, v in voice.items() if v["source"] != "real"]
    if not step("P2 voice code loaded", not fake, 0, ", ".join(fake) or "all real", voice):
        return 1

    if Path(args.recipe).is_file():
        with open(args.recipe, "rb") as f:
            r, t = timed(client.post, "/voice/stt", files={"audio": (Path(args.recipe).name, f)})
        body = r.json()
        step("Speech to text (Sarvam)", r.status_code == 200 and bool(body.get("text")), t,
             body.get("text") or json.dumps(body, ensure_ascii=False)[:200], body)

    r, t = timed(send, client, "/voice/recipe", args.recipe)
    talk = r.json()
    if not step("Recipe understood (Gemini)", r.status_code == 200 and talk.get("state") not in ("", "error"), t,
                f"HTTP {r.status_code}", talk):
        print(json.dumps(talk, ensure_ascii=False, indent=2)[:1500])
        return finish(1)
    show_talk(talk)

    answers = list(args.answer)
    while talk["state"] == "needs_clarification":
        step("Asked instead of guessing", bool(talk.get("clarification_questions")), 0,
             f"{len(talk.get('clarification_questions') or [])} question(s)")
        if not answers:
            print("      No --answer given. Re-run with --answer <audio file or text> to continue.")
            return finish(0)
        r, t = timed(send, client, "/voice/recipe/answer", answers.pop(0))
        talk = r.json()
        if not step("Her answer understood", r.status_code == 200, t, f"HTTP {r.status_code}", talk):
            print(json.dumps(talk, ensure_ascii=False, indent=2)[:1500])
            return finish(1)
        show_talk(talk)

    step("Read-back ready", talk["state"] == "awaiting_confirmation", 0, talk.get("spoken_response", "")[:120])
    if talk.get("readback_url"):
        r, t = timed(client.get, "/voice/recipe/readback")
        ok = r.status_code == 200 and len(r.content) > 1000
        if ok:
            Path("readback.wav").write_bytes(r.content)
        step("Kannada voice (Bulbul)", ok, t, f"saved readback.wav, {len(r.content) // 1024} KB" if ok
             else f"HTTP {r.status_code}")
    else:
        step("Kannada voice (Bulbul)", False, 0, f"no audio; tts_error: {talk.get('tts_error')}")

    if args.no_confirm or talk["state"] != "awaiting_confirmation":
        return finish(0)
    r, t = timed(client.post, "/voice/recipe/confirm")
    body = r.json()
    step("Recipe saved after her yes", r.status_code == 200, t,
         f"version {body.get('version')}, {len(body.get('ingredients', []))} ingredients" if r.status_code == 200
         else json.dumps(body, ensure_ascii=False)[:200], body)
    return finish(0)


def finish(code: int) -> int:
    Path("voice_check_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str),
                                               encoding="utf-8")
    failed = [s["step"] for s in report if not s["ok"]]
    print(f"\n{'ALL PASSED' if not failed else 'FAILED: ' + ', '.join(failed)}. Report: voice_check_report.json")
    return 1 if failed else code


if __name__ == "__main__":
    sys.exit(main())
