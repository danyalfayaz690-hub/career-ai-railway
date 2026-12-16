import asyncio
import hashlib
import json
import logging
import re
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
AUTO_SCRAPED_DIR = ROOT_DIR / "documents" / "auto_scraped"
HASH_INDEX_FILE = AUTO_SCRAPED_DIR / "_hashes.json"

UOT_FACEBOOK_URL = "https://www.facebook.com/131596457402671/"

TARGET_URLS: Dict[str, str] = {
    "home_notices": "https://uotnowshera.edu.pk/",
    "admissions": "https://uotnowshera.edu.pk/admissions/",
    "oric": "https://uotnowshera.edu.pk/oric/",
    "downloads": "https://uotnowshera.edu.pk/downloads/",
}

REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

MOJIBAKE_MAP: Dict[str, str] = {
    "â€™": "’",
    "â€˜": "‘",
    "â€œ": "“",
    "â€": "”",
    "â€“": "–",
    "â€”": "—",
    "Â": "",
}

NOISE_PREFIXES = (
    "about about uot",
    "management chancellor",
    "support offices qec",
    "campus life facilities",
    "departments department of",
    "admission at uot",
    "vision & mission vision",
    "managment chancellor",
    "programs bachelor programs",
    "financial matters fee structure",
    "arrangements academic calendar",
)

MENU_ITEM_EXACT = {
    "chancellor message",
    "vice chancellor’s message",
    "vice chancellor's message",
    "finance directorate",
    "office of research, innovation and commercialization (oric)",
    "directorate of examination",
    "uot code of conduct",
    "vision & mission",
    "department of electrical engineering technology",
    "department of electronics engineering technology",
    "department of mechanical engineering technology",
    "department of civil engineering technology",
    "department of information engineering technology",
    "department of energy engineering technology",
    "vice chancellor",
    "admin directory & offices",
    "quality enhancement cell (qec)",
    "bachelor programs",
    "master programs",
    "ehsaas scholarships",
    "need base scholarships",
    "merit based scholarships",
    "vice chancellor scholarships",
    "fee structure",
    "fee refund policy",
    "scholarships & financial aid",
    "academic calendar",
    "admissions schedule",
    "cancellation of admission",
}


def _decode_utf8_html(resp: httpx.Response) -> str:
    text = resp.content.decode("utf-8", errors="replace")
    for bad, good in MOJIBAKE_MAP.items():
        text = text.replace(bad, good)
    return text


def _load_hashes() -> Dict[str, str]:
    if HASH_INDEX_FILE.exists():
        try:
            return json.loads(HASH_INDEX_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_hashes(hashes: Dict[str, str]) -> None:
    AUTO_SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
    HASH_INDEX_FILE.write_text(json.dumps(hashes, indent=2), encoding="utf-8")


def _extract_facebook_link(raw_html: str, base_url: str) -> Optional[str]:
    soup = BeautifulSoup(raw_html, "html.parser")
    for anchor in soup.find_all("a", href=True):
        href = urljoin(base_url, anchor["href"].strip())
        if "facebook.com" in href.lower():
            return href
    return None


def _is_menu_bloat(text: str) -> bool:
    lowered = re.sub(r"\s+", " ", text).strip().lower()
    if lowered in MENU_ITEM_EXACT:
        return True
    if any(lowered.startswith(prefix) for prefix in NOISE_PREFIXES):
        return True
    words = text.split()
    if len(words) >= 8 and not re.search(r"[.!?]", text):
        title_like = sum(1 for w in words if w[:1].isupper() or w.isupper())
        if title_like / len(words) > 0.70:
            return True
    return False


def _clean_html_text(raw_html: str) -> str:
    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
        tag.decompose()

    lines: List[str] = []
    seen: set[str] = set()

    for elem in soup.find_all(["h1", "h2", "h3", "p", "li"]):
        text = re.sub(r"\s+", " ", elem.get_text(" ", strip=True)).strip()
        if len(text) < 15 or _is_menu_bloat(text):
            continue

        if elem.name in {"h1", "h2", "h3"}:
            formatted = f"\n## {text}"
        elif elem.name == "li":
            formatted = f"- {text}"
        else:
            formatted = text

        if formatted not in seen:
            seen.add(formatted)
            lines.append(formatted)

    return "\n".join(lines).strip()


async def _fetch_once(url: str, attempts: int = 2) -> httpx.Response:
    last_exc: Optional[Exception] = None
    for attempt in range(1, attempts + 1):
        try:
            async with httpx.AsyncClient(
                timeout=20.0,
                follow_redirects=True,
                headers=REQUEST_HEADERS,
                http2=False,
            ) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                return resp
        except Exception as exc:
            last_exc = exc
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, attempts, url, exc)
            if attempt < attempts:
                await asyncio.sleep(2.0 * attempt)
    assert last_exc is not None
    raise last_exc


async def run_uot_sync() -> Dict[str, str]:
    """Fetch official UoT pages and save only new or updated Markdown files."""
    AUTO_SCRAPED_DIR.mkdir(parents=True, exist_ok=True)
    hashes = _load_hashes()
    results: Dict[str, str] = {}

    for slug, url in TARGET_URLS.items():
        try:
            resp = await _fetch_once(url, attempts=2)
            html_text = _decode_utf8_html(resp)
            detected_fb = _extract_facebook_link(html_text, str(resp.url))
            fb_link = detected_fb or UOT_FACEBOOK_URL

            cleaned = _clean_html_text(html_text)
            if not cleaned:
                results[slug] = "empty"
                continue

            new_hash = hashlib.sha256(f"{fb_link}\n{cleaned}".encode("utf-8")).hexdigest()
            if hashes.get(slug) == new_hash:
                results[slug] = "unchanged"
                continue

            md_content = (
                f"# UoT Nowshera Auto-Synced: {slug.replace('_', ' ').title()}\n\n"
                f"- **Source URL:** {url}\n"
                f"- **Official Facebook (More Campus Updates):** {fb_link}\n"
                f"- **Last Scraped:** {date.today().isoformat()}\n\n"
                f"{cleaned}\n"
            )
            out_file = AUTO_SCRAPED_DIR / f"{slug}.md"
            out_file.write_text(md_content, encoding="utf-8")
            hashes[slug] = new_hash
            results[slug] = "updated"
        except Exception as exc:
            err_msg = str(exc) or exc.__class__.__name__
            logger.warning("Failed to scrape %s: %s", url, err_msg)
            results[slug] = f"error: {err_msg}"

        await asyncio.sleep(1.5)

    _save_hashes(hashes)
    return results


if __name__ == "__main__":
    print(asyncio.run(run_uot_sync()))