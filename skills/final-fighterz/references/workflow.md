# Exam-review workflow

## 1. Resolve course and acquire files

Read the user's request and retained configuration before asking questions. Carry forward an explicit course, folder, review type, week/year range, language, format, and output destination. An explicit choice made before inventory remains selected after inventory.

Use the bundled helper relative to the installed skill directory, not relative to the shell's current working directory:

```text
python "<skill-dir>/scripts/exam_review.py" --help
python "<skill-dir>/scripts/exam_review.py" doctor
python "<skill-dir>/scripts/exam_review.py" download --course "COURSE"
python "<skill-dir>/scripts/exam_review.py" inventory --course-dir "COURSE_DIR"
```

Select only the commands and supported arguments needed for the request. Read the command result and exit status. Do not treat a failed command, missing download, or a prepared prompt as a completed review.

- **Local materials already supplied:** resolve that folder and inventory it. Website setup is unnecessary for a local-only request.
- **Website-backed course review:** prefer `download` for the requested course before inventory, unless the user explicitly chose the existing local snapshot. Carry the original goal through connection, login, course selection, and download; do not stop after installation or require a new user request. Use the adapter only to obtain course materials, without routing to another learning skill.
- A request that combines website acquisition and “make/produce exam-review materials” authorizes the end-to-end flow. If it names a course and asks for a review without choosing a type, inventory first and select `past-paper` when verified local past papers exist or `rescue` otherwise; do not ask the review-type menu.
- Before downloading a large or mixed-category course, use the metadata-only preview to list document, recording, and other-resource counts. If recordings/other resources are present or more than 30 items were found, ask once which categories to download and wait. Default to all directly downloadable documents, including lecture slides/PDFs, assignment sheets/answers, papers, and readable course/assignment pages; skip recordings and other binary files. Show assignment materials as a subset of the category counts. Identify external/interactive resources that the adapter cannot download and report them as gaps, including when the user chooses all. If the user already specified “all” or a category, proceed without this question.
- **Missing download adapter:** use `bootstrap` once to cache the revision pinned in `backend.lock.json` and verify the archive SHA256 without registering another skill. `bootstrap --archive PATH` accepts the matching offline archive. The default is this pinned independent cache, not any installed upstream code the assistant happens to discover. `--backend-dir` or `EXAM_REVIEW_BACKEND` is only an explicit development override.
- **First website connection:** let `download` reuse the existing profile and authentication or establish the missing connection. Ask only for a missing website URL; use `--site URL` and detect the platform rather than asking the user to choose Canvas/Moodle. Low-level `setup` remains available for diagnostics but is not a separate user onboarding task. Configuration and course metadata are not migrated or rewritten during profile reuse; an explicitly initiated login can update the selected profile's session. No upstream skill or doctor flow is invoked. If authentication is unusable, enter the original browser login instead of repeatedly requesting a token. The stdin-based `backend token-set` path is only an explicit Canvas-token alternative.
- **Connection expired or acquisition failed:** report the precise failed step and what is needed to continue. Do not restart all configuration. If some files failed, are too large, or unsupported, keep the acquisition record and continue a broad review using the successful readable files when they support useful work. Ask for input only if a missing file is essential to a specific requested result, no useful sources remain, or the course selection is ambiguous.

When browser login returns `dependency_commands`, first check whether available host libraries can be used by the helper. If not, install only the reported login requirements, including Playwright/Chromium as needed, then retry the login. Do not install the upstream project's entire dependency list. The CLI configures UTF-8 output itself; no separate console-encoding onboarding is required.

### High-level download and login loop

