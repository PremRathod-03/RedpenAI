"""Local, single-worker RedPen web application."""

import os
import re
from pathlib import Path
from threading import RLock
from time import monotonic
from typing import Literal
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from copy import deepcopy
from .coach import GROQ_MODELS, advise, route
from .activities import fmt, root_entry
from .tutor import Tutor, is_diagnosis_challenge
from .vision import (
    AppleVision,
    Gemini,
    vision_model,
    normalized,
    Reading,
    Step,
    canonical,
    check_decisive_crop,
    corroborate_locations,
)

from .uploads import MAX_BYTES

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
app = FastAPI(title="RedPen AI")
lock = RLock()
sessions = {}
providers = {"apple": AppleVision, "gemini": Gemini}


def provider_name():
    return os.getenv("VISION_PROVIDER", "gemini")


def save(tutor):
    with lock:
        purge()
        while len(sessions) >= 24:
            del sessions[min(sessions, key=lambda k: sessions[k].touched)]
        sessions[tutor.id] = tutor
        return tutor.public()


def purge():
    for key in list(sessions):
        if monotonic() - sessions[key].touched > 3600:
            del sessions[key]


def get(key):
    purge()
    if key not in sessions:
        raise HTTPException(404, "Session expired. Start a new notebook.")
    tutor = sessions[key]
    tutor.touched = monotonic()
    return tutor


@app.get("/api/health")
def health():
    provider = provider_name()
    return dict(
        provider=provider,
        model=vision_model() if provider == "gemini" else "Apple Vision",
        configured=bool(os.getenv("GEMINI_API_KEY") and vision_model())
        if provider == "gemini"
        else (ROOT / ".local/recognize").is_file(),
    )


def read_page(image, page, rotation=0):
    data = image.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File exceeds 32 MB.")
    try:
        result = canonical(data, page)
        if rotation:
            import io
            from PIL import Image

            with Image.open(io.BytesIO(result)) as image:
                out = io.BytesIO()
                image.rotate(-rotation, expand=True).save(out, "JPEG", quality=95)
                result = out.getvalue()
        return result
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


@app.post("/api/preview")
def preview(
    image: UploadFile = File(),
    page: int = Form(1, ge=1, le=10000),
    rotation: int = Form(0, ge=0, le=270, multiple_of=90),
):
    return Response(
        read_page(image, page, rotation),
        media_type="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/analyze")
def upload(
    image: UploadFile = File(),
    language: Literal["en", "hinglish"] = Form("en"),
    page: int = Form(1, ge=1, le=10000),
    rotation: int = Form(0, ge=0, le=270, multiple_of=90),
    chat: bool = Form(False),
):
    started = monotonic()
    data = read_page(image, page, rotation)
    times = {
        "preprocessing_ms": round((monotonic() - started) * 1000),
        "extraction_ms": 0,
        "crop_ms": 0,
        "verification_ms": 0,
    }
    provider = provider_name()
    reader = None

    def finish(tutor):
        calls = getattr(reader, "calls", [])
        if calls:
            times["extraction_ms"] = sum(
                c["ms"] for c in calls if c["stage"] == "extraction"
            )
            times["crop_ms"] = sum(c["ms"] for c in calls if c["stage"] == "crop")
        times["total_ms"] = round((monotonic() - started) * 1000)
        tutor.recognition.update(
            timing=times, calls=calls, latency_ms=times["total_ms"]
        )
        return save(tutor)

    try:
        reader = providers[provider]()
        extraction_start = monotonic()
        reading = reader.extract(data)
        times["extraction_ms"] = round((monotonic() - extraction_start) * 1000)
        corroborate_locations(data, reading)
        check_decisive_crop(reader, data, reading)
    except Exception as e:
        code = getattr(e, "code", None)
        tutor = Tutor(
            Reading(question="", question_uncertain=True, steps=[]),
            data,
            "Manual · reading unavailable",
            language,
        )
        tutor.recognition = {
            "provider": provider,
            "model": vision_model() if provider == "gemini" else "Apple Vision",
            "failure": str(code or type(e).__name__),
            "latency_ms": round((monotonic() - started) * 1000),
        }
        return finish(tutor)
    tutor = Tutor(reading, data, "Live · " + provider, language)
    tutor.recognition = {
        "provider": provider,
        "model": vision_model() if provider == "gemini" else "Apple Vision",
        "latency_ms": round((monotonic() - started) * 1000),
    }
    tutor.initial_reading = reading
    verification_start = monotonic()
    if not chat:
        tutor.begin()
    times["verification_ms"] = round((monotonic() - verification_start) * 1000)
    if (
        tutor.stage in ("uncertain", "unsupported", "empty")
        or reading.question_uncertain
        or any(row.uncertain or row.role == "unclear" for row in reading.steps)
    ):
        tutor.stage = "review"
        tutor.result = {}
    return finish(tutor)


