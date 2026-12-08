# Host and tool compatibility

## Installation and continuity

This package is designed for skill-capable coding assistants, including Codex and Claude Code. Design intent is not a claim that every host, operating system, or version has been tested. Report the environment and commands actually verified when giving compatibility advice.

Install the packaged skill once using the project's supported installation flow. Reuse its bundled scripts and pinned adapter cache on later requests. The independently cached upstream dependency supplies existing login and LMS clients; the project's integration serves selected-course acquisition and does not register the upstream learning skill in the host. The user does not need to install another learning skill or repeat website configuration for each review. A local-only request does not need a website connection.

By default, load only the independent cache selected by `backend.lock.json` and established from the revision's SHA256-verified archive. Do not automatically import an arbitrary version from the user's installed third-party connector skill. `--backend-dir` or `EXAM_REVIEW_BACKEND` is an explicit developer override whose code is not asserted to be the pinned default. Code selection is separate from profile reuse: an existing profile's configuration, course metadata, and session can still be reused.

The repository installer accepts `--agent codex|claude` and optional `--skills-dir`. It refuses an existing same-name skill by default. An authorized `--update` backs up the old version outside the skills directory; `--backup-dir` selects that location. After installation, read the installed skill and continue the user's existing course goal.

Locate `scripts/exam_review.py` from this skill's installed folder. Do not assume the current directory is the repository root, a fixed Windows desktop path, or the original author's course directory. Use the Python interpreter available in the environment and quote paths that contain spaces.

Run the helper's actual `--help` before choosing unfamiliar arguments. Its responsibilities are separated:

| Command | Purpose | What it does not establish |
| --- | --- | --- |
| `download` | Preserve the first-run loop through optional site setup, browser login, course selection, and selected/all-course acquisition | That waiting for login or downloading some files means acquisition is complete |
| `doctor` | Inspect configuration and available tools | That every source is readable |
| `bootstrap` | Cache a pinned download adapter and verify its SHA256; `--archive PATH` supports its matching offline archive | That website login is complete |
| `setup --site URL` | Create the selected supported website connection | That course files were downloaded |
| `backend info` / `backend courses` | Inspect a connection or list its courses | That all course materials were downloaded |
| `backend login` | Start the pinned upstream `cc_session` browser login flow | That a `waiting` result means authentication succeeded |
| `backend login-check` | Confirm login through upstream `cc_session.check` | That course materials have been downloaded |
| `backend token-set` | Set a supported Canvas token through stdin | That Moodle supports Canvas tokens |
| `sync` | Acquire requested course files through the download adapter | That every website resource downloaded successfully |
| `inventory` | Discover and describe local candidate sources | That every page has been read or classification verified |
| `prepare` | Prepare the selected review handoff | That the assistant has generated or checked a final review |
| `check` | Check a Markdown document's source-citation structure against its manifest | That a solution or source interpretation is correct |

Read command results and failures. Use the returned paths and supported configuration instead of inventing another directory layout. `sync` refreshes the course list and selects one course; inspect `complete`, `coverage`, `errors`, `warnings`, and `course_dir`. Its status is retained in `.exam-review/acquisition.json`. `prepare` writes a manifest and brief carrying the acquisition status and reader gaps; these are not completed teaching material. `--exclude-source PATH` is available only for the user's explicit scope reduction. Keep tokens and connection secrets outside prompts, source indexes, examples, logs shown to the user, and generated review documents. For `backend token-set`, use stdin and avoid echoing the token.

Prefer `download` for ordinary website-backed requests. It accepts optional `--site URL`, `--course NAME`, `--all-courses`, `--destination ROOT`, repeatable `--resource-scope`, `--home`, and `--backend-dir`. Ask for a URL only when none is known, and detect the platform. Reuse existing authentication; without usable authentication, start the original browser login instead of repeatedly asking for a token. Token authentication is an explicitly chosen Canvas alternative.

An explicit course needs no second selection prompt. If several courses are available without a selected scope, show the actual course table and ask for one or all; use `--all-courses` only for an explicit all-course request. `--destination` denotes a materials root containing independent course subfolders. New profiles default to `FinalFighterz` under the real Desktop via upstream `desktop_dir`, including OneDrive redirection; existing profile roots are reused unless the user specifies a destination.

Browser login may return `dependency_commands` for missing Playwright/Chromium and necessary companion packages. Reuse available host libraries when the helper can use them; otherwise install only those missing login dependencies and retry. Do not install every upstream package. The CLI configures UTF-8 output itself.

## Source acquisition versus review content

Website access is used to obtain the user's selected course files through an authorized connection. The wrapper exposes Canvas and Moodle platform selection, subject to the download adapter's actual capabilities and the site's authentication requirements; do not imply that every LMS, Moodle deployment, or school login is supported. Reuse the connection when available. If missing or expired, request only the setup or renewal information actually needed by the supported provider. Do not run an upstream learning-skill workflow, generate its weekly report, or ask the user to install a second skill.

`setup` uses this project's download-only connection module. Reuse an existing upstream profile's configuration, course metadata, and saved session without migrating or rewriting its configuration/metadata; a new connection uses a dedicated exam-review profile. An explicitly initiated login updates the selected profile's session, so do not promise that login never writes. Neither route runs the upstream doctor/onboarding flow or registers its skill.

The integration reuses upstream `cc_session`, the Canvas session/token clients, `moodle_api.MoodleClient`, existing course metadata helpers, and Moodle structure parsing. The project supplies the selected-course orchestration and local review boundary; it does not claim those reused capabilities as new implementations.

