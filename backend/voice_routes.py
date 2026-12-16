"""Voice transcription fallback for the chat microphone.

Used when the browser's built-in speech recognition is unavailable (for example Brave, which
blocks the browser speech service, or Firefox). The browser records a short clip and sends it
here. The audio is transcribed in memory and never written to disk or the database.

Provider: any OpenAI-compatible transcription endpoint. Configure with STT_API_KEY, STT_BASE_URL
and optionally STT_MODEL. If those are not set and LLM_BASE_URL points at Groq, the chat key is
reused, since Groq provides Whisper.
"""

import logging
import os
import time
from collections import defaultdict, deque
from typing import Any, Deque, Dict, Optional, Tuple

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from student_auth import get_current_student

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/voice", tags=["Voice"])

MAX_AUDIO_BYTES = 8 * 1024 * 1024  # 8 MB, well above one minute of compressed speech
DEFAULT_STT_MODEL = "whisper-large-v3-turbo"
ALLOWED_LANGUAGES = {"en", "ur"}
TRANSCRIBE_TIMEOUT_SECONDS = 30.0
RATE_LIMIT_MAX = 20
RATE_LIMIT_WINDOW_SECONDS = 60
_hits: Dict[int, Deque[float]] = defaultdict(deque)

# Content type (base, without codec parameters) -> file extension Whisper uses to detect format.
_EXTENSIONS = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/mp4": "m4a",
    "audio/mpeg": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "video/webm": "webm",  # some browsers label audio-only WebM this way
}


def stt_config() -> Optional[Tuple[str, str, str]]:
    """Returns (api_key, base_url, model) or None when transcription is not configured."""
    key = os.getenv("STT_API_KEY", "").strip()
    base = os.getenv("STT_BASE_URL", "").strip()
    if not key or not base:
        llm_base = os.getenv("LLM_BASE_URL", "").strip()
        if "groq.com" in llm_base:
            key = os.getenv("LLM_API_KEY", "").strip()
            base = llm_base
    if not key or not base:
        return None
    model = os.getenv("STT_MODEL", "").strip() or DEFAULT_STT_MODEL
    return key, base.rstrip("/"), model


def _check_rate_limit(student_id: int) -> None:
    now = time.monotonic()
    hits = _hits[student_id]
    while hits and now - hits[0] > RATE_LIMIT_WINDOW_SECONDS:
        hits.popleft()
    if len(hits) >= RATE_LIMIT_MAX:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many voice messages. Please wait a minute and try again.",
        )
    hits.append(now)


def _base_content_type(value: Optional[str]) -> str:
    return (value or "").split(";", 1)[0].strip().lower()


def _make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TRANSCRIBE_TIMEOUT_SECONDS, follow_redirects=False)


@router.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    language: str = Form("en"),
    current: Dict[str, Any] = Depends(get_current_student),
):
    config = stt_config()
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Voice transcription is not configured. Please type your question instead.",
        )
    _check_rate_limit(int(current["student_id"]))

    content_type = _base_content_type(audio.content_type)
    extension = _EXTENSIONS.get(content_type)
    if extension is None:
        raise HTTPException(status_code=415, detail="Unsupported audio format.")

    data = await audio.read(MAX_AUDIO_BYTES + 1)
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="The recording is too long. Please record a shorter message.")
    if len(data) < 500:
        raise HTTPException(status_code=422, detail="The recording was too short.")

    lang = language.strip().lower()[:2]
    api_key, base_url, model = config
    form_fields = {"model": model, "response_format": "json"}
    if lang in ALLOWED_LANGUAGES:
        form_fields["language"] = lang

    try:
        async with _make_client() as client:
            resp = await client.post(
                f"{base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data=form_fields,
                files={"file": (f"recording.{extension}", data, content_type)},
            )
    except httpx.HTTPError as err:
        logger.warning("Transcription request failed: %s", type(err).__name__)
        raise HTTPException(status_code=502, detail="Voice transcription is unavailable right now.")

    if resp.status_code != 200:
        logger.warning("Transcription provider returned HTTP %s", resp.status_code)
        raise HTTPException(status_code=502, detail="Voice transcription is unavailable right now.")

    try:
        text = str(resp.json().get("text", "")).strip()
    except ValueError:
        raise HTTPException(status_code=502, detail="Voice transcription is unavailable right now.")

    # Audio is discarded here: it lived only in memory for this request.
    return {"text": text[:1500]}
