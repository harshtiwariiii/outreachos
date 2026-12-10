"""Fill in an account from its website: description, industry and the page text
(saved to the account's knowledge base so the Research Agent can use it)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit

from . import llm, net

log = logging.getLogger(__name__)

MAX_TEXT_CHARS = 12_000

_INDUSTRY_WORDS = [
    ("Cybersecurity", r"cyber ?security|security posture|threats?|zero trust|siem|soc 2"),
    ("Fintech", r"fintech|payments?|banking|lending|corporate cards?|invoic\w*|expense management"),
    ("Healthtech", r"health ?care|healthtech|patients?|clinical|hospitals?|medical"),
    ("Martech", r"marketing automation|martech|campaigns?|seo|advertising|attribution"),
    ("Sales tech", r"sales engagement|pipeline|crm|revenue intelligence|prospecting|outbound"),
    ("E-commerce", r"e-?commerce|online stores?|shopify|checkout|retail brands?"),
    ("Logistics", r"logistics|freight|shipping|supply chain|warehous\w*"),
    ("HR tech", r"payroll|recruiting|hiring platform|hr software|people ops"),
    ("Education", r"edtech|learning platform|students?|courses?|education"),
    ("B2B SaaS", r"saas|platform|software|api|cloud|dashboards?|workflows?"),
]
INDUSTRY_RULES: list[tuple[str, re.Pattern]] = [
    (name, re.compile(rf"\b({words})\b", re.I)) for name, words in _INDUSTRY_WORDS
]

ENRICH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "description": {"type": "string"},
        "industry": {"type": "string"},
    },
    "required": ["description", "industry"],
}


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta: dict[str, str] = {}
        self.parts: list[str] = []
        self._skip = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        a = {k.lower(): (v or "") for k, v in attrs}
        if tag == "meta":
            key = (a.get("name") or a.get("property") or "").lower()
            if key in ("description", "og:description", "og:site_name", "og:title"):
                self.meta.setdefault(key, a.get("content", "").strip())
        elif tag == "title":
            self._in_title = True
        if tag in self.SKIP:
            self._skip += 1

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            text = " ".join(data.split())
            if len(text) > 1:
                self.parts.append(text)


@dataclass
class WebsiteInfo:
    website: str
    host: str
    title: str
    name: str | None
    description: str | None
    industry: str | None
    text: str
    engine: str  # llm | heuristic


def extract(html: str) -> _TextExtractor:
    parser = _TextExtractor()
    try:
        parser.feed(html)
        parser.close()
    except Exception:  # malformed HTML – keep whatever was parsed
        log.debug("HTML parse stopped early", exc_info=True)
    return parser


def guess_industry(text: str) -> str | None:
    best, best_hits = None, 0
    for industry, pattern in INDUSTRY_RULES:
        hits = len(pattern.findall(text))
        # the generic SaaS bucket only wins when nothing more specific matches
        if industry == "B2B SaaS":
            hits = hits // 3
        if hits > best_hits:
            best, best_hits = industry, hits
    return best


def _first_sentences(text: str, limit: int = 320) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    out = ""
    for s in sentences:
        if len(out) + len(s) > limit:
            break
        out = f"{out} {s}".strip()
    return out or text[:limit]


def _site_name(parser: _TextExtractor, host: str) -> str | None:
    name = parser.meta.get("og:site_name") or ""
    if not name and parser.title:
        name = re.split(r"\s+[|\-–—:]\s+", parser.title.strip())[0]
    name = name.strip()
    return name[:200] or host.split(".")[0].capitalize()


def enrich_website(raw_url: str, use_llm: bool = True) -> WebsiteInfo:
    url = net.normalize_website(raw_url)
    page = net.fetch_public_url(url)
    if page.status >= 400:
        raise net.FetchError(f"The website answered with HTTP {page.status}")
    if "html" not in page.content_type.lower() and "<html" not in page.text[:2000].lower():
        raise net.FetchError("The website did not return a web page")

    parser = extract(page.text)
    host = (urlsplit(page.url).hostname or "").removeprefix("www.")
    body = " ".join(parser.parts)
    meta_desc = parser.meta.get("description") or parser.meta.get("og:description") or ""
    text = "\n".join(filter(None, [parser.title.strip(), meta_desc, body]))[:MAX_TEXT_CHARS]
    if len(body) < 40 and not meta_desc:
        raise net.FetchError("The page has almost no readable text (it may need JavaScript)")

    description = meta_desc.strip() or _first_sentences(body)
    industry = guess_industry(text)
    engine = "heuristic"
    if use_llm:
        try:
            raw = llm.chat_json(
                "You summarise company websites for B2B sales research. Use only the page text. "
                "Never invent customers, numbers or claims.",
                f"Website: {host}\n\nPage text:\n{text[:6000]}\n\n"
                "Return JSON with description (2 sentences: what the company does and for whom) "
                "and industry (2-3 words, e.g. 'B2B SaaS', 'Fintech', 'Cybersecurity').",
                schema=ENRICH_SCHEMA,
            )
            if str(raw.get("description") or "").strip():
                description = str(raw["description"]).strip()
            if str(raw.get("industry") or "").strip():
                industry = str(raw["industry"]).strip()
            engine = "llm"
        except llm.LLMError as exc:
            log.info("Website enrichment falling back to rules: %s", exc)

    return WebsiteInfo(
        website=page.url if len(page.url) <= 300 else url,
        host=host,
        title=parser.title.strip()[:200],
        name=_site_name(parser, host),
        description=(description or "")[:5000] or None,
        industry=(industry or "")[:120] or None,
        text=text,
        engine=engine,
    )
