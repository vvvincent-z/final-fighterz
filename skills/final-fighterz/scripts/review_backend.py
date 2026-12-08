"""Download one selected course through the isolated CourseBridge adapter.

This module does not import the backend until its CLI is invoked.  Tests can
provide a context with cfg/api/materials_dir without credentials or network.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import redirect_stdout
from datetime import datetime, timezone
from html import escape
from html.parser import HTMLParser
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote, urljoin, urlparse
import uuid


class CourseSelectionError(ValueError):
    def __init__(self, message, candidates):
        super().__init__(message)
        self.candidates = candidates


def select_course(courses, query):
    """Prefer an exact code/name/id, otherwise require a unique substring."""
    needle = str(query).strip().casefold()
    rows = [c for c in courses if isinstance(c, dict) and c.get("code")]
    exact = [c for c in rows if needle and needle in
             {str(c.get(k, "")).strip().casefold() for k in ("code", "name", "id")}]
    matches = exact or [c for c in rows if needle and any(
        needle in str(c.get(k, "")).casefold() for k in ("code", "name"))]
    if len(matches) != 1:
        candidates = [{k: c.get(k) for k in ("code", "name", "id")} for c in matches or rows]
        raise CourseSelectionError("Course is ambiguous" if matches else "Course not found", candidates)
    return dict(matches[0])


def safe_component(value):
    name = re.sub(r"[^\w.\-]+", "-", str(value), flags=re.UNICODE).strip(".-")
    return (name or "source")[:90]


VIDEO_EXTENSIONS = {".3gp", ".avi", ".m4v", ".mkv", ".mov", ".mp4", ".mpeg", ".mpg", ".webm", ".wmv",
                    ".m4a", ".mp3", ".ogg", ".wav", ".wma", ".aac"}
SLIDE_EXTENSIONS = {".odp", ".ppt", ".pptm", ".pptx"}
DOCUMENT_EXTENSIONS = {".csv", ".doc", ".docm", ".docx", ".htm", ".html", ".md", ".odt", ".pdf",
                       ".rtf", ".tex", ".txt", ".xls", ".xlsm", ".xlsx"} | SLIDE_EXTENSIONS
RECORDING_HINTS = ("video", "recording", "lecture capture", "panopto", "kaltura", "echo360", "zoom.us",
                    "mediasite", "vimeo", "youtube", "youtu.be", "media_objects", "media_attachments_iframe")
ASSIGNMENT_HINTS = re.compile(
    r"(?i)(assignment|home\s*work|problem\s*set|worksheet|tutorial|solution|answer\s*key|作业|习题|解答|答案)"
)


def classify_file(name, metadata=None):
    metadata = metadata or {}
    value = str(name or "")
    path = urlparse(value).path if "://" in value else value
    extension = Path(path).suffix.casefold()
    mime = str(metadata.get("content-type") or metadata.get("content_type") or
               metadata.get("mime_type") or "").split(";", 1)[0].strip().casefold()
    if extension in VIDEO_EXTENSIONS or mime.startswith(("video/", "audio/")):
        return "recordings"
    if extension in DOCUMENT_EXTENSIONS or mime == "application/pdf" or mime.startswith("text/"):
        return "documents"
    return "other"


def is_recording_reference(name, url=""):
    if classify_file(name) == "recordings" or classify_file(url) == "recordings":
        return True
    value = (str(name or "") + " " + str(url or "")).casefold()
    return any(hint in value for hint in RECORDING_HINTS)


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.media_links = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        for key, value in attrs:
            if key in ("href", "src", "data-api-endpoint") and value:
                self.links.append(value)
        if tag in ("iframe", "video", "audio", "source"):
            for key in ("src", "data", "href"):
                if values.get(key):
                    self.media_links.append((tag, values[key]))


class DownloadSession:
    def __init__(self, ctx, course, output_dir=None, *, preview_only=False, resource_scope=None):
        self.ctx, self.course, self.api = ctx, course, ctx.api
        self.code = course["code"]
        self.platform = str(ctx.cfg.get("lms") or "canvas").lower()
        self.preview_only = bool(preview_only)
        self.resource_scope = None if resource_scope is None else set(resource_scope)
        self.host = str(ctx.cfg.get("canvas_host") or getattr(self.api, "host", "")).rstrip("/")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        self.course_root = Path(output_dir).expanduser().resolve() if output_dir else Path(ctx.course_dir(self.code)).resolve()
        self.dest = self.course_root / "课件" / "exam-review-sync" / stamp if output_dir else Path(ctx.materials_dir(self.code)) / "exam-review-sync" / stamp
        self.dest = self.dest.resolve()
        self.downloaded, self.errors, self.warnings = [], [], []
        self.seen_files, self.seen_html = set(), set()
        self.file_refs, self.preview_entries = {}, []
        self.filtered_by_scope = Counter()
        self.coverage = {"indexes": {}, "files_discovered": 0, "html_saved": 0,
                         "scope": "Student-accessible course files, pages and assignment descriptions",
                         "excludes": ["unpublished/inaccessible items", "live quiz questions", "external tools"]}
        self.incomplete = False

    def note(self, text, incomplete=True):
        if text not in self.warnings:
            self.warnings.append(text)
        self.incomplete |= incomplete

    def error(self, label, exc=None):
        detail = (": " + type(exc).__name__) if exc else ""
        self.errors.append(label + detail)
        self.incomplete = True

    def request(self, label, fn):
        try:
            return fn()
        except Exception as exc:
            self.error(label, exc)
            return None

    def listing(self, path, label):
        # Upstream .get follows Link rel=next and raises on its pagination cap.
        rows = self.request(label, lambda: self.api.get(path))
        valid = isinstance(rows, list) and all(isinstance(x, dict) for x in rows)
        self.coverage["indexes"][label] = {"complete": valid, "count": len(rows) if valid else None}
        if rows is not None and not valid:
            self.error(label + " did not return a complete list")
        return rows if valid else []

    def download(self, file_id, label="file", origin="course"):
        identity = str(file_id)
        if not identity:
            return
        if identity in self.file_refs:
            self.file_refs[identity]["origins"].add(origin)
            return
        self.seen_files.add(identity)
        self.file_refs[identity] = {"id": file_id, "label": str(label), "origins": {origin}}

    def _include_file(self, category, name, origins):
        scope = self.resource_scope
        if scope is None or "all" in scope:
            return True
        if category == "documents" and "documents" in scope:
            return True
        if category == "recordings" and "recordings" in scope:
            return True
        if category == "other" and "other" in scope:
            return True
        if category == "documents" and Path(str(name or "")).suffix.casefold() in SLIDE_EXTENSIONS and "slides" in scope:
            return True
        return "assignments" in scope and "assignment" in origins

    def _include_html(self, kind):
        scope = self.resource_scope
        if scope is None or "all" in scope or "documents" in scope:
            return True
        return kind == "assignments" and "assignments" in scope

    def _preview_entry(self, identity, entry):
        if any(item.get("identity") == identity for item in self.preview_entries):
            for item in self.preview_entries:
                if item.get("identity") == identity:
                    item.setdefault("origins", set()).update(entry.get("origins", set()))
                    item["downloadable"] = item.get("downloadable", True) or entry.get("downloadable", True)
                    return
        item = {**entry, "identity": identity}
        item["origins"] = set(entry.get("origins", set()))
        item["downloadable"] = entry.get("downloadable", True)
        self.preview_entries.append(item)

    def catalog_unavailable(self, identity, title, *, category="other", origin="course"):
        name = str(title or "External or interactive resource")
        self._preview_entry(identity, {"name": name, "category": category, "kind": "external",
                                      "downloadable": False, "origins": {origin}})
        self.note("Discovered but not directly downloadable: " + name)

    def scan_media_embeds(self, body, base_url, *, origin="course"):
        parser = Links()
        parser.feed(str(body or ""))
        for tag, link in parser.media_links:
            full = urljoin(base_url or self.host + "/", link)
            parsed = urlparse(full)
            if parsed.scheme not in ("http", "https"):
                continue
            same_site = parsed.netloc.casefold() == urlparse(self.host).netloc.casefold()
            direct_file = ((self.platform == "canvas" and re.search(r"/files/(\d+)(?:/|$)", parsed.path))
                           or (self.platform == "moodle" and "/pluginfile.php" in parsed.path))
            if same_site and direct_file:
                continue
            recording = tag in ("video", "audio", "source") or is_recording_reference("", full)
            category = "recordings" if recording else "other"
            label = Path(unquote(parsed.path)).name or parsed.netloc
            identity = "external:" + hashlib.sha256(full.encode("utf-8")).hexdigest()
            self.catalog_unavailable(identity, label, category=category, origin=origin)

    def _flush_files(self):
        """Inspect files first, then download only the categories the user selected."""
        for identity, ref in self.file_refs.items():
            metadata = None
            if self.preview_only or self.resource_scope is not None:
                metadata = self.request("Inspect " + ref["label"], lambda ref=ref: self.api.file_meta(ref["id"]))
                if not isinstance(metadata, dict):
                    self.error("File metadata was unavailable or invalid: " + ref["label"])
                    continue
            name = ((metadata or {}).get("display_name") or (metadata or {}).get("filename") or ref["label"])
            category = classify_file(name, metadata)
            size = (metadata or {}).get("size")
            origins = set(ref["origins"])
            if ASSIGNMENT_HINTS.search(str(name)):
                origins.add("assignment")
            entry = {"name": str(name), "category": category, "size": size,
                     "origins": origins, "kind": "file"}
            self.coverage["files_discovered"] += 1
            self._preview_entry("file:" + identity, entry)
            if self.preview_only:
                continue
            if not self._include_file(category, name, origins):
                self.filtered_by_scope[category] += 1
                continue
            # A directory per ID also protects against duplicate remote filenames.
            key = safe_component(identity) if identity.isdigit() else hashlib.sha256(identity.encode()).hexdigest()[:20]
            target = self.dest / "files" / key
            target.mkdir(parents=True, exist_ok=True)
            max_mb = (self.ctx.cfg.get("materials") or {}).get("max_mb", 50)
            try:
                max_bytes = max(1, int(float(max_mb) * 1024 * 1024))
            except (TypeError, ValueError):
                max_bytes = 50 * 1024 * 1024
            label = ref["label"]
            result = self.request("Download " + label,
                                  lambda ref=ref, target=target: self.api.download(ref["id"], str(target), max_bytes=max_bytes))
            if not isinstance(result, dict):
                if result is not None:
                    self.error("Download " + label + " returned invalid metadata")
                continue
            if not result.get("saved"):
                self.note("Not downloaded: " + label + " (" + str(result.get("skipped") or result.get("lock_explanation") or "locked/unavailable") + ")")
                continue
            saved = Path(result["saved"]).resolve()
            if not saved.is_relative_to(self.dest) or not saved.is_file():
                self.error("Download " + label + " did not produce a file inside the destination")
                continue
            self.downloaded.append({"source_id": identity, "category": category, "kind": "file",
                                    **result, "saved": str(saved)})

    def save_html(self, kind, key, title, body, source_url):
        identity = (kind, str(key))
        if identity in self.seen_html:
            return
        self.seen_html.add(identity)
        self.scan_media_embeds(body, source_url, origin="assignment" if kind == "assignments" else "page")
        # Keep upstream HTML inert: scripts/iframes must not run when previewed.
        body = re.sub(r"(?is)<(script|iframe|object)\b[^>]*>.*?</\1\s*>", "", str(body or ""))
        origin = "assignment" if kind == "assignments" else "page"
        self._preview_entry("html:" + kind + ":" + str(key),
                            {"name": str(title), "category": "documents", "kind": "html",
                             "origins": {origin}})
        if self.preview_only:
            self.scan_links(body, source_url, origin=origin)
            return
        if self._include_html(kind):
            folder = self.dest / kind
            folder.mkdir(parents=True, exist_ok=True)
            stem = safe_component(key) + "-" + safe_component(title)
            path, suffix = folder / (stem + ".html"), 2
            while path.exists():
                path = folder / (stem + "-" + str(suffix) + ".html")
                suffix += 1
            document = ('<!doctype html><html><head><meta charset="utf-8">'
                        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
                        '<title>' + escape(str(title)) + '</title></head><body><h1>' + escape(str(title)) + '</h1>'
                        '<p>Source: ' + escape(source_url) + '</p>' + body + '</body></html>')
            path.write_text(document, encoding="utf-8")
            self.coverage["html_saved"] += 1
            self.downloaded.append({"kind": kind, "name": str(title), "saved": str(path), "source_url": source_url})
        else:
            self.filtered_by_scope["documents"] += 1
        self.scan_links(body, source_url, origin=origin)

    def scan_links(self, body, base_url, *, origin="course"):
        parser = Links()
        parser.feed(str(body or ""))
        for link in parser.links:
            full = urljoin(base_url or self.host + "/", link)
            parsed = urlparse(full)
            if parsed.scheme not in ("http", "https"):
                continue
            if parsed.netloc.casefold() != urlparse(self.host).netloc.casefold():
                category = "recordings" if is_recording_reference("", full) else classify_file(parsed.path)
                if category != "other":
                    label = Path(unquote(parsed.path)).name or parsed.netloc
                    identity = "external:" + hashlib.sha256(full.encode("utf-8")).hexdigest()
                    self.catalog_unavailable(identity, label, category=category, origin=origin)
                else:
                    self.note("External resource was not fetched: " + parsed.netloc + parsed.path)
                continue
            match = re.search(r"/files/(\d+)(?:/|$)", parsed.path)
            if self.platform == "canvas" and match:
                self.download(match.group(1), "linked file " + match.group(1), origin=origin)
            elif self.platform == "moodle" and "/pluginfile.php" in parsed.path:
                self.download(full, "Moodle attachment " + unquote(parsed.path.rsplit("/", 1)[-1]), origin=origin)

    def canvas(self):
        cid = quote(str(self.course["id"]), safe="")
        prefix = "/api/v1/courses/" + cid
        for row in self.listing(prefix + "/files?per_page=100", "course files"):
            if row.get("id") is None:
                self.error("Course file missing ID")
            else:
                self.download(row["id"], row.get("display_name") or str(row["id"]), origin="course")
        modules = self.listing(prefix + "/modules?per_page=100", "modules")
        for module in modules:
            mid = module.get("id")
            if mid is None:
                self.error("Module missing ID")
                continue
            items = self.listing(prefix + "/modules/" + quote(str(mid), safe="") + "/items?per_page=100", "module " + str(mid))
            expected = module.get("items_count")
            if isinstance(expected, int) and expected != len(items):
                self.error("Module " + str(mid) + " item count differs from its index")
            for item in items:
                kind, content = item.get("type"), item.get("content_id")
                if kind == "File" and content is not None:
                    self.download(content, item.get("title") or str(content), origin="module")
                elif kind == "File":
                    self.error("Module file missing content ID: " + str(item.get("title") or item.get("id")))
                elif kind in ("ExternalUrl", "ExternalTool"):
                    title = item.get("title") or kind
                    url = item.get("external_url") or item.get("html_url") or ""
                    category = "recordings" if is_recording_reference(title, url) else "other"
                    identity = "canvas-module:" + str(item.get("id") or url or title)
                    self.catalog_unavailable(identity, title, category=category)
                elif kind in ("Quiz", "Discussion"):
                    title = item.get("title") or kind
                    self.catalog_unavailable("canvas-module:" + str(item.get("id") or title), title)
        pages = self.listing(prefix + "/pages?per_page=100", "pages")
        for page in pages:
            slug = page.get("url")
            if not slug:
                self.error("Page missing URL slug")
                continue
            detail = self.request("Read page " + str(slug), lambda slug=slug: self.api.get(prefix + "/pages/" + quote(str(slug), safe="")))
            if not isinstance(detail, dict) or "body" not in detail:
                self.error("Page body unavailable: " + str(slug))
                continue
            self.save_html("pages", page.get("page_id") or slug, detail.get("title") or slug,
                           detail["body"], detail.get("html_url") or self.host + "/courses/" + cid + "/pages/" + str(slug))
        for assignment in self.listing(prefix + "/assignments?per_page=100", "assignments"):
            aid = assignment.get("id")
            if aid is None or "description" not in assignment:
                self.error("Assignment ID or description unavailable")
                continue
            self.save_html("assignments", aid, assignment.get("name") or str(aid), assignment.get("description"),
                           assignment.get("html_url") or self.host + "/courses/" + cid + "/assignments/" + str(aid))
            for attachment in assignment.get("attachments") or []:
                if isinstance(attachment, dict) and attachment.get("id") is not None:
                    self.download(attachment["id"], attachment.get("filename") or "assignment attachment",
                                  origin="assignment")
            if assignment.get("quiz_id") or "external_tool" in (assignment.get("submission_types") or []):
                self.note("Assignment has interactive or external content: " + str(assignment.get("name") or aid))

    def moodle(self):
        import mdl_collect
        state = self.request("Moodle course structure", lambda: mdl_collect._state(self.api, self.course["id"]))
        if not isinstance(state, dict) or not isinstance(state.get("cm"), list):
            self.error("Moodle course structure unavailable")
            return
        def run(label, fn, **kwargs):
            return self.request(label, fn)
        modules = self.request("Moodle modules", lambda: mdl_collect._modules(
            self.api, run, self.errors, self.code, state, self.host, {}))
        if not isinstance(modules, list):
            self.error("Moodle module list unavailable")
            return
        self.coverage["indexes"]["Moodle course structure"] = {"complete": True, "count": len(modules)}
        represented = {str(item.get("id")) for m in modules for item in m.get("items", [])}
        for cm in state["cm"]:
            if not isinstance(cm, dict):
                self.error("Invalid Moodle activity in course structure")
                continue
            if cm.get("module") in ("label", "subsection"):
                self.note("Moodle inline labels/section descriptions are not fully exported")
            elif str(cm.get("id")) not in represented and cm.get("module") != "folder":
                self.note("Moodle activity not represented in downloadable modules: " + str(cm.get("name") or cm.get("id")))
        for module in modules:
            for item in module.get("items") or []:
                kind, identity = item.get("type"), item.get("content_id")
                title = item.get("title") or str(item.get("id"))
                if (item.get("content_details") or {}).get("locked_for_user"):
                    self.note("Locked Moodle material: " + title)
                    continue
                if kind == "File" and identity is not None:
                    self.download(identity, title, origin="module")
                elif kind in ("Page", "Assignment"):
                    url = item.get("html_url") or item.get("url")
                    body = self.request("Read Moodle " + title, lambda url=url: self.api.page(url))
                    if isinstance(body, str):
                        self.save_html("assignments" if kind == "Assignment" else "pages", item.get("id"), title, body, url)
                    else:
                        self.error("Moodle page body unavailable: " + title)
                    if "/mod/book/" in str(url):
                        self.note("Moodle Book chapters beyond the landing page were not traversed: " + title)
                else:
                    category = "recordings" if is_recording_reference(title, item.get("url")) else "other"
                    self.catalog_unavailable("moodle-module:" + str(item.get("id") or title), title,
                                             category=category,
                                             origin="assignment" if kind == "Assignment" else "course")
        self.note("Moodle support exports resources/folders and page/assignment HTML; complete course text coverage is not guaranteed")

    def result(self):
        selected = sorted(self.resource_scope) if self.resource_scope is not None else ["all"]
        self.coverage["resource_scope"] = selected
        self.coverage["filtered_by_scope"] = dict(self.filtered_by_scope)
        return {"complete": not self.incomplete and not self.errors, "platform": self.platform,
                "course": {k: self.course.get(k) for k in ("code", "name", "id")},
                "course_dir": str(self.course_root),
                "download_dir": str(self.dest), "materials_dir": str(self.dest),
                "course_folder": str(self.course_root),
                "downloaded": self.downloaded, "errors": self.errors,
                "warnings": self.warnings, "coverage": self.coverage}

    def preview_result(self):
        counts, examples = Counter(), {}
        downloadable, unavailable, unavailable_examples = Counter(), Counter(), {}
        assignment_count = 0
        assignment_examples = []
        for item in self.preview_entries:
            category = item.get("category") or "other"
            counts[category] += 1
            examples.setdefault(category, [])
            if len(examples[category]) < 5:
                examples[category].append(item.get("name"))
            if item.get("downloadable", True):
                downloadable[category] += 1
            else:
                unavailable[category] += 1
                unavailable_examples.setdefault(category, [])
                if len(unavailable_examples[category]) < 5:
                    unavailable_examples[category].append(item.get("name"))
            if "assignment" in item.get("origins", set()):
                assignment_count += 1
                if len(assignment_examples) < 5:
                    assignment_examples.append(item.get("name"))
        return {"course": {k: self.course.get(k) for k in ("code", "name", "id")},
                "platform": self.platform, "total_items": len(self.preview_entries),
                "categories": {key: {"count": counts.get(key, 0), "examples": examples.get(key, []),
                                      "downloadable_count": downloadable.get(key, 0),
                                      "not_directly_downloadable_count": unavailable.get(key, 0),
                                      "not_directly_downloadable_examples": unavailable_examples.get(key, [])}
                               for key in ("documents", "recordings", "other")},
                "assignment_materials": {"count": assignment_count,
                                         "examples": assignment_examples,
                                         "overlaps_categories": True},
                "indexes": self.coverage["indexes"], "errors": self.errors,
                "warnings": self.warnings, "complete": not self.incomplete and not self.errors}


def _collect(session):
    if session.platform == "canvas":
        session.canvas()
    elif session.platform == "moodle":
        session.moodle()
    else:
        session.error("Unsupported platform: " + session.platform)
    session._flush_files()


def preview_course(ctx, query, output_dir=None):
    course = select_course(ctx.cfg.get("courses") or [], query)
    session = DownloadSession(ctx, course, output_dir, preview_only=True)
    _collect(session)
    return session.preview_result()


def sync_course(ctx, query, output_dir=None, resource_scope=None):
    course = select_course(ctx.cfg.get("courses") or [], query)
    session = DownloadSession(ctx, course, output_dir, resource_scope=resource_scope)
    _collect(session)
    result = session.result()
    # A successful empty listing is different from a usable review source.
    if not result["downloaded"]:
        result["complete"] = False
        result["warnings"].append("No course materials were downloaded")
    return result


def isolate_profile_token(ctx):
    """A standalone review profile must never borrow another school's token."""
    if not ctx.cfg.get("exam_review_profile"):
        return
    from review_connect import isolate_token
    isolate_token(Path(ctx.home), ctx.cfg)


