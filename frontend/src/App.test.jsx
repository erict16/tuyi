import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "./App";
import { PREFS_KEY } from "./lib/constants";
import { fakeBackend, fakeNative } from "./test/fakeBackend";

async function openFloorPlan(user, backend) {
  await user.click(screen.getByRole("button", { name: /添加图纸/ }));
  await screen.findByRole("heading", { name: "floor.dxf" });
  await waitFor(() => expect(backend.called("POST", "/api/drawings/extract")).toHaveLength(1));
  await screen.findByText("天花图");
}

async function openAdvanced(user) {
  await user.click(screen.getByRole("button", { name: /设置/ }));
  await user.click(screen.getByText("高级翻译设置"));
}

function dstInputs() {
  return screen.getAllByRole("textbox", { name: "译文" });
}

describe("work view", () => {
  it("starts on a calm empty state", async () => {
    fakeBackend();
    render(<App />);
    expect(screen.getByText("把 DWG / DXF 拖到这里")).toBeInTheDocument();
    // One drop target, nothing greyed out: no rail, no translate button, no PDF yet.
    expect(screen.getAllByRole("button", { name: /添加图纸/ })).toHaveLength(1);
    expect(screen.queryByRole("button", { name: /快速翻译/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /导出 PDF/ })).not.toBeInTheDocument();
    await screen.findByText("ODA 已安装");
    await screen.findByText("v9.9.9");
  });

  it("offers ODA help when it is missing", async () => {
    fakeBackend({ "GET /api/odafc-status": () => ({ installed: false }) });
    render(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /没装 ODA/ }));
    expect(screen.getByRole("tab", { name: /图上怎么写/ })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByText(/没装 ODA，DWG 打不开/)).toBeInTheDocument();
  });

  it("reads every copy, hides numbers and repeats on screen, and badges repeats", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);

    const sent = backend.last("POST", "/api/drawings/extract").body;
    expect(sent).toMatchObject({ skip_dupes: false, skip_numbers: false, skip_nonsource: false, translation_mode: "zh_to_en" });
    expect(screen.queryByText("1200")).not.toBeInTheDocument();
    expect(dstInputs()).toHaveLength(3);
    expect(screen.getByTitle(/图上出现 2 次/)).toHaveTextContent("×2");
    expect(screen.getByText("这张图有 3 句要译")).toBeInTheDocument();
  });

  it("quick translate sends only the shown rows and writes every copy", async () => {
    const backend = fakeBackend();
    const native = fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);

    await user.click(screen.getByRole("button", { name: /快速翻译/ }));
    await screen.findByText(/已写出新文件，写了 4 句/);

    const translated = backend.last("POST", "/api/drawings/translate").body;
    expect(translated.items.map((item) => item.source)).toEqual(["平面布置图", "天花图", "配电箱"]);
    expect(translated.skip_dupes).toBe(false);

    const written = backend.last("POST", "/api/drawings/writeback").body;
    const repeat = written.items.find((item) => item.handle === "B1");
    expect(repeat).toMatchObject({ target: "floor plan", duplicate: true });
    expect(written.style).toBe("纯译文");
    expect(dstInputs().map((input) => input.value)).toEqual(["floor plan", "reflected ceiling plan", "distribution board"]);
    expect(within(screen.getByRole("listbox", { name: "打开的图纸" })).getByText("已写出")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "在文件夹中显示" }));
    expect(native.reveal_file).toHaveBeenCalledWith("/out/en_floor_1200.dxf");
  });

  it("only translates what is still empty the second time", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.click(screen.getByRole("button", { name: /快速翻译/ }));
    await screen.findByText(/已写出新文件/);
    await user.click(screen.getByRole("button", { name: /快速翻译/ }));
    await waitFor(() => expect(backend.called("POST", "/api/drawings/writeback")).toHaveLength(2));
    expect(backend.called("POST", "/api/drawings/translate")).toHaveLength(1);
  });

  it("points to the key when nothing could be translated", async () => {
    const backend = fakeBackend({
      "POST /api/drawings/translate": (body) => ({ items: body.items.map((item) => ({ ...item, target: "", via: "needs_engine" })), glossary: 0, mt: 0, skipped: body.items.length, has_engine: false }),
    });
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.click(screen.getByRole("button", { name: /快速翻译/ }));
    await screen.findByText(/剩下的要填网上翻译的密钥，或手填译文。/);
    expect(backend.called("POST", "/api/drawings/writeback")).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "去填密钥" }));
    expect(screen.getByRole("heading", { name: "翻译" })).toBeInTheDocument();
  });

  it("hand edits are written and follow to repeats", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    const write = screen.getByRole("button", { name: /写出新文件/ });
    expect(write).toBeDisabled();
    await user.type(dstInputs()[0], "Layout");
    expect(write).toBeEnabled();
    await user.click(write);
    await screen.findByText(/已写出新文件，写了 2 句/);
    const items = backend.last("POST", "/api/drawings/writeback").body.items;
    expect(items.find((item) => item.handle === "A1")).toMatchObject({ target: "Layout", via: "edit" });
    expect(items.find((item) => item.handle === "B1")).toMatchObject({ target: "Layout" });
  });

  it("Enter moves to the next 译文", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.click(dstInputs()[0]);
    await user.keyboard("{Enter}");
    expect(dstInputs()[1]).toHaveFocus();
  });

  it("adds drawings instead of replacing them and keeps edits per drawing", async () => {
    const backend = fakeBackend();
    const native = fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.type(dstInputs()[0], "Layout");

    native.pick_cad_files.mockResolvedValueOnce({ paths: ["/d/floor.dxf", "/d/second.dxf"] });
    await user.click(screen.getByRole("button", { name: /添加/ }));
    await screen.findByRole("heading", { name: "second.dxf" });
    expect(screen.getAllByRole("option")).toHaveLength(2);

    await user.click(screen.getByRole("option", { name: /floor\.dxf/ }));
    expect(await screen.findByDisplayValue("Layout")).toBeInTheDocument();
    expect(backend.called("POST", "/api/drawings/extract")).toHaveLength(2);
  });

  it("removes a drawing and moves to its neighbour", async () => {
    const backend = fakeBackend();
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByRole("heading", { name: "floor.dxf" });
    await user.click(screen.getByRole("button", { name: "从队列去掉 floor.dxf" }));
    await screen.findByRole("heading", { name: "second.dxf" });
    expect(backend.called("POST", "/api/drawings/close")).toHaveLength(0);
    expect(screen.getAllByRole("option")).toHaveLength(1);
  });

  it("shows a calm error when a drawing cannot be read", async () => {
    fakeBackend();
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/broken.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("无法读取DXF文件");
    expect(within(screen.getByRole("listbox")).getByText("出错了")).toBeInTheDocument();
  });

  it("先别译 settings bring numbers back without re-reading the drawing", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await openAdvanced(user);
    await user.click(screen.getByRole("checkbox", { name: "数字、尺寸先别译" }));
    await user.click(screen.getByRole("checkbox", { name: "已经是外文的先别译" }));
    await user.click(screen.getByRole("button", { name: "返回" }));
    expect(await screen.findByText("1200")).toBeInTheDocument();
    expect(backend.called("POST", "/api/drawings/extract")).toHaveLength(1);
    expect(JSON.parse(localStorage.getItem(PREFS_KEY)).filters.numbers).toBe(false);
  });

  it("search narrows the rows", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.type(screen.getByRole("searchbox", { name: "在图纸文字里找" }), "配电");
    expect(dstInputs()).toHaveLength(1);
    await user.clear(screen.getByRole("searchbox", { name: "在图纸文字里找" }));
    await user.type(screen.getByRole("searchbox", { name: "在图纸文字里找" }), "没有的");
    expect(screen.getByText("没有找到「没有的」。")).toBeInTheDocument();
  });

  it("Ctrl+Enter translates, Ctrl+O opens", async () => {
    const backend = fakeBackend();
    const native = fakeNative();
    render(<App />);
    fireEvent.keyDown(window, { key: "o", ctrlKey: true });
    await screen.findByRole("heading", { name: "floor.dxf" });
    expect(native.pick_cad_files).toHaveBeenCalled();
    await screen.findByText("天花图");
    fireEvent.keyDown(window, { key: "Enter", ctrlKey: true });
    await waitFor(() => expect(backend.called("POST", "/api/drawings/writeback")).toHaveLength(1));
  });

  it("changing languages re-reads with the new pair", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.click(screen.getByRole("button", { name: /中.*英/ }));
    const targets = screen.getByRole("group", { name: "译文" });
    await user.click(within(targets).getByRole("button", { name: "日语" }));
    await waitFor(() => expect(backend.called("POST", "/api/drawings/extract")).toHaveLength(2));
    expect(backend.last("POST", "/api/drawings/extract").body.translation_mode).toBe("zh-Hans_to_ja");
    expect(within(screen.getByRole("group", { name: "原文" })).getByRole("button", { name: "日语" })).toBeDisabled();
  });

  it("exports a PDF of the written drawing with the chosen look", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.click(screen.getByRole("button", { name: /快速翻译/ }));
    await screen.findByText(/已写出新文件/);
    await user.click(screen.getByRole("button", { name: /导出 PDF/ }));
    const looks = screen.getByRole("radiogroup", { name: "PDF 看起来" });
    await user.click(within(looks).getByRole("radio", { name: "白纸，颜色还在" }));
    await user.click(screen.getByRole("radio", { name: "A3 横向" }));
    await user.click(screen.getAllByRole("button", { name: "导出 PDF" }).at(-1));
    await screen.findByText(/PDF 已导出（写回图纸）/);
    expect(backend.last("POST", "/api/drawings/export-pdf").body).toMatchObject({
      path: "/out/en_floor_1200.dxf",
      appearance: "彩色",
      paper: "a3l",
      items: [],
    });
  });
});

