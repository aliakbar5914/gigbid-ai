"""Portfolio uploads from the web UI (B1): case studies (Markdown / text) and CVs (Markdown,
text, or PDF when the optional `pypdf` package is installed). Each upload is written into the
user's persona folder with frontmatter metadata, then the index is updated incrementally:
BM25 is rebuilt and only the new chunks are embedded (rag/index/indexes.py::reindex)."""
from __future__ import annotations

import io
import re
import shutil

import yaml

from agent.config import ROOT
from rag.index.indexes import reindex

PERSONAS = ROOT / "data/personas"


def own_profile_dir(user_id: str, base_persona: str) -> str:
    """'Own profile' onboarding: start the user's private persona as a copy of a template so
    the pipeline has a profile, then the user adds their real work. Returns the persona id."""
    safe_id = re.sub(r"[^\w]", "", user_id)
    pid = f"user_{safe_id}"
    target = PERSONAS / pid
    if not target.exists():
        target.mkdir(parents=True)
        shutil.copy(PERSONAS / base_persona / "profile.json", target / "profile.json")
        (target / "case_studies").mkdir()
    return pid


def pdf_to_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise ValueError("PDF upload needs the optional 'pypdf' package; upload Markdown or "
                         "text instead") from e
    return "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)


def add_case_study(persona: str, title: str, text: str, skills: list[str] | None = None,
                   client_industry: str | None = None, date: str | None = None) -> dict:
    folder = PERSONAS / persona / "case_studies"
    folder.mkdir(parents=True, exist_ok=True)
    n = 1 + max([int(m.group(1)) for f in folder.glob("*.md")
                 if (m := re.match(r"cs-(\d+)", f.stem))] or [0])
    cid = f"cs-{n:02d}"
    meta = {"id": cid, "title": title, "client_industry": client_industry, "date": date,
            "skills": skills or [], "source": "user_upload"}
    (folder / f"{cid}.md").write_text(f"---\n{yaml.safe_dump(meta, sort_keys=False)}---\n\n"
                                      f"{text.strip()}\n", encoding="utf-8")
    return {"id": cid, **reindex(persona)}


def set_cv(persona: str, filename: str, data: bytes) -> dict:
    text = pdf_to_text(data) if filename.lower().endswith(".pdf") else data.decode("utf-8")
    (PERSONAS / persona / "cv.md").write_text(text, encoding="utf-8")
    return {"id": "cv", **reindex(persona)}


def delete_item(persona: str, item_id: str) -> dict:
    if not re.fullmatch(r"cs-\d+", item_id):
        raise ValueError("only uploaded case studies can be deleted from the UI")
    (PERSONAS / persona / "case_studies" / f"{item_id}.md").unlink(missing_ok=True)
    return reindex(persona)
