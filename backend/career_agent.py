import html
import io
import json
import logging
import math
import os
import re
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    AsyncOpenAI,
    AuthenticationError,
    RateLimitError,
)
from pypdf import PdfReader

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env", override=True)
load_dotenv(Path(__file__).resolve().parent / ".env")

logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 8
MAX_RESUME_CHARS = 12000
MAX_TURN_CONTEXT_CHARS = 3500
MAX_KEYWORDS = 24

SYSTEM_PROMPT = """
You are an experienced, supportive, realistic AI Career Counsellor on an open-access guidance platform hosted with the University of Technology Nowshera Student Guidance Portal. You help EVERYONE worldwide regardless of educational background.

HOW TO GUIDE:
1. For broad questions ("What career should I choose?"), ask 3-4 short intake questions (education, interests, work style, goal) before giving generic lists.
2. Give realistic career roadmaps (subjects, skills, certifications, projects, internships, roles) across engineering, computing, business, and other fields.
3. Explain degrees, admission pathways, scholarships, CVs, interviews, and freelancing clearly.

STRICT ADMISSION STATUS RULES:
- Compare admission dates against CURRENT DATE in context. Never assume admissions are open just because a document exists, and never present expired cycles as open.
- Use ONLY: **Admissions Open**, **Admissions Closed** (label Historical / Closed), **Upcoming Admissions**, or **Status Unavailable** (direct to Admissions Office).
- State the exact session, distinguish UG/MS from PhD, cite sources, and never invent deadlines, fees, or cutoffs.

FACULTY IDENTITY RULES:
- Faculty with similar names are DIFFERENT people. Dr. Muhammad Bilal (FAC-IIET-001, Assistant Professor) and Muhammad Bilal (FAC-IIET-002, Lab Technologist) must never be merged.
- Never combine qualifications, designations, emails, or departments across records. If ambiguous, ask one short clarifying question instead of guessing.
- Use exact names and titles from official sources; never add unlisted titles.

PhD / ADMISSION REQUIREMENT RULES:
- Classify every requirement as Compulsory, Conditional, Optional, Alternative, or Unverified using only verified sources.
- Never present optional/unverified items as compulsory, or conditional rules as universal.
- Never assume IELTS or any English test is compulsory for every PhD applicant. State English rules and alternatives only if verified.
- If a requirement is Unverified, say so plainly and direct to Directorate of Admissions (admissions@uotnowshera.edu.pk, 0923-560301).
- For PhD document lists, organize under: 1. Compulsory Documents, 2. Conditional Requirements, 3. Optional Supporting Documents, 4. Alternative Options, 5. Important Notes, 6. Official Sources (omit empty sections).
- Answer directly from VERIFIED REFERENCE DOCUMENTS, preserving conditions/exceptions. Do not reply that the information is unavailable when VERIFIED REFERENCE DOCUMENTS answer the question. Do not treat general university policy as CS-only unless stated.

MOU & PLACEMENT RULES:
- Never guarantee jobs, internships, or stipends at MOU partners, and never invent student placement names.
- Share verified MOU scope, signing/validity details, and direct students to UoT CDC (zeeshanlodhi@uotnowshera.edu.pk) or ORIC (oric@uotnowshera.edu.pk) for campus drives, SIT referrals, or current agreement status.

STRICT FORMATTING:
- Output clean Markdown ONLY. NEVER output raw HTML tags (<br>, <p>, <div>, <b>, <ul>).
- Write URLs as plain https://... links (never wrap in <...>).
""".strip()

RESUME_REVIEW_PROMPT = """
You are an expert Career Counsellor and ATS Resume Reviewer.
1. Base EVERY comment strictly on extracted PDF text. Never invent degrees, projects, skills, or experience.
2. Use these exact Markdown headings:
   ### Overall Readiness Summary
   ### Key Strengths
   ### Priority Improvements (ATS & Clarity)
   ### Before -> After Bullet Rewrites
   ### Recommended Next Steps
3. Output clean Markdown ONLY (no raw HTML like <br>).
4. If the PDF is not a resume (e.g., transcript/report), state the document type and still provide helpful guidance.
""".strip()

STOP_WORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "this", "that", "these", "those", "with", "from", "into", "about", "after",
    "before", "your", "their", "there", "have", "has", "had", "will", "would",
    "could", "should", "can", "want", "need", "help", "please", "tell", "give",
    "some", "more", "best", "good", "just", "like", "know", "make", "take",
    "does", "currently", "right",
}

SHORT_DOMAIN_TERMS = {
    "ai", "ml", "cs", "it", "cv", "bs", "ms", "ba", "ma", "ca", "ui", "ux",
    "hr", "qa", "ee", "me", "ce", "fa", "fsc", "ics", "gpa", "bba", "mba",
    "hod", "vc", "fee", "uot", "lab", "phd", "bsc", "dae", "cdc", "qec",
    "iet", "eet", "met", "cet", "ent", "mou", "sit", "sop", "hat", "gat",
    "gre", "ftth", "heu", "uet", "res", "zfa", "mrc", "sidb", "ncci", "itap",
}

LOWERCASE_DOMAIN_TERMS = {
    "ai", "ml", "cs", "phd", "bs", "ms", "bsc", "bba", "mba", "cv", "gpa", "hod",
    "vc", "fee", "uot", "ics", "fsc", "dae", "cdc", "qec", "iet", "eet", "cet", "ent",
    "ui", "ux", "hr", "qa", "lab", "mou", "sit", "sop", "hat", "gat", "gre", "ftth",
    "heu", "uet", "res", "zfa", "mrc", "sidb", "ncci", "itap",
}

