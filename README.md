# 图译 · 工程图纸翻译

中文 · [English](README.en.md)

![v0.4.0](https://img.shields.io/badge/version-0.4.0-146B63) ![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-35628A) ![MIT](https://img.shields.io/badge/license-MIT-444) ![Zero AutoCAD](https://img.shields.io/badge/AutoCAD-not_required-146B63)

**图译是桌面级 DWG/DXF 本地化引擎。** 把整套图纸中的重复标注合并成一张审校表，译一次，按原位置写回每张图，再用 PDF 和 PNG 校样检查排版。

无需 AutoCAD 或桌面客户端。直接使用 CLI、安装 AI 助手技能、接入 MCP，或在内网提供网页和 REST 服务。MCP 和 HTTP 层只用 Python 标准库。

> **DXF 可直接处理。** DWG 需另装 [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter)，加入 PATH 或设置 `CAD_ODA_EXEC`。[ODA 规定](https://www.opendesign.com/faq/question/what-are-oda-viewer-and-oda-file-converter)非会员仅限非商业用途。企业部署前请确认授权。

## 工业图纸能力

- **文字与表格** · `TEXT`, `MTEXT`, `ATTRIB`, `ATTDEF`, `MULTILEADER`, `DIMENSION`, `ACAD_TABLE`. 自动合并 CAXA 拆成单字的连续中文。
- **排版** · 根据表格边线和引线平台估算可用宽度。相同译文以最窄单元格为准。
- **936+ 条工业术语** · `transformer` (477, IEC 60076), `electrical` (227), `mechanical` (232). 另有开关 `switch` 和建筑 `arch`（`architecture`）词库。
- **工程标识保护** · 识别标准号、联结组别、钢号、端子号、电缆编号和人名签字。
- **多语言校样** · 按目标语言选择字体，保留 Ø ± ° µ Ω △ 等符号。中译英后保留的中文签名和双语标注使用 Noto Sans SC 出图。

## 1 · CLI + AI 助手技能（推荐，免翻译 API Key）

用 Python 3.10+ 安装。将 `codex` 换成 `claude`、`cursor` 或 `antigravity` 即可切换助手。源码环境可用 `python -m tuyi`。

```sh
pipx install tuyi
tuyi skill install --target codex
```

将原图放在 `input/`，输出目录放在它旁边。以下五步默认中译英。

```sh
# 1  检查环境和 ODA
tuyi doctor --json
# 2  跨图去重并预填词库
tuyi extract input --bundle --glossary all -o terms.json
# 3  让助手补齐 terms.json 中空白的 items[].target，再审校
# 4  从原图写入独立目录
tuyi apply input --map terms.json --output-dir out --preserve-tree
# 5  检查残留原文、碰撞和实际出图
tuyi verify out --json
tuyi pdf out --output-dir proofs --appearance 黑白 --png
```

审校时保留 `protected_tokens`、单位和定位信息。若 `verify` 返回 1，检查 `leftover_source` 和 `layout_collisions`，同时核对代理对象和 XREF 警告。对照 PNG 缩短超宽译文，再从原图回填。

## 2 · MCP Server （stdio 与内网 HTTP）

运行 `tuyi mcp --print-config` 获取以下配置。客户端会启动 `tuyi mcp`，每行收发一条 JSON-RPC 消息。

```json
{
  "mcpServers": {
    "tuyi": { "command": "tuyi", "args": ["mcp"] }
  }
}
```

六个工具共用 CLI 引擎。

- `tuyi_doctor` · `tuyi_extract` · `tuyi_apply` · `tuyi_translate` · `tuyi_verify` · `tuyi_pdf`
- 用 `tuyi://skill` 读取流程，用 `tuyi://glossaries` 列出词库。回填时传 `map_path`，或直接传 `translations` 字典或完整审校包。
- 企业 AI 门户可通过 `tuyi serve` 的 `POST /mcp` 使用 Streamable HTTP。路径位于服务器，远程访问须配置令牌。仅向可信客户端开放。

## 3 · 一步翻译，离线词库或模型

```sh
tuyi translate input --offline --provider off --glossary transformer,electrical,mechanical --output-dir out
```

词库优先。`off` 保留未命中的原文。使用本机 Ollama 可改为 `--provider ollama`。内网 vLLM 等 OpenAI 兼容服务使用 `--provider openai`，设置 `TUYI_OPENAI_BASE` 和 `TUYI_OPENAI_MODEL`。离线模式禁止公网翻译。联网环境配置密钥后可用 DeepL 或 Azure。

## 4 · 内网与隔离网部署

```sh
tuyi serve --offline --provider off --glossary-dir ./company-glossaries
```

浏览器打开 [本机门户](http://127.0.0.1:8765/)，无需 CDN。用 REST `/api/v1/` 上传文件，或用 MCP 处理服务器上的图纸。开放局域网前设置 `TUYI_API_TOKEN`。参阅[部署指南](docs/INTRANET.md)了解 Docker、共享词库和各平台离线 wheelhouse。

## 命令速查

| `tuyi` | 用途 |
| --- | --- |
| `doctor` | 检查版本、ODA 和离线状态 |
| `extract` | 导出 JSON、CSV 或 XLSX 审校表 |
| `apply` | 按审校表写回图纸 |
| `translate` | 词库优先，按需调用模型 |
| `verify` | 检查残留文字、碰撞、代理和外部参照 |
| `pdf` | 输出 PDF 和逐页 PNG |
| `glossary` | 列出、查询、校验术语 |
| `config` | 查看、设置或清除配置 |
| `skill` | 查看或安装助手技能 |
| `mcp` | 启动 stdio 服务或打印配置 |
| `serve` | 启动内网页面、REST 和 MCP |

代码采用 [MIT](LICENSE)，随包 Noto Sans SC 字体采用 [SIL OFL](fonts/NOTICE)。旧版桌面程序见 [v0.2.0 发布页](https://github.com/erict16/tuyi/releases/tag/v0.2.0)。