When `download` returns `awaiting_login`, or `backend login` returns `waiting`, the user completes login in the original school window. After the user returns, call `backend login-check` for the same profile, confirm `ok`/`done`, then rerun `download` with the retained original arguments. Continue waiting or report the actual login problem if unauthenticated. Do not pass upstream `login --check` directly to the wrapper; `login-check` is its supported action.

If the adapter reports `no_window`, or the user cannot see the window after checking the taskbar, use the host's normal permission mechanism to rerun the same login command on the visible desktop, preserving `--home` and the adapter. Explain that the school login window needs to be visible. Do not change global permission settings or substitute another browser whose session the adapter cannot read.

The other high-level states are `needs_site`, `needs_course_selection`, `needs_material_selection`, `resource_preview_incomplete`, `no_materials_found`, `downloaded`, and `partial`; follow their actual missing information, preview categories, saved per-course paths, and gaps. For `needs_material_selection`, the preview has not downloaded files; show the discovered counts, examples, and assignment subset, then ask whether to use the default document-only scope, download all adapter-supported categories, or select categories. Resume with `--resource-scope documents|slides|assignments|recordings|other|all` (repeat for multiple categories). The default document scope includes supported documents and readable course/assignment pages; it skips recordings and other binary files. External links and interactive resources that cannot be downloaded are reported separately even when the user chooses all. Worker `needs_login`/`recover_with=login` is an authentication recovery; `connection_error` or `access_denied` should not trigger a repeated-login loop.

For low-level `sync --output-dir DIR`, `DIR` is the course source root and returned `course_dir`, with raw materials inside `课件/exam-review-sync/<snapshot>`. High-level `download --destination ROOT` creates independent safe course-code subfolders beneath the root. Inventory each returned course root so explicit destinations remain included in review evidence.

After an installation-plus-review request, continue in the same conversation to inventory and the actual review. For a general request to “make exam-review materials,” automatically use `past-paper` when verified papers exist and `rescue` otherwise; do not stop at a review-type menu. For a download-only request, stop at the saved originals. The user should not have to perform Python/environment setup manually when the assistant can resolve the missing necessary dependency through available host mechanisms.

No standalone download queue or worker is exposed by this project. Use foreground or host-supported asynchronous execution and report observed progress. Do not claim that a command is downloading in the background merely because the tool yielded a running session.

| Platform | Current acquisition scope | Coverage boundary |
| --- | --- | --- |
| Canvas | Accessible course files, module file references, course-page HTML, assignment descriptions and discoverable attachments | External tools/links, quizzes, discussions, locked resources, and unsuccessful reads/downloads are reported as gaps |
| Moodle | Discoverable resources/folders, page/assignment HTML and supported same-site attachments | Inline labels/section descriptions, Book chapters beyond the landing page, and interactive/external resources are not fully covered; the current adapter always reports `complete=false` |

Saved HTML does not establish that all embedded images, linked assets, or mathematical rendering resources are available offline. Record these acquisition/readability boundaries rather than claiming this integration makes complete offline copies of web pages. The download behavior itself is preserved in this integration update.

For a broad request to download course materials and produce a review, continue from successfully downloaded and readable sources when they support a useful result, even if acquisition is partial. Do not describe that result as complete or comprehensive. Report exact downloaded counts, types, and gaps in the review and final response; a Markdown inventory is supplementary and cannot replace the actual local materials folder or the review. Ask for a scope decision only when a missing resource is essential to a specific requested result, no useful sources remain, or the course is ambiguous. Moodle's `complete=false` status alone does not block useful work. Preserve the acquisition record.

After acquisition, use the local course inventory as review evidence. Do not substitute general web content for missing lecture pages, questions, or official solutions. Download status and reviewed local coverage are different facts and should be reported accurately.

Opt-in offline contract tests against the real pinned dependency verify component calls and returned states with controlled responses. They are not real-school SSO, MFA, or course-download tests. Do not infer school compatibility from those tests or from local review verification.

## Reading course files

Prefer tools already available in the current environment. Optional PDF, presentation, or document skills may improve extraction and inspection, but this skill does not require a particular host's commercial tool or another installed skill.

- **PDF:** `pypdf` is optional for the helper's machine extraction. Use an available reliable PDF tool when it is absent. Preserve page boundaries and inspect page images when a formula, chart, or scan does not extract reliably. OCR text alone may need checking against the page image. A host reader can resolve reading gaps, but the manifest's machine-checkable locations still depend on its recorded extraction; report that structural-check limit accurately.
- **PPTX:** preserve slide boundaries and inspect relevant equations, diagrams, and speaker notes when they carry requested content. Text extraction alone may miss visual information.
- **PPT:** use an available compatible reader or conversion tool. If none exists, identify the file and request a readable export; do not claim that legacy slides were parsed.
- **Other formats:** include them when requested and supported by a reliable reader. Explain the precise missing capability when a required format cannot be read.

For extracted text, reference HTML/DOCX by `paraN` and Markdown/text by `lN`. These are extraction positions rather than printed page numbers. Preserve the actual manifest source ID and location syntax when transferring citations into an export.

Do not interpret a tool's presence as a successful read. Check the resulting content and actual page/slide coverage. Pause on unreadable requested source content according to the workflow rather than inventing missing details.

## Export and inspection

Markdown is the default portable output. Use standard math delimiters and verify representative formulas in a compatible renderer when available. State when visual verification was unavailable.

For requested Word or PDF output, use the environment's available authoring and rendering tools, with optional specialized skills when present. Check the rendered result before claiming visual verification. If the requested export cannot be produced with the available tools, explain the missing capability and ask for the user's preferred alternative.

Do not ask the user to change host permissions or model effort settings as part of the ordinary review flow. Do not claim to have installed dependencies, connected to a website, rendered a file, or completed a cross-host test unless that action actually succeeded.
