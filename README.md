<h4 align="right"><b>中文</b> · <a href="README.en.md">English</a> · <a href="README.ja.md">日本語</a> · <a href="README.ko.md">한국어</a> · <a href="README.es.md">Español</a></h4>

<p align="center">
  <a href="https://erict16.github.io/tuyi/"><img src="landing/shots/og.png" width="900" alt="图译 Tuyi，DWG/DXF File Translator：一张平面布置图，图上的字已经换成英文"></a>
</p>

<h1 align="center">图译 Tuyi</h1>
<h3 align="center">DWG / DXF 图纸翻译软件：图纸上的字，换成任何语言</h3>

<p align="center">
  <a href="https://github.com/erict16/tuyi/releases/latest"><img alt="最新版本" src="https://img.shields.io/github/v/release/erict16/tuyi?style=flat-square&color=0a84ff"></a>
  <a href="https://github.com/erict16/tuyi/releases"><img alt="下载次数" src="https://img.shields.io/github/downloads/erict16/tuyi/total?style=flat-square&color=30d158"></a>
  <img alt="Windows 10/11 x64" src="https://img.shields.io/badge/Windows-10%2F11%20x64-0078d4?style=flat-square">
  <img alt="macOS Apple 芯片" src="https://img.shields.io/badge/macOS-Apple%20芯片-111111?style=flat-square">
  <a href="LICENSE"><img alt="MIT" src="https://img.shields.io/badge/协议-MIT-6e7781?style=flat-square"></a>
  <a href="https://github.com/erict16/tuyi/stargazers"><img alt="GitHub stars" src="https://img.shields.io/github/stars/erict16/tuyi?style=flat-square&color=ffb340"></a>
</p>

<p align="center">
  <img src="docs/icons/app-rounded.png" width="20" alt=""> <a href="https://erict16.github.io/tuyi/"><b>官网</b></a> ·
  <a href="#下载"><b>下载</b></a> ·
  <a href="#让-ai-助手替你翻译"><b>AI 助手</b></a> ·
  <a href="#常见问题"><b>常见问题</b></a>
</p>

图译打开 DWG / DXF 图纸，把标题栏、注释、块属性、标注、表格里的字译好，写回图纸，另存一份新文件。**原图不动，不用装 AutoCAD。** 免费开源，Windows 和 Mac 都能用，AI 助手也能替你跑。

- **36 种语言互译**：中、英、日、韩、德、法、西、俄、越、泰……不只是中译英。
- **专业词先查术语库**：内置建筑、电气、开关、变压器常用词，对上的不联网。
- **翻译用你选的**：DeepL、Azure、DeepSeek 等 OpenAI 兼容接口，或本机 Ollama（图纸不出电脑）。
- **一次一批，直接出 PDF**：多张图一起译，黑白或彩色，A4 / A3。

## 下载

**v0.1.15，免费，不用注册。**