describe("settings", () => {
  it("restores the saved engine and saves edits by itself", async () => {
    const backend = fakeBackend({ "GET /api/config": () => ({ provider: "openai", openai_base: "https://api.x/v1", openai_model: "m", output_dir: "/out" }) });
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await waitFor(() => expect(backend.called("GET", "/api/config")).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: /设置/ }));
    expect(screen.getByRole("radio", { name: /自己配接口/ })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("textbox", { name: "模型名" })).toHaveValue("m");

    await user.click(screen.getByRole("radio", { name: /网上翻译/ }));
    await user.type(screen.getByLabelText("DeepL 密钥"), "abc");
    await waitFor(() => expect(backend.last("POST", "/api/config")?.body).toMatchObject({ provider: "deepl", deepl_key: "abc" }), { timeout: 2000 });
    await screen.findByText("已保存");
  });

  it("tries one sentence with the current engine", async () => {
    const backend = fakeBackend({
      "POST /api/drawings/translate": (body) => ({ items: body.items.map((item) => ({ ...item, target: "Confirm the wiring" })), has_engine: true }),
    });
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByRole("button", { name: "试译一句" }));
    await screen.findByText("通了：Confirm the wiring");
    expect(backend.last("POST", "/api/drawings/translate").body.use_glossary).toBe(false);
  });

  it("picks an output folder and Escape goes back", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await waitFor(() => expect(backend.called("GET", "/api/config")).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByRole("tab", { name: /图上怎么写/ }));
    await user.click(screen.getByRole("button", { name: /选取文件夹/ }));
    await waitFor(() => expect(backend.last("POST", "/api/config")?.body.output_dir).toBe("/picked"), { timeout: 2000 });
    await user.keyboard("{Escape}");
    expect(screen.getByText("把 DWG / DXF 拖到这里")).toBeInTheDocument();
  });

  it("re-reads the drawing after scan options change, keeping 译文", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.type(dstInputs()[1], "RCP");
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByText("高级翻译设置"));
    await user.click(screen.getByRole("checkbox", { name: "块里的字" }));
    await user.click(screen.getByRole("button", { name: "返回" }));
    await waitFor(() => expect(backend.called("POST", "/api/drawings/extract")).toHaveLength(2));
    expect(backend.last("POST", "/api/drawings/extract").body.include_blocks).toBe(false);
    expect(await screen.findByDisplayValue("RCP")).toBeInTheDocument();
  });

  it("switches the window theme", async () => {
    fakeBackend();
    const native = fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByRole("tab", { name: /外观和更新/ }));
    await user.click(screen.getByRole("radio", { name: "深色" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
    expect(native.set_chrome_theme).toHaveBeenLastCalledWith(true);
    expect(localStorage.getItem("tuyi-theme")).toBe("dark");
  });

  it("picks another app icon", async () => {
    fakeBackend();
    const native = fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByRole("tab", { name: /外观和更新/ }));
    const icons = within(screen.getByRole("radiogroup", { name: "图标" })).getAllByRole("radio");
    expect(icons.map((b) => b.textContent)).toEqual(["蓝图", "米色", "撞色", "文件夹"]);
    expect(screen.getByRole("radio", { name: "蓝图" })).toHaveAttribute("aria-checked", "true");
    await user.click(screen.getByRole("radio", { name: "文件夹" }));
    expect(native.set_app_icon).toHaveBeenLastCalledWith("folder");
    expect(screen.getByRole("radio", { name: "文件夹" })).toHaveAttribute("aria-checked", "true");
    expect(localStorage.getItem("tuyi-icon")).toBe("folder");
  });
});

