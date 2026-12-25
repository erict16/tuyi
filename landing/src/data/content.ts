export type Lang = 'zh' | 'en';

export interface PageCopy {
  langAttr: string;
  title: string;
  description: string;
  brand: string;
  navFeatures: string;
  navAi: string;
  navFaq: string;
  langSwitch: string;
  eyebrowText: string;
  heroTitleHtml: string;
  heroLead: string;
  tabPrompt: string;
  tabCli: string;
  installPrompt: string;
  installCmd: string;
  copyPrompt: string;
  copyCmd: string;
  copy: string;
  copied: string;
  heroFootHtml: string;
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
  termLines: [string, string][];
  extraMcpLabel: string;
  extraServeLabel: string;
  faqTitle: string;
  faqs: { q: string; aHtml: string }[];
  footerCreditHtml: string;
  footerReleases: string;
  footerIssues: string;
}

export const CONTENT: Record<Lang, PageCopy> = {
  zh: {
    langAttr: 'zh-Hans',
    title: '图译 Tuyi：DWG / DXF 图纸翻译引擎，免费开源，不用 AutoCAD',
    description:
      '图译 Tuyi 把 DWG / DXF 图纸上的文字译成任何语言，写回新文件。原图不动，不用装 AutoCAD。一句 Prompt 交给 AI 助手安装并运行，支持 CLI、Skill、零依赖 MCP 与内网服务。',
    brand: '图译 Tuyi',
    navFeatures: '特性',
    navAi: '实战',
    navFaq: '问答',
    langSwitch: 'English',
    eyebrowText: 'DWG / DXF Localization Engine',
    heroTitleHtml: '图纸上的字，<br /><em>换成任何语言</em>',
    heroLead:
      '把标题栏、注释、块属性、标注和表格里的文字译好写回新图纸。原图不动，不用装 AutoCAD。',
    tabPrompt: 'AI 助手安装',
    tabCli: '命令行',
    installPrompt:
      '帮我安装图译（Tuyi）：运行 pipx install tuyi（没装 pipx 就用 pip install tuyi），装好后运行 tuyi skill install 把技能装到当前助手里，再运行 tuyi doctor --json 检查环境和 ODA File Converter。',
    installCmd: 'pipx install tuyi && tuyi skill install --target claude',
    copyPrompt: '复制 Prompt',
    copyCmd: '复制命令',
    copy: '复制',
    copied: '已复制 ✓',
    heroFootHtml:
      '开源 MIT · DXF 开箱即用，DWG 需装免费 <a href="https://www.opendesign.com/guestfiles/oda_file_converter">ODA File Converter</a> · <a href="https://github.com/erict16/tuyi/releases/tag/v0.2.0">旧版桌面端</a>',
    featKicker: '为图纸而生',
    featTitle: '不是贴进网页的机翻，是完整的图纸本地化引擎。',
    feat1Title: '36 种语言，零 Key 或自选引擎',
    feat1Body:
      '搭配 AI 助手（Skill / MCP）走审校表闭环无需额外翻译 API Key；也支持本机 Ollama、内网 OpenAI 兼容接口、DeepL 与 Azure。',
    feat1Engines: ['AI Skill', 'MCP', 'Ollama', 'OpenAI 兼容', 'DeepL / Azure'],
    feat2Title: '全实体覆盖，自动适配单元格',
    feat2Body:
      'TEXT、MTEXT、ATTRIB、MULTILEADER、DIMENSION、TABLE 一次扫全。译文按表格单元格与引线空间自动缩放，CAXA 单字拆分自动重组。',
    feat3Title: '936+ 工业术语与型号保护',
    feat3Body:
      '内置变压器（IEC 60076）、电气、机械、开关词库；标准号、钢号、端子号与人名签名自动保护不被误翻。',
    feat4Title: '整套图纸与 XREF',
    feat4BodyHtml:
      '支持递归目录、跟随外部参照 <code>--follow-xrefs</code>、还原目录树与 <code>--keep-name</code> 保持参照路径。',
    feat5Title: 'PDF / PNG 校样与离线内网',
    feat5BodyHtml:
      '一键出黑白或彩色 A4 / A3 校样；支持 <code>--offline</code> 严格离线与零依赖内网网页服务。',
    aiKicker: 'AI 实战',
    aiTitle: '装好后，一句话译完整个文件夹。',
    aiSub: '助手自动完成提取去重、补全译文、写回新图、溢出校验与出图校样。',
    aiPrompt:
      '用图译（Tuyi）把「图纸」文件夹里的 DWG / DXF 译成英文，另存到「译好」目录，原图不要改，最后导出黑白 PDF 和 PNG 让我检查。',
    termLines: [
      ['c', '# 零 API Key 闭环：提取 → 写回 → 核对 → 出图'],
      ['cmd', 'tuyi extract 图纸 --bundle -o terms.json --glossary all'],
      ['ok', 'terms.json (unique: 14, glossary: 12)'],
      ['cmd', 'tuyi apply 图纸 --map terms.json --output-dir 译好 --keep-name'],
      ['ok', '译好/floor_plan.dxf'],
      ['cmd', 'tuyi verify 译好 --json && tuyi pdf 译好 --output-dir 校样 --appearance 黑白 --png'],
      ['ok', '校样/floor_plan.pdf · floor_plan.png'],
    ],
    extraMcpLabel: 'MCP 配置',
    extraServeLabel: '内网网页服务',
    faqTitle: '常见问题',
    faqs: [
      {
        q: '要装 AutoCAD 吗？',
        aHtml: '不用。图译直接读写 DXF；DWG 用免费的 ODA File Converter 转换，Windows、macOS、Linux 都能跑。',
      },
      {
        q: '收费吗？必须买翻译 API Key 吗？',
        aHtml:
          '免费、MIT 开源。搭配 AI 助手走 <code>extract</code> → <code>apply</code> 闭环不需要任何额外翻译 Key；也可以接本机 Ollama、内网模型或 DeepL / Azure。',
      },
      {
        q: '图纸会被上传吗？能在隔离内网用吗？',
        aHtml:
          '图纸文件不上传。支持 <code>--offline</code> / <code>TUYI_OFFLINE=1</code> 严格离线模式，并附带 Docker 与离线 wheel 打包脚本。',
      },
      {
        q: '译错了或文字超框怎么办？',
        aHtml:
          '直接改审校表（JSON / CSV / XLSX）再 <code>tuyi apply</code> 即可，原图始终不动。<code>tuyi verify</code> 会标出残留原文与文字碰撞位置。',
      },
    ],
    footerCreditHtml:
      '图译 Tuyi · <a href="https://github.com/erict16/tuyi/blob/main/LICENSE">MIT</a>',
    footerReleases: '版本',
    footerIssues: '反馈',
  },
  en: {
    langAttr: 'en',
    title: 'Tuyi: DWG / DXF Drawing Localization Engine, Free & Open Source, No AutoCAD',
    description:
      'Tuyi translates the text inside DWG and DXF engineering drawings into any of 36 languages and writes a new file. Originals stay untouched, no AutoCAD needed. Install with one prompt.',
    brand: 'Tuyi',
    navFeatures: 'Features',
    navAi: 'Workflow',
    navFaq: 'FAQ',
    langSwitch: '中文',
    eyebrowText: 'DWG / DXF Localization Engine',
    heroTitleHtml: 'Every label on the drawing,<br /><em>in any language</em>',
    heroLead:
      'Translate title blocks, notes, block attributes, dimensions and tables into fresh copies. Originals stay untouched. No AutoCAD.',
    tabPrompt: 'AI Prompt',
    tabCli: 'CLI',
    installPrompt:
      'Install Tuyi for me: run `pipx install tuyi` (or `pip install tuyi` if pipx is missing), then run `tuyi skill install` for this assistant, and check the environment and ODA File Converter with `tuyi doctor --json`.',
    installCmd: 'pipx install tuyi && tuyi skill install --target claude',
    copyPrompt: 'Copy Prompt',
    copyCmd: 'Copy Command',
    copy: 'Copy',
    copied: 'Copied ✓',
    heroFootHtml:
      'MIT Open Source · DXF ready out of the box; DWG uses free <a href="https://www.opendesign.com/guestfiles/oda_file_converter">ODA File Converter</a> · <a href="https://github.com/erict16/tuyi/releases/tag/v0.2.0">Legacy desktop</a>',
    featKicker: 'Built for CAD',
    featTitle: 'A real drawing localization engine, not copy-paste web translate.',
    feat1Title: '36 languages, zero-key or your engine',
    feat1Body:
      'Pair with an AI agent via Skill or MCP with no extra API key, or bring local Ollama, an intranet OpenAI-compatible endpoint, DeepL or Azure.',
    feat1Engines: ['AI Skill', 'MCP', 'Ollama', 'OpenAI-compat', 'DeepL / Azure'],
    feat2Title: 'Full entity coverage, auto-fit to cells',
    feat2Body:
      'Covers TEXT, MTEXT, ATTRIB, MULTILEADER, DIMENSION and TABLE. Auto-fits translated text inside table cells and leader shelves; rejoins split CAXA characters.',
    feat3Title: '936+ industrial terms & code protection',
    feat3Body:
      'Built-in transformer (IEC 60076), electrical, mechanical and switch glossaries. Protects standards, steel grades, terminal IDs and signatures.',
    feat4Title: 'Whole drawing sets & XREFs',
    feat4BodyHtml:
      'Walk folders, follow <code>--follow-xrefs</code>, preserve directory trees, and keep filenames with <code>--keep-name</code> so XREF links stay intact.',
    feat5Title: 'PDF / PNG proofs & air-gapped portal',
    feat5BodyHtml:
      'Export monochrome or color A4 / A3 proofs, enforce <code>--offline</code>, or launch the zero-dependency intranet web portal.',
    aiKicker: 'AI in Action',
    aiTitle: 'Once installed, one prompt localizes a whole folder.',
    aiSub: 'Your agent extracts, translates, writes back, verifies fit and renders proofs end to end.',
    aiPrompt:
      'Use Tuyi to translate the DWG / DXF drawings in ./drawings into English, write fresh copies to ./out without touching originals, verify them, and export monochrome PDF and PNG proofs.',
    termLines: [
      ['c', '# Zero-key loop: extract → apply → verify → proof'],
      ['cmd', 'tuyi extract drawings --bundle -o terms.json --glossary all'],
      ['ok', 'terms.json (unique: 14, glossary: 12)'],
      ['cmd', 'tuyi apply drawings --map terms.json --output-dir out --keep-name'],
      ['ok', 'out/floor_plan.dxf'],
      ['cmd', 'tuyi verify out --json && tuyi pdf out --output-dir proofs --appearance 黑白 --png'],
      ['ok', 'proofs/floor_plan.pdf · floor_plan.png'],
    ],
    extraMcpLabel: 'MCP config',
    extraServeLabel: 'Intranet portal',
    faqTitle: 'FAQ',
    faqs: [
      {
        q: 'Do I need AutoCAD?',
        aHtml: 'No. Tuyi reads and writes DXF directly and converts DWG via the free ODA File Converter on Windows, macOS and Linux.',
      },
      {
        q: 'Is it free? Do I need a translation API key?',
        aHtml:
          'Free and MIT open source. Using an AI agent with <code>extract</code> → <code>apply</code> requires no extra translation key. Local Ollama, OpenAI-compatible endpoints, DeepL and Azure are also supported.',
      },
      {
        q: 'Are drawings uploaded? Can it run air-gapped?',
        aHtml:
          'Drawing files are never uploaded. Strict <code>--offline</code> / <code>TUYI_OFFLINE=1</code> mode blocks all public endpoints, with Docker and offline wheelhouse scripts included.',
      },
      {
        q: 'What if a label is wrong or overflows its cell?',
        aHtml:
          'Edit that entry in the JSON, CSV or XLSX review map and re-run <code>tuyi apply</code> against the untouched originals. <code>tuyi verify</code> flags residual text and collisions.',
      },
    ],
    footerCreditHtml:
      'Tuyi · <a href="https://github.com/erict16/tuyi/blob/main/LICENSE">MIT</a>',
    footerReleases: 'Releases',
    footerIssues: 'Issues',
  },
};
