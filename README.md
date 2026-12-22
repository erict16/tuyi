# 图译 Tuyi · DWG / DXF 图纸翻译 v0.4.0

[English](README.en.md)

命令行、AI 助手和内网网页共用一套 CAD 引擎。可翻译标题栏、块属性、尺寸标注和表格，另存新图，保留原件。无需安装桌面端或 AutoCAD。

## 快速开始

需要 Python 3.10+。可用 `uvx tuyi --help` 试用，在源码目录装好依赖后可用 `python -m tuyi`。DXF 可直接处理。DWG 需单独安装 [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter)，加入 PATH 或设置 `CAD_ODA_EXEC`。

```sh
pipx install tuyi
tuyi doctor --json
tuyi skill install --target codex
tuyi extract input --bundle -o terms.json --glossary transformer,electrical --json
```

## 让 AI 助手翻译，无需翻译 API Key

将 `input` 换成图纸目录。用 `tuyi skill show` 查看操作说明。`--target` 可选 `claude`、`codex`、`cursor`、`antigravity` 或自定义技能目录。

让助手在 `terms.json` 中补齐空白的 `items[].target`，保留型号、单位和受保护字符，按最窄单元格控制译文长度。然后回填并出校样。

```sh
tuyi apply input --map terms.json --output-dir out --preserve-tree --json
tuyi verify out --json
tuyi pdf out --output-dir proofs --appearance 黑白 --png --json
```

核对残留原文和 `layout_collisions`。有问题时 verify 返回 1。缩短溢出标签，从原图重新回填，逐页检查 PNG。

## 工业词库和内网部署

- 只用本地词库可运行 `tuyi translate input --offline --provider off --glossary all --output-dir out`。未命中的文字可能保留原文。
- 中译英可叠加 `transformer,electrical,mechanical`（变压器、电气、机械）。[词库规则](docs/LANGUAGE_ASSETS.md)说明了合并顺序。其他方向可用 `--mode en_to_zh`、`--mode zh-Hans_to_ja` 等。
- 提取和回填时同时加 `--follow-xrefs` 可分别处理外部参照。请核对原链接和只读代理对象警告。
- 运行 `tuyi serve --offline`，打开 `http://127.0.0.1:8765/`。网页和 REST API 使用 Python 标准库，无需 CDN。Docker、离线安装包、共享词库和内部大模型配置见[内网部署手册](docs/INTRANET.md)。

旧版桌面应用仍可从 [GitHub Releases v0.2.0](https://github.com/erict16/tuyi/releases/tag/v0.2.0) 下载。项目采用 MIT 许可，随附 Noto Sans SC 字体采用 SIL Open Font License。