describe("glossary", () => {
  it("adds, edits and deletes my terms", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /术语管理/ }));
    const add = screen.getByRole("button", { name: /加上/ });
    expect(add).toBeDisabled();
    await user.type(screen.getByRole("textbox", { name: "新术语原文" }), "进线柜");
    await user.type(screen.getByRole("textbox", { name: "新术语译文" }), "Incoming cabinet{Enter}");
    await screen.findByRole("textbox", { name: "术语原文" });
    await waitFor(() => expect(screen.getByRole("textbox", { name: "新术语原文" })).toHaveValue(""));
    expect(backend.last("POST", "/api/language-assets/terms").body).toMatchObject({ source: "进线柜", target: "Incoming cabinet", scope: "global", mode: "zh_to_en" });
    expect(screen.getByRole("textbox", { name: "新术语原文" })).toHaveValue("");

    const target = screen.getByDisplayValue("Incoming cabinet");
    await user.clear(target);
    await user.type(target, "Incomer{Enter}");
    await waitFor(() => expect(backend.last("POST", "/api/language-assets/terms").body).toMatchObject({ id: "t1", target: "Incomer" }));
    const saves = backend.called("POST", "/api/language-assets/terms").length;
    await user.click(screen.getByRole("textbox", { name: "术语原文" }));
    await user.tab();
    expect(backend.called("POST", "/api/language-assets/terms")).toHaveLength(saves);

    await user.click(screen.getByRole("checkbox", { name: "选中 进线柜" }));
    await user.click(screen.getByRole("button", { name: /删掉选中的 1/ }));
    await screen.findByText("还没有自己定的译法。上面填一行再点加上。");
  });

  it("does not list the built-in vocabulary", async () => {
    fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /术语管理/ }));
    await screen.findByText("还没有自己定的译法。上面填一行再点加上。");
    expect(screen.queryByText("grounding")).not.toBeInTheDocument();
    expect(screen.queryByText(/软件自带/)).not.toBeInTheDocument();
    expect(screen.queryByRole("searchbox", { name: "搜译法" })).not.toBeInTheDocument();
  });

  it("exports terms as a CSV through the native dialog", async () => {
    const backend = fakeBackend();
    backend.state.terms = [{ id: "t1", scope: "global", source: "柜,箱", target: "Cabinet", mode: "zh_to_en" }];
    const native = fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /术语管理/ }));
    await screen.findByDisplayValue("柜,箱");
    await user.click(screen.getByRole("button", { name: "导出术语" }));
    expect(native.save_table_file).toHaveBeenCalledWith("术语表.csv", 'source,target,mode\n"柜,箱",Cabinet,zh_to_en\n', "");
  });
});

