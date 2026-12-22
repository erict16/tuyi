# Agent instructions

Before starting any task, read `docs/MEMORY.md` and every document in `docs/` relevant to the requested work. Treat these documents as durable project memory.

Preferred CLI is `python -m tuyi` (installed command `tuyi`). User data lives under `~/.tuyi_*`. Older Honsen filenames listed as `LEGACY_*` in `backend/app_meta.py` migrate once; do not write new files under those names.

Before handing off every task, record its completed work, current state, and any changed decision in `docs/MEMORY.md`. Update the relevant document in `docs/` when the task changes a project decision, workflow, version, packaging rule, or acceptance criterion.

## v0.4.0

Keep the CLI, packaged `skills/tuyi/SKILL.md` and intranet API in sync. The portal must work without external assets. Use only the Python standard library for HTTP. Keep ODA conversions serialized and isolate request files. See [intranet deployment](docs/INTRANET.md).

Test with `python -m unittest discover -s tests`. Build the wheel and check version, doctor and skill outside the checkout. Build separate offline kits for each target platform. Do not commit generated wheels, company glossaries or tokens.

## Cursor Cloud specific instructions

- Environment install: `pip install -r requirements.txt` (see `.cursor/environment.json`).
- Prefer `python -m tuyi` for CLI.
- Verify with `python -m unittest discover -s tests` when touching backend/CLI.
- Do not bundle ODA. Do not add paid licensing.
- Secrets (API keys for DeepL/Azure/etc.) stay in Cursor Dashboard Secrets, not in this file.
