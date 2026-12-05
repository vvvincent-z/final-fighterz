"""Read-only course-material inventory. Text extraction never verifies visual content."""
from __future__ import annotations

import hashlib
import os
import posixpath
import re
import zipfile
from collections import Counter
from html.parser import HTMLParser
from importlib import import_module
from pathlib import Path
from xml.etree import ElementTree as ET

SUPPORTED = {".pdf", ".ppt", ".pptx", ".docx", ".md", ".txt", ".html", ".htm"}
EXCLUDED = {".coach", ".exam-review", "产出", "outputs", ".git", "node_modules"}
KINDS = ("lecture", "assignment", "worked-example", "past-paper", "unknown")
MAX_XML_BYTES = 32 * 1024 * 1024
TEXT_LIMITATION = "Text extraction does not verify equations, diagrams, tables, or reading order; inspect source pages."


def _hint(path: Path) -> str:
    name = str(path).replace("_", " ").replace("-", " ").casefold()
    # Parent folders are useful hints; no filename classification is authoritative.
    patterns = (
        ("past-paper", r"past\s*(?:paper|exam)|exam\s*paper|final\s*exam|历年|往年|真题|期末试卷"),
        ("assignment", r"assignment|homework|problem\s*set|作业|习题集"),
        ("worked-example", r"worked\s*example|tutorial|example|例题|示例|辅导"),
        ("lecture", r"lecture|lesson|slides?|课件|讲义|课堂"),
    )
    for kind, pattern in patterns:
        if re.search(pattern, name):
            return kind
    return "unknown"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    return data.decode("utf-8-sig")


def _xml(archive: zipfile.ZipFile, member: str) -> ET.Element:
    if archive.getinfo(member).file_size > MAX_XML_BYTES:
        raise ValueError(f"XML member exceeds {MAX_XML_BYTES} bytes: {member}")
    return ET.fromstring(archive.read(member))


def _paragraph_text(element: ET.Element) -> str:
    pieces = []
    for node in element.iter():
        local = node.tag.rsplit("}", 1)[-1]
        if local == "t":
            pieces.append(node.text or "")
        elif local in {"br", "cr"}:
            pieces.append("\n")
        elif local == "tab":
            pieces.append("\t")
    return "".join(pieces)


def _slide_members(archive: zipfile.ZipFile) -> list[str]:
    names = archive.namelist()
    if "ppt/presentation.xml" in names:
        root = _xml(archive, "ppt/presentation.xml")
        rels = _xml(archive, "ppt/_rels/presentation.xml.rels")
        targets = {
            rel.attrib["Id"]: posixpath.normpath(
                rel.attrib["Target"].lstrip("/") if rel.attrib["Target"].startswith("/")
                else "ppt/" + rel.attrib["Target"]
            ) for rel in rels if rel.attrib.get("TargetMode") != "External"
        }
        return [targets[node.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
                for node in root.findall("./{http://schemas.openxmlformats.org/presentationml/2006/main}sldIdLst/"
                                         "{http://schemas.openxmlformats.org/presentationml/2006/main}sldId")]
    return sorted(
        (name for name in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)),
        key=lambda name: int(re.search(r"slide(\d+)\.xml$", name).group(1)),
    )