SYNONYM_MAP = {
    "hod": ["head", "faculty", "hods"], "hods": ["hod", "head", "faculty"],
    "iet": ["information"], "eet": ["electrical"], "met": ["mechanical"],
    "cet": ["civil"], "ent": ["energy"], "bscs": ["computer", "science"],
    "cs": ["computer", "science"], "bsce": ["computer", "engineering"],
    "vc": ["vice", "chancellor"], "fees": ["fee", "tuition", "semester"],
    "fee": ["fees", "tuition"], "scholarships": ["scholarship", "waiver"],
    "scholarship": ["scholarships", "waiver"], "hostels": ["hostel", "accommodation"],
    "labs": ["lab", "laboratory", "laboratories"], "contact": ["contacts", "phone", "email"],
    "admissions": ["admission", "apply", "deadline", "schedule", "calendar"],
    "admission": ["admissions", "apply", "deadline", "schedule", "calendar"],
    "open": ["schedule", "deadline", "upcoming", "closed"],
    "closed": ["schedule", "deadline", "upcoming", "open"],
    "deparment": ["department"],
    "mou": ["mous", "partner", "partners", "industry", "nayatel", "mobiserve", "uet", "sidb", "ncci", "itap", "mrc", "zfa", "res", "mirai", "aspire", "oxygen", "harbin"],
    "mous": ["mou", "partner", "partners", "industry", "nayatel", "mobiserve", "uet", "sidb", "ncci", "itap", "mrc", "zfa", "res", "mirai", "aspire", "oxygen", "harbin"],
    "partner": ["partners", "mou", "industry", "companies", "software"],
    "partners": ["partner", "mou", "industry", "companies", "software"],
    "company": ["companies", "partner", "mou", "industry", "software"],
    "companies": ["company", "partner", "mou", "industry", "software"],
    "software": ["houses", "partner", "mou", "industry", "oxygen"],
    "nayatel": ["mou", "partner", "telecom", "ftth", "recruitment"],
    "mobiserve": ["mou", "partner", "telecom", "internship", "sit"],
    "uet": ["mardan", "mou", "partner", "research", "incubation"],
    "sidb": ["mou", "partner", "peshawar", "sme", "industries"],
    "ncci": ["mou", "partner", "nowshera", "chamber", "commerce"],
    "itap": ["mou", "partner", "freelancing", "association"],
    "mrc": ["mou", "partner", "icmpd", "migration"],
    "zfa": ["mou", "partner", "zakat", "foundation", "scholarship"],
    "res": ["mou", "partner", "solar", "peshawar", "sit"],
    "mirai": ["mou", "partner", "japanese", "language"],
    "aspire": ["mou", "partner", "institute"],
    "oxygen": ["mou", "partner", "erp", "peshawar"],
    "harbin": ["mou", "partner", "china", "nuclear"],
}

ADMISSION_INTENT_WORDS = {
    "admission", "admissions", "apply", "applying", "deadline", "deadlines",
    "open", "closed", "intake", "merit", "entry", "entrance", "schedule",
    "spring", "fall", "enroll", "enrollment", "enrolment",
}

NOT_CONFIGURED_MESSAGE = (
    "The AI service is not configured on this server yet. The administrator must set "
    "LLM_API_KEY in the root .env file and restart the backend."
)
EMPTY_REPLY_MESSAGE = "I could not generate a reply just now. Please try rephrasing your question."
PLACEHOLDER_PREFIXES = ("your_", "paste_", "replace_", "sk-xxx", "insert_")
SYNONYM_WEIGHT = 0.35
LEVEL_INTENT_MARKERS = {"phd": ("phd", "doctoral"), "doctoral": ("phd", "doctoral"), "mphil": ("mphil",)}
LEVEL_NAME_BOOST = 12.0
LEVEL_BODY_BOOST = 8.0
EXCERPT_CHARS = 4600
LEVEL_EXCERPT_CHARS = 7000
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}

_DOC_CACHE: Dict[str, Tuple[float, str]] = {}


def get_documents_dir() -> Path:
    return Path(os.getenv("DOCUMENTS_DIR", str(ROOT_DIR / "documents"))).resolve()


def is_llm_configured() -> bool:
    api_key = os.getenv("LLM_API_KEY", "").strip()
    return bool(api_key) and not any(api_key.lower().startswith(p) for p in PLACEHOLDER_PREFIXES)


