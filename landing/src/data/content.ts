export type Lang = 'zh' | 'en';

export interface PageCopy {
  langAttr: string;
  title: string;
  description: string;
  skip: string;
  brand: string;
  navHow: string;
  navAi: string;
  navFaq: string;
  navInstall: string;
  langSwitch: string;
  eyebrowBadge: string;
  eyebrowText: string;
  heroTitleHtml: string;
  heroLead: string;
  heroCtaPrimary: string;
  heroCtaSecondary: string;
  heroNotePrefix: string;
  chipsKicker: string;
  chipsTitle: string;
  chipsSub: string;
  chipsHtml: string[];
  howKicker: string;
  howTitle: string;
  steps: { title: string; body: string }[];
  featKicker: string;
  featTitle: string;
  feat1Title: string;
  feat1Body: string;
  feat1Engines: string[];
  feat2Title: string;
  feat2Body: string;
  feat3Title: string;
  feat3Body: string;
  feat4Title: string;
  feat4BodyHtml: string;
  feat5Title: string;
  feat5BodyHtml: string;
  aiKicker: string;
  aiTitle: string;
  aiSub: string;
  aiPrompt: string;
  copy: string;
  copied: string;
  termLines: [string, string][];
  installKicker: string;
  installTitle: string;
  installSubSuffix: string;
  installCard1Title: string;
  installCard1Desc: string;
  installPrompt: string;
  installCard1Small: string;
  installCard2Title: string;
  installCard2Desc: string;
  installCmd: string;
  installCard2SmallHtml: string;
  installFootHtml: string;
  faqKicker: string;
  faqTitle: string;
  faqs: { q: string; aHtml: string }[];
  closingTitle: string;
  closingPrimary: string;
  closingSecondary: string;
  footerCreditHtml: string;
  footerReleases: string;
  footerIssues: string;
}

