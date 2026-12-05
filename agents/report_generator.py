from io import BytesIO
from xml.sax.saxutils import escape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def run(state):
    if state.get("kind") == "partial":
        return {"conclusion": "Fact checking was interrupted. The source list and any completed assessments are available below."}
    return {"conclusion": ("The retrieved passages support these findings: " + " ".join(f["claim"] for f in state["findings"] if f["status"] == "supported by retrieved evidence"))
            if any(f["status"] == "supported by retrieved evidence" for f in state["findings"]) else "No claim was supported from the retrieved passages."}


def pdf(r):
    buf = BytesIO()
    styles = getSampleStyleSheet()
    story = []
    def add(value, style="BodyText"):
        story.extend([Paragraph(escape(str(value)), styles[style]), Spacer(1, 5)])
    add(r["topic"], "Title")
    add("Fictional demonstration" if r["mode"] == "demo" else {"partial": "Partial research report", "web": "Web source summary", "benchmark": "Dated silver benchmark"}.get(r.get("kind"), "Research report"))
    for warning in r.get("warnings", []):
        add(warning)
    add("Research questions", "Heading2")
    for task in r["tasks"]:
        add(task)
    add("Findings", "Heading2")
    add(r["analysis"])
    if r.get("coverage"):
        add(r["coverage"])
    for f in r["findings"]:
        add(f["status"].upper() + " | " + f["claim"], "Heading3")
        for e in f["evidence"]:
            add(f'[{e["source"]}] {e["stance"]}: {e["quote"]}')
    add("Comparison and conclusion", "Heading2")
    for line in r["comparisons"]:
        add(line)
    add(r["conclusion"])
    add("Verification describes evidence in this collection. Model judgments can be wrong. Abstracts may omit study limitations.")
    add("References", "Heading2")
    for s in r["sources"]:
        add(f'[{s["id"]}] {s["title"]}. {s["author"]} ({s["year"]}). ' + ". ".join(s["signals"]))
        if r.get("kind") == "web":
            add(s["abstract"])
        add(s["url"] or "Fictional demo source")
    SimpleDocTemplate(buf).build(story)
    return buf.getvalue()