class _HTMLText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.ignored = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.ignored.append(tag)
        elif not self.ignored and tag in {"p", "div", "li", "br", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.ignored:
            if tag == self.ignored[-1]:
                self.ignored.pop()
        elif tag in {"p", "div", "li", "tr", "h1", "h2", "h3"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.ignored:
            self.parts.append(data)


def _extract(path: Path) -> tuple[dict, list[dict]]:
    suffix = path.suffix.casefold()
    details = {"text_units": []}
    warnings = []
    method = "none"
    status = "extracted"
    if suffix in {".txt", ".md"}:
        method = "utf-text"
        details["text_units"] = [
            {"line": i, "text": line} for i, line in enumerate(_decode(path.read_bytes()).splitlines(), 1)
            if line.strip()
        ]
    elif suffix in {".html", ".htm"}:
        method = "html.parser"
        parser = _HTMLText()
        parser.feed(_decode(path.read_bytes()))
        details["text_units"] = [
            {"paragraph": i, "text": line.strip()}
            for i, line in enumerate("".join(parser.parts).splitlines(), 1) if line.strip()
        ]
    elif suffix == ".pptx":
        method = "pptx-xml"
        with zipfile.ZipFile(path) as archive:
            slides = _slide_members(archive)
            details["slides"] = len(slides)
            for index, name in enumerate(slides, 1):
                root = _xml(archive, name)
                paragraphs = root.findall(".//{http://schemas.openxmlformats.org/drawingml/2006/main}p")
                details["text_units"].append({
                    "slide": index, "text": "\n".join(_paragraph_text(p) for p in paragraphs).strip(),
                })
        warnings.append({"code": "visual-check-required", "message": TEXT_LIMITATION})
    elif suffix == ".docx":
        method = "docx-xml"
        with zipfile.ZipFile(path) as archive:
            root = _xml(archive, "word/document.xml")
            details["text_units"] = [
                {"paragraph": i, "text": _paragraph_text(p)}
                for i, p in enumerate(root.findall(".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"), 1)
            ]
        warnings.append({"code": "visual-check-required", "message": TEXT_LIMITATION})
    elif suffix == ".pdf":
        method = "pypdf"
        try:
            reader_type = import_module("pypdf").PdfReader
        except ImportError:
            status = "needs-reader"
            warnings.append({"code": "pdf-reader-unavailable", "message": "pypdf is not installed; use an available PDF reader or install the optional dependency."})
        else:
            reader = reader_type(str(path))
            if reader.is_encrypted:
                status = "needs-reader"
                warnings.append({"code": "encrypted-pdf", "message": "Encrypted PDF requires an authorized reader or an unlocked copy."})
            else:
                details["pages"] = len(reader.pages)
                details["text_units"] = [
                    {"page": index, "text": page.extract_text() or ""}
                    for index, page in enumerate(reader.pages, 1)
                ]
                warnings.append({"code": "visual-check-required", "message": TEXT_LIMITATION})
    else:  # Legacy binary PPT needs a host reader or a faithful conversion.
        status = "needs-reader"
        warnings.append({"code": "legacy-ppt-reader-required", "message": "Use an available PPT reader or convert a copy; the source file is not modified."})

    empty = [u for u in details["text_units"] if not u["text"].strip()]
    if status == "extracted" and (not details["text_units"] or empty):
        status = "needs-reader"
        warnings.append({
            "code": "no-text-or-empty-units",
            "message": "Some pages/slides have no machine-readable text; inspect for scans, diagrams, or blank pages.",
            "units": [{k: v for k, v in unit.items() if k != "text"} for unit in empty],
        })
    details["extraction"] = {"status": status, "method": method}
    return details, warnings


def build_inventory(course_dir: Path) -> dict:
    """Inventory supported sources without following links or changing course files.

    ``kind_hint`` is always provisional. PDF page numbers are physical 1-based
    page indices; DOCX paragraphs and HTML blocks are not printed page numbers.
    """
    root = Path(course_dir).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError(f"Course directory is not a directory: {root}")
    sources, warnings, paths, skipped_files = [], [], [], []
    seen_hashes = {}

    def walk_error(error):
        warnings.append({"code": "directory-unreadable", "path": str(error.filename or ""), "message": str(error)})

    for current, directories, files in os.walk(root, followlinks=False, onerror=walk_error):
        directories[:] = sorted(
            (name for name in directories if name.casefold() not in EXCLUDED
             and not name.startswith(".") and not (Path(current) / name).is_symlink()),
            key=str.casefold,
        )
        for name in files:
            path = Path(current) / name
            if name.startswith(".") or path.is_symlink():
                continue
            if path.suffix.casefold() in SUPPORTED:
                paths.append(path)
            else:
                skipped_files.append({
                    "path": path.relative_to(root).as_posix(),
                    "format": path.suffix.lstrip(".").casefold(),
                    "reason": "unsupported-format",
                })

    skipped_files.sort(key=lambda item: item["path"])
    warnings.extend({
        "code": "unsupported-format", "path": item["path"],
        "message": "This format is not extracted; verify its relevance and use an available reader or convert a copy.",
    } for item in skipped_files)

    for path in sorted(paths, key=lambda item: item.relative_to(root).as_posix()):
        relative = path.relative_to(root).as_posix()
        source = {
            "id": "src-" + hashlib.sha256(relative.encode("utf-8")).hexdigest()[:16],
            "path": relative, "filename": path.name, "format": path.suffix.lstrip(".").casefold(),
            "kind_hint": _hint(Path(relative)), "hint_only": True,
            "sha256": None, "size_bytes": None, "text_units": [],
        }
        try:
            path.resolve(strict=True).relative_to(root)
            source["size_bytes"] = path.stat().st_size
            source["sha256"] = _sha256(path)
            details, extraction_warnings = _extract(path)
            source.update(details)
            warnings.extend({"path": relative, **warning} for warning in extraction_warnings)
        except (OSError, ValueError, KeyError, zipfile.BadZipFile, ET.ParseError, RuntimeError) as error:
            source["extraction"] = {"status": "error", "method": "unavailable", "error": str(error)}
            warnings.append({"code": "source-unreadable", "path": relative, "message": str(error)})
        except Exception as error:  # Optional third-party readers have their own error types.
            source["extraction"] = {"status": "error", "method": "unavailable", "error": str(error)}
            warnings.append({"code": "source-unreadable", "path": relative, "message": str(error)})
        if source["sha256"]:
            if source["sha256"] in seen_hashes:
                source["duplicate_of"] = seen_hashes[source["sha256"]]
            else:
                seen_hashes[source["sha256"]] = source["id"]
        sources.append(source)
    counts = Counter(source["kind_hint"] for source in sources)
    return {
        "schema_version": 1, "course_dir": str(root), "sources": sources,
        "warnings": warnings, "counts": {kind: counts[kind] for kind in KINDS},
        "skipped_files": skipped_files,
    }