describe("translate all", () => {
  function twoDrawings(extra = {}) {
    return fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }), ...extra });
  }

  it("one button translates every open drawing and writes each one", async () => {
    const backend = fakeBackend();
    twoDrawings();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    expect(screen.queryByRole("button", { name: /快速翻译/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /翻译全部 2 张/ }));
    await screen.findByText("2 张都写好了。");
    const written = backend.called("POST", "/api/drawings/writeback").map((call) => call.body.input_file);
    expect(written).toEqual(["/d/floor.dxf", "/d/second.dxf"]);
    expect(within(screen.getByRole("listbox")).getAllByText("已写出")).toHaveLength(2);
    expect(screen.getByRole("heading", { name: "second.dxf" })).toBeInTheDocument();
  });

  it("keeps going past a drawing that cannot be read", async () => {
    const backend = fakeBackend();
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/broken.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: /翻译全部 3 张/ }));
    await screen.findByText(/写好 2 张，1 张没写成/);
    expect(backend.called("POST", "/api/drawings/writeback")).toHaveLength(2);
    expect(within(screen.getByRole("listbox")).getByText("出错了")).toBeInTheDocument();
  });

  it("stop finishes the current drawing and leaves the rest", async () => {
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const backend = fakeBackend({
      "POST /api/drawings/translate": async (body) => {
        await gate;
        return { items: body.items.map((item) => ({ ...item, target: "x", via: "glossary" })), glossary: body.items.length, mt: 0, skipped: 0, has_engine: false };
      },
    });
    twoDrawings();
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: /翻译全部 2 张/ }));
    expect(await screen.findByText(/正在译第 1 \/ 2 张/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "停止" }));
    release();
    await screen.findByText("已停止，写好 1 张。");
    expect(backend.called("POST", "/api/drawings/writeback")).toHaveLength(1);
  });
});

