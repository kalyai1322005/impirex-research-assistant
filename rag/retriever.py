import re
import faiss
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from config import ask


def answer(report, question):
    chunks = [(s["id"], part.strip()) for s in report["sources"]
              for part in re.split(r"(?<=[.!?])\s+|\n+", s["abstract"]) if part.strip()]
    missing = "No matching evidence was found in this report."
    if not chunks:
        return missing
    vectorizer = TfidfVectorizer(stop_words="english", strip_accents="unicode")
    try:
        matrix = vectorizer.fit_transform([part for _, part in chunks])
    except ValueError:
        return missing
    index = faiss.IndexFlatIP(matrix.shape[1])
    index.add(matrix.toarray().astype(np.float32))
    scores, ids = index.search(vectorizer.transform([question]).toarray().astype(np.float32), min(5, len(chunks)))
    passages = [chunks[i] for score, i in zip(scores[0], ids[0]) if score > 0.05]
    if not passages:
        return missing
    if report["mode"] == "live" and not report.get("kind"):
        selected = ask("Answer by selecting only passages directly answering the question. Return {indices:[zero-based integers]}. Return an empty list for insufficient evidence.", [question, passages]).get("indices", [])
        passages = [passages[i] for i in dict.fromkeys(selected) if type(i) is int and 0 <= i < len(passages)]
    return "\n\n".join(f"[{sid}] {part}" for sid, part in passages) or missing
