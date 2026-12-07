<h4 align="right"><a href="README.md">中文</a> · <b>English</b> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a> · <a href="README.es.md">Español</a></h4>

<p align="center">
  <a href="https://erict16.github.io/tuyi/en.html"><img src="landing/shots/og.png" width="900" alt="Tuyi, the DWG/DXF File Translator: a floor plan whose labels are now in English"></a>
</p>

<h1 align="center">Tuyi: DWG/DXF File Translator</h1>
<h3 align="center">Translate the text on CAD drawings into any language. No AutoCAD.</h3>

<p align="center">
  <a href="https://github.com/erict16/tuyi/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/erict16/tuyi?style=flat-square&color=0a84ff"></a>
  <a href="https://github.com/erict16/tuyi/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/erict16/tuyi/total?style=flat-square&color=30d158"></a>
  <img alt="Windows 10/11 x64" src="https://img.shields.io/badge/Windows-10%2F11%20x64-0078d4?style=flat-square">
  <img alt="macOS Apple silicon" src="https://img.shields.io/badge/macOS-Apple%20silicon-111111?style=flat-square">
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-6e7781?style=flat-square"></a>
  <a href="https://github.com/erict16/tuyi/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/erict16/tuyi?style=flat-square&color=ffb340"></a>
</p>

<p align="center">
  <img src="docs/icons/app-rounded.png" width="20" alt=""> <a href="https://erict16.github.io/tuyi/en.html"><b>Website</b></a> ·
  <a href="#download"><b>Download</b></a> ·
  <a href="#let-your-ai-assistant-do-it"><b>AI assistants</b></a> ·
  <a href="#faq"><b>FAQ</b></a>
</p>

Tuyi (图译, "drawing translation") opens a DWG or DXF file, translates the title block, notes, block attributes, dimensions and tables, and writes it all back into a **new** file. **The original stays as it is, and you do not need AutoCAD.** It is free and open source, runs on Windows and Mac, and your AI assistant can run it for you.

- **36 languages, any direction**: Chinese, English, Japanese, Korean, German, French, Spanish, Russian, Vietnamese, Thai and more. Not only Chinese to English.
- **Glossary first**: built-in building, electrical, switchgear and transformer terms are used offline.
- **Your translation service**: DeepL, Azure, an OpenAI-compatible API such as DeepSeek, or Ollama on your own computer (the drawing never leaves it).
- **Batches and PDF**: translate many drawings at once, then print to PDF in black and white or colour, A4 or A3.

## Download

**v0.1.15, free, no account.**

