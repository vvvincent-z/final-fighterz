"""Download one selected course through an existing, isolated jiujia backend.

This module does not import the backend until its CLI is invoked.  Tests can
provide a context with cfg/api/materials_dir without credentials or network.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import datetime, timezone
from html import escape
from html.parser import HTMLParser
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


class Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("href", "src", "data-api-endpoint") and value:
                self.links.append(value)


class DownloadSession:
    def __init__(self, ctx, course, output_dir=None):
        self.ctx, self.course, self.api = ctx, course, ctx.api
        self.code = course["code"]
        self.platform = str(ctx.cfg.get("lms") or "canvas").lower()
        self.host = str(ctx.cfg.get("canvas_host") or getattr(self.api, "host", "")).rstrip("/")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        self.course_root = Path(output_dir).expanduser().resolve() if output_dir else Path(ctx.course_dir(self.code)).resolve()
        self.dest = self.course_root / "课件" / "exam-review-sync" / stamp if output_dir else Path(ctx.materials_dir(self.code)) / "exam-review-sync" / stamp
        self.dest = self.dest.resolve()
        self.downloaded, self.errors, self.warnings = [], [], []
        self.seen_files, self.seen_html = set(), set()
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

    def download(self, file_id, label="file"):
        identity = str(file_id)
        if not identity or identity in self.seen_files:
            return
        self.seen_files.add(identity)
        self.coverage["files_discovered"] += 1
        # A directory per ID also protects against duplicate remote filenames.
        import hashlib
        key = safe_component(identity) if identity.isdigit() else hashlib.sha256(identity.encode()).hexdigest()[:20]
        target = self.dest / "files" / key
        target.mkdir(parents=True, exist_ok=True)
        max_mb = (self.ctx.cfg.get("materials") or {}).get("max_mb", 50)
        try:
            max_bytes = max(1, int(float(max_mb) * 1024 * 1024))
        except (TypeError, ValueError):
            max_bytes = 50 * 1024 * 1024
        result = self.request("Download " + label, lambda: self.api.download(file_id, str(target), max_bytes=max_bytes))
        if not isinstance(result, dict):
            if result is not None:
                self.error("Download " + label + " returned invalid metadata")
            return
        if not result.get("saved"):
            self.note("Not downloaded: " + label + " (" + str(result.get("skipped") or result.get("lock_explanation") or "locked/unavailable") + ")")
            return
        saved = Path(result["saved"]).resolve()
        if not saved.is_relative_to(self.dest) or not saved.is_file():
            self.error("Download " + label + " did not produce a file inside the destination")
            return
        self.downloaded.append({"source_id": identity, "kind": "file", **result, "saved": str(saved)})

    def save_html(self, kind, key, title, body, source_url):
        identity = (kind, str(key))
        if identity in self.seen_html:
            return
        self.seen_html.add(identity)
        folder = self.dest / kind
        folder.mkdir(parents=True, exist_ok=True)
        stem = safe_component(key) + "-" + safe_component(title)
        path, suffix = folder / (stem + ".html"), 2
        while path.exists():
            path = folder / (stem + "-" + str(suffix) + ".html")
            suffix += 1
        # Keep upstream HTML inert: scripts/iframes must not run when previewed.
        body = re.sub(r"(?is)<(script|iframe|object)\b[^>]*>.*?</\1\s*>", "", str(body or ""))
        document = ('<!doctype html><html><head><meta charset="utf-8">'
                    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'">'
                    '<title>' + escape(str(title)) + '</title></head><body><h1>' + escape(str(title)) + '</h1>'
                    '<p>Source: ' + escape(source_url) + '</p>' + body + '</body></html>')
        path.write_text(document, encoding="utf-8")
        self.coverage["html_saved"] += 1
        self.downloaded.append({"kind": kind, "name": str(title), "saved": str(path), "source_url": source_url})
        self.scan_links(body, source_url)

    def scan_links(self, body, base_url):
        parser = Links()
        parser.feed(str(body or ""))
        for link in parser.links:
            full = urljoin(base_url or self.host + "/", link)
            parsed = urlparse(full)
            if parsed.scheme not in ("http", "https"):
                continue
            if parsed.netloc.casefold() != urlparse(self.host).netloc.casefold():
                self.note("External resource was not fetched: " + parsed.netloc + parsed.path)
                continue
            match = re.search(r"/files/(\d+)(?:/|$)", parsed.path)
            if self.platform == "canvas" and match:
                self.download(match.group(1), "linked file " + match.group(1))
            elif self.platform == "moodle" and "/pluginfile.php" in parsed.path:
                self.download(full, "Moodle attachment " + unquote(parsed.path.rsplit("/", 1)[-1]))

    def canvas(self):
        cid = quote(str(self.course["id"]), safe="")
        prefix = "/api/v1/courses/" + cid
        for row in self.listing(prefix + "/files?per_page=100", "course files"):
            if row.get("id") is None:
                self.error("Course file missing ID")
            else:
                self.download(row["id"], row.get("display_name") or str(row["id"]))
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
                    self.download(content, item.get("title") or str(content))
                elif kind == "File":
                    self.error("Module file missing content ID: " + str(item.get("title") or item.get("id")))
                elif kind in ("ExternalUrl", "ExternalTool"):
                    self.note("External module item not fetched: " + str(item.get("title") or kind))
                elif kind in ("Quiz", "Discussion"):
                    self.note("Interactive module content not exported: " + str(item.get("title") or kind))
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
                    self.download(attachment["id"], attachment.get("filename") or "assignment attachment")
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
                    self.download(identity, title)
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
                    self.note("Moodle interactive/external activity not exported: " + title)
        self.note("Moodle support exports resources/folders and page/assignment HTML; complete course text coverage is not guaranteed")

    def result(self):
        return {"complete": not self.incomplete and not self.errors, "platform": self.platform,
                "course": {k: self.course.get(k) for k in ("code", "name", "id")},
                "course_dir": str(self.course_root),
                "download_dir": str(self.dest), "materials_dir": str(self.dest),
                "course_folder": str(self.course_root),
                "downloaded": self.downloaded, "errors": self.errors,
                "warnings": self.warnings, "coverage": self.coverage}


def sync_course(ctx, query, output_dir=None):
    course = select_course(ctx.cfg.get("courses") or [], query)
    session = DownloadSession(ctx, course, output_dir)
    if session.platform == "canvas":
        session.canvas()
    elif session.platform == "moodle":
        session.moodle()
    else:
        session.error("Unsupported platform: " + session.platform)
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
            result = sync_course(ctx, args.course, args.output_dir)
        code = 0 if result["complete"] else 1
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
