"""Key-free lookups. Preserve the source date and distinguish snippets from checked claims."""
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
import json
import re

from bs4 import BeautifulSoup
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

IBJA = "https://ibjarates.com/"
IST = timezone(timedelta(hours=5, minutes=30))


class LookupFailure(RuntimeError):
    pass


def silver_question(topic):
    text = topic.lower()
    return bool(re.search(r"\bsilver\b", text) and re.search(r"\b(price|prize|rate|cost|value)s?\b", text)
                and not re.search(r"\b(usd|dollars?|usa|uk|china|pakistan|forecast|predict\w*|tomorrow|history|historical|yesterday|why|trend|vs|gold)\b|\b20\d\d\b", text))


def silver_report(topic):
    try:
        with urlopen(Request(IBJA, headers={"User-Agent": "ImpireX-Research/2"}), timeout=18) as response:
            page = BeautifulSoup(response.read(2_000_000), "html.parser")
        series = json.loads(page.select_one("#HdnSilver")["value"])
        dates, values = series["labels"], series["silverRate"]
        if len(dates) != len(values):
            raise ValueError("Unaligned observations")
        today = datetime.now(IST).date()
        observations = [(datetime.strptime(d, "%d/%m/%Y").date(), Decimal(str(v))) for d, v in zip(dates, values) if v]
        date, kg = max((d, v) for d, v in observations if d <= today and v.is_finite() and v > 0)
    except Exception as exc:
        raise LookupFailure("IBJA's dated silver rate could not be retrieved. Retry or open https://ibjarates.com/ to check the published rate.") from exc
    label = date.strftime("%d %b %Y")
    conclusion = f"India silver 999 on {label}: INR {kg:,.0f} per kg (INR {kg/1000:,.2f} per gram)."
    src = dict(id="S1", title="IBJA daily silver benchmark", abstract=conclusion, author="IBJA",
               year=str(date.year), url=IBJA, signals=["National benchmark", "Excludes GST and making charges"])
    warnings = [] if date == today else [f"Latest available observation is dated {label}. Today's rate is unavailable in the series."]
    return dict(topic=topic, mode="live", kind="benchmark", tasks=[topic], sources=[src], warnings=warnings,
                findings=[dict(claim=conclusion, status="source-reported", evidence=[dict(source="S1", quote=conclusion, stance="reports")])],
                analysis="IBJA national benchmark, excluding GST and making charges.", conclusion=conclusion,
                comparisons=[], quote_date=date.isoformat(), per_kg=float(kg))


def web_sources(topic):
    from ddgs import DDGS
    results = DDGS(timeout=8).text(topic, max_results=5)
    sources = []
    for hit in results:
        url = hit.get("href", "")
        host = urlsplit(url).hostname
        if not host or urlsplit(url).scheme not in ("http", "https") or not hit.get("body"):
            continue
        sources.append(dict(id=f"S{len(sources)+1}", title=hit.get("title") or host,
                            abstract=hit["body"], url=url, author=host, year="",
                            signals=["Search excerpt; open the page for context"]))
    return sources


def search_subject(topic):
    subject = re.sub(r"^(?:explain(?: about)?|tell me about|what (?:is|are)|who (?:is|was)|define|definition of)\s+", "", topic.strip(), flags=re.I).strip(" ?!.")
    # Keep the named subject when a conversational question also asks about places.
    subject = re.sub(r"\b(places?)(?=tell me\b)", r"\1 ", subject, flags=re.I)
    subject = re.sub(r"\btheir (?=is any\b|are any\b)", "there ", subject, flags=re.I)
    subject = re.sub(r"\s+explain it(?=\s+and\b|$)", "", subject, flags=re.I)
    place_request = re.fullmatch(
        r"(.+?)\s+and\s+(?:like\s+)?(?:are there (?:any )?|there (?:is|are) (?:any )?)?"
        r"places?(?:\s+(?:are|any|think|there|tell|me|please|too|also))*",
        subject, flags=re.I,
    )
    if place_request:
        subject = place_request.group(1).strip() + " place"
    expansions = {"ai": "artificial intelligence", "rag": "retrieval augmented generation",
                  "llm": "large language model", "ml": "machine learning"}
    return expansions.get(subject.casefold(), subject) or topic


def relevant_sources(subject, rows):
    def terms(text):
        return set(re.findall(r"[^\W_]+", text.casefold())) - ENGLISH_STOP_WORDS

    wanted = terms(subject)
    subject_terms = wanted - {"place", "places"}
    ranked = []
    for row in rows:
        title = wanted & terms(row["title"])
        body = wanted & terms(row["abstract"])
        overlap = len(title | body)
        if subject_terms and not subject_terms.intersection(title | body):
            continue
        if not body or overlap < max(1, (len(wanted)+1)//2):
            continue
        score = 2*len(body) + len(title)
        ranked.append((score, row))
    ranked.sort(key=lambda item: -item[0])
    return [dict(row, id=f"S{i}") for i, (_, row) in enumerate(ranked, 1)]


def quick_report(topic):
    subject = search_subject(topic)
    failures = 0
    try:
        sources = relevant_sources(subject, web_sources(subject))
    except Exception:
        failures += 1
        sources = []
    if not sources:
        from rag.document_loader import search_encyclopedia
        try:
            sources = [dict(row, id=f"S{i}", signals=["Wikipedia introduction"]) for i, row in enumerate(search_encyclopedia(subject), 1)]
            sources = relevant_sources(subject, sources)
        except Exception:
            failures += 1
            sources = []
    if not sources:
        if failures == 2:
            raise LookupFailure(f'Both public search providers failed while looking up "{subject}". Please retry shortly.')
        raise LookupFailure(f'No matching excerpts were returned for "{subject}". Try a place, region, or more specific name.')
    return dict(topic=topic, mode="live", kind="web", sources=sources, warnings=[], tasks=[topic],
                analysis=f"{len(sources)} source excerpts", conclusion=sources[0]["abstract"],
                findings=[], comparisons=[])