1. Run `download`, preserving any known `--site URL`, `--course NAME`, `--all-courses`, `--destination ROOT`, `--home`, and explicit development `--backend-dir`. The user need not supply all of them. If the site is unknown, ask for the website URL once and resume with it.
2. Reuse usable authentication. Without it, `download` starts the pinned upstream `cc_session.start_login` browser flow and returns `awaiting_login` (the underlying worker may report `waiting`). Explain that the user needs to complete school login and wait for them to return; do not mark authentication complete or repeatedly launch windows.
3. When the user says they have logged in, run `backend login-check` for the same selected profile. The wrapper calls upstream `cc_session.check`; confirm authenticated `ok`/`done`, then rerun `download` with the original arguments. Do not replace the retained course goal with a fresh setup task.
4. If checking still reports waiting or failure, retain the actual state and explain the specific next step. An open window, saved cookie file, or zero exit code alone is not proof of login.
5. If several courses exist and neither one course nor all courses were requested, show a concise actual course table. Ask the user to select one or all. An explicit unique course proceeds without another selection prompt; `--all-courses` requires the user's explicit all-course request.
6. Treat `--destination ROOT` as the materials root; each course has its own subdirectory. Without it, reuse an existing profile's root. For a new profile, default to `FinalFighterz` under the system's real Desktop, using upstream `desktop_dir` so Windows/OneDrive redirects are respected. Do not ask the user to reselect a destination already stated.
7. When `download` returns `needs_material_selection`, present the returned category counts and up to five examples, state the document-only default, and wait for the user's scope choice. Resume with the retained request plus `--resource-scope`; `documents`, `slides`, `assignments`, `recordings`, `other`, and `all` are supported, and several scopes may be repeated. Do not treat the preview as a download.
8. Inspect the download result and per-course paths/coverage. For a review request, continue to local inventory and the retained type or automatic route (`past-paper` with verified papers, otherwise `rescue`). For a pure download request, deliver the original-file locations and actual acquisition limits, then stop without a review-type menu.

Do not hard-code a school, login method specific to one institution, or an expected course count. The user only needs to supply missing site information, complete necessary school authentication, and choose a course/destination when that choice is needed. Handle available interpreters and missing necessary dependencies yourself through the host's normal mechanisms.

This project currently has no independent background download queue. A command may run in the foreground or through a host's asynchronous execution support; report its observed progress and completion accurately. Do not call it a background download simply because the command has not returned. Do not promise the upstream queue/worker behavior through this wrapper.

Handle the high-level result rather than guessing the next step:

| `download` state | Continue with |
| --- | --- |
| `needs_site` | Ask only for the missing website URL, then retain the request and resume |
| `awaiting_login` | User login, `backend login-check`, then rerun the retained `download` arguments |
| `needs_course_selection` | Show the returned course table and ask for one/all only if not already specified |
| `needs_material_selection` | Show actual category counts/examples and assignment subset; identify resources that cannot be downloaded; default to all documents and wait for a category choice before downloading |
| `resource_preview_incomplete` | Report the failed inventory step; no download has started |
| `resource_preview_failed` | Report the preview command failure; no download has started |
| `no_materials_found` | Report that no downloadable materials were discovered |
| `downloaded` | Inspect per-course paths and coverage, then inventory/review or finish a download-only request |
| `partial` | Record per-course gaps; continue a broad review from successful readable sources when useful evidence remains, and disclose the coverage boundary |

Worker authentication failures use `needs_login` with `recover_with=login`. Recover those through login. `connection_error` and `access_denied` represent different problems; report and handle the actual connection/access issue instead of repeatedly opening login windows. Preserve returned `dependency_commands` when resolving a missing dependency.

Do not execute an upstream `login --check` command verbatim through this wrapper. Its supported action is `backend login-check`. Code is pinned independently of the saved profile; do not solve a login issue by importing an arbitrary locally installed upstream version.

CourseBridge is the display name of the course connection layer. This integration reuses third-party login/session implementation, Canvas/Moodle clients, existing course metadata, and Moodle structure parsing; see [third-party attribution](../THIRD_PARTY_NOTICES.md). It limits orchestration to the requested course's acquisition and the subsequent local review. It does not run the upstream learning workflow or claim the reused components were built from scratch.

