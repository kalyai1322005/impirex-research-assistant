import json
import re
from html import unescape
from urllib.parse import urlencode, quote
from urllib.request import urlopen

FIXTURES = [
    ("Atlas pilot methods", "The Atlas pilot included 40 editors. The primary analysis reported shorter editing time."),
    ("Atlas independent reanalysis", "The independent analysis found no reduction in editing time in the Atlas pilot.")
]


def search(query):
    params = urlencode({"query": "(" + query + ") AND HAS_ABSTRACT:Y", "format": "json", "resultType": "core", "pageSize": 4})
    with urlopen("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + params, timeout=25) as response:
        hits = json.load(response)["resultList"]["result"]
    rows = []
    for hit in hits:
        if not hit.get("id") or not hit.get("source") or not hit.get("abstractText"):
            continue
        url = "https://europepmc.org/article/" + "/".join(quote(str(hit[k]), safe="") for k in ("source", "id"))
        rows.append(dict(title=hit.get("title", url), url=url, abstract=unescape(re.sub("<[^>]+>", " ", hit["abstractText"]))[:6000],
                         author=hit.get("authorString") or "Unknown", year=hit.get("pubYear") or "Unknown",
                         journal=hit.get("journalTitle") or hit.get("journalInfo", {}).get("journal", {}).get("title") or "Unknown",
                         type=hit.get("pubTypeList", {}).get("pubType", [])))
    return rows


def search_encyclopedia(query):
    from urllib.request import Request
    params = urlencode(dict(action="query", format="json", generator="search", gsrsearch=query,
                            gsrlimit=2, prop="extracts|info", inprop="url", explaintext=1,
                            exintro=1, redirects=1))
    req = Request("https://en.wikipedia.org/w/api.php?" + params, headers={"User-Agent": "ImpireXResearchAssistant/0.1 (local educational prototype)"})
    with urlopen(req, timeout=20) as response:
        pages = json.load(response).get("query", {}).get("pages", {})
    return [dict(title=p["title"], abstract=p["extract"][:4500], url=p["fullurl"],
                 author="Wikipedia contributors", year="undated", journal="Wikipedia",
                 type=["tertiary overview"]) for p in pages.values() if p.get("extract")]
