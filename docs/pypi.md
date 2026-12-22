# Tuyi · DWG and DXF localization

[GitHub](https://github.com/erict16/tuyi) · [中文](https://github.com/erict16/tuyi/blob/main/README.md)

![v0.4.0](https://img.shields.io/badge/version-0.4.0-146B63) ![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-35628A) ![MIT](https://img.shields.io/badge/license-MIT-444) ![Zero AutoCAD](https://img.shields.io/badge/AutoCAD-not_required-146B63)

**Tuyi is a desktop-class localization engine for DWG and DXF drawings.** Review a repeated label once across an entire drawing set. Write it back to every occurrence and inspect the result on PDF and PNG proofs.

Use the CLI, install an AI agent skill, connect an MCP client or host the browser portal and REST API on your intranet. No AutoCAD or desktop app required. MCP and HTTP add zero dependencies beyond Python’s standard library.

> **DXF works directly.** DWG requires a separate [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter) installation on PATH or via `CAD_ODA_EXEC`. [ODA limits non-member use](https://www.opendesign.com/faq/question/what-are-oda-viewer-and-oda-file-converter) to non-commercial applications. Check licensing before commercial deployment.

## Industrial drawings

- **Entity coverage** · `TEXT`, `MTEXT`, `ATTRIB`, `ATTDEF`, `MULTILEADER`, `DIMENSION`, `ACAD_TABLE`. Tuyi rejoins Chinese labels split into individual characters by CAXA.
- **Fit** · Cell boundaries and leader shelves determine usable width. The narrowest occurrence sets the shared label budget.
- **936+ industrial terms** · `transformer` (477, IEC 60076), `electrical` (227), `mechanical` (232). Add `switch` for switchgear or `arch` (`architecture`) for building plans.
- **Protected text** · Preserve standards, vector groups, steel grades, terminal and cable IDs, and personal signatures.
- **Multilingual proofs** · Target-aware fonts preserve engineering symbols such as Ø ± ° µ Ω △. Chinese signatures and bilingual labels use Noto Sans SC in proofs.

## 1 · CLI + AI skill (recommended, no translation API key)

Install with Python 3.10+. Replace `codex` with `claude`, `cursor` or `antigravity` for another agent. From a checkout with dependencies installed, use `python -m tuyi`.

```sh
pipx install tuyi
tuyi skill install --target codex
```

Put originals in `input/`. Keep outputs outside it. These five steps use Chinese to English by default.

```sh
# 1  Check the environment and ODA
tuyi doctor --json
# 2  Deduplicate and prefill glossary hits
tuyi extract input --bundle --glossary all -o terms.json
# 3  Have the agent fill empty items[].target values in terms.json, then review
# 4  Write fresh copies from the originals
tuyi apply input --map terms.json --output-dir out --preserve-tree
# 5  Check residual text, collisions and rendered sheets
tuyi verify out --json
tuyi pdf out --output-dir proofs --appearance 黑白 --png
```

Keep `protected_tokens`, units and occurrence handles intact. If `verify` exits 1, inspect `leftover_source` and `layout_collisions`. Review proxy and XREF warnings too. Check the PNGs, shorten crowded labels and reapply from the originals.

## 2 · MCP Server (stdio and intranet HTTP)

Run `tuyi mcp --print-config` for this client configuration. The client launches `tuyi mcp` and exchanges one JSON-RPC message per line.

```json
{
  "mcpServers": {
    "tuyi": { "command": "tuyi", "args": ["mcp"] }
  }
}
```

Six tools share the CLI engine.

- `tuyi_doctor` · `tuyi_extract` · `tuyi_apply` · `tuyi_translate` · `tuyi_verify` · `tuyi_pdf`
- Read `tuyi://skill` for the workflow and `tuyi://glossaries` for available packs. Supply `map_path` or inline `translations` as a source-to-target object or complete review bundle.
- Enterprise AI portals can use Streamable HTTP at `POST /mcp` on `tuyi serve`. Paths refer to the server filesystem. Remote clients need a token. Grant access only to trusted clients.

## 3 · One-step translation with glossaries or models

```sh
tuyi translate input --offline --provider off --glossary transformer,electrical,mechanical --output-dir out
```

Glossaries run first. With `off`, unmatched labels stay unchanged. Use `--provider ollama` for local Ollama or `--provider openai` with `TUYI_OPENAI_BASE` and `TUYI_OPENAI_MODEL` for intranet vLLM and other OpenAI-compatible endpoints. Offline mode blocks public translation services. Online deployments can configure keys for DeepL or Azure.

## 4 · Intranet and air-gapped teams

```sh
tuyi serve --offline --provider off --glossary-dir ./company-glossaries
```

Open the [local portal](http://127.0.0.1:8765/). All browser assets ship inline. Upload files through REST under `/api/v1/` or process server files over MCP. Set `TUYI_API_TOKEN` before binding to the LAN. See the [deployment guide](https://github.com/erict16/tuyi/blob/main/docs/INTRANET.md) for Docker, shared glossaries and platform-specific offline wheelhouses.

## CLI reference

| `tuyi` | Purpose |
| --- | --- |
| `doctor` | Inspect version, ODA and offline status |
| `extract` | Export JSON, CSV or XLSX for review |
| `apply` | Apply a reviewed map |
| `translate` | Translate with glossary priority |
| `verify` | Check residual text, collisions, proxies and XREFs |
| `pdf` | Produce PDF and per-page PNGs |
| `glossary` | List, look up or validate terms |
| `config` | Show, set or unset preferences |
| `skill` | Show or install the agent skill |
| `mcp` | Start stdio or print client config |
| `serve` | Host the portal, REST and MCP |

Code is licensed under [MIT](https://github.com/erict16/tuyi/blob/main/LICENSE). Bundled Noto Sans SC uses the [SIL OFL](https://github.com/erict16/tuyi/blob/main/fonts/NOTICE). Download the historical [desktop v0.2.0 release](https://github.com/erict16/tuyi/releases/tag/v0.2.0).
