# Working in this repository

This project has one user-facing skill: `skills/final-fighterz`. Its scope is course-material acquisition and exam review.

## Continue the user's task after installation

- Install through `scripts/install.py` for the selected host, then continue the user's current course-review request. Do not stop at an installation acknowledgement when useful authorized work remains.
- An existing skill is protected by default. Use `--update` only for an authorized update; the installer backs up outside the skills directory. `--skills-dir` and `--backup-dir` select custom locations.
- Reuse the existing course, local directory, download connection, and review type. Ask only for genuinely missing information.
- For website-backed work, download the selected course, inventory local sources, resolve the review type once, then read and write the review. A local-only request skips website setup.
- Treat “connect to Canvas, download [course] materials, and make the review” as authorization for the full workflow. If the user does not name a review type, inventory first, then choose `past-paper` when verified past papers exist or `rescue` otherwise; do not stop for the type menu.
- Before a large or mixed-category course download, run the metadata-only resource preview and show the user the discovered counts. If recordings or other files are present, or more than 30 resources were found, ask once what to download and wait. Default to all directly downloadable documents (slides, PDFs, assignments, answers, papers, and readable course pages), excluding recordings and other binary files. Show assignment resources as a subset. Report external/interactive resources the adapter cannot fetch, even when “all” is selected. Honor an explicit “all” or category choice without another prompt.
- Resume a material-choice response with `download --resource-scope`. Supported scopes are `documents`, `slides`, `assignments`, `recordings`, `other`, and `all`; multiple selections may be combined. Do not claim the preview downloaded files.
- For a broad course-review request, use all successfully downloaded, readable sources and finish a useful review when the available set supports one. Record failed, unsupported, oversized, and unreadable materials with their actual status. Ask before proceeding only when a missing item is essential to the user's specific request, no useful sources remain, or ambiguity prevents selecting a course.
- Final delivery must link both the actual local course-materials folder and the finished review document. An inventory/index Markdown file may be an optional aid; it does not replace the downloaded files or the review.
- Offer `knowledge`, `rescue`, and `custom` when the user asks to choose a review type. For a general request to produce review materials, auto-select `past-paper` when verified local papers exist and `rescue` otherwise. Offer `past-paper` only when the local documents have been verified as papers. An explicit user choice needs no repeated menu.
- Default to Markdown with Chinese explanations and preserved English questions. Do not ask the user to reconfirm these defaults.
- When the user explicitly chooses already-downloaded files as the scope, continue within that scope and retain its limits. Do not repeatedly stop on the same accepted Moodle coverage warning.

## Keep the download adapter scoped

Use **CourseBridge（课程连接层）** as the connection layer's display name in code comments, product documentation, and release notes. Keep a single linked source acknowledgement in README, preserve original dependency attribution and licensing in `THIRD_PARTY_NOTICES.md`, preserve real download URLs in the lock file, and retain exact external protocol identifiers needed for legacy-profile compatibility.

The separately cached adapter is used only to obtain course materials. Do not install or invoke an upstream learning skill, run its onboarding workflow, or produce weekly reports, deadlines, or study plans. Do not change host permissions or model effort settings.

Connection credentials and downloaded school materials must not be committed. Do not pass tokens as command arguments or expose them in logs or review output. Follow the supported login/token flow.

For missing browser-login dependencies, inspect the returned `dependency_commands`, reuse available host libraries when usable by the helper, and install only the necessary login components. Do not install every upstream dependency. `pypdf` is optional; use an available reliable PDF reader when appropriate and report any remaining source-index or structural-check limitation accurately.

## Preserve evidence

Read `skills/final-fighterz/SKILL.md` and the relevant references before changing the review workflow. Treat inventory classifications as hints until checked against contents. Preserve source IDs, precise page/slide/text locations, the separation of source facts from derivations, and the rule to pause on unreadable requested material.

`prepare` creates an agent handoff, not a finished review. Structural checks do not establish the correctness of a solution. Do not claim website coverage, rendering, or cross-host verification without actually performing it.

Use the self-authored `examples/demo-course` materials for demonstrations; identify them as synthetic. Do not modify the user's original installed skill or personal course sources when working on this repository.

For executable changes, run the relevant tests, including `python -m unittest discover -s tests -v` when the tool workflow changes. Record the actual environment and limits of validation. Keep public documentation aligned with the implemented CLI rather than inventing flags or compatibility claims.