`sync --course NAME` remains a low-level single-course entry point. It refreshes the course list; its JSON contains `complete`, `coverage`, `errors`, `warnings`, and `course_dir`. With `sync --output-dir DIR`, `DIR` is that course's source root and returned `course_dir`; raw materials are saved under `DIR/课件/exam-review-sync/<snapshot>`. High-level `download --destination ROOT` creates an independent safe course-code subfolder under `ROOT` for each selected course and uses it as that course root. Use the returned per-course roots for inventory so a chosen destination does not drop sources from the review.

Acquisition status is saved in `course_dir/.exam-review/acquisition.json` and carried into the later manifest. Do not erase or ignore it by preparing a new handoff. Preserve the distinction between successful downloads, skipped files, failures, and local-only sources. For a broad request to download course materials and make a review, successful readable files are the working scope when they support a useful result; do not ask the user to re-approve that scope merely because some resources failed. Report exact gaps (including unsupported or oversized media) inside the review and in the final response, and describe the deliverable as based on the available files rather than comprehensive. Ask before proceeding only when a missing resource is essential to a specific requested result, no useful sources remain, or the course is ambiguous. Moodle always reports `complete=false` under the current adapter because full course-text coverage is unsupported; this alone does not block a useful review. The acquisition record remains intact. Limit acquisition to the requested course; do not enroll, submit assignments, post messages, or modify the course website.

## 2. Inventory local sources before selecting a type

Resolve the course by code or name. A clear prefix can identify a single longer course code. When two or more courses remain plausible, ask the user to choose rather than guessing. For a multi-course request, keep each course's evidence and deliverable separate.

By default, consider all relevant local PDF, PPT, and PPTX files recursively within the selected course folder, respecting the requested week/year scope. Include another format when the user requested it and a reliable reader is available. Exclude `.coach`, every `产出` directory, the configured output directory, hidden tool metadata, and files outside the selected scope. Do not use a previous generated review as primary course evidence.

Use the helper inventory as a starting point, then inspect document contents to verify:

- source filename and format;
- lecture, assignment, worked-example, past-paper, or other role;
- detectable weeks, paper years, question numbers, and page/slide coverage;
- readability and any uncertain portions;
- lecture-to-problem relationships that can support source links.

Filenames are clues. A course outline is not a paper; an assignment is not an exam; a solutions sheet alone does not establish the original question. If the document itself does not establish the year or week, label it unknown. Use physical PDF page indices consistently and distinguish printed page numbers when they differ. Presentation references use slide numbers.

An inventory entry is not proof that every page was read. Record actual reviewed coverage and carry unresolved extraction issues forward. The user does not need a separate checklist deliverable before receiving the review.

`inventory --course-dir DIR --out JSON` can save the source inventory when required by the calling flow. Do not invent classifications from an inventory's filename-based hints; verify them from contents before offering `past-paper`.

## 3. Resolve the review type once

If the user chose a type, proceed with it. For a general request to produce exam-review materials, inspect the sources and automatically use `past-paper` when verified papers exist or `rescue` otherwise. If neither condition applies and the user has not asked for a review deliverable, ask one concise question, for example:

> 资料已盘点。你想做哪种复习：①知识点精讲，结合讲义和 assignment 例题；②综合考前急救，由我按现有资料组合；③自定义要求？

Only when verified local past papers exist, append:

> ④历年卷精讲，以题目和解法为主，并回链相关课件页。

State a material gap in the same question when it affects the choices, such as the absence of any past papers. Do not advertise the fourth option for a filename-only guess. Do not re-ask the type after receiving the answer, after preparing the handoff, or after a source update within the same request. Clarify a genuinely missing constraint without repeating the menu.

### `knowledge`: knowledge explanations with examples

Organize by topic. For each topic, explain the meaning of its concepts, the relevant formula and variables, assumptions and application conditions, and the connection to neighboring topics. Use worked examples from lecture notes and assignments where available. Show the solution process and why the method applies, with the original source location. Do not substitute a bare topic checklist for the requested explanations.

### `rescue`: integrated exam preparation

Choose the combination based on available material and the user's stated scope or time constraints. Avoid another submodule questionnaire.

- When past papers are available, use representative question types to organize the review: recognition cues, source question, worked solution, then supporting concepts and lecture-page links. Add another example only when it introduces a material variant.
- With lectures and assignments but no past papers, combine essential concepts with representative supplied problems. Identify these as course or assignment examples; do not describe their frequency in exams.
- With only lectures, build a focused concept-and-example review from those lectures. Explain the limited evidence for exam emphasis.
- With only papers, explain the supported questions and methods; ask for lectures if the user requires lecture-backed knowledge links. Do not fabricate those links.

Describe the chosen emphasis briefly inside the review. Do not turn observed repetition into predictions or guarantee coverage of the actual exam. Generate extra practice only when requested.

### `custom`: the user's own requirements

Follow the requested topics, structure, problem selection, language, and format. This can include a particular assignment problem, a mixed selection, or a mock quiz. Ask only about a missing requirement that materially prevents completion.

If a mock quiz is requested without a specified count, use five questions grounded in the supplied scope and place the explained answers after all questions. Mark generated questions as new practice. Do not invent source quotations or authentic examination status.

### `past-paper`: questions first, knowledge second

Require verified local papers. State which papers and questions are covered. Group questions by type when useful, retain the year and question number, and explain recognition cues, calculations, and solution steps. After the worked solution, explain the knowledge needed and cite the specific lecture page or slide supporting it. An assignment can be a supporting example but must retain its correct source label.

If lectures are absent and the user requires lecture links, or a specific requested question is unreadable, identify the gap and ask how the user wants to proceed. For a general paper review, solve the readable questions and state that lecture-linked knowledge references were unavailable; never invent sources.

### Prepare the agent handoff

After the type is resolved, run:

```text
python "<skill-dir>/scripts/exam_review.py" prepare --course-dir "COURSE_DIR" --mode knowledge --format md --language zh
```

Substitute the selected mode: `knowledge`, `rescue`, `custom`, or `past-paper`. Supported output values are `--format md|docx|pdf` and `--language zh|en|bilingual`; omit them when using their defaults. `custom` requires `--request TEXT`; pass the user's actual requirements as a properly quoted argument, preserving their meaning. `--course NAME` can provide the display course name. `--date YYYY-MM-DD` can preserve the user's date when it differs from the execution host's date.

Only after the user explicitly narrows the scope may `--exclude-source PATH` omit a source, using its course-relative inventory path. It can be repeated. Do not use it to silently hide a reader gap, and do not treat exclusions as resolving website resources that were never downloaded. Record the accepted scope and remaining acquisition boundary in the handoff and final review.

Read the resulting `.exam-review` manifest and brief. They are agent inputs, not review deliverables. Check `manifest.acquisition` and `reader_gaps`; the existence of these files is not approval to continue past a gap. Preserve stable source IDs in citations and use the returned `output_path` as the suggested destination unless the user specified another destination. The assistant must still read the actual sources, solve questions, compose the review, and perform the checks below.

## 4. Read and solve against evidence

Use course documents and supplied papers as the authority. The prior website-acquisition phase does not authorize external answer searches. Do not fill a source gap with a web explanation presented as course content.

For each key explanation or solved question, preserve:

- source filename and page or slide;
- paper year and question number, when identifiable;
- quantities, units, symbols, conditions, and the distinction between given facts and derived steps;
- links from the solution's supporting knowledge to the relevant lecture locations.

Use manifest-backed citations such as `[src-ID:p3]` for a physical PDF page, `[src-ID:s5]` for a presentation slide, `[src-ID:para4]` for an extracted HTML/DOCX paragraph, and `[src-ID:l7]` for a Markdown/text line, with the actual source ID substituted. Extracted paragraph indices are not printed page numbers. Keep a human-readable source list mapping each source ID to its filename. Do not fabricate an ID or use a location the reader did not inspect.

Quote or show enough of a question to make the solution understandable without reproducing an entire paper. For English questions, preserve the English original and provide Chinese meaning and explanation by default. A translated question must retain the same conditions. Label a newly derived solution as a worked solution; call it official only when a supplied official solution establishes that.

When analyzing several years, state both count and actual coverage, for example “4 papers from 2022–2025.” Distinguish a topic appearing in three supplied papers from three questions in one paper. Use marks only when the source supplies them. Do not infer difficulty, trends, future probabilities, or guaranteed topics without evidence.

If a specific requested question, equation, scan, table, chart label, handwritten part, or value cannot be read reliably, pause work on that dependent part. Report the precise filename, page/slide, and missing content, and ask for a clearer copy or the user's preference. For a broad review, continue with the remaining readable sources if they support a useful document; identify the unreadable parts and avoid claims that depend on them. Do not silently invent missing content.

## 5. Compose and verify the requested document

Defaults are Markdown and Chinese explanations. Do not ask the user to reconfirm them. Accept explicit `docx`, `pdf`, `english`, and `bilingual` requests. Preserve technical terminology, variable names, and abbreviations consistently. Full bilingual output pairs each English paragraph with its Chinese counterpart, English first.

Use one coherent document per course. Adapt headings to the chosen type, generally including:

1. Course, requested scope, and actual source coverage.
2. Main explanations and/or question-type sections.
3. Requested practice and its explained answers, if any.
4. Source references and limitations accepted by the user.

For question-based sections, keep the order question → solution → supporting knowledge. Avoid duplicating an explanation across modules. A source index supports the review; it does not replace teaching or worked solutions.

In Markdown, use `$...$` for inline math and `$$...$$` on separate lines for display math. Do not put equations intended to render inside code spans or fences. Inspect saved source for matched delimiters, intact braces, subscripts, superscripts, fractions, and consistent units. Check representative inline and display formulas in the target preview if available; otherwise use conservative standard LaTeX and say that visual rendering could not be verified.

For Word or PDF, use available creation and rendering tools. Inspect representative pages, equations, tables, and page breaks, and fix visible problems. If the requested export or rendering is unavailable, state the missing capability and ask for a workable alternative; do not rename another format to mimic the requested output or claim an unperformed check.

## 6. Save and deliver

Use the user's destination when specified. Otherwise create `产出/考试复习` under the selected course folder. Use a filename containing the course, scope or review type, and the current date. Add `-02`, `-03`, and so on for collisions; do not overwrite earlier work. Keep source files unchanged.

Verify the saved file is readable and local source links resolve. Check that citations correspond to actual inspected pages and that the stated scope does not exceed the examined evidence. Neither `inventory` nor `prepare` alone satisfies this verification.

For a Markdown review, run the available structural check against the prepared manifest:

```text
python "<skill-dir>/scripts/exam_review.py" check --manifest "MANIFEST_JSON" --document "REVIEW_MD"
```

Inspect the result and correct relevant structural issues. This checks citation syntax and manifest references; it does not establish the correctness of an explanation, a calculation, or the cited page's meaning. For Word/PDF, retain source mapping during export and inspect citations in the rendered output; do not claim that this Markdown checker validates a binary document.

In the final response to a website-backed review, give separate direct links to the actual local course-materials folder and the finished review document. Include the folder's absolute path when a clickable directory link is unsupported. A generated Markdown inventory/index is optional and must never stand in for either the downloaded source files or the review. Summarize actual downloaded file counts/types and paper-year coverage; identify failed, oversized, unsupported, or unreadable materials. Mention any rendering check that could not be completed. Do not claim a full website sync, a full-course review, or an official answer without evidence. Do not update a study dashboard, produce a weekly report, or register the output elsewhere unless the user separately requested it.
