# tuyi: translate DWG/DXF drawings from the terminal, for you and your AI agent

`tuyi` is the command line of [Tuyi (图译)](https://github.com/erict16/tuyi), a free, open-source DWG/DXF translator for Mac and Windows. It opens a drawing, translates the title block, notes, block attributes, dimensions and tables, and writes everything into a **new** file. The original is never changed, and you do not need AutoCAD.

It asks nothing and opens no window, so Claude Code, Codex or any agent that runs commands can use it:

```console
you    › Translate the drawings in ./site into English.

agent  $ tuyi translate site/floor_plan.dwg site/panel.dxf --output-dir out --mode zh_to_en
         out/en_floor_plan_03h17_22-11-26.dwg
         extracted: 128
         translated: 128
agent  › Both drawings are in ./out. The originals are untouched.
```

## Install

```sh
pipx install tuyi
```

Python 3.10 or newer. Update with `pipx upgrade tuyi`.

DXF works as is. DWG needs the free [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) on the same computer: on its `PATH`, or named by `CAD_ODA_EXEC`.

## Translate without an API key

Run `tuyi skill show` to see the agent instructions. Install them with `tuyi skill install`.
Extract a directory, fill the `target` fields in the JSON, then apply it to the originals.

```sh
tuyi doctor --json
tuyi extract site --bundle -o terms.json
tuyi apply site --map terms.json --output-dir out --preserve-tree
tuyi verify out --json
tuyi pdf out --png --dpi 180 --output-dir previews
```

The bundle groups identical text and keeps every occurrence. The smallest cell sets the character budget.
Verification exits with 1 for residual source text or layout collisions. Proxy and XREF warnings are advisory.
Use `--offline --provider off` with translate for local glossary matches only.

### Industrial drawings

```console
tuyi extract main.dxf --follow-xrefs --glossary transformer,electrical,./project.json --protect-file keep.txt -o terms.json
tuyi apply main.dxf --follow-xrefs --protect-file keep.txt --map terms.json --output-dir out --font auto
tuyi verify out --protect-file keep.txt --json
```

Use the same protection options throughout a job. Codes and title-block names are skipped by default. Each mixed label lists its `protected_tokens`. Providers receive only unprotected fragments. Apply rejects a changed or missing token. Repeat `--protect-regex PATTERN` or `--protect-file PATH` to add rules. UTF-8 rule files take one pattern per line. Start a comment with `#` or use `literal:` for exact text containing regex punctuation. `--no-protect-codes` disables built-in rules. Source-language and numeric filters still apply.

With `--follow-xrefs`, extract, translate and apply follow relative or sibling drawings once. Use `--output-dir` for multiple outputs. Files are translated separately and XREF links retain their original paths. Check `xref_warnings` and `proxy_warnings` in JSON. Proxy graphics are inspected on a best-effort basis and remain read-only.

Translate and apply accept `--font auto` or an explicit font filename. Automatic SHX replacement uses bundled Noto Sans SC for CJK and an installed Unicode sans-serif for other scripts. Plotting checks installed font coverage for engineering symbols.
Offline mode also accepts intranet Ollama and OpenAI-compatible URLs.

## Use

```sh
tuyi translate drawing.dxf --output-dir out --mode zh_to_en
tuyi pdf out/*.dxf --output-dir out --appearance 黑白
tuyi translate --help
```

| Option | What it does |
| --- | --- |
| `translate --mode` | `zh_to_en` (default), `en_to_zh`, `zh_to_fr`, or `source_to_target` such as `zh-Hans_to_ja` |
| `-o` / `--output` | with one drawing, write to this file |
| `--output-dir` | write into this folder; works for many drawings |
| `translate --glossary` | `all` (default), `off`, or a comma-separated stack of `switch`, `transformer`, `electrical`, `mechanical`, `architecture` and JSON/YAML paths |
| `translate --provider` | `off` / `deepl` / `azure` / `ollama` / `openai`. Environment variables override `tuyi config set` values |
| `translate --style` | `纯译文` (translation only) / `原译对照` / `译原对照` (both) |
| `pdf --appearance` | `Chrome` (default, dark), `彩色` (white paper), `黑白` (black and white) |
| `pdf --paper` | `a4` (default), `a4l`, `a3`, `a3l` |

Each drawing prints three lines: the new file, the number of `extracted` texts and the number `translated`. Errors go to stderr with exit code 1; wrong options exit with 2.

Built-in building, electrical, switchgear and transformer terms are used first, offline. A paragraph to put in your `CLAUDE.md` or `AGENTS.md` is in [the README](https://github.com/erict16/tuyi/blob/main/README.en.md#let-your-ai-assistant-do-it).

MIT licence. The bundled Noto Sans SC font is under the SIL Open Font License. Source: [github.com/erict16/tuyi](https://github.com/erict16/tuyi).