| 系统 | 下载 | 大小 |
| --- | --- | --- |
| Windows 10 / 11（64 位） | [安装包 Tuyi_v0.1.15_Setup.exe](https://github.com/erict16/tuyi/releases/download/v0.1.15/Tuyi_v0.1.15_Setup.exe) | 68 MB |
| Windows 免安装版 | [Tuyi_v0.1.15_windows_x64.zip](https://github.com/erict16/tuyi/releases/download/v0.1.15/Tuyi_v0.1.15_windows_x64.zip) | 84 MB |
| Mac（Apple 芯片，M1 及以后） | [Tuyi_v0.1.15_macOS_arm64.dmg](https://github.com/erict16/tuyi/releases/download/v0.1.15/Tuyi_v0.1.15_macOS_arm64.dmg) | 74 MB |

以后的版本在图译里一点就装好（设置 › 外观和更新 › 检查更新），不用再下载；也可以去 [Releases](https://github.com/erict16/tuyi/releases/latest) 下。Intel Mac 不支持。

<p><img src="landing/shots/icon-blueprint.png" width="44" alt="蓝图"> <img src="landing/shots/icon-cream.png" width="44" alt="米色"> <img src="landing/shots/icon-bold.png" width="44" alt="撞色"> <img src="landing/shots/icon-folder.png" width="44" alt="文件夹"></p>

图标有四种：蓝图（默认）、米色、撞色、文件夹，在「设置 › 外观和更新」里换。

安装包还没签名，第一次打开系统会拦，这是正常的。Windows 点「更多信息」，再点「仍要运行」。Mac 打开 DMG，把图译拖进应用程序，第一次打开时右键图标，选「打开」。

DXF 装上就能译。译 DWG 还要装免费的 [ODA File Converter](https://www.opendesign.com/guestfiles/oda_file_converter)。

## 三步译完一张图

1. **加图纸**：拖进窗口，或点「添加」。DWG、DXF 都行，一次好几张。
2. **点「翻译」**：术语库先对，剩下的交给你选的翻译。每一句都能改。
3. **拿新文件**：新文件写到下载文件夹，名字前加上语言，比如 `en_floor_plan.dxf`。原图不动。

<p align="center">
  <img src="docs/screenshots/app-home.png" alt="图译 v0.1.15：floor_plan.dxf 的 6 句都对上术语库，写出新文件">
</p>

### 译前 → 译后

| 图上的字 | 写回去的英文 | 从哪来 |
| --- | --- | --- |
| 平面布置图 | floor plan | 术语库 |
| 天花图 | reflected ceiling plan | 术语库 |
| 剪力墙 | shear wall | 术语库 |
| 隔墙定位图 | partition location plan | 术语库 |
| 配电箱 | distribution board | 术语库 |
| 接地 | grounding | 术语库 |

上面是仓库里的测试图 `tests/fixtures/floor_plan.dxf`，没填任何翻译密钥，全部由术语库译出。

<table>
  <tr>
    <td align="center" valign="top" width="50%">
      <h3>术语管理</h3>
      <img src="docs/screenshots/app-glossary.png" alt="自己的术语：进线柜写成 Incoming cabinet，断路器写成 Circuit breaker">
    </td>
    <td align="center" valign="top" width="50%">
      <h3>设置</h3>
      <img src="docs/screenshots/app-settings.png" alt="选翻译：DeepL 或 Azure，自己配的接口，或不联网的本机 Ollama">
    </td>
  </tr>
  <tr>
    <td align="center" valign="top" width="50%">
      <h3>图上怎么写</h3>
      <img src="docs/screenshots/app-write.png" alt="图纸上只留译文，或原文译文都留；PDF 选黑白或彩色、A4 或 A3">
    </td>
    <td align="center" valign="top" width="50%">
      <h3>深色</h3>
      <img src="docs/screenshots/app-dark.png" alt="深色模式">
    </td>
  </tr>
</table>

## 让 AI 助手替你翻译

在用 WorkBuddy、ChatGPT、Claude、Cursor？能在电脑上运行程序的助手，都能直接用图译。把这句话发给它：

> 我电脑上装了图译（Tuyi）。请用它把「图纸」文件夹里的 DWG / DXF 译成英文，另存新文件，原图不要改。

助手要能在你的电脑上运行程序，一般是桌面版，而且会先问你同不同意。它跑的是下面的[命令行](#命令行让-ai-助手替你翻译图纸)。

## 和别的办法比

| | 图译 | 在 AutoCAD 里手改 | 复制到网页翻译 |
| --- | --- | --- | --- |
| 要装 AutoCAD | 不用 | 要 | 要（得先把字抄出来） |
| 块属性、标注、表格 | 自动 | 一个个点开改 | 很容易漏 |
| 写回图纸 | 自动，另存新文件 | 手动 | 手动贴回去 |
| 专业词统一 | 术语库 | 靠人记 | 每次可能不一样 |
| 一次几十张 | 一起译 | 很慢 | 很慢 |
| 交给 AI 助手 | 可以 | 不行 | 不行 |
| 价格 | 免费（翻译接口用你自己的） | AutoCAD 授权 | 免费或按字数 |

老实说：图译只处理图上的文字，不改图形；机翻的质量取决于你选的翻译接口，重要图纸请让懂行的人过一遍。

## 常见问题

**怎么把 DWG 图纸里的中文翻译成英文？**
下载图译，把图纸拖进窗口，点「翻译」。译好的新文件在下载文件夹，原图不动。译 DWG 要先装免费的 ODA File Converter。

**不装 AutoCAD 能翻译 DWG 吗？**
能。图译直接读写 DXF；DWG 用免费的 ODA File Converter 转换，全程不用 AutoCAD。

**能译成哪些语言？**
36 种语言互译，包括中文（简体、繁体）、英语、日语、韩语、德语、法语、西班牙语、葡萄牙语、俄语、越南语、泰语、阿拉伯语等。桌面版直接选常用的 10 种，命令行支持全部 36 种。

**收费吗？要注册吗？**
图译免费，MIT 开源，不用注册。术语库里的词不联网直接用；其余句子用你自己的 DeepL、Azure、OpenAI 兼容接口（如 DeepSeek、通义），或本机 Ollama。

**图纸会被上传吗？**
图纸文件不上传。只有要机翻的句子会发给你选的翻译接口；用本机 Ollama 就完全不出电脑。图译不收集数据。

**哪些字会被翻译？**
单行文字、多行文字、块属性、标注、表格、标题栏，需要的话文件名也能译。

**译错了怎么办？**
每一句都能在表格里改，改完点「写出新文件」再写一次。常用的写法加进术语库，下次自动用。

**Intel 芯片的 Mac 能用吗？**
不能。Mac 版只支持 Apple 芯片（M1 及以后）。

## 给开发者

### 命令行：让 AI 助手替你翻译图纸

命令行不弹窗、不提问，跑完自己退出，所以 AI 助手和脚本都能用。上面那句话发给助手后，它跑的就是这个。

```bash
python -m tuyi translate drawings/floor_plan.dxf drawings/dims_tables.dxf --output-dir out --mode zh_to_en
python -m tuyi pdf out/*.dxf --output-dir out --appearance 黑白
```

单装命令行：`pipx install tuyi`（要 Python 3.10 以上），之后命令就是 `tuyi`，上面的 `python -m tuyi` 换成 `tuyi` 即可。在源码目录里用 `python -m tuyi`。装好的桌面版里，Windows 的 `tuyi-cli.exe` 在 `Tuyi.exe` 旁边，Mac 的在 `Tuyi.app/Contents/MacOS/tuyi-cli`。

每张图打印三行：新文件路径、`extracted` 句数、`translated` 句数。出错写到 stderr，退出码 1；参数不对退出码 2。原图不会被覆盖。

```text
out/en_floor_plan_03h17_22-11-26.dxf
extracted: 8
translated: 8
```

| 参数 | 说明 |
| --- | --- |
| `translate --mode` | `zh_to_en`（默认）、`en_to_zh`、`zh_to_fr`，或 `源_to_目标` 如 `zh-Hans_to_ja` |
| `-o` / `--output` | 只译一张时，写到这个文件 |
| `--output-dir` | 写到这个文件夹，多张也行 |
| `translate --glossary` | `all`（默认）、`switch` 开关、`transformer` 变压器、`off`，或你自己的术语 JSON |
| `translate --provider` | `deepl` / `azure` / `ollama` / `openai`，密钥用桌面版设置里存的 |
| `translate --style` | `纯译文` / `原译对照` / `译原对照` |
| `translate --translate-filename` | 文件名里的中文也译 |
| `pdf --appearance` | `Chrome`（默认，深色）、`彩色`（白纸）、`黑白` |
| `pdf --paper` | `a4`（默认竖向）、`a4l`、`a3`、`a3l` |

DWG 要本机装 ODA File Converter，放在 `PATH` 里，或设 `CAD_ODA_EXEC`。全部参数看 `python -m tuyi --help`。

想写进项目的 `AGENTS.md` / `CLAUDE.md` / Cursor 规则，可以贴这段：

```text
翻译 CAD 图纸用图译命令行（pipx install tuyi 装的用 tuyi；源码目录里用 python -m tuyi；桌面版里是 tuyi-cli）：
python -m tuyi translate <图纸.dwg 或 .dxf，可以多张> --output-dir <输出文件夹> --mode zh_to_en
成功时每张图打印新文件路径、extracted、translated。失败看 stderr，退出码不是 0。
要 PDF：python -m tuyi pdf <译好的图纸> --output-dir <输出文件夹>
不会覆盖原图。不确定参数先跑 python -m tuyi translate --help。
```

### 从源码运行

开发环境和测试见 [CONTRIBUTING.md](CONTRIBUTING.md)。欢迎提 [issue](https://github.com/erict16/tuyi/issues) 和 PR，尤其是你行业里的术语。

## 觉得有用？

点个星（Star），让更多要翻译图纸的人找到图译。也欢迎把[官网](https://erict16.github.io/tuyi/)转给同事。

## 协议

[MIT](LICENSE)。最早从 [etianwang/CAD_translator](https://github.com/etianwang/CAD_translator) 分出来。