| System | Download | Size |
| --- | --- | --- |
| Windows 10 / 11 (64-bit) | [Installer Tuyi_v0.1.15_Setup.exe](https://github.com/erict16/tuyi/releases/download/v0.1.15/Tuyi_v0.1.15_Setup.exe) | 68 MB |
| Windows, portable | [Tuyi_v0.1.15_windows_x64.zip](https://github.com/erict16/tuyi/releases/download/v0.1.15/Tuyi_v0.1.15_windows_x64.zip) | 84 MB |
| Mac with Apple silicon (M1 and later) | [Tuyi_v0.1.15_macOS_arm64.dmg](https://github.com/erict16/tuyi/releases/download/v0.1.15/Tuyi_v0.1.15_macOS_arm64.dmg) | 74 MB |

New versions install from inside Tuyi in one click (Settings › Appearance and updates › Check for updates), no new download; they are also on [Releases](https://github.com/erict16/tuyi/releases/latest). Intel Macs are not supported.

<p><img src="landing/shots/icon-blueprint.png" width="44" alt="Blueprint"> <img src="landing/shots/icon-cream.png" width="44" alt="Cream"> <img src="landing/shots/icon-bold.png" width="44" alt="Bold"> <img src="landing/shots/icon-folder.png" width="44" alt="Folder"></p>

Four app icons: Blueprint (default), Cream, Bold and Folder. Pick one in Settings › Appearance and updates.

The installers are not signed yet, so the system stops them the first time. That is expected. On Windows, click More info, then Run anyway. On Mac, open the DMG, drag Tuyi into Applications, and the first time right-click the icon and choose Open.

DXF works right after install. For DWG, also install the free [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter).

## Three steps

The app's buttons are in Chinese for now. The Chinese name is in brackets.

1. **Add drawings**: drop them on the window, or click Add (添加). DWG or DXF, several at once.
2. **Click Translate (翻译)**: the glossary goes first, your translation service does the rest. You can edit any line.
3. **Get the new file**: it goes to your Downloads folder with the language in front, like `en_floor_plan.dxf`. The original is not changed.

<p align="center">
  <img src="docs/screenshots/app-home.png" alt="Tuyi v0.1.15: all 6 lines of floor_plan.dxf matched the glossary and the new file is written">
</p>

### Before and after

| On the drawing | Written back | From |
| --- | --- | --- |
| 平面布置图 | floor plan | glossary |
| 天花图 | reflected ceiling plan | glossary |
| 剪力墙 | shear wall | glossary |
| 隔墙定位图 | partition location plan | glossary |
| 配电箱 | distribution board | glossary |
| 接地 | grounding | glossary |

This is the test drawing `tests/fixtures/floor_plan.dxf` in this repository, translated with no API key at all: every line came from the glossary.

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <h3>Glossary</h3>
      <img src="docs/screenshots/app-glossary.png" alt="Your own terms: 进线柜 becomes Incoming cabinet, 断路器 becomes Circuit breaker">
    </td>
    <td align="center" valign="top" width="50%">
      <h3>Settings</h3>
      <img src="docs/screenshots/app-settings.png" alt="Pick a translation service: DeepL or Azure, your own API, or Ollama offline">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <h3>On the drawing</h3>
      <img src="docs/screenshots/app-write.png" alt="Keep only the translation or both texts; PDF in black and white or colour, A4 or A3">
    </td>
    <td align="center" valign="top" width="50%">
      <h3>Dark</h3>
      <img src="docs/screenshots/app-dark.png" alt="Dark mode">
    </td>
  </tr>
</table>

## Let your AI assistant do it

Using WorkBuddy, ChatGPT, Claude or Cursor? Any assistant that can run programs on your computer can use Tuyi. Send it this:

> Tuyi is installed on my computer. Use it to translate the DWG and DXF files in my "Drawings" folder into English. Save new files and do not change the originals.

The assistant has to be allowed to run programs on your computer. That usually means the desktop app, and it asks you first. It runs the [command line](#command-line-let-your-ai-assistant-translate-the-drawings) below.

## Compared with other ways

| | Tuyi | Edit by hand in AutoCAD | Copy into a web translator |
| --- | --- | --- | --- |
| Needs AutoCAD | No | Yes | Yes, to copy the text out |
| Block attributes, dimensions, tables | Automatic | Open and edit each one | Easy to miss |
| Back into the drawing | Automatic, as a new file | By hand | Paste back by hand |
| Same term every time | Glossary | Memory | Can change each time |
| Dozens of drawings | One batch | Slow | Slow |
| AI assistant can do it | Yes | No | No |
| Cost | Free (bring your own translation API) | AutoCAD licence | Free or per character |

To be fair: Tuyi changes text only, not geometry. Machine translation is only as good as the service you pick, so have someone who knows the trade check important drawings.

## FAQ

**How do I translate a DWG drawing from Chinese to English?**
Download Tuyi, drop the drawing into the window and click Translate. The new file goes to your Downloads folder and the original is not changed. For DWG, also install the free ODA File Converter.

**Can I translate a DWG without AutoCAD?**
Yes. Tuyi reads and writes DXF itself, and DWG goes through the free ODA File Converter. AutoCAD is never needed.

**Which languages does it support?**
36 languages in any direction, including Chinese (Simplified and Traditional), English, Japanese, Korean, German, French, Spanish, Portuguese, Russian, Vietnamese, Thai and Arabic. The desktop app lists the 10 most used; the command line takes all 36.

**Is it free? Do I need an account?**
Free, MIT licensed, no account. Glossary terms are used offline; other lines go to your own DeepL, Azure, OpenAI-compatible API, or Ollama on your computer.

**Are my drawings uploaded?**
No. Only the lines that need machine translation go to the service you chose. With Ollama nothing leaves your computer. Tuyi collects no data.

**Which text is translated?**
Text, multiline text, block attributes, dimensions, tables, title blocks, and the file name if you want.

**What if a line is wrong?**
Edit it in the table and write the new file again. Add the term to your glossary and Tuyi uses it next time.

**Does it run on an Intel Mac?**
No. The Mac version needs Apple silicon (M1 and later).

## For developers

### Command line: let your AI assistant translate the drawings

The command line has no dialogs and no prompts, and it exits when done, so AI assistants and scripts can use it. This is what an assistant runs after you send it the sentence above.

```bash
python -m tuyi translate drawings/floor_plan.dxf drawings/dims_tables.dxf --output-dir out --mode zh_to_en
python -m tuyi pdf out/*.dxf --output-dir out --appearance 黑白
```

To get only the command line: `pipx install tuyi` (Python 3.10 or newer); the command is then `tuyi`, so write `tuyi` where the examples say `python -m tuyi`. Use `python -m tuyi` from the source folder. In the desktop app, `tuyi-cli.exe` sits next to `Tuyi.exe` on Windows, and on Mac it is `Tuyi.app/Contents/MacOS/tuyi-cli`.

Each drawing prints three lines: the new file path, the `extracted` count and the `translated` count. Errors go to stderr with exit code 1; bad arguments exit 2. The original is never overwritten.

```text
out/en_floor_plan_03h17_22-11-26.dxf
extracted: 8
translated: 8
```

| Option | Meaning |
| --- | --- |
| `translate --mode` | `zh_to_en` (default), `en_to_zh`, `zh_to_fr`, or `source_to_target` such as `zh-Hans_to_ja` |
| `-o` / `--output` | Single drawing only: write to this file |
| `--output-dir` | Write into this folder; works for several drawings |
| `translate --glossary` | `all` (default), `switch`, `transformer`, `off`, or your own term JSON |
| `translate --provider` | `deepl` / `azure` / `ollama` / `openai`; keys come from the desktop settings |
| `translate --style` | `纯译文` / `原译对照` / `译原对照` |
| `translate --translate-filename` | Also translate Chinese in the file name |
| `pdf --appearance` | `Chrome` (default, dark), `彩色` (white paper), `黑白` |
| `pdf --paper` | `a4` (default, portrait), `a4l`, `a3`, `a3l` |

DWG needs ODA File Converter on the machine, on `PATH` or set via `CAD_ODA_EXEC`. See `python -m tuyi --help` for everything.

For your project's `AGENTS.md` / `CLAUDE.md` / Cursor rules:

```text
To translate CAD drawings, use the Tuyi command line (tuyi if installed with pipx install tuyi; python -m tuyi in the source folder; tuyi-cli in the desktop app):
python -m tuyi translate <drawing.dwg or .dxf, several allowed> --output-dir <output folder> --mode zh_to_en
On success it prints the new file path, extracted and translated for each drawing. On failure read stderr; the exit code is not 0.
For PDF: python -m tuyi pdf <translated drawings> --output-dir <output folder>
It never overwrites the original. If unsure about options, run python -m tuyi translate --help first.
```

### Run from source

See [CONTRIBUTING.md](CONTRIBUTING.md) for the dev setup and tests. Issues and pull requests are welcome, especially glossary terms from your own trade.

## Like it?

Give it a star so more people who need to translate drawings can find it, and share the [website](https://erict16.github.io/tuyi/en.html) with your team.

## License

[MIT](LICENSE). Originally forked from [etianwang/CAD_translator](https://github.com/etianwang/CAD_translator).