@app.post("/api/practice/{name}")
def practice(name: str, language: Literal["en", "hinglish"] = "en"):
    examples = {
        "square": ["(x+3)^2=49", "x^2+9=49", "x^2=40"],
        "sign": ["-2(y-3)=8", "-2y-6=8", "-2y=14"],
    }
    if name not in examples:
        raise HTTPException(404, "Unknown practice page.")
    q, *lines = examples[name]
    steps = [
        Step(
            text=t,
            box=[
                round((190 + 144 * i) / 480 * 1000),
                80,
                round((258 + 144 * i) / 480 * 1000),
                600,
            ],
        )
        for i, t in enumerate(lines)
    ]
    return save(
        Tutor(
            Reading(question=q, steps=steps),
            (ROOT / "frontend/samples" / f"{name}.jpg").read_bytes(),
            "Practice · supplied transcription",
            language,
        )
    )


class Action(BaseModel):
    session_id: str = Field(max_length=64)
    version: int
    action: str = Field(max_length=32)
    value: str = Field(default="", max_length=160)
    reading: Reading | None = None
    chat: bool = False


@app.post("/api/respond")
def respond(body: Action):
    advice = None
    checked_answer = None
    challenge_updated = False
    if body.action == "ask":
        with lock:
            t = get(body.session_id)
            if body.version != t.version:
                raise HTTPException(409, "Refresh the session.")
            if (
                not body.value.strip()
                or (
                    not t.chat
                    and t.stage
                    in {
                        "review",
                        "empty",
                        "unsupported",
                        "uncertain",
                        "done",
                        "clear",
                        "end",
                    }
                )
                or t.stage == "review"
            ):
                raise HTTPException(422, "Ask about an active problem.")
            snapshot = deepcopy(t)
        turns = snapshot.conversation
        retry = (len(turns) >= 2 and turns[-1].get("source") == "unavailable"
                 and turns[-2]["role"] == "student" and turns[-2]["text"] == body.value)
        if retry:
            del turns[-2:]
        challenge = (
            snapshot.reverify_challenge(body.value)
            if snapshot.chat and is_diagnosis_challenge(body.value)
            else None
        )
        challenge_updated = bool(challenge and challenge.get("diagnosis_updated"))
        advice = advise(snapshot, body.value, challenge=challenge)
        if snapshot.chat:
            intent = advice.get("intent")
            check_value = body.value.strip()
            if advice["source"] == "unavailable" and root_entry(check_value):
                # These open exercises explicitly ask for numbers. Context resolves the
                # reply even when the provider cannot classify it or is unavailable.
                if snapshot.active_activity == "roots":
                    intent = "check_roots"
                elif snapshot.active_activity == "prerequisite":
                    intent = "check_activity"
            # Accept an explicit answer label without trusting model-extracted numbers.
            final_values = re.sub(
                r"^(?:(?:the|my)\s+)?(?:final\s+)?(?:roots?|solutions?|answers?)\s*(?:are|is|:|=)\s*",
                "",
                check_value,
                flags=re.I,
            )
            explicit_final = final_values != check_value and bool(
                root_entry(final_values)
            )
            if advice["source"] == "unavailable" and explicit_final:
                intent = "check_roots"
            if intent == "check_roots":
                if snapshot.active_activity != "roots" and not explicit_final:
                    intent = None
                check_value = final_values
            checked_answer = snapshot.check_chat_answer(intent, check_value)
            if checked_answer:
                advice = advise(
                    snapshot, body.value, checked_answer=checked_answer, challenge=challenge
                )
                if advice["source"] == "unavailable":
                    advice.update(
                        message=checked_answer,
                        source="verified",
                        intervention="question",
                        fallback=True,
                        fallback_reason="verified_answer",
                    )
                else:
                    advice["message"] = f"{checked_answer} {advice['message']}"

            if challenge:
                if advice["source"] == "unavailable":
                    advice.update(
                        message=challenge["fallback_message"],
                        source="verified",
                        intervention="question",
                        fallback=True,
                        fallback_reason="verified_challenge",
                    )
            elif (intent == "diagnosis" and not root_entry(body.value)) or re.search(
                r"\b(?:which|what)\s+(?:notebook\s+)?(?:line|step)\s+(?:is|was|went)\s+(?:wrong|incorrect)\b|\bwhere\s+did\s+i\s+(?:go|gp)\s+wrong\b|\bwhat(?:\s+is|[’\x27]s)\s+wrong\s+(?:in|with)\s+my\s+(?:solution|work)\b",
                body.value,
                re.I,
            ):
                advice["intervention"] = "question"
                visible_line, written = snapshot.visible_error()
                if visible_line:
                    prefix = (
                        f"Pehli galti solution ki line {visible_line} par hai: {written}."
                        if snapshot.language == "hinglish"
                        else f"The first verified mistake is on line {visible_line} of the transcribed solution: {written}."
                    )
                elif snapshot.result.get("status") == "NO_ERROR_IN_SUPPORTED_STEPS":
                    prefix = (
                        "Jin steps ko check kiya, unmein koi galti nahi mili."
                        if snapshot.language == "hinglish"
                        else "I found no mistake in the steps I could verify."
                    )
                else:
                    prefix = (
                        "Main abhi galat line verify nahi kar sakta."
                        if snapshot.language == "hinglish"
                        else "I can’t verify which line is wrong from this reading."
                    )
                if advice["source"] == "unavailable" or (
                    not visible_line and (intent == "diagnosis" or advice.get("activity_intro"))
                ):
                    advice.update(
                        message=prefix,
                        activity_intro=False,
                        source="verified",
                        fallback=True,
                        fallback_reason="verified_diagnosis" if visible_line else "diagnosis_unconfirmed",
                    )
                elif visible_line and (
                    f"line {visible_line}" not in advice["message"].lower()
                    and written.replace(" ", "") not in advice["message"].replace(" ", "")
                ):
                    advice["message"] = f"{prefix} {advice['message']}"

    confirmed = None
    if body.action == "confirm" and body.reading:
        with lock:
            original = get(body.session_id)
            if original.version != body.version or original.stage != "review":
                raise HTTPException(409, "This reading changed. Refresh the session.")
            confirmed = deepcopy(original)
        updated = body.reading.model_copy(deep=True)
        updated.question_uncertain = (
            not updated.question.strip() or "?" in updated.question
        )
        for i, row in enumerate(updated.steps):
            row.box = (
                confirmed.reading.steps[i].box
                if len(updated.steps) == len(confirmed.reading.steps)
                else None
            )
            row.uncertain = (
                row.role == "unclear" or not row.text.strip() or "?" in row.text
            )
        confirmed.initial_reading = confirmed.initial_reading or confirmed.reading
        confirmed.reading = updated
        confirmed.chat = body.chat
        confirmed.begin()
        if confirmed.chat or (
            confirmed.task and confirmed.source.startswith(("Live", "Manual"))
        ):
            advice = advise(
                confirmed,
                "Start the session based on the verification evidence. Invite the learner to think about their work.",
            )
    with lock:
        t = get(body.session_id)
        before = t.stage
        if body.version != t.version:
            raise HTTPException(409, "This step changed. Refresh the session.")
        if confirmed is not None:
            sessions[t.id] = t = confirmed
            t.guidance = advice or {}
            if t.chat and advice:
                t.chat_message(
                    "tutor",
                    advice["message"],
                    "activity" if advice.get("activity_intro") else advice["source"],
                )
        elif body.action == "edit_reading":
            fresh = Tutor(
                t.reading, t.image, t.source, t.language, id=t.id, version=t.version
            )
            fresh.recognition = t.recognition
            fresh.initial_reading = t.initial_reading or t.reading
            sessions[t.id] = t = fresh
        elif body.action == "ask":
            if checked_answer or retry or challenge_updated:
                sessions[t.id] = t = snapshot
            t.guidance = advice
            if t.chat:
                t.chat_message("student", body.value)
                t.chat_message(
                    "tutor",
                    advice["message"],
                    "activity" if advice.get("activity_intro") else advice["source"],
                )
                if advice["source"] in ("groq", "gemini"):
                    if t.stage != "done" and advice["intervention"] not in {"next", "roots", "transfer"}:
                        t.open_activity(advice["intervention"])
            else:
                route(t, advice)
        elif body.action == "reset":
            del sessions[t.id]
            return {"reset": True}
        elif t.chat and body.action == "activity":
            if body.value not in t.available_activities():
                raise HTTPException(422, "Activity unavailable.")
            t.open_activity(body.value)
        else:
            if (
                t.chat
                and body.action != "language"
                and (
                    not t.active_activity
                    or body.action not in ("choose", "roots", "value")
                )
            ):
                raise HTTPException(422, "Choose an active activity.")
            try:
                t.act(body.action, body.value)
            except ValueError as e:
                raise HTTPException(422, str(e)) from e
            if t.chat and body.action in ("choose", "roots"):
                t.chat_message("student", body.value)
                correct = t.stage != before and t.stage != "replay"
                english = (
                    "That checks out."
                    if correct
                    else "That attempt needs another look."
                )
                hinglish = (
                    "Haan, yeh sahi hai." if correct else "Is koshish ko phir dekho."
                )
                t.chat_message(
                    "tutor",
                    t.phrase(t.feedback)
                    or (hinglish if t.language == "hinglish" else english),
                    "verified",
                )
                if correct or t.stage != before:
                    t.active_activity = None
        if body.action not in ("ask", "confirm"):
            t.guidance = {}
        t.events.append(
            dict(
                stage=before,
                action=body.action,
                response=body.value,
                new_stage=t.stage,
                feedback=t.feedback,
                hint=t.guidance.get("message") or t.phrase(t.stage),
                intervention=t.guidance.get("intervention"),
                hypothesis=t.guidance.get("hypothesis"),
                evidence=t.guidance.get("evidence"),
                failure=t.guidance.get("failure"),
                rejection=t.guidance.get("rejection"),
                latency_ms=t.guidance.get("latency_ms"),
                model=t.guidance.get("model"),
                activity_intro=t.guidance.get("activity_intro"),
                fallback=t.guidance.get("fallback"),
                fallback_reason=t.guidance.get("fallback_reason"),
                usage=t.guidance.get("usage"),
                engine=t.guidance.get("engine"),
                agent_executed=t.guidance.get("agent_executed"),
                model_calls=t.guidance.get("model_calls"),
                tool_trace=t.guidance.get("tool_trace"),
                source=(
                    "fallback"
                    if t.guidance.get("source") == "template"
                    else t.guidance.get("source", "template")
                ),
            )
        )
        t.events = t.events[-24:]
        t.version += 1
        return t.public()