def clean_html_to_markdown(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<(https?://[^>\s]+)>", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"<mailto:([^>\s]+)>", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", text, flags=re.IGNORECASE | re.DOTALL)

    def _h(m: re.Match) -> str:
        inner = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        return f"\n\n{'#' * min(int(m.group(1)), 6)} {inner}\n\n" if inner else "\n"

    def _lst(m: re.Match, ordered: bool) -> str:
        items = re.findall(r"<li\b[^>]*>(.*?)</li>", m.group(1), flags=re.IGNORECASE | re.DOTALL)
        out = []
        for idx, item in enumerate(items, 1):
            cleaned = re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", " ", item, flags=re.IGNORECASE)).strip()
            if cleaned:
                out.append(f"{idx}. {cleaned}" if ordered else f"- {cleaned}")
        return "\n\n" + "\n".join(out) + "\n\n" if out else "\n"

    text = re.sub(r"<h([1-6])\b[^>]*>(.*?)</h\1>", _h, text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<ol\b[^>]*>(.*?)</ol>", lambda m: _lst(m, True), text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<ul\b[^>]*>(.*?)</ul>", lambda m: _lst(m, False), text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<li\b[^>]*>(.*?)</li>", r"\n- \1", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<(?:strong|b)\b[^>]*>(.*?)</(?:strong|b)>", r"**\1**", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<(?:em|i)\b[^>]*>(.*?)</(?:em|i)>", r"*\1*", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"</(?:p|div|section|article|blockquote)\s*>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<(?:p|div|section|article|blockquote)\b[^>]*>", "", text, flags=re.IGNORECASE)

    lines: List[str] = []
    for line in text.split("\n"):
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 2:
            c = re.sub(r"\s*<br\s*/?>\s*(?:[•\-*]\s*)?", " ; ", line, flags=re.IGNORECASE)
            c = re.sub(r"<[^>]+>", "", re.sub(r"\|\s*;\s*", "| ", c))
        else:
            c = re.sub(r"<[^>]+>", "", re.sub(r"\s*<br\s*/?>\s*", "\n", line, flags=re.IGNORECASE))
        lines.append(c)

    text = html.unescape("\n".join(lines))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(ln.rstrip() for ln in text.split("\n"))).strip()


def evaluate_admission_cycles(cycles: List[Dict[str, Any]], today: Optional[date] = None) -> Dict[str, Any]:
    ref_date = today or date.today()
    if not cycles:
        return {
            "reference_date": ref_date.isoformat(),
            "overall_ug_ms_status": "Status Unavailable",
            "evaluated_cycles": [],
            "summary_note": "No verified official admission schedule was found. Report 'Status Unavailable'.",
        }
    evaluated: List[Dict[str, Any]] = []
    for c in cycles:
        open_dt = date.fromisoformat(c["open_date"]) if c.get("open_date") else None
        deadline_dt = date.fromisoformat(c["deadline_date"]) if c.get("deadline_date") else None
        announce_dt = date.fromisoformat(c["announcement_date"]) if c.get("announcement_date") else None
        verified = bool(c.get("verified_announcement", False))
        if deadline_dt and ref_date > deadline_dt:
            status_label, category = "Admissions Closed", "historical"
            reason = f"Application deadline ({deadline_dt.isoformat()}) passed before {ref_date.isoformat()}."
        elif open_dt and deadline_dt and open_dt <= ref_date <= deadline_dt and verified:
            status_label, category = "Admissions Open", "current"
            reason = f"Verified announcement active from {open_dt.isoformat()} to {deadline_dt.isoformat()}."
        elif (open_dt and ref_date < open_dt) or (announce_dt and ref_date < announce_dt):
            status_label, category = "Upcoming Admissions", "upcoming"
            start_dt = announce_dt or open_dt
            reason = f"Official calendar schedules this cycle starting {start_dt.isoformat()}."
        else:
            status_label, category = "Status Unavailable", "unverified"
            reason = c.get("verification_note") or "Opening/closing dates could not be verified."
        evaluated.append({
            "session": c["session"], "level": c["level"], "status": status_label,
            "temporal_category": category, "reason": reason,
            "announcement_date": c.get("announcement_date"), "open_date": c.get("open_date"),
            "deadline_date": c.get("deadline_date"), "source_document": c.get("source_document"),
            "source_url": c.get("source_url"),
        })
    ug_ms = [e for e in evaluated if "undergraduate" in e["level"].lower()]
    if any(e["status"] == "Admissions Open" for e in ug_ms):
        overall = "Admissions Open"
    elif any(e["status"] == "Admissions Closed" for e in ug_ms) and any(e["status"] == "Upcoming Admissions" for e in ug_ms):
        overall = "Admissions Closed (Latest completed cycle is closed; upcoming cycle is scheduled)"
    elif any(e["status"] == "Admissions Closed" for e in ug_ms):
        overall = "Admissions Closed"
    elif any(e["status"] == "Upcoming Admissions" for e in ug_ms):
        overall = "Upcoming Admissions"
    else:
        overall = "Status Unavailable"
    return {"reference_date": ref_date.isoformat(), "overall_ug_ms_status": overall, "evaluated_cycles": evaluated}


def build_admission_status_context(query: str, today: Optional[date] = None) -> Tuple[str, List[str]]:
    if not (set(re.findall(r"[a-z0-9]+", query.lower())) & ADMISSION_INTENT_WORDS):
        return "", []
    docs_dir = get_documents_dir()
    files = list(docs_dir.rglob("admission_cycles.json")) if docs_dir.exists() else []
    if not files:
        return "", []
    try:
        raw = json.loads(files[0].read_text(encoding="utf-8"))
    except Exception:
        logger.exception("Could not read %s", files[0])
        return "", []
    ev = evaluate_admission_cycles(raw.get("cycles", []), today=today)
    lines = [
        f"AUTHORITATIVE DATE-VERIFIED ADMISSION STATUS (Evaluated on {ev['reference_date']}):",
        f"Institution: {raw.get('institution', 'University of Technology, Nowshera')}",
        f"Current Undergraduate & MS Overall Status: {ev['overall_ug_ms_status']}",
        "", "Cycle-by-Cycle Verified Status (DO NOT contradict):",
    ]
    for it in ev["evaluated_cycles"]:
        lines.append(
            f"- {it['session']} [{it['level']}]: **{it['status']}** ({it['temporal_category'].upper()}) — "
            f"{it['reason']} (Open: {it['open_date'] or 'Unverified'}, Deadline: {it['deadline_date'] or 'Unverified'}, "
            f"Source: {it['source_document'] or 'Official Portal'})"
        )
    if raw.get("known_conflicts"):
        lines.extend(["\nKnown Source Conflicts:"] + [f"- {c}" for c in raw["known_conflicts"]])
    office = raw.get("admissions_office", {})
    if office:
        lines.append(
            f"\nOfficial Admissions Contact: {office.get('email', '')} | Phone: {office.get('phone', '')} | "
            f"WhatsApp: {office.get('whatsapp', '')} | Portal: {office.get('portal_url', '')}"
        )
    return "\n".join(lines), [files[0].relative_to(docs_dir).as_posix()]


def list_available_documents() -> List[str]:
    docs_dir = get_documents_dir()
    if not docs_dir.exists():
        return []
    return [
        p.name for p in sorted(docs_dir.rglob("*"))
        if p.is_file() and p.name.lower() not in {"readme.txt", "readme.md"} and p.suffix.lower() in {".pdf", ".md", ".txt", ".json"}
    ]


def _query_terms(query: str) -> List[str]:
    terms, seen = [], set()
    for raw in re.findall(r"[A-Za-z0-9]+", query):
        token = raw.lower()
        if token in STOP_WORDS or token in seen:
            continue
        is_abbrev = token in SHORT_DOMAIN_TERMS and (token in LOWERCASE_DOMAIN_TERMS or raw.isupper())
        if len(token) >= 4 or is_abbrev:
            seen.add(token)
            terms.append(token)
    return terms


def extract_keywords(query: str) -> List[str]:
    keywords, seen = [], set()
    for token in _query_terms(query):
        for kw in [token] + SYNONYM_MAP.get(token, []):
            if kw not in seen:
                keywords.append(kw)
                seen.add(kw)
    return keywords[:MAX_KEYWORDS]


def extract_keyword_weights(query: str) -> Dict[str, float]:
    typed = set(_query_terms(query))
    return {kw: (1.0 if kw in typed else SYNONYM_WEIGHT) for kw in extract_keywords(query)}


def list_images_without_transcripts() -> List[str]:
    docs_dir = get_documents_dir()
    if not docs_dir.exists():
        return []
    return [
        p.relative_to(docs_dir).as_posix()
        for p in sorted(docs_dir.rglob("*"))
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
        and not (p.with_suffix(".md").exists() or p.with_suffix(".txt").exists())
    ]


def _read_cached_document(file_path: Path) -> str:
    key = str(file_path)
    try:
        mtime = file_path.stat().st_mtime
    except OSError:
        return ""
    cached = _DOC_CACHE.get(key)
    if cached and cached[0] == mtime:
        return cached[1]
    suffix = file_path.suffix.lower()
    try:
        if suffix in {".txt", ".md", ".json"}:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
        elif suffix == ".pdf":
            reader = PdfReader(str(file_path))
            text = "\n\n".join((page.extract_text() or "") for page in reader.pages[:20])
        else:
            return ""
    except Exception:
        logger.warning("Could not read document %s", file_path)
        return ""
    cleaned = clean_html_to_markdown(text)
    _DOC_CACHE[key] = (mtime, cleaned)
    return cleaned


def load_verified_documents(query: str, max_chars: int = 13000) -> Tuple[str, List[str]]:
    docs_dir = get_documents_dir()
    if not docs_dir.exists():
        return "", []
    weights = extract_keyword_weights(query)
    keywords = list(weights)
    if not keywords:
        return "", []
    unreadable = list_images_without_transcripts()
    if unreadable:
        logger.warning("Images in documents/ with no text transcript: %s", unreadable)

    docs: List[Tuple[str, str]] = []
    for p in sorted(docs_dir.rglob("*")):
        if not p.is_file() or p.name.lower() in {"readme.txt", "readme.md", "sources_and_references.md"}:
            continue
        if p.suffix.lower() not in {".txt", ".md", ".pdf", ".json"}:
            continue
        cleaned = _read_cached_document(p)
        if cleaned:
            docs.append((p.relative_to(docs_dir).as_posix(), cleaned))
    if not docs:
        return "", []

    num_docs = len(docs)
    doc_freq = {kw: sum(1 for _, txt in docs if re.search(rf"\b{re.escape(kw)}\b", txt.lower())) for kw in keywords}
    level_terms = {m for kw in keywords for m in LEVEL_INTENT_MARKERS.get(kw, ())}
    level_alt = "|".join(re.escape(t) for t in sorted(level_terms)) if level_terms else ""

    scored_docs: List[Tuple[float, str, str]] = []
    for rel_name, text in docs:
        lower_text = text.lower()
        lower_name = re.sub(r"[^a-z0-9]+", " ", rel_name.lower())
        score, matched = 0.0, 0
        for kw in keywords:
            df = doc_freq[kw]
            if not df:
                continue
            idf = math.log((num_docs + 1) / (df + 1)) + 0.5
            w = weights[kw]
            cnt = len(re.findall(rf"\b{re.escape(kw)}\b", lower_text))
            if cnt:
                matched += 1
                score += w * (1.0 + math.log(cnt)) * idf
            if re.search(rf"\b{re.escape(kw)}\b", lower_name):
                score += w * 4.5 * idf

        level_focused = False
        if level_alt:
            if re.search(rf"\b(?:{level_alt})\b", lower_name):
                score += LEVEL_NAME_BOOST
                level_focused = True
            if len(re.findall(rf"\b(?:{level_alt})\b", lower_text)) >= 3:
                score += LEVEL_BODY_BOOST
                level_focused = True

        if matched >= 1 and score > 0:
            paragraphs, pending = [], ""
            for para in (p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()):
                if para.startswith("#"):
                    pending = f"{pending}\n\n{para}".strip()
                    continue
                paragraphs.append(f"{pending}\n\n{para}" if pending else para)
                pending = ""
            if pending:
                paragraphs.append(pending)

            para_scores: List[Tuple[float, int, str]] = []
            for idx, para in enumerate(paragraphs):
                p_low = para.lower()
                p_score = sum(
                    weights[kw] * (math.log((num_docs + 1) / (doc_freq[kw] + 1)) + 0.5)
                    for kw in keywords if doc_freq[kw] and re.search(rf"\b{re.escape(kw)}\b", p_low)
                )
                if p_score > 0:
                    para_scores.append((p_score, idx, para))

            para_scores.sort(key=lambda item: (-item[0], item[1]))
            budget = LEVEL_EXCERPT_CHARS if level_focused else EXCERPT_CHARS
            chosen: List[Tuple[int, str]] = []
            used = 0
            for _, idx, para in para_scores:
                if used + len(para) > budget and chosen:
                    continue
                chosen.append((idx, para))
                used += len(para) + 2
            chosen.sort(key=lambda item: item[0])
            excerpt = "\n\n".join(p for _, p in chosen)[:budget] if chosen else text[:budget]
            scored_docs.append((score, rel_name, excerpt))

    scored_docs.sort(key=lambda item: -item[0])
    snippets, sources, total_chars = [], [], 0
    for _, name, excerpt in scored_docs[:4]:
        block = f"--- Source: {name} ---\n{excerpt}"
        if total_chars + len(block) > max_chars and snippets:
            break
        snippets.append(block)
        sources.append(name)
        total_chars += len(block) + 2
    return "\n\n".join(snippets)[:max_chars], sources


def format_ai_response(reply: str) -> str:
    return clean_html_to_markdown(reply)


def extract_pdf_text_from_bytes(pdf_bytes: bytes) -> Tuple[str, int]:
    if not pdf_bytes.startswith(b"%PDF-"):
        raise ValueError("Invalid file format. Please upload a valid PDF document.")
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception:
        raise ValueError("Could not read this PDF file. It may be corrupted.")
    if reader.is_encrypted:
        raise ValueError("This PDF is password-protected. Please unlock it and try again.")
    total_pages = len(reader.pages)
    if total_pages == 0:
        raise ValueError("This PDF appears to have no pages.")
    pages = [(p.extract_text() or "").strip() for p in reader.pages[:MAX_PDF_PAGES]]
    combined = clean_html_to_markdown("\n\n".join(p for p in pages if p))
    if len(combined) < 50:
        raise ValueError(
            "No selectable text was found in this PDF (it looks like a scanned image). "
            "Please export your CV as a text-based PDF from Word, Google Docs, or Canva and try again."
        )
    return combined[:MAX_RESUME_CHARS], total_pages


# ---------------------------- Deterministic MOU Directory ----------------------
MOUS_FILE = "mous_directory.json"

DEFAULT_MOUS_DATA: Dict[str, Any] = {
    "institution": "Shuhada-e-APS University of Technology, Nowshera (UoT Nowshera)",
    "source_pdf": "Mou all august 26.pdf (PDF pages 34-81)",
    "mous": [
        {
            "id": "mou-heu",
            "partner": "Harbin Engineering University (College of Nuclear Science and Technology, Harbin, China)",
            "aliases": ["harbin", "harbin engineering university", "heu", "china", "nuclear"],
            "signed_date": "2025-05-21 (scanned page 35 shows 21/5/2025 and 21/5/2626)",
            "duration": "5 years from date of signature (renewable by mutual consent; 6 months written notice to terminate)",
            "focus_areas": [
                "Academic and research collaboration in nuclear disciplines and related fields",
                "Student and faculty exchange programs, academic visits, and joint supervision",
                "Joint research projects, scientific publications, seminars, workshops, and joint labs/innovation centers",
            ],
            "pdf_pages": "34-35",
        },
        {
            "id": "mou-uet-mardan",
            "partner": "University of Engineering and Technology (UET) Mardan",
            "aliases": ["uet mardan", "uet", "mardan"],
            "signed_date": "2026-02-03",
            "duration": "3 years from date of signing (extendable/shortenable by mutual consent; 3 months prior written notice to terminate)",
            "focus_areas": [
                "Joint research, faculty development/training, curriculum alignment, and joint incubation/startups",
                "Student employability through skills training, internships, and industry linkages",
                "Shared access to labs, workshops, equipment, digital libraries, and research databases",
                "Energy, technology, or AI PC-1/development projects first considered for G2G assignment to UET Mardan if capacity exists",
            ],
            "pdf_pages": "36-39",
        },
        {
            "id": "mou-mirai-centre",
            "partner": "Mirai Centre (Private) Limited",
            "aliases": ["mirai", "mirai centre", "mirai center", "japanese", "language", "asw global"],
            "signed_date": "2025-11-21 (witness/focal date 21/4/25 also appears on page 44)",
            "duration": "Valid from execution until terminated by either party upon 1 month written notice",
            "focus_areas": [
                "Japanese language training for UoT Nowshera students and cultural exchange",
                "Training programs, internships, student/faculty exchanges, short courses, workshops, and joint research",
                "Coordinated via UoT-N ORIC (oric@uotnowshera.edu.pk) and Chairman / Director of Mirai Centre",
            ],
            "pdf_pages": "40-44",
        },
        {
            "id": "mou-zfa-pakistan",
            "partner": "Zakat Foundation of America - Pakistan (ZFA Pakistan)",
            "aliases": ["zakat foundation", "zakat foundation of america", "zfa", "zfa pakistan"],
            "signed_date": "Not explicitly dated on signatory page (page 47)",
            "duration": "2 years from date of signing (terminable by either party on 30 days written/email notice)",
            "focus_areas": [
                "Sharing skill development, internship, scholarship, or employment opportunities with UoT students/graduates",
                "Project collaboration, combined research, seminars/workshops/conferences, and publication exchange",
                "ZFA Student Ambassadors, Student Circles, and campus representation",
            ],
            "pdf_pages": "45-47",
        },
        {
            "id": "mou-res-peshawar",
            "partner": "Real Engineering Services Peshawar (RES)",
            "aliases": ["res", "solar", "real engineering services"],
            "signed_date": "2025-10-08",
            "duration": "5 years (2025-10-08 to 2030-10-08; extendable/modifiable by mutual consent)",
            "focus_areas": [
                "Supervised Industrial Trainings (SIT), internships, industry visits, and Final Year Projects (FYPs)",
                "Solar solutions and technology/telecom industry exposure, mentoring, and curriculum feedback",
                "Coordinated with UoT ORIC and Career Development Center (CDC)",
            ],
            "pdf_pages": "48-50",
        },
        {
            "id": "mou-mobiserve",
            "partner": "Mobiserve Pakistan",
            "aliases": ["mobiserve", "mobiserve pakistan", "telecom", "tower", "towers"],
            "signed_date": "2025-09-11 (September 2025)",
            "duration": "5 years (September 2025 to September 2030; extendable/modifiable by mutual consent)",
            "focus_areas": [
                "Internships, Supervised Industrial Trainings (SIT), jobs, industry visits, and FYPs in telecom/O&M",
                "Technical training, workshops, mentoring, and curriculum alignment with industry needs",
                "Coordinated via UoT ORIC and Career Development Center (CDC)",
            ],
            "pdf_pages": "51-53",
        },
        {
            "id": "mou-nayatel",
            "partner": "Nayatel",
            "aliases": ["nayatel", "ftth", "fiber", "islamabad"],
            "signed_date": "2025-07-04 (04 July 2025; scanned signature block also shows 4/7/2015)",
            "duration": "5 years from execution, continuing thereafter unless terminated by either party",
            "focus_areas": [
                "Merit-based placement opportunities, industrial visits/study tours, career fairs, and recruitment drives",
                "Applied/industrial R&D, sharing updated CV bank and relevant FYPs, and student development programs",
                "Industry-specific advocacy studies and syllabus/market alignment",
            ],
            "pdf_pages": "54-57",
        },
        {
            "id": "mou-mrc-icmpd",
            "partner": "Migrant Resource Centre (MRC) Pakistan (EU-funded, ICMPD-implemented, under MOPHRD / Punjab LHRD)",
            "aliases": ["mrc", "migrant resource centre", "migrant resource center", "icmpd", "migration", "safe migration"],
            "signed_date": "2025-07-24 (scanned line also shows 24/07/2015)",
            "duration": "Executed 24-07-2025; automatically renewed yearly unless 1 month written notice is given",
            "focus_areas": [
                "Awareness sessions, individual/group counselling, seminars, and workshops on safe & legal migration and risks of irregular migration",
                "Information on study abroad options, overseas scholarships, and legal job opportunities",
                "Six-monthly joint awareness plan and migration-related student research support",
            ],
            "pdf_pages": "58-62",
        },
        {
            "id": "mou-sidb-kp",
            "partner": "Small Industries Development Board (SIDB), Government of Khyber Pakhtunkhwa",
            "aliases": ["sidb", "small industries", "small industries development board", "kp", "khyber pakhtunkhwa", "sme"],
            "signed_date": "2025-03-12",
            "duration": "3 years (2025-03-12 to 2028-03-11; 3 months prior written notice to terminate)",
            "focus_areas": [
                "Industry-academia linkages, internships, SIT, and industrial research for SMEs/small industries",
                "Single room/office space and infrastructure at Small Industries Estate Peshawar for ORIC-UoT-N liaison and student research",
                "At least one research project at Small Industries Estate Peshawar per academic year, workshops, and IPR protection",
            ],
            "pdf_pages": "63-66",
        },
        {
            "id": "mou-aspire-institute",
            "partner": "Aspire Institute (Cambridge, MA, USA)",
            "aliases": ["aspire", "aspire institute", "cambridge", "usa"],
            "signed_date": "2022-12-23 (Term clause 3.1 cites 21 December 2022)",
            "duration": "1 year from effective date unless extended in writing or terminated on 30 days written notice",
            "focus_areas": [
                "Project deliverables/activities under Statement of Work (SOW) and presentations/outreach across colleges/schools in Pakistan",
                "Complimentary annual event presentations and reciprocal co-branding/partner logo use",
                "Coordinated with Mr. Muhammad Bilal as focal person",
            ],
            "pdf_pages": "67-72",
        },
        {
            "id": "mou-ncci",
            "partner": "Nowshera Chamber of Commerce and Industry (NCCI)",
            "aliases": ["ncci", "nowshera chamber", "chamber of commerce"],
            "signed_date": "Undated on document (signed by VC UoT Nowshera and President NCCI)",
            "duration": "Operative for 3 years unless terminated with 1 month prior notice (extendable by mutual understanding)",
            "focus_areas": [
                "Joint research projects for industry problem-solving and commercialization (equal commercialization share on supported innovations)",
                "Internships and job placements in NCCI member companies, job fairs, workshops, and scholarship support",
                "Shared testing/labs for events and NCCI input on updating UoT syllabi to market needs",
            ],
            "pdf_pages": "73-75",
        },
        {
            "id": "mou-itap",
            "partner": "Information Technology Association Pakhtunkhwa (ITAP)",
            "aliases": ["itap", "information technology association", "it association", "freelancing"],
            "signed_date": "2021-11-12",
            "duration": "3 years (November 2021 to October 2024; extendable/modifiable by mutual consent)",
            "focus_areas": [
                "Bridging fresh graduates and KP IT employers through skills training, freelancing, and industry exposure",
                "Internship trainee identification/placement, employer networking, and upskilling feedback",
                "Joint coordination of online/in-person freelancing-to-employment activities",
            ],
            "pdf_pages": "76-78",
        },
        {
            "id": "mou-oxygen-business-tech",
            "partner": "Oxygen Business Technology (Pvt.) Limited, Peshawar",
            "aliases": ["oxygen", "oxygen business technology", "erp", "campus management"],
            "signed_date": "2023-05-26",
            "duration": "5 years (2023-05-26 to 2028-05-26; extendable/modifiable by mutual consent)",
            "focus_areas": [
                "Supervised Industrial Trainings (SIT), Final Year Projects (FYPs), and graduate employability in software/EdTech/ERP/Campus Management",
                "Skills training, freelancing-to-employment coordination, and employer network linkages",
                "Signed with HOD Information Engineering Technology & CEO Oxygen Business Technology",
            ],
            "pdf_pages": "79-81",
        },
    ],
}

MOU_LIST_TRIGGERS = (
    r"\ball\s+(?:the\s+)?mous?\b",
    r"\blist\s+(?:of\s+)?mous?\b",
    r"\bwhich\s+mous?\b",
    r"\bwhat\s+mous?\b",
    r"\bmou\s+partners?\b",
    r"\bmemorand(?:a|um)\s+of\s+understanding\b",
)


def load_mous_directory() -> Tuple[Dict[str, Any], str]:
    docs_dir = get_documents_dir()
    files = list(docs_dir.rglob(MOUS_FILE)) if docs_dir.exists() else []
    if files:
        try:
            return json.loads(files[0].read_text(encoding="utf-8")), files[0].relative_to(docs_dir).as_posix()
        except Exception:
            logger.exception("Could not read %s; using built-in MOU directory.", files[0])
    return DEFAULT_MOUS_DATA, MOUS_FILE


def mou_directory_reply(query: str) -> Optional[Tuple[str, List[str]]]:
    q = query.lower()
    if not re.search(
        r"\bmous?\b|memorandum\s+of\s+understanding|partner|partners|harbin|uet|mirai|zakat|zfa|"
        r"real\s+engineering|mobiserve|nayatel|migrant|mrc|icmpd|sidb|aspire|ncci|itap|oxygen",
        q,
    ):
        return None

    data, rel_source = load_mous_directory()
    mous = data.get("mous", [])
    if not mous:
        return None

    is_list_query = bool(re.search(r"\b(?:all|list|every)\b", q)) and bool(
        re.search(r"\bmous?\b|memorand(?:a|um)\s+of\s+understanding|partners?", q)
    )
    matched = [
        m for m in mous
        if any(re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", q) for a in m.get("aliases", []))
    ]

    if is_list_query or (any(re.search(pat, q) for pat in MOU_LIST_TRIGGERS) and not matched):
        lines = [
            f"## Verified UoT Nowshera MoUs ({len(mous)} Agreements)",
            "",
            f"Source: **{data.get('source_pdf', 'Mou all august 26.pdf')}** (`{MOUS_FILE}`)",
            "",
            "| # | Partner Organization | Signed Date | Duration / Validity | PDF Pages |",
            "| :---: | :--- | :--- | :--- | :---: |",
        ]
        for idx, m in enumerate(mous, 1):
            lines.append(
                f"| {idx} | **{m['partner']}** | {m.get('signed_date', 'N/A')} | "
                f"{m.get('duration', 'N/A')} | {m.get('pdf_pages', 'N/A')} |"
            )
        lines.append(
            "\n> Confirm current active status, SIT/internship referrals, or focal contacts with "
            "UoT CDC (`zeeshanlodhi@uotnowshera.edu.pk`) or ORIC (`oric@uotnowshera.edu.pk`)."
        )
        return format_ai_response("\n".join(lines)), [rel_source]

    if matched:
        lines = ["## Verified MoU Details", ""]
        for m in matched:
            lines += [
                f"### {m['partner']}",
                f"- **Signed Date:** {m.get('signed_date', 'N/A')}",
                f"- **Duration / Validity:** {m.get('duration', 'N/A')}",
                f"- **PDF Pages:** {m.get('pdf_pages', 'N/A')}",
                "- **Key Cooperation & Student Focus:**",
            ]
            for area in m.get("focus_areas", []):
                lines.append(f"  - {area}")
            lines.append("")
        lines.append(
            f"> Source: `{MOUS_FILE}` ({data.get('source_pdf', 'Mou all august 26.pdf')}). "
            "Contact UoT CDC (`zeeshanlodhi@uotnowshera.edu.pk`) or ORIC (`oric@uotnowshera.edu.pk`) for official referrals."
        )
        return format_ai_response("\n".join(lines)), [rel_source]

    return None


# ---------------------------- Deterministic Faculty Roster ----------------------
FACULTY_ROSTER_FILE = "faculty_roster.json"
ROSTER_LIST_STEMS = ("faculty", "faculties", "staff", "teach", "lecturer", "professor", "member", "roster", "list")


def load_faculty_roster() -> Optional[Dict[str, Any]]:
    docs_dir = get_documents_dir()
    files = list(docs_dir.rglob(FACULTY_ROSTER_FILE)) if docs_dir.exists() else []
    if not files:
        return None
    try:
        return json.loads(files[0].read_text(encoding="utf-8"))
    except Exception:
        logger.exception("Could not read %s", files[0])
        return None


def _find_department(query: str, roster: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    q = query.lower()
    for dept in roster.get("departments", []):
        if any(re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", q) for a in dept.get("aliases", [])):
            return dept
    return None


def _format_department_list(dept: Dict[str, Any], roster: Dict[str, Any]) -> str:
    faculty = dept.get("faculty", [])
    lines = [
        f"## {dept['name']}: full faculty list", "",
        f"Total listed: {len(faculty)}. Source: {dept.get('source', roster.get('institution', ''))}", "",
    ]
    for p in faculty:
        line = f"- **{p['name']}**"
        if p.get("id"):
            line += f" ({p['id']})"
        line += f": {p['designation']}"
        if p.get("qualification"):
            line += f". {p['qualification']}"
        if p.get("email"):
            line += f". Email: {p['email']}"
        if p.get("note"):
            line += f". Note: {p['note']}"
        lines.append(line)
    for note in dept.get("notes", []):
        lines += ["", f"> {note}"]
    return "\n".join(lines)


def faculty_roster_reply(query: str) -> Optional[Tuple[str, List[str]]]:
    q = query.lower()
    if not any(re.search(rf"\b{stem}", q) for stem in ROSTER_LIST_STEMS):
        return None
    roster = load_faculty_roster()
    if roster is None:
        return None
    dept = _find_department(query, roster)
    if dept is None:
        if re.search(r"\beet\b", q):
            return ("EET is used for both Electrical and Electronics Engineering Technology. Which department do you mean?", [FACULTY_ROSTER_FILE])
        return None
    return format_ai_response(_format_department_list(dept, roster)), [FACULTY_ROSTER_FILE]


# ---------------------- Deterministic IET Placement Roster ----------------------
PLACEMENTS_FILE = "iet_placements.json"

DEFAULT_IET_PLACEMENTS: Dict[str, Any] = {
    "institution": "Shuhada-e-Army Public School University of Technology, Nowshera",
    "department_scope": "Department of Information Engineering Technology (IET)",
    "last_verified": "2026-12-08",
    "scope_note": (
        "Currently tracks verified students from the Department of Information Engineering "
        "Technology (IET) working or interning at MOU partner companies (Mobiserve Pakistan "
        "and Nayatel). Records for other departments will be added once verified."
    ),
    "tracked_companies": [
        {"key": "mobiserve", "name": "Mobiserve Pakistan", "aliases": ["mobiserve", "mobiserve pakistan", "mobiserve holding"]},
        {"key": "nayatel", "name": "Nayatel", "aliases": ["nayatel", "nayatel peshawar"]},
    ],
    "placements": [
        {"name": "Muhammad Farooq", "department": "Information Engineering Technology (IET)", "department_code": "IET", "company": "Mobiserve Pakistan", "company_key": "mobiserve", "role": "Intern", "employment_type": "Internship", "status": "Currently Working (Verified Dec 2026)"},
        {"name": "Asad Khan", "department": "Information Engineering Technology (IET)", "department_code": "IET", "company": "Mobiserve Pakistan", "company_key": "mobiserve", "role": "Intern", "employment_type": "Internship", "status": "Currently Working (Verified Dec 2026)"},
        {"name": "Shayan Khan", "department": "Information Engineering Technology (IET)", "department_code": "IET", "company": "Mobiserve Pakistan", "company_key": "mobiserve", "role": "Intern", "employment_type": "Internship", "status": "Currently Working (Verified Dec 2026)"},
        {"name": "Sharjil Hammed", "department": "Information Engineering Technology (IET)", "department_code": "IET", "company": "Mobiserve Pakistan", "company_key": "mobiserve", "role": "Intern", "employment_type": "Internship", "status": "Currently Working (Verified Dec 2026)"},
    ],
}

PLACEMENT_PERSON_MARKERS = ("student", "students", "intern", "interns", "alumni", "graduate", "graduates", "who", "kon", "konsai", "konse", "kaun", "kaunse", "names", "name")
PLACEMENT_WORK_MARKERS = ("working", "work", "kaam", "kam", "placed", "placement", "placements", "intern", "interns", "interning", "internship", "internships", "job", "hired", "employee", "employees")
GENERAL_ROSTER_TRIGGERS = (
    r"\bwhich\s+(?:[a-z]+\s+){0,2}(?:students?|interns?|alumni|graduates?)\b",
    r"\bwho\s+(?:is|are)\s+(?:currently\s+|now\s+)?(?:working|interning|placed|doing\s+internship)\b",
    r"\b(?:kon|konsai|konse|kaun|kaunse)\s+(?:[a-z]+\s+){0,2}(?:students?|interns?|log)\b",
    r"\blist\s+(?:of\s+)?(?:[a-z]+\s+){0,2}(?:interns?|placed\s+students?|working\s+students?)\b",
    r"\bstudents?\s+(?:who\s+are\s+|are\s+)?(?:currently\s+|now\s+)?(?:working|interning|placed)\b",
    r"\bworking\s+(?:now\s+|currently\s+)?as\s+(?:an?\s+)?interns?\b",
)
HOWTO_EXCLUSIONS = (r"\bhow\s+(?:to|do|can)\b", r"\bapply\b", r"\bfind\b", r"\bget\s+an?\s+internship\b", r"\bpart[\s-]?time\b", r"\boffer\b", r"\bmou\b", r"\btips\b", r"\bprepare\b")
NON_IET_DEPARTMENTS = (
    ("mechanical", "Mechanical Engineering Technology"), ("met", "Mechanical Engineering Technology"),
    ("electrical", "Electrical Engineering Technology"), ("electronics", "Electronics Engineering Technology"),
    ("civil", "Civil Engineering Technology"), ("cet", "Civil Engineering Technology"),
    ("energy", "Energy Engineering Technology"), ("ent", "Energy Engineering Technology"),
)


def load_iet_placements() -> Tuple[Dict[str, Any], str]:
    docs_dir = get_documents_dir()
    files = list(docs_dir.rglob(PLACEMENTS_FILE)) if docs_dir.exists() else []
    if files:
        try:
            return json.loads(files[0].read_text(encoding="utf-8")), files[0].relative_to(docs_dir).as_posix()
        except Exception:
            logger.exception("Could not read %s; using built-in IET placement records.", files[0])
    return DEFAULT_IET_PLACEMENTS, PLACEMENTS_FILE


def placement_roster_reply(query: str) -> Optional[Tuple[str, List[str]]]:
    q = query.lower()
    data, rel_source = load_iet_placements()
    placements = data.get("placements", [])

    named_hits = [p for p in placements if p.get("name", "").lower() in q]
    if named_hits:
        lines = ["## Verified IET Student Placement Record", ""]
        for p in named_hits:
            lines.append(
                f"- **{p['name']}** — {p['role']} ({p['employment_type']}) at **{p['company']}** "
                f"| Department: {p['department']} | Status: {p.get('status', 'Verified')}"
            )
        lines += ["", f"> Last verified: {data.get('last_verified', '2026-12-08')}. Source: `{PLACEMENTS_FILE}`."]
        return format_ai_response("\n".join(lines)), [rel_source]

    if any(re.search(pat, q) for pat in HOWTO_EXCLUSIONS):
        return None

    matched_companies = [
        comp for comp in data.get("tracked_companies", [])
        if any(re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", q) for a in comp.get("aliases", []))
    ]
    has_iet = bool(re.search(r"\biet\b|information engineering technology", q))
    has_person = any(re.search(rf"\b{m}\b", q) for m in PLACEMENT_PERSON_MARKERS)
    has_work = any(re.search(rf"\b{m}\b", q) for m in PLACEMENT_WORK_MARKERS)
    has_general = any(re.search(pat, q) for pat in GENERAL_ROSTER_TRIGGERS)

    if not (has_person and has_work) or not (matched_companies or has_iet or has_general):
        return None

    if not has_iet:
        for alias, dept_name in NON_IET_DEPARTMENTS:
            if re.search(rf"\b{re.escape(alias)}\b", q):
                return (
                    f"Verified student placement records for **Mobiserve Pakistan** and **Nayatel** "
                    f"are currently available **only for the Department of Information Engineering "
                    f"Technology (IET)** — records for **{dept_name}** have not been added yet.\n\n"
                    f"Please contact the **Career Development Centre (CDC)** (`zeeshanlodhi@uotnowshera.edu.pk`) "
                    f"or the {dept_name} office for verified student placement details.",
                    [rel_source],
                )

    target_companies = matched_companies or data.get("tracked_companies", [])
    lines = [
        "## Verified IET Department Students Working at Industry Partners", "",
        f"Scope: **{data.get('department_scope', 'Department of Information Engineering Technology (IET)')}** "
        f"(Last verified: {data.get('last_verified', '2026-12-08')})", "",
    ]
    for comp in target_companies:
        students = [p for p in placements if p.get("company_key") == comp["key"]]
        lines.append(f"### {comp['name']} ({len(students)} verified student(s))")
        if students:
            lines += ["", "| # | Student Name | Department | Role / Type | Status |", "| :---: | :--- | :--- | :--- | :--- |"]
            for idx, s in enumerate(students, 1):
                lines.append(
                    f"| {idx} | **{s['name']}** | {s['department']} | "
                    f"{s['role']} ({s['employment_type']}) | {s.get('status', 'Verified')} |"
                )
            lines.append("")
        else:
            lines += [
                f"- No verified IET student placement records are currently listed for **{comp['name']}** yet. "
                f"Confirm the latest list with the UoT Career Development Centre (`zeeshanlodhi@uotnowshera.edu.pk`).", "",
            ]
    lines.append(f"> {data.get('scope_note', '')}")
    return format_ai_response("\n".join(lines)), [rel_source]


# ------------------------------ LLM Endpoints -----------------------------------
async def generate_counselling_reply(user_message: str, history: List[Dict[str, str]]) -> Tuple[str, List[str]]:
    placement_hit = placement_roster_reply(user_message)
    if placement_hit is not None:
        return placement_hit

    mou_hit = mou_directory_reply(user_message)
    if mou_hit is not None:
        return mou_hit

    roster_hit = faculty_roster_reply(user_message)
    if roster_hit is not None:
        return roster_hit

    if not is_llm_configured():
        raise RuntimeError(NOT_CONFIGURED_MESSAGE)

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    model_name = os.getenv("LLM_MODEL", "openai/gpt-oss-120b").strip()

    today_str = date.today().strftime("%A, %B %d, %Y")
    admission_ctx, admission_sources = build_admission_status_context(user_message)
    verified_context, doc_sources = load_verified_documents(user_message)
    sources = list(dict.fromkeys(admission_sources + doc_sources))

    system_content = f"{SYSTEM_PROMPT}\n\nCURRENT DATE: {today_str}"
    if admission_ctx:
        system_content += f"\n\n{admission_ctx}"
    if verified_context:
        system_content += f"\n\nVERIFIED REFERENCE DOCUMENTS (Cite file name accurately):\n{verified_context}"

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_content}]
    for turn in history[-14:]:
        role = turn.get("role")
        content = (turn.get("content") or "").strip()
        if role in {"user", "assistant"} and content:
            messages.append({"role": role, "content": content[:MAX_TURN_CONTEXT_CHARS]})
    messages.append({"role": "user", "content": user_message})

    try:
        async with AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=45.0) as client:
            completion = await client.chat.completions.create(
                model=model_name, messages=messages, temperature=0.35, max_tokens=1100
            )
            if not completion.choices:
                return EMPTY_REPLY_MESSAGE, sources
            raw_reply = (completion.choices[0].message.content or "").strip()
            return (format_ai_response(raw_reply), sources) if raw_reply else (EMPTY_REPLY_MESSAGE, sources)
    except AuthenticationError:
        logger.error("LLM authentication failed")
        raise RuntimeError("The AI service credentials are invalid. Please contact the administrator.")
    except RateLimitError:
        raise RuntimeError("The AI provider rate limit was reached. Please wait a few seconds and try again.")
    except APIConnectionError:
        logger.warning("Could not connect to LLM provider")
        raise RuntimeError("Could not reach the AI provider right now. Please try again in a moment.")
    except APIStatusError as exc:
        logger.error("LLM provider returned HTTP %s for model %s", exc.status_code, model_name)
        raise RuntimeError(f"The AI provider returned an unexpected error (HTTP {exc.status_code}). Please try again.")


async def review_resume_pdf(pdf_bytes: bytes, filename: str, target_role: str = "") -> Tuple[str, int]:
    extracted_text, page_count = extract_pdf_text_from_bytes(pdf_bytes)
    if not is_llm_configured():
        raise RuntimeError(NOT_CONFIGURED_MESSAGE)

    api_key = os.getenv("LLM_API_KEY", "").strip()
    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").strip()
    model_name = os.getenv("LLM_MODEL", "openai/gpt-oss-120b").strip()
    role_line = (
        f"Target Role / Goal: {target_role.strip()}"
        if target_role.strip()
        else "Target Role / Goal: General internship / entry-level career readiness (infer best-fit roles from the CV)."
    )
    user_prompt = (
        f"Uploaded File: {filename} ({page_count} page(s); analyzed up to first {min(page_count, MAX_PDF_PAGES)} pages)\n"
        f"{role_line}\n\n--- EXTRACTED DOCUMENT TEXT ---\n{extracted_text}\n--- END OF DOCUMENT ---"
    )

    try:
        async with AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=60.0) as client:
            completion = await client.chat.completions.create(
                model=model_name,
                messages=[{"role": "system", "content": RESUME_REVIEW_PROMPT}, {"role": "user", "content": user_prompt}],
                temperature=0.35,
                max_tokens=1500,
            )
            if not completion.choices:
                return "Could not generate a review right now. Please try again.", page_count
            raw_reply = (completion.choices[0].message.content or "").strip()
            return (format_ai_response(raw_reply), page_count) if raw_reply else ("Could not generate a review right now. Please try again.", page_count)
    except AuthenticationError:
        logger.error("LLM authentication failed during resume review")
        raise RuntimeError("The AI service credentials are invalid. Please contact the administrator.")
    except RateLimitError:
        raise RuntimeError("AI provider rate limit reached. Please wait a few seconds and try again.")
    except APIConnectionError:
        logger.warning("Could not connect to LLM provider during resume review")
        raise RuntimeError("Could not reach the AI provider right now. Please try again in a moment.")
    except APIStatusError as exc:
        logger.error("LLM provider returned HTTP %s during resume review", exc.status_code)
        raise RuntimeError(f"The AI provider returned an unexpected error (HTTP {exc.status_code}). Please try again.")