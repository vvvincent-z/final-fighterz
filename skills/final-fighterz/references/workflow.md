# Exam-review workflow

## 1. Resolve course and acquire files

Read the user's request and retained configuration before asking questions. Carry forward an explicit course, folder, review type, week/year range, language, format, and output destination. An explicit choice made before inventory remains selected after inventory.

Use the bundled helper relative to the installed skill directory, not relative to the shell's current working directory:

```text
python "<skill-dir>/scripts/exam_review.py" --help
python "<skill-dir>/scripts/exam_review.py" doctor
python "<skill-dir>/scripts/exam_review.py" sync --course "COURSE"
python "<skill-dir>/scripts/exam_review.py" inventory --course-dir "COURSE_DIR"
```

Select only the commands and supported arguments needed for the request. Read the command result and exit status. Do not treat a failed command, missing download, or a prepared prompt as a completed review.

- **Local materials already supplied:** resolve that folder and inventory it. Website setup is unnecessary for a local-only request.
- **Website-backed course review:** reuse the existing connection and local course location; run `sync --course NAME` for the requested course before inventory, unless the user explicitly chose the existing local snapshot. Use the project's download adapter only to obtain course materials. Do not route to or install another learning skill.
- **Missing download adapter:** use `bootstrap` once to cache the revision pinned in `backend.lock.json` and verify the archive SHA256 without registering another skill. `bootstrap --archive PATH` accepts the matching offline archive. The default is this pinned independent cache, not any installed upstream code the assistant happens to discover. `--backend-dir` or `EXAM_REVIEW_BACKEND` is only an explicit development override.
- **First website connection:** inspect `doctor` or `backend info` and the integration's actual requirements. Reuse an existing upstream profile's configuration, course metadata, and saved session when present; otherwise use `setup --site URL` with `--platform canvas|moodle` when needed to create a dedicated download connection. Configuration and course metadata are not migrated or rewritten during reuse; an explicitly initiated login can update the selected profile's session. This runs the project's download-only connection module, not the upstream skill or doctor. Ask only for information absent from context and configuration. `backend courses` lists available courses. For the supported Canvas-token alternative, `backend token-set` receives stdin, not a command argument, source file, generated artifact, or echoed log.
- **Connection expired or acquisition failed:** report the precise failed step and what is needed to continue. Do not restart all configuration. If the requested review depends on missing files, ask whether the user wants to supply them or use a clearly identified existing local snapshot.

When browser login returns `dependency_commands`, first check whether available host libraries can be used by the helper. If not, install only the reported login requirements, including Playwright/Chromium as needed, then retry the login. Do not install the upstream project's entire dependency list. The CLI configures UTF-8 output itself; no separate console-encoding onboarding is required.

### Browser-login handoff

1. Run `backend login` only when authentication is needed. It uses the pinned upstream `cc_session.start_login` flow.
2. A `waiting` state means the user still needs to complete the school login. Explain that step and wait for the user to return; do not mark authentication complete or repeatedly launch login windows.
3. After the user returns, run `backend login-check`. The wrapper calls upstream `cc_session.check`; confirm an authenticated `ok`/`done` result before continuing to `backend courses` or `sync`.
4. If checking still reports waiting or a failure, retain the actual state and continue the necessary user-login handoff or report the specific problem. Do not infer success from an open window, saved cookie file, or zero exit code alone.

Do not execute an upstream `login --check` command verbatim through this wrapper. Its supported action is `backend login-check`. Code is pinned independently of the saved profile; do not solve a login issue by importing an arbitrary locally installed upstream version.

This integration reuses Jiujiastudy's login/session implementation, Canvas/Moodle clients, existing course metadata, and Moodle structure parsing. It limits orchestration to the requested course's acquisition and the subsequent local review. It does not run the upstream learning workflow or claim the reused components were built from scratch.

`sync` refreshes the course list before selecting one course. Its JSON contains `complete`, `coverage`, `errors`, `warnings`, and `course_dir`; use the returned course directory. Optional `--backend-dir DIR` and `--home DIR` select the configured adapter and data home when needed. `--output-dir DIR` selects a supported download destination; inspect the returned paths rather than assuming it is the course root.

Acquisition status is saved in `course_dir/.exam-review/acquisition.json` and carried into the later manifest. Do not erase or ignore it by preparing a new handoff. Do not infer full coverage merely because some files exist. Preserve the distinction between successful downloads, skipped files, failures, and local-only sources. A failed or incomplete acquisition that affects the requested scope is a source gap: identify it and ask whether the user wants to supply the missing material or explicitly reduce the scope. Moodle always reports `complete=false` under the current adapter because full course-text coverage is unsupported. Offer the concrete option to review only the already-downloaded files. Once the user accepts that scope, record it in `--request` and the review's coverage section, then continue without repeatedly stopping on the same accepted warning. The acquisition record remains intact. Limit acquisition to the requested course; do not enroll, submit assignments, post messages, or modify the course website.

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

If the user already chose a type or gave a sufficiently specific request, proceed with it. Otherwise, after inventory, ask one concise question, for example:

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

If lectures are absent or a required question is unreadable, identify the gap and ask how the user wants to proceed. A user's explicit choice to review papers without lecture links is allowed; retain that limitation in the deliverable instead of inventing sources.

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

If an equation, scan, table, chart label, handwritten part, or question value cannot be read reliably, pause before drafting or saving the review. Report the precise filename, page/slide, and missing part. Ask for a clearer copy or the user's preference. Do not silently skip the issue or deliver partial material while that decision is pending. Resume once the user supplies the missing content or explicitly authorizes a revised scope.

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

In the final response, link the deliverable, state its language and format, and summarize actual source and paper-year coverage. Mention relevant accepted limitations and any rendering check that could not be completed. Do not claim a full website sync, a full-course review, or an official answer without the corresponding evidence. Do not update a study dashboard, produce a weekly report, or register the output elsewhere unless the user separately requested it.
