# Tuyi · DWG/DXF translation v0.4.0

Translate engineering drawings from the command line, an AI agent or an intranet browser. The same CAD engine handles title blocks, attributes, dimensions and tables. Outputs go to separate files. No desktop app or AutoCAD required.

## Quickstart

Use Python 3.10+ and pipx, or try `uvx tuyi --help`. From a checkout with dependencies installed, use `python -m tuyi`. DXF works directly. For DWG, install [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) separately on PATH or set `CAD_ODA_EXEC`.

```sh
pipx install tuyi
tuyi doctor --json
tuyi skill install --target codex
tuyi extract input --bundle -o terms.json --glossary transformer,electrical --json
```

## Agent review without API keys

Replace `input` with a directory of drawings. Run `tuyi skill show` for the workflow. Install targets include `claude`, `codex`, `cursor`, `antigravity` and custom skills directories.

Have the agent fill empty `items[].target` values in `terms.json`. Preserve codes and units. Fit each label to the smallest cell in its occurrences.

```sh
tuyi apply input --map terms.json --output-dir out --preserve-tree --json
tuyi verify out --json
tuyi pdf out --output-dir proofs --appearance 黑白 --png --json
```

Review residual text and `layout_collisions` (exit 1). Shorten overflowing labels, apply again from originals and inspect the PNGs.

## Industrial drawings

For one-step local translation, run `tuyi translate input --offline --provider off --glossary all --output-dir out`. Unmatched text may remain. Stack Chinese-to-English packs such as `transformer,electrical,mechanical`. Later matches win, with `switch` last when selected. Use `--mode en_to_zh` or `--mode zh-Hans_to_ja` for other directions.

Add `--protect-file keep.txt` consistently across extraction, application and verification. Each line is a regex or a `literal:` value. Use `--follow-xrefs` on extract and apply to process references separately. Check links and read-only proxy warnings. Use `--font auto` for SHX substitution.

## Intranet

Run `tuyi serve --offline` and open `http://127.0.0.1:8765/`. The portal and REST API use the Python standard library and local assets. See the [deployment guide](https://github.com/erict16/tuyi/blob/main/docs/INTRANET.md) for authentication, shared glossaries, internal LLMs, Docker and offline wheelhouses.

The [legacy desktop v0.2.0](https://github.com/erict16/tuyi/releases/tag/v0.2.0) remains available. MIT license. Bundled Noto Sans SC uses the SIL Open Font License.
