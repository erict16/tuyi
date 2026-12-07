# tuyi: translate DWG/DXF drawings from the terminal, for you and your AI agent

`tuyi` is the command line of [Tuyi (图译)](https://erict16.github.io/tuyi/en.html), a free, open-source DWG/DXF translator for Mac and Windows. It opens a drawing, translates the title block, notes, block attributes, dimensions and tables, and writes everything into a **new** file. The original is never changed, and you do not need AutoCAD.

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

Python 3.10 or newer. Update with `pipx upgrade tuyi`. Or get the desktop app, which comes with the same command (`tuyi-cli`).

DXF works as is. DWG needs the free [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) on the same computer: on its `PATH`, or named by `CAD_ODA_EXEC`.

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
| `translate --glossary` | `all` (default), `switch`, `transformer`, `off`, or your own glossary JSON |
| `translate --provider` | `deepl` / `azure` / `ollama` / `openai`; keys are the ones saved in the desktop app's settings |
| `translate --style` | `纯译文` (translation only) / `原译对照` / `译原对照` (both) |
| `pdf --appearance` | `Chrome` (default, dark), `彩色` (white paper), `黑白` (black and white) |
| `pdf --paper` | `a4` (default), `a4l`, `a3`, `a3l` |

Each drawing prints three lines: the new file, the number of `extracted` texts and the number `translated`. Errors go to stderr with exit code 1; wrong options exit with 2.

Built-in building, electrical, switchgear and transformer terms are used first, offline. A paragraph to put in your `CLAUDE.md` or `AGENTS.md` is in [the README](https://github.com/erict16/tuyi/blob/main/README.en.md#let-your-ai-assistant-do-it).

MIT licence. The bundled Noto Sans SC font is under the SIL Open Font License. Source: [github.com/erict16/tuyi](https://github.com/erict16/tuyi).