export const CONTENT: Record<Lang, PageCopy> = {
  zh: {
    langAttr: 'zh-Hans',
    title: '图译 Tuyi：DWG / DXF 图纸翻译引擎，免费开源，不用 AutoCAD',
    description:
      '图译 Tuyi（DWG/DXF Localization Engine）把 CAD 图纸上的文字译成任何语言，写回图纸，另存新文件。原图不动，不用装 AutoCAD。纯命令行、AI Skill、零依赖 MCP 与内网服务，免费开源。',
    skip: '跳到安装',
    brand: '图译 Tuyi',
    navHow: '怎么用',
    navAi: 'AI 助手',
    navFaq: '问答',
    navInstall: '安装',
    langSwitch: 'English',
    eyebrowBadge: '免费开源',
    eyebrowText: 'DWG/DXF Localization Engine',
    heroTitleHtml: '图纸上的字，<br /><em>换成任何语言</em>',
    heroLead:
      '图译打开 DWG / DXF，把标题栏、注释、块属性、标注、表格里的字译好，写回图纸，另存一份新文件。原图不动，不用装 AutoCAD。',
    heroCtaPrimary: '安装图译',
    heroCtaSecondary: '在 GitHub 上点星',
    heroNotePrefix: 'Windows · macOS · Linux · CLI / AI Skill / MCP · ',
    chipsKicker: '图上的字',
    chipsTitle: '该译的，一个都不落。',
    chipsSub: '36 种语言互译。内置 936+ 工业术语库先匹配，型号、标准号、联结组与人名签名自动保护。',
    chipsHtml: [
      '单行文字 <code>TEXT</code>',
      '多行文字 <code>MTEXT</code>',
      '块属性 <code>ATTRIB</code>',
      '多重引线 <code>MULTILEADER</code>',
      '标注 <code>DIMENSION</code>',
      '表格 <code>TABLE</code>',
      '标题栏',
      '外部参照 <code>XREF</code>',
    ],
    howKicker: '三步闭环',
    howTitle: '提取、翻译、写回校样，全程不碰原图。',
    steps: [
      {
        title: '提取审校表',
        body: '跨整套图纸去重，先用术语库预填，并测算每处表格单元格的字宽预算。',
      },
      {
        title: 'AI 补全或一步直译',
        body: '交给 AI 助手零 Key 补全剩余译文，或用本地 Ollama、内网模型、DeepL、Azure 一步跑完。',
      },
      {
        title: '写回图纸并出校样',
        body: '按原位置写回新文件，自动核对残留与溢出，直接输出黑白或彩色 PDF / PNG 校样。',
      },
    ],
    featKicker: '为什么用图译',
    featTitle: '为工程图纸做的本地化引擎，不是贴进网页的翻译。',
    feat1Title: '任何语言，零 Key 或自选引擎',
    feat1Body:
      '36 种语言互译。搭配 AI 助手（Skill / MCP）无需额外翻译 API Key；也支持本机 Ollama、内网 OpenAI 兼容接口、DeepL 与 Azure。',
    feat1Engines: ['AI Skill', 'MCP', 'Ollama 本机', 'OpenAI 兼容', 'DeepL / Azure'],
    feat2Title: '原图不动，自动适配图框与单元格',
    feat2Body:
      '译文写回新文件，不改原图。标题与表格文字按单元格和引线平台空间自动缩放，CAXA 单字拆分自动重组。',
    feat3Title: '936+ 工业术语与型号保护',
    feat3Body:
      '内置变压器（IEC 60076）、电气、机械、开关、建筑词库，自动保护标准号、钢号、端子号与人名签名。',
    feat4Title: '整套图纸与 XREF',
    feat4BodyHtml:
      '支持递归目录、跟随外部参照 <code>--follow-xrefs</code>、还原目录树与 <code>--keep-name</code> 保持参照路径。',
    feat5Title: 'PDF / PNG 校样与内网服务',
    feat5BodyHtml:
      '一键出黑白或彩色 A4 / A3 图纸校样；也可运行 <code>tuyi serve --offline</code> 给团队起零依赖内网网页与 REST API。',
    aiKicker: '交给 AI',
    aiTitle: '一句话，让 AI 助手译完整个文件夹。',
    aiSub: '装好 Skill 或接上 MCP 后，助手自动完成提取、补全译文、写回、核对溢出和出图校样，不弹窗、不打断。',
    aiPrompt:
      '用图译（Tuyi）把「图纸」文件夹里的 DWG / DXF 译成英文，另存到「译好」目录，原图不要改，最后导出黑白 PDF 和 PNG 让我检查。',
    copy: '复制',
    copied: '已复制',
    termLines: [
      ['c', '# 零 API Key 闭环：提取 → 写回 → 核对 → 出图'],
      ['cmd', 'tuyi extract 图纸 --bundle -o terms.json --glossary all'],
      ['ok', 'terms.json (unique: 14, glossary: 12)'],
      ['cmd', 'tuyi apply 图纸 --map terms.json --output-dir 译好 --keep-name'],
      ['ok', '译好/floor_plan.dxf'],
      ['cmd', 'tuyi verify 译好 --json && tuyi pdf 译好 --output-dir 校样 --appearance 黑白 --png'],
      ['ok', '校样/floor_plan.pdf · floor_plan.png'],
    ],
    installKicker: '安装',
    installTitle: '把这段话发给你的 AI 助手，直接装好。',
    installSubSuffix: ' · MIT 开源 · Python 3.10+ · Windows / macOS / Linux',
    installCard1Title: 'Prompt 一键安装（推荐）',
    installCard1Desc:
      '复制发给 Claude Code、Codex、Cursor、Antigravity 等助手，自动装好 CLI、Skill 并检查环境。',
    installPrompt:
      '帮我安装图译（Tuyi）：运行 pipx install tuyi（没装 pipx 就用 pip install tuyi），装好后运行 tuyi skill install 把技能装到当前助手里，再运行 tuyi doctor --json 检查环境和 ODA File Converter。',
    installCard1Small: '装完后直接让助手翻译你的图纸文件夹即可，不需要手动记任何参数。',
    installCard2Title: '命令行 / MCP / 内网',
    installCard2Desc: '自己敲两行命令装好，或接进 MCP 客户端与团队内网。',
    installCmd: 'pipx install tuyi\ntuyi skill install --target claude',
    installCard2SmallHtml:
      '支持 <code>--target claude|codex|cursor|antigravity</code>。MCP 配置跑 <code>tuyi mcp --print-config</code>，内网网页跑 <code>tuyi serve --offline</code>。',
    installFootHtml:
      'DXF 装上就能译。译 DWG 需另装免费的 <a href="https://www.opendesign.com/guestfiles/oda_file_converter">ODA File Converter</a>。历史桌面安装包保留在 <a href="https://github.com/erict16/tuyi/releases/tag/v0.2.0">v0.2.0 Release</a>。',
    faqKicker: '问答',
    faqTitle: '常见问题',
    faqs: [
      {
        q: '怎么把 DWG 图纸里的中文翻译成英文？',
        aHtml:
          '把上面的安装 Prompt 发给 AI 助手装好图译，然后直接告诉它「用图译把某文件夹里的 DWG 译成英文」。原图不动，新文件输出到单独目录。译 DWG 需先装免费的 ODA File Converter。',
      },
      {
        q: '要装 AutoCAD 吗？',
        aHtml: '不用。图译直接读写 DXF；DWG 用免费的 ODA File Converter 转换，Windows、macOS、Linux 都能跑。',
      },
      {
        q: '能译成哪些语言？',
        aHtml:
          '36 种语言互译，包括中文、英语、日语、韩语、德语、法语、西班牙语、俄语、越南语、泰语，通过 <code>--mode 源_to_目标</code> 指定。',
      },
      {
        q: '收费吗？必须买翻译 API Key 吗？',
        aHtml:
          '图译免费，MIT 开源。搭配 AI 助手走 <code>extract</code> → <code>apply</code> 审校表闭环完全不需要额外翻译 Key；也支持本机 Ollama、内网 OpenAI 兼容接口或 DeepL / Azure。',
      },
      {
        q: '图纸会被上传吗？能在隔离内网用吗？',
        aHtml:
          '图纸文件不上传。支持 <code>--offline</code> / <code>TUYI_OFFLINE=1</code> 严格离线模式，拦截所有公网翻译接口，并附带 Docker 与离线 wheel 打包脚本供内网部署。',
      },
      {
        q: '译错了或文字超框怎么办？',
        aHtml:
          '直接改审校表（JSON / CSV / XLSX）里的对应行再 <code>tuyi apply</code> 即可，原图始终完好。<code>tuyi verify</code> 会自动标出残留原文与文字碰撞位置。',
      },
    ],
    closingTitle: '下一张图纸，交给图译。',
    closingPrimary: '复制 Prompt 安装',
    closingSecondary: '看源码',
    footerCreditHtml:
      '图译 Tuyi · <a href="https://github.com/erict16/tuyi/blob/main/LICENSE">MIT</a> · 最早分自 <a href="https://github.com/etianwang/CAD_translator">etianwang/CAD_translator</a>',
    footerReleases: '所有版本',
    footerIssues: '反馈问题',
  },
  en: {
    langAttr: 'en',
    title: 'Tuyi: DWG / DXF Drawing Localization Engine, Free & Open Source, No AutoCAD',
    description:
      'Tuyi translates the text inside DWG and DXF engineering drawings into any of 36 languages and writes a new file. Originals stay untouched, no AutoCAD needed. CLI, AI Skill, zero-dependency MCP and intranet portal.',
    skip: 'Skip to install',
    brand: 'Tuyi',
    navHow: 'Workflow',
    navAi: 'AI Agents',
    navFaq: 'FAQ',
    navInstall: 'Install',
    langSwitch: '中文',
    eyebrowBadge: 'Free & Open Source',
    eyebrowText: 'DWG/DXF Localization Engine',
    heroTitleHtml: 'Every label on the drawing,<br /><em>in any language</em>',
    heroLead:
      'Tuyi opens DWG and DXF drawings, translates title blocks, notes, block attributes, dimensions and tables, and writes a new file. Originals stay untouched. No AutoCAD.',
    heroCtaPrimary: 'Install Tuyi',
    heroCtaSecondary: 'Star on GitHub',
    heroNotePrefix: 'Windows · macOS · Linux · CLI / AI Skill / MCP · ',
    chipsKicker: 'Coverage',
    chipsTitle: 'Every piece of text, nothing missed.',
    chipsSub:
      '36 languages in any direction. 936+ built-in industrial terms match offline first, while codes, standards and signatures stay protected.',
    chipsHtml: [
      'Single-line <code>TEXT</code>',
      'Multiline <code>MTEXT</code>',
      'Attributes <code>ATTRIB</code>',
      'Leaders <code>MULTILEADER</code>',
      'Dimensions <code>DIMENSION</code>',
      'Tables <code>TABLE</code>',
      'Title blocks',
      'References <code>XREF</code>',
    ],
    howKicker: 'Three steps',
    howTitle: 'Extract, translate, apply and proof.',
    steps: [
      {
        title: 'Extract once',
        body: 'Deduplicate across an entire drawing set, prefill glossary hits, and measure cell width budgets.',
      },
      {
        title: 'Translate with AI or MT',
        body: 'Let your AI agent fill remaining labels with zero API keys, or run local Ollama, OpenAI-compatible, DeepL or Azure.',
      },
      {
        title: 'Write back and proof',
        body: 'Save fresh copies without touching originals, verify residual text and collisions, and render PDF / PNG proofs.',
      },
    ],
    featKicker: 'Why Tuyi',
    featTitle: 'Built for engineering drawings, not copy-paste web translate.',
    feat1Title: 'Any language, zero-key or your engine',
    feat1Body:
      '36 languages in any pair. Pair with an AI agent via Skill or MCP with no extra API key, or bring Ollama, an intranet OpenAI-compatible endpoint, DeepL or Azure.',
    feat1Engines: ['AI Skill', 'MCP', 'Local Ollama', 'OpenAI-compatible', 'DeepL / Azure'],
    feat2Title: 'Originals untouched, fit to cells',
    feat2Body:
      'Translated labels write to fresh copies and auto-fit inside table cells and leader shelves. Split CAXA characters rejoin automatically.',
    feat3Title: '936+ industrial terms & code protection',
    feat3Body:
      'Built-in transformer (IEC 60076), electrical, mechanical, switch and architecture glossaries. Protects standards, steel grades, terminal IDs and signatures.',
    feat4Title: 'Whole drawing sets & XREFs',
    feat4BodyHtml:
      'Walk folders, follow <code>--follow-xrefs</code>, preserve directory trees, and use <code>--keep-name</code> so XREF links keep resolving.',
    feat5Title: 'PDF / PNG proofs & intranet portal',
    feat5BodyHtml:
      'Export monochrome or color A4 / A3 proofs, or launch <code>tuyi serve --offline</code> for a zero-dependency browser portal and REST API.',
    aiKicker: 'For AI agents',
    aiTitle: 'One prompt to localize an entire folder.',
    aiSub:
      'With the Tuyi Skill or MCP server connected, your agent extracts, translates, writes back, verifies layout fit and renders proofs end to end.',
    aiPrompt:
      'Use Tuyi to translate the DWG / DXF drawings in ./drawings into English, write fresh copies to ./out without touching originals, verify them, and export monochrome PDF and PNG proofs.',
    copy: 'Copy',
    copied: 'Copied',
    termLines: [
      ['c', '# Zero-key loop: extract → apply → verify → proof'],
      ['cmd', 'tuyi extract drawings --bundle -o terms.json --glossary all'],
      ['ok', 'terms.json (unique: 14, glossary: 12)'],
      ['cmd', 'tuyi apply drawings --map terms.json --output-dir out --keep-name'],
      ['ok', 'out/floor_plan.dxf'],
      ['cmd', 'tuyi verify out --json && tuyi pdf out --output-dir proofs --appearance 黑白 --png'],
      ['ok', 'proofs/floor_plan.pdf · floor_plan.png'],
    ],
    installKicker: 'Install',
    installTitle: 'Paste this prompt to your AI agent.',
    installSubSuffix: ' · MIT · Python 3.10+ · Windows / macOS / Linux',
    installCard1Title: 'Install via Prompt (Recommended)',
    installCard1Desc:
      'Send this to Claude Code, Codex, Cursor or Antigravity to install the CLI, add the skill and check your setup.',
    installPrompt:
      'Install Tuyi for me: run `pipx install tuyi` (or `pip install tuyi` if pipx is missing), then run `tuyi skill install` for this assistant, and check the environment and ODA File Converter with `tuyi doctor --json`.',
    installCard1Small: 'Once installed, just ask your agent to translate any folder of DWG or DXF drawings.',
    installCard2Title: 'CLI / MCP / Intranet',
    installCard2Desc: 'Or install directly from your terminal, wire up MCP, or serve on your LAN.',
    installCmd: 'pipx install tuyi\ntuyi skill install --target claude',
    installCard2SmallHtml:
      'Supports <code>--target claude|codex|cursor|antigravity</code>. Print MCP config with <code>tuyi mcp --print-config</code> or host locally with <code>tuyi serve --offline</code>.',
    installFootHtml:
      'DXF works out of the box. DWG requires the free <a href="https://www.opendesign.com/guestfiles/oda_file_converter">ODA File Converter</a>. Legacy desktop installers remain in the <a href="https://github.com/erict16/tuyi/releases/tag/v0.2.0">v0.2.0 Release</a>.',
    faqKicker: 'FAQ',
    faqTitle: 'Common questions',
    faqs: [
      {
        q: 'How do I translate a DWG drawing?',
        aHtml:
          'Send the install prompt above to your AI agent, then ask it to translate your folder with Tuyi. Originals stay untouched; translated copies go to a separate directory. DWG requires the free ODA File Converter.',
      },
      {
        q: 'Do I need AutoCAD?',
        aHtml: 'No. Tuyi reads and writes DXF directly and converts DWG via the free ODA File Converter on Windows, macOS and Linux.',
      },
      {
        q: 'Which languages are supported?',
        aHtml:
          '36 languages in any direction via <code>--mode source_to_target</code>, including Chinese, English, Japanese, Korean, German, French, Spanish, Russian, Vietnamese and Thai.',
      },
      {
        q: 'Is it free? Do I need a translation API key?',
        aHtml:
          'Free and MIT open source. Using an AI agent with the <code>extract</code> / <code>apply</code> review bundle requires no external translation key. Local Ollama, OpenAI-compatible endpoints, DeepL and Azure are also supported.',
      },
      {
        q: 'Are drawings uploaded? Can it run air-gapped?',
        aHtml:
          'Drawing files are never uploaded. Strict <code>--offline</code> / <code>TUYI_OFFLINE=1</code> mode blocks all public endpoints, and Docker / offline wheelhouse scripts are included for intranet teams.',
      },
      {
        q: 'What if a label is wrong or overflows its cell?',
        aHtml:
          'Edit that entry in the JSON, CSV or XLSX review map and re-run <code>tuyi apply</code> against the untouched originals. <code>tuyi verify</code> flags residual source text and cell collisions.',
      },
    ],
    closingTitle: 'Hand the next drawing to Tuyi.',
    closingPrimary: 'Copy install prompt',
    closingSecondary: 'View source',
    footerCreditHtml:
      'Tuyi · <a href="https://github.com/erict16/tuyi/blob/main/LICENSE">MIT</a> · Originally forked from <a href="https://github.com/etianwang/CAD_translator">etianwang/CAD_translator</a>',
    footerReleases: 'Releases',
    footerIssues: 'Issues',
  },
};