describe("review regressions", () => {
  it("keeps a loaded term package when settings save later", async () => {
    const backend = fakeBackend();
    fakeNative({ pick_term_package: async () => ({ path: "/p/项目.hcterms.json" }) });
    const user = userEvent.setup();
    render(<App />);
    await waitFor(() => expect(backend.called("GET", "/api/config")).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: /术语管理/ }));
    await user.click(screen.getByRole("button", { name: "加载术语表" }));
    await screen.findByText("已加载术语表。");
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.type(screen.getByLabelText("DeepL 密钥"), "k");
    await waitFor(() => expect(backend.last("POST", "/api/config")?.body.deepl_key).toBe("k"), { timeout: 2000 });
    expect(backend.last("POST", "/api/config").body.project_package_path).toBe("/p/项目.hcterms.json");
  });

  it("never saves settings when the saved config could not be read", async () => {
    const backend = fakeBackend({ "GET /api/config": () => new Response("boom", { status: 500 }) });
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await waitFor(() => expect(backend.called("GET", "/api/config")).toHaveLength(1));
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.type(screen.getByLabelText("DeepL 密钥"), "k");
    await new Promise((resolve) => setTimeout(resolve, 700));
    expect(backend.called("POST", "/api/config")).toHaveLength(0);
  });

  it("re-reads after scan options change even when 设置 is left via 术语管理", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByText("高级翻译设置"));
    await user.click(screen.getByRole("checkbox", { name: "块里的字" }));
    await user.click(screen.getByRole("button", { name: /术语管理/ }));
    await waitFor(() => expect(backend.called("POST", "/api/drawings/extract")).toHaveLength(2));
    expect(backend.last("POST", "/api/drawings/extract").body.include_blocks).toBe(false);
  });

  it("keeps hand edits on other drawings when scan options change", async () => {
    const backend = fakeBackend();
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.type(dstInputs()[1], "RCP");
    await user.click(screen.getByRole("option", { name: /second\.dxf/ }));
    await screen.findByRole("heading", { name: "second.dxf" });
    await user.click(screen.getByRole("button", { name: /设置/ }));
    await user.click(screen.getByText("高级翻译设置"));
    await user.click(screen.getByRole("checkbox", { name: "块属性" }));
    await user.click(screen.getByRole("button", { name: "返回" }));
    await user.click(screen.getByRole("option", { name: /floor\.dxf/ }));
    expect(await screen.findByDisplayValue("RCP")).toBeInTheDocument();
    expect(backend.last("POST", "/api/drawings/extract").body).toMatchObject({ path: "/d/floor.dxf", include_attribs: false });
  });

  it("an unticked repeat is sent as excluded", async () => {
    const backend = fakeBackend();
    fakeNative();
    const user = userEvent.setup();
    render(<App />);
    await openFloorPlan(user, backend);
    await openAdvanced(user);
    await user.click(screen.getByRole("checkbox", { name: "重复的句子先别译" }));
    await user.click(screen.getByRole("button", { name: "返回" }));
    const ticks = screen.getAllByRole("checkbox", { name: /翻译这一句：平面布置图/ });
    expect(ticks).toHaveLength(2);
    expect(ticks[1]).toBeChecked();
    await user.click(ticks[1]);
    await user.click(screen.getByRole("button", { name: /快速翻译/ }));
    await screen.findByText(/已写出新文件，写了 3 句/);
    const items = backend.last("POST", "/api/drawings/writeback").body.items;
    expect(items.find((item) => item.handle === "B1")).toMatchObject({ excluded: true });
    expect(items.find((item) => item.handle === "A1")).toMatchObject({ excluded: false, target: "floor plan" });
  });

  it("Enter on a file's 去掉 button removes it, and 撤销 brings it back with its edits", async () => {
    const backend = fakeBackend();
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.type(dstInputs()[1], "RCP");
    screen.getByRole("button", { name: "从队列去掉 floor.dxf" }).focus();
    await user.keyboard("{Enter}");
    await waitFor(() => expect(screen.getAllByRole("option")).toHaveLength(1));
    // The dropped copy is only closed after the undo window.
    expect(backend.called("POST", "/api/drawings/close")).toHaveLength(0);
    await user.click(await screen.findByRole("button", { name: "撤销" }));
    expect(screen.getAllByRole("option")).toHaveLength(2);
    expect(await screen.findByDisplayValue("RCP")).toBeInTheDocument();
  });
});


