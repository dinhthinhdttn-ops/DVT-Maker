"""Turn a Word file, PDF, text file or web link into plain text for the script writer."""
from __future__ import annotations

import html
import os
import re
from html.parser import HTMLParser

MAX_CHARS = 40000


def from_docx(path: str) -> str:
    import docx
    d = docx.Document(path)
    parts = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def from_pdf(path: str) -> str:
    from pypdf import PdfReader
    r = PdfReader(path)
    out = []
    for page in r.pages:
        try:
            out.append(page.extract_text() or "")
        except Exception:
            pass
        if sum(len(x) for x in out) > MAX_CHARS:
            break
    return "\n".join(out)


def from_txt(path: str) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1258", "latin-1"):
        try:
            with open(path, encoding=enc) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    return ""


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "nav", "footer", "header", "aside", "form", "svg"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article"}

    def __init__(self):
        super().__init__()
        self.depth = 0
        self.out: list[str] = []
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.depth += 1
        if tag == "title":
            self._in_title = True
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1
        if tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.depth:
            self.out.append(data)


def html_to_text(raw: str) -> str:
    p = _Text()
    p.feed(raw)
    text = html.unescape("".join(p.out))
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if len(ln) > 25 or (ln and ln[-1] in ".:!?")]
    body = "\n".join(lines)
    return ((p.title.strip() + "\n") if p.title.strip() else "") + body


def from_url(url: str, timeout: float = 20.0) -> str:
    import httpx
    if not re.match(r"^https?://", url.strip(), re.I):
        url = "https://" + url.strip()
    r = httpx.get(url, timeout=timeout, follow_redirects=True,
                  headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) DVT-Maker"})
    r.raise_for_status()
    ctype = r.headers.get("content-type", "")
    if "pdf" in ctype:
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as f:
            f.write(r.content)
        try:
            return from_pdf(f.name)
        finally:
            os.remove(f.name)
    return html_to_text(r.text)


def load(path_or_url: str) -> str:
    s = path_or_url.strip().strip('"')
    if re.match(r"^(https?://|www\.)", s, re.I):
        text = from_url(s)
    else:
        ext = os.path.splitext(s)[1].lower()
        text = {".docx": from_docx, ".pdf": from_pdf}.get(ext, from_txt)(s)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text[:MAX_CHARS]