@app.get("/api/sessions/{key}")
def session(key: str):
    with lock:
        return get(key).public()


@app.get("/api/sessions/{key}/image")
def image(key: str):
    with lock:
        return Response(
            get(key).image,
            media_type="image/jpeg",
            headers={"Cache-Control": "no-store"},
        )


@app.get("/api/sessions/{key}/evaluation")
def evaluation(key: str):
    if os.getenv("EVALUATOR_MODE", "false").lower() != "true":
        raise HTTPException(404, "Evaluator mode is disabled.")
    with lock:
        t = get(key)
        raw = t.initial_reading or t.reading
        return dict(
            recognition=t.recognition,
            tutor_models=GROQ_MODELS if t.chat else [os.getenv("GEMINI_TUTOR_MODEL")],
            raw=raw.model_dump(),
            confirmed=t.reading.model_dump(),
            normalized=[
                normalized(s)
                for s in [t.reading.question, *(row.text for row in t.reading.steps)]
            ],
            verification=t.result,
            concept=t.task["kind"] if t.task else None,
            difference=fmt(t.task["original"] - t.task["written"]) if t.task else None,
            learning=dict(
                repaired=t.repaired,
                transferred=t.transferred,
                stage=t.stage,
                language=t.language,
            ),
            guidance=t.guidance,
            events=t.events,
            conversation=t.conversation,
        )


@app.get("/api/sessions/{key}/evidence")
def evidence(key: str):
    with lock:
        t = get(key)
        if not t.repaired:
            raise HTTPException(403, "Repair the line first.")
        task = t.task
        return dict(
            rule=task["kind"],
            confirmed_reading=t.reading.model_dump(),
            initial_reading=t.initial_reading.model_dump()
            if t.initial_reading
            else None,
            previous=task["previous"],
            attempt=task["attempt"],
            difference=fmt(task["original"] - task["written"]),
            transitions=t.result["transitions"],
        )


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="frontend")