describe("drawings with nothing to translate", () => {
  it("says an English schematic needs no translation and marks it 不用译", async () => {
    const backend = fakeBackend();
    backend.state.rows["/d/cma7.dxf"] = [
      { id: 0, source: "Motor drive unit", handle: "C1", field: "text", layer: "0", type: "TEXT", duplicate: false, selected: true, target: "", via: "" },
      { id: 1, source: "AC400V", handle: "C2", field: "text", layer: "0", type: "TEXT", duplicate: false, selected: true, target: "", via: "" },
    ];
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/cma7.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: /翻译全部 2 张/ }));
    await screen.findByText("写好了。");
    expect(screen.getByText("这张图没有中文，不用译。")).toBeInTheDocument();
    expect(within(screen.getByRole("listbox")).getByText("不用译")).toBeInTheDocument();
    expect(screen.getByText("没有要翻译的文字")).toBeInTheDocument();
    expect(backend.called("POST", "/api/drawings/writeback")).toHaveLength(1);
  });
});

describe("review round 2", () => {
  it("a missing key stops 翻译全部 after the first drawing with one notice", async () => {
    const backend = fakeBackend({
      "POST /api/drawings/translate": (body) => ({ items: body.items.map((item) => ({ ...item, target: "", via: "needs_engine" })), glossary: 0, mt: 0, skipped: body.items.length, has_engine: false }),
    });
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: /翻译全部 2 张/ }));
    await screen.findByText(/要填翻译密钥才能继续/);
    expect(backend.called("POST", "/api/drawings/translate")).toHaveLength(1);
  });

  it("settings cannot be opened in the middle of a run", async () => {
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    fakeBackend({
      "POST /api/drawings/translate": async (body) => {
        await gate;
        return { items: body.items.map((item) => ({ ...item, target: "x", via: "glossary" })), glossary: body.items.length, mt: 0, skipped: 0, has_engine: false };
      },
    });
    fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: /翻译全部 2 张/ }));
    await screen.findByText(/正在译第 1 \/ 2 张/);
    await user.click(screen.getByRole("button", { name: /设置/ }));
    expect(await screen.findByText("等译完再去设置。")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "停止" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "停止" }));
    expect(screen.getByRole("button", { name: "译完这张就停…" })).toBeDisabled();
    release();
    await screen.findByText(/已停止，写好 1 张/);
  });

  it("按表格写出全部 picks a table and writes in one go", async () => {
    const backend = fakeBackend({
      "POST /api/batch/import": () => ({ results: [{ file: "floor.dxf", written: 3, path: "/out/en_floor.dxf" }, { file: "second.dxf", written: 1, path: "/out/en_second.dxf" }], written: 4, files: 2 }),
    });
    const native = fakeNative({
      pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }),
      pick_table_file: vi.fn(async () => ({ path: "/t/filled.csv", text: "file,source,target\n" })),
    });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: "更多" }));
    await user.click(screen.getByRole("menuitem", { name: /按表格写出全部/ }));
    await screen.findByText(/按表格写好 2 张/);
    expect(native.pick_table_file).toHaveBeenCalledTimes(1);
    expect(backend.last("POST", "/api/batch/import").body.files).toEqual(["/d/floor.dxf", "/d/second.dxf"]);
    expect(within(screen.getByRole("listbox")).getAllByText("已写出")).toHaveLength(2);
  });

  it("the final 在文件夹中显示 reveals the file just written", async () => {
    fakeBackend();
    const native = fakeNative({ pick_cad_files: async () => ({ paths: ["/d/floor.dxf", "/d/second.dxf"] }) });
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole("button", { name: /添加图纸/ }));
    await screen.findByText("天花图");
    await user.click(screen.getByRole("button", { name: /翻译全部 2 张/ }));
    await screen.findByText("2 张都写好了。");
    const toastBox = screen.getByText("2 张都写好了。").closest(".toast");
    await user.click(within(toastBox).getByRole("button", { name: "在文件夹中显示" }));
    expect(native.reveal_file).toHaveBeenLastCalledWith("/out/en_floor_1200.dxf");
  });
});

