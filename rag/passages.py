"""Select a bounded, contiguous passage from each relevant source."""
import re
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS


def words(value):
    return set(re.findall(r"[a-z0-9]+", value.lower())) - ENGLISH_STOP_WORDS


def select_passages(query, sources, *, count=10, width=1500):
    terms = words(query)
    ranked = []
    for source in sources:
        if "search excerpt" in source.get("type", []):
            continue
        abstract = source["abstract"]
        windows = [abstract[i:i+width] for i in range(0, len(abstract), max(1, width*3//4))]
        if not windows:
            continue
        def score(passage):
            return len(terms & words(passage))
        passage = max(windows, key=score)
        ranked.append((score(passage) + 0.5 * score(source["title"]),
                       dict(id=source["id"], title=source["title"], abstract=passage)))
    return [doc for _,doc in sorted(ranked, key=lambda pair: -pair[0])[:count]]
