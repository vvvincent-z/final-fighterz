# Final Fighterz

Follow [AGENTS.md](AGENTS.md) for repository scope, evidence requirements, and development checks. The user-facing workflow lives in [skills/final-fighterz/SKILL.md](skills/final-fighterz/SKILL.md).

Install for Claude Code with:

```bash
python scripts/install.py --agent claude
```

After installation, continue the user's existing course-review goal. Reuse their course, source connection, local files, and selected review type; do not restart configuration or repeat a choice already made.

The installer refuses an existing skill by default. An authorized `--update` first backs it up outside the skills directory; `--skills-dir` and `--backup-dir` support custom locations. If a Moodle coverage limit has already been explained and the user chooses the downloaded-file scope, continue that accepted scope without asking the same question again.

The separately cached download adapter only downloads selected course materials. Do not register or route to an upstream learning skill, invoke its weekly-report/onboarding flow, or extend this task into deadlines and study planning. The workflow is download → local inventory → one review-type choice if needed → source-grounded review.

Markdown and Chinese explanations are defaults. Past-paper review is offered when verified local papers exist. `prepare` creates an agent handoff; the assistant must still read sources and produce the actual review. Available tools determine whether export and visual checks can be performed; report actual results without claiming universal host compatibility.