def isolate_profile_root(ctx):
    """Only the isolated worker drops upstream environment path overrides."""
    if not ctx.cfg.get("exam_review_profile"):
        return
    import brand
    names = {brand.env_name("ROOT")}
    names.update(str(prefix) + "_ROOT" for prefix in getattr(brand, "LEGACY_ENV_PREFIXES", ()))
    for name in names:
        os.environ.pop(name, None)


def override_courses(ctx, courses_json):
    """Use fresh course discovery for this run without changing the profile."""
    courses = json.loads(courses_json)
    if not isinstance(courses, list) or any(
        not isinstance(c, dict) or c.get("id") is None
        or not isinstance(c.get("code"), str) or not c["code"].strip()
        or (c.get("name") is not None and not isinstance(c["name"], str))
        for c in courses
    ):
        raise ValueError("--courses-json must be a list of course id/code/name objects")
    ctx.cfg["courses"] = [{k: c.get(k) for k in ("id", "code", "name")} for c in courses]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-dir", required=True, help="Existing backend root containing tools/")
    parser.add_argument("--home", help="Existing backend profile directory")
    parser.add_argument("--course", required=True)
    parser.add_argument("--courses-json", help="Fresh course id/code/name list; used in memory only")
    parser.add_argument("--output-dir")
    parser.add_argument("--preview-only", action="store_true", help="List resource categories without downloading files")
    parser.add_argument("--resource-scope", action="append",
                        choices=["documents", "slides", "assignments", "recordings", "other", "all"])
    args = parser.parse_args(argv)
    backend = Path(args.backend_dir).resolve()
    tools = backend / "tools" if (backend / "tools").is_dir() else backend
    if not (tools / "cc_config.py").is_file():
        print(json.dumps({"complete": False, "errors": ["Backend tools were not found"], "warnings": []}))
        return 2
    sys.path.insert(0, str(tools))
    ctx = None
    try:
        # Backend helpers may print notices; stdout is one JSON object only.
        with redirect_stdout(io.StringIO()):
            from review_connect import make_context
            ctx = make_context(args.home)
            if args.courses_json is not None:
                override_courses(ctx, args.courses_json)
            isolate_profile_token(ctx)
            isolate_profile_root(ctx)
            result = (preview_course(ctx, args.course, args.output_dir) if args.preview_only else
                      sync_course(ctx, args.course, args.output_dir, args.resource_scope))
        code = (2 if result.get("errors") else 0) if args.preview_only else (0 if result.get("complete") else 1)
    except CourseSelectionError as exc:
        result = {"complete": False, "errors": [str(exc)], "warnings": [], "candidates": exc.candidates}
        code = 2
    except Exception as exc:
        result = {"complete": False, "errors": ["Backend failed: " + type(exc).__name__], "warnings": []}
        code = 2
    finally:
        if ctx is not None and getattr(ctx, "_api", None) is not None:
            try:
                with redirect_stdout(io.StringIO()):
                    ctx._api.close()
            except Exception:
                pass
    print(json.dumps(result, ensure_ascii=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
