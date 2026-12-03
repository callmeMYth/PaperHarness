# PaperHarness 技术架构与全局索引文档 (`ARCHITECTURE.md`)

> **文档定位（AI 协作单一事实源 Single Source of Truth）**
> 本文档完整记录 `PaperHarness` 的目录结构、模块职责、全量 API 路由、核心数据契约、底层运行机制与本机环境约束。
> - **修改前**：先读本文档定位目标文件，**禁止盲目扫描全仓库代码**。
> - **修改后**：任何涉及文件增删、API 路由、数据结构、Agent 工具、前端状态或打包/热更新逻辑的改动，**必须在同一次任务中同步更新本文档对应章节**。

---

## 1. 项目概览与运行环境硬约束

- **项目名称**：**PaperHarness**（独立无边框 Windows 学术论文写作、精读与科研绘图桌面工作台）
- **项目路径**：`e:\transfer\paper-harness`（Git 仓库根目录）
- **GitHub 仓库**：`https://github.com/callmeMYth/PaperHarness`（主分支：`main`）
- **当前代码版本**：`backend/version.py` -> `APP_VERSION = "2.2.2"`
- **核心技术栈**：
  - **桌面壳层**：`pywebview`（Microsoft Edge WebView2 无边框窗口 `frameless=True`，提供原生文件/文件夹选择框、拖拽完整路径捕获与窗口控制桥 `window.pywebview.api`）
  - **后端引擎**：Python 3.12 + FastAPI + Uvicorn（默认监听 `127.0.0.1:8765`，端口被占用时桌面端自动分配空闲端口）+ `httpx` + `PyMuPDF (pymupdf)` + `python-docx` + `python-pptx` + `matplotlib` + `Pillow` + `BeautifulSoup4`
  - **前端界面**：React 18 + TypeScript（严格模式）+ Vite 6 + `katex` + `lucide-react`
  - **学术语料底座**：内置 3,000 篇顶会论文语料技能包 `skills/academic-polish/`（104,474 句 gzip 压缩语料 `examples.jsonl.gz` 仅 **6.48 MB**，BM25 内存倒排秒级检索，整包由 79.5 MB 零损瘦身至 6.58 MB）
  - **分发与升级**：PyInstaller `--onedir --windowed` 免安装便携版（`build_exe.py`）+ GitHub Releases **~1.5 MB 增量热补丁**（`PaperHarness_patch.zip` -> `local_data/app_patch/`）

### 本机开发与验证必知约束（避坑必读）
1. **Python 解释器路径**：
   - 本机系统级 PATH 中 `C:\Python314\python.exe` 排在前面但**未装项目依赖**；完整依赖安装在 Conda 环境 **`E:\ac\python.exe`**（及 `E:\ac\pythonw.exe`，Python 3.12.3）。
   - 命令行跑测试或脚本时**必须显式调用 `E:\ac\python.exe`**；`启动_PaperHarness.bat` 已内置遍历全部 `where python` 自动跳过缺依赖环境的逻辑。
2. **TypeScript 严格编译检查**：
   - `frontend/tsconfig.json` 开启了 `noUnusedLocals: true` 与 `noUnusedParameters: true`，任何未使用的变量/import 都会导致 `npm run build` 失败。
   - 前端构建命令：`cd e:\transfer\paper-harness\frontend; npm run build`（产出至 `frontend/dist/`，由 FastAPI 直接托管）。
3. **隐私与安全红线**：
   - 所有本机私有数据全部存放在 `e:\transfer\paper-harness\local_data\`（已被 `.gitignore` 严格忽略）：
     - `local_data/settings.json`：用户真实 API Key、Base URL、角色路由与偏好
     - `local_data/app_state.json`：持久化的全部论文工作区、已保存流程图蓝图、聊天会话历史
     - `local_data/memories.json`：三层科研长期记忆库（个人偏好 + 单篇论文摘要）
     - `local_data/user_glossary.json`：用户自定义锁定的多模态术语表
     - `local_data/doc_assets/`：导入的 `.pdf` 原文件（`source.pdf`）与 `.docx` 提取的内嵌图片（`media/`）
     - `local_data/workspaces/`：通过 `.zip` 或网页拖拽导入的 LaTeX 工作区副本
     - `local_data/app_patch/` & `app_patch_backup/`：增量热更新补丁目录与回滚备份
     - `local_data/exports/`：导出的 `.docx` / `.tex` / `.pptx` / `.pdf` / `.png` 默认目录
   - **严禁将 `local_data/` 提交至 Git、打入 Release 压缩包或在日志/文档中打印明文 API Key**。

---

## 2. 目录结构与文件职责速查表

### 2.1 根目录与构建运维文件
| 文件路径 | 核心职责与修改场景 |
| :--- | :--- |
| `launch_desktop.py` | 桌面端主入口：① **最高优先级挂载 `local_data/app_patch` 至 `sys.path[0]`**；② 绕过系统代理检测 `/api/health`；③ 启动后台 Uvicorn 线程；④ 创建无边框 WebView2 窗口并注入 `DesktopWindowBridge`（多选文件导入、文件夹选择、原生拖拽路径事件 `ph:native-folder-drop`、异常弹窗 `MessageBoxW`）。 |
| `启动_PaperHarness.bat` | 用户双击启动入口：开启延迟变量扩展，遍历全部 `where python` 校验依赖完整性，优先使用 `pythonw.exe` 无黑框启动 `launch_desktop.py`。 |
| `开发模式_修改代码热更新.bat` | 前后端分离热重载开发脚本。 |
| `重新构建前端.bat` | 一键执行 `frontend` 下的 `npm run build`。 |
| `build_exe.py` | PyInstaller 便携版打包脚本：打包 `frontend/dist` 与瘦身后 `skills/academic-polish`（6.58 MB）至 `release/PaperHarness/PaperHarness.exe`，剔除 `torch/scipy/pandas/numba/tests` 等冗余大包并在 `_slim_portable_bundle()` 中自动裁剪冗余 MKL DLL、测试目录与重复字库。 |
| `manage_knowledge_pack.py` | 维护者专用 CLI（对普通用户隐藏）：语料灌入 `ingest`、导出微调数据 `export-sft`、打包热插拔语料覆盖包 `package-override`。 |
| `.github/workflows/ci-and-release.yml` | GitHub Actions：Linux 跑前端 `tsc && vite build` + 后端冒烟测试；打 `v*` tag 或手动触发时在 Windows 构建完整包 `PaperHarness_Windows_x64.zip` 与 **~1.5 MB 增量补丁 `PaperHarness_patch.zip`** 并自动发布 Release。 |

### 2.2 后端模块（`backend/`）
| 文件路径 | 核心职责与关键函数 |
| :--- | :--- |
| `backend/version.py` | 全局版本号 `APP_VERSION = "2.2.2"` 与仓库常量 `GITHUB_REPO = "callmeMYth/PaperHarness"`。 |
| `backend/config.py` | 路径解析（兼容源码与 PyInstaller `_MEIPASS`）、热插拔语料目录发现 `get_skill_dir()`、厂商预设列表 `_PRESET_SPECS`（国内 9 家 + 统一 `第三方 (claude_relay)` + 本地 3 家）、`load_settings()` / `save_settings()` / `mask_key()`。 |
| `backend/main.py` | FastAPI 实例、全部 `/api/*` 路由定义，以及静态前端托管（**优先挂载 `local_data/app_patch/frontend/dist`**，回退 `frontend/dist`）。 |
| `backend/services/llm_gateway.py` | 多协议大模型网关：实时 `/models` 探测；`anthropic_relay` 按模型名自动分流 **Claude 原生 `/v1/messages`**、**Gemini 原生 `v1beta :streamGenerateContent?alt=sse`**、**OpenAI `/v1/chat/completions`**；实时分离 `thinking` 与 `text` 流（含 `<think>` 标签流式切分）；HTML 网页响应拦截；HTTP 429/502/503/529 指数退避自动重试（3 次）；学术润色/双步防翻译腔引擎 `stream_academic_agent()`（注入按 `source_type` 区分的严格原格式锁定约束；英文润色 `polish` 强制通过 `_split_manuscript_into_sections()` 按章节/分段推进并逐句输出 `suggest`/`keep` 建议卡片，禁止一次性改写全文）；源码悬浮条精准改稿智能体 `stream_source_edit_agent()`（支持选区精准替换与全稿外科手术式补丁 `_apply_surgical_source_edits()`，严格按原文档格式锁定）。 |
| `backend/services/omni_agent.py` | 全站多模态调度智能体 `stream_omni_chat()`：注入长期记忆 + 当前论文 + `@引用论文` 上下文，解析模型输出的 ```` ```tool_call ```` JSON 块并流式执行 11 种工具，推送 `ui_action` 联动右侧工作台；向 `edit_manuscript` 传递 `source_type` 防止润色/改写混入异构标记；对话结束后异步触发 `auto_distill_memories()`。 |
| `backend/services/state_and_memory.py` | 本机磁盘持久化与三层记忆系统：`load_app_state()` / `save_app_state()`（自动压缩超长历史 base64 并重绑活跃 LaTeX 目录）；`load_memories()`、用户偏好记忆 CRUD、单篇论文记忆 CRUD、Prompt 格式化 `format_memories_for_prompt()`、后台静默记忆提炼 `auto_distill_memories()`。 |
| `backend/services/updater.py` | GitHub 增量热更新器：`get_version_info()`、`check_github_update()`（内置 `api.github.com` 403 限流自动回退 GitHub Web JSON 接口）、`apply_hot_patch()`（支持 `ghfast.top` / `gh-proxy.com` 镜像回退、ZIP 校验、原子替换至 `local_data/app_patch/` 并备份上一版）、`rollback_hot_patch()`、`trigger_self_restart()`。 |
| `backend/services/doc_io.py` | **多格式文档无损往返 I/O、Word 整体分页精读、PDF 原位微调与结构化跨格式转换引擎**：`import_pdf_bytes()`（持久化原版 `source.pdf` + 双栏阅读顺序结构映射 `pdf_map.json`）；`get_pdf_page_blocks()` / `get_pdf_block_page_hints()`；`render_patched_pdf_page_png()`；`export_pdf_bytes()`（**PDF 进 → 原排版 PDF 出**）；`import_docx_bytes()`（持久化原版 `source.docx` + `source_map.json` v2 + 内嵌图片与 OMML 公式）；**`get_word_reader_info()` / `render_word_preview_page_png()`（整体 Word 精读引擎：优先通过隔离 `DispatchEx("Word.Application")` / WPS / LibreOffice 将 `.docx` 静默转为带书签分页 PDF，无 Office 环境降级 OOXML 分页）**；**`get_export_capabilities()`（零副作用秒测本机 Word/WPS/LibreOffice 与可选 TeX 编译器）与 `export_docx_to_pdf_bytes()`（复用 Word 引擎 1:1 直出原排版分页 PDF）**；`export_docx_bytes()`（原版 `.docx` 走 `_patch_source_docx_bytes()` 原位 XML 补丁；非 `.docx` 的 LaTeX 源经 `_extract_latex_blocks()` 结构化转换 `abstract`/`tabular` 三线表/工作区插图真实嵌入/列表/粗斜体与原生 OMML 公式）；`export_latex_bytes()` / `export_latex_string()`（LaTeX 源严格无损拼接 `preamble+body+postamble`，Word/MD 源经 `_markdown_to_latex_body()` 自动转换 `booktabs` 三线表、`equation`/`align`、粗斜体、列表、安全字符转义与中文 `xeCJK`）；`get_pdf_reader_info()`、`render_pdf_page_png()`。 |
| `backend/services/tex_workspace.py` | 完整 LaTeX 项目文件夹/Overleaf `.zip` 管理：`scan_latex_workspace()`（采用 `split_tex_document_lossless()` 保留 `preamble`/`postamble`、忽略 `%` 注释行、检测 `compiled_pdf`、合并 `.bib`）；`read_workspace_text_file()` / `save_workspace_text_file()`（显式支持 `root_dir` 与 `postamble`，自动读取原文件或 `.bak` 的 CRLF/LF 与 UTF-8 BOM 并无损写回）；`get_full_paper_preview()`；`read_workspace_asset_preview(ref, root_dir)`；`export_submission_zip_bytes(root_dir, override_files)`（支持把未保存的内存修改无损打入纯净投稿包）。 |
| `backend/services/formula_studio.py` | **整篇论文视角 + 3,000 篇顶会语料驱动的公式排版与建议引擎**：`split_paragraphs_preserving_blocks()`（保护 `figure*`/`table*`/`abstract`/列表，记录章节归属 `section`、PDF 页码 `page`、标题 `raw` 与公式 `orig_env`/`orig_latex`/`raw`）；`analyze_formulas_and_placements()`（全文符号冲突审计、尾标点与 `where`/其中 衔接检查、双栏超宽风险检测、未引用公式检测、复杂行内公式体检，零写死假公式）；**`stream_corpus_formula_advisor()`（检索内置 104,474 句 3,000 篇顶会语料库，内置 `_repair_json_latex_escapes()` 防止 LaTeX 单反斜杠破坏 JSON 解析）**；**`apply_formula_recommendation()`（跨格式精准导入：支持 CRLF/空白容错替换、多文件 LaTeX 子文件自动定位写回并备份 `.bak`、Word `$$...$$` 格式锁，以及 PDF 论文自动生成页面可视化公式补丁 `pdf_visual_patch`）**；`rebuild_manuscript_from_blocks(..., source_type)`（原样保留未改公式、章节 `\label{...}` 与原公式环境）。 |
| `backend/services/diagram_studio.py` | **顶刊流程图与 1:1 可编辑 PPTX 引擎**（下一阶段重点打磨对象）：4 种布局原型（`pipeline` / `dual_branch` / `zoom_callout` / `sample_left`）、确定性网格排版 `compute_clean_grid_layout()`、避障正交走廊布线器 `compute_routed_edges()`（SVG / PDF / PNG / PPTX 四端严格共用同一套几何坐标）、13 种 2.5D 深度学习矢量图标生成 `make_procedural_icon_png()`、4 阶段多智能体协同生成流水线 `stream_concurrent_diagram_agents()`（总架构师 -> 并发阶段绘制员 -> 幻觉连线审查官 -> 确定性排版 + 可选 VLM 视觉自检 -> PPTX）。 |
| `backend/services/chart_table_studio.py` | 智能数据绘图与出版级三线表：CSV 数据特征分析与图表推荐、7 种顶会配色与 8 种期刊预设、防重叠 Matplotlib 代码生成与安全执行（600 DPI PNG / SVG / PDF）、LaTeX `booktabs` 与 Word 原生三线表生成（自动加粗最优、下划线次优）。 |
| `backend/services/figure_patcher.py` | 安全改图文字：SVG 矢量 `<text>` 节点无损编辑与位移 `patch_svg_text_nodes()`；PDF 插图文字框提取 `inspect_pdf_figure()`；位图选区内背景采样覆盖重写 + **框外 0.00% 像素改动完整性校验** `patch_raster_figure()`。 |
| `backend/services/citation_verifier.py` | 引用防幻觉核验：本地核查正文中 `\cite{}` 漏引、未引、重复键 `audit_citations_local()`，以及并发请求 Crossref API 在线校验标题/年份/DOI 真实性 `verify_bibtex_online()`。 |
| `backend/services/terminology_and_search.py` | 多模态深度学习术语表（内置 44 条核心术语 + 本机增删覆盖）、译文术语一致性检查、多引擎联网学术检索 `web_search()`（默认免 Key `builtin_free` 聚合 arXiv + 去广告版 Bing CN，支持 Bocha / Tavily / Serper）与生词联网查译法 `lookup_term_online()`。 |
| `backend/services/academic_engine.py` | 封装 3,000 篇顶会语料技能包：中式英语/AI 高频套话/过度声称诊断 `audit_manuscript()`、缩写与术语提取 `extract_glossary()`、带缓存的母语例句向量/关键词检索 `retrieve_native_examples()`、格式安全标点清理 `clean_typography()`（严格保护 Markdown 图片/链接/表格/编号标题、LaTeX `%` 注释与全部浮动体/公式/代码块环境、行首缩进与 CRLF/末尾换行）。 |
| `backend/services/corpus_trainer.py` | 增量语料包与微调数据飞轮：自定义语料包 CRUD、论文灌入与风格蒸馏、采纳/拒绝修改反馈记录 `record_edit_feedback()`、导出 SFT/DPO 训练 JSONL（前端已对普通同学隐藏复杂训练台，由 `manage_knowledge_pack.py` 调用）。 |

### 2.3 前端模块（`frontend/src/`）
| 文件路径 | 核心职责与状态契约 |
| :--- | :--- |
| `frontend/src/types.ts` | 全局 TypeScript 类型定义：`PaperProject`（含 `postamble`、`sourceFilename`、`sourceDocId`、`pdfDocId`、`pdfPatches`、`author`、`texWorkspace`）、`PdfVisualPatch`、`EditCard`（含 `location`/`keep`）、`FormulaBlock`（含 `section`/`page`/`orig_latex`/`orig_env`/`wrapped_aligned`/`raw`）、`FormulaDiagnostic`、`FormulaRecommendation`（含 `corpus_basis`/`can_replace`/`original_snippet`/`revised_snippet`）、`CorpusFormulaExemplar`、`TexWorkspaceInfo`（含 `compiled_pdf`）、`SavedDiagramItem`、`MemoryStorePayload`、`DiagramBlueprint`、`SettingsPayload` 等。 |
| `frontend/src/api.ts` | 全部后端 REST 接口封装（含 `pdfReaderBlocks`/`pdfPreviewPageBlob`/`wordReaderInfo`/`exportCapabilities`）、桌面原生保存对话框桥接 `saveExportBlob()`、`downloadBlob()`（支持 RFC 5987 `filename*=UTF-8''` 中文文件名解码）、一键直出至默认导出目录 `exportBlobToFolder()`、SSE 流读取器 `readSse()`（`streamOmniChat`、`streamFormulaAdvisor`、`streamSourceEditAgent` 均支持 `AbortSignal`）。 |
| `frontend/src/i18n.ts` | 中英双语词典（默认简体中文 `zh`）。 |
| `frontend/src/App.tsx` | 顶层无边框三栏工作台壳层（**最左窄图标栏 + 可折叠多论文工作区与对话历史侧栏 + 中间主对话窗 + 右侧动态工具工作台**；在「源码编辑」展开对半实时预览时通过 `sourceSplitFocus` 自动临时收起左侧边栏与对话窗，使源码与实时渲染严格 50/50 铺满主视区，收起预览后自动恢复）。负责启动时从 `/api/state` 恢复状态并自动 `workspaceActivate`、1 秒防抖落盘保存、多会话并发流管理 `streamingMap` + `abortMapRef`、**全局字体与字号缩放调节面板**（左下 `Aa` 弹窗支持 80%–140% 根级 CSS `zoom` 无死锁实时缩放、5 套界面字体预设及 `Ctrl + / - / 0` 快捷键）、**精简顶栏统一导出入口**（已删除散落的 `.pdf`/`.md`/`.tex`/`.docx`/`.zip` 导出按钮，统一由「确认修改导出」唤起 `ExportPaperModal`，旁留「导出位置」与 LaTeX 场景「保存当前文件」）、向对话透传 `source_type`、启动静默检查 GitHub 热更新、处理 Omni-Agent `ui_action` 事件。 |
| `frontend/src/components/ExportPaperModal.tsx` | **统一导出格式选择与跨格式风险提示弹窗**：按当前文档类型动态排序并默认预选原格式无损方案；实时探测 `/api/manuscript/export-capabilities` 判断本机是否支持 Word 1:1 直出 PDF；针对跨格式转换（如 PDF→Word、Word→LaTeX、LaTeX→Word、LaTeX 需外部 TeX 编译）展示如实的转换提示横幅；支持 Word 洁净版/修订红线版切换、文件名编辑以及默认导出文件夹直出或自定义另存为。 |
| `frontend/src/components/ConversationPane.tsx` | 主对话面板：支持 `@论文名` 弹窗多选引用工作区、多图粘贴/拖拽上传、深度思考开关、**0.1 秒实时跳动的深度思考计时器**、停止当前会话按钮、工具执行状态卡片（含 SVG/PNG 预览与一键跳转工作台）、完整学术 Markdown 渲染 `<ChatMarkdown />`。 |
| `frontend/src/components/ManuscriptStudio.tsx` | 论文整体精读、源码对半实时编辑、整篇公式排版与逐句润色审核室：**①「论文精读」仅保留整体原版「PDF 精读 (`PdfPaperReader`)」与「Word 精读 (`WordPaperReader`)」（已彻底移除独立「实时排版阅读」模式）；②「源码编辑」支持点击「展开预览 (`Ctrl+\`)」自动收起侧栏进入可拖动 50/50 对半分屏（左半屏源码 + 底部悬浮智能体对话条 `SourceFloatingAgentBar`，右半屏实时渲染效果）；③「公式排版」保持左侧整篇论文视图不变，右侧贴靠「3,000 篇顶会语料公式顾问 + 公式清单」面板（点击建议可跨页定位整篇论文，一键采纳写入并支持撤销）；④右侧「逐句润色建议卡片」按章节逐句推进**。 |
| `frontend/src/components/PdfPaperReader.tsx` | **原版 PDF 高清阅读与交互式原位微调工作台**：基于后端 PyMuPDF 渲染高分页面（页码跳转、书签目录、缩放适宽、懒加载、支持外部 `jumpPageRequest` 联动跳页）；开启「PDF 原位微调」后可直接在原版 PDF 页面上点选任意段落/标题框或新增文本框，支持拖动位移/缩放边框、1pt 方向微调、字号直输与 `A-/A+`、行距/字体/粗斜体/对齐/字色/底色**实时自动同步生效**（按用户显式字号自动扩展框高、不再被紧盒压缩），并与逐句润色修改实时 1:1 同步渲染。 |
| `frontend/src/components/WordPaperReader.tsx` | **整体 Word (`.docx`) 精读阅读器**：优先加载后端 Word/WPS/LibreOffice 静默生成的 1:1 原版分页页面（带标题书签目录、页码导航、缩放适宽、源码改动后一键「同步最新修改」刷新排版，并支持公式建议按章节联动跳转）；无 Office 环境自动渲染 OOXML 轻量分页视图。 |
| `frontend/src/components/SourceFloatingAgentBar.tsx` | **源码编辑区底部悬浮智能体对话条**（支持 `Ctrl+K` 呼出与折叠胶囊）：提示「需要更改什么？」，实时感知源码选中行范围与光标行号，点击「安排智能体更改」流式调用 `/api/agent/source-edit`，默认**直接写入源码并立即驱动右侧实时渲染同步更新**，同时弹出「保留 / 一键撤销 / 改动详情 Diff」确认浮条并维护多步撤销栈。 |
| `frontend/src/components/MathTex.tsx` | 学术排版与聊天渲染核心：① `normalizeTexForKatex()` 自动修复裸上下标 `^\circ`、`~^\circ`、`\bm`、`align` 等防止公式乱码；② `TypesetParagraph` 支持摘要、嵌套花括号 `tabular` 三线表、Word Markdown 表格、列表、LaTeX/Word 插图（支持点击全屏放大 `FigureLightbox`）、`\ref`/`\eqref`/`\cite` 真实编号解析；③ `ChatMarkdown` 聊天富文本与带一键复制的代码块。 |
| `frontend/src/components/DiagramStudio.tsx` | **顶刊流程图交互画布**（下一阶段重点打磨对象）：前端实时复刻与后端 1:1 一致的 `computeRoutedEdges` 与 `NodeGlyph`；支持拖拽移动/缩放模块与分组、自定义主色/强调色取色器、4 种框内配图方式（13 种 2.5D 图标 / LaTeX 工作区图片 / 本地上传 / AI 生成）、已保存流程图切换与自动持久化、导出 `.pptx` / `.svg` / `.pdf` / `600 DPI .png`。 |
| `frontend/src/components/DataTableStudio.tsx` | 智能数据绘图（Matplotlib 600 DPI）与顶刊/Word 三线表工作台。 |
| `frontend/src/components/FigurePatcherStudio.tsx` | 安全改图文字工作台（SVG 节点拖拽微调 + 位图选区重写与框外零改动证书）。 |
| `frontend/src/components/CitationStudio.tsx` | BibTeX 引用覆盖率审计与 Crossref 在线防幻觉核验工作台。 |
| `frontend/src/components/ModelHubModal.tsx` | 统一设置中心弹窗（7 个页签：`国内模型`、`第三方`、`本地模型`、`角色分配`、`术语与联网`、`记忆管理`、`版本热更新`）。在「第三方」页签自动实时展示 Claude/Gemini/OpenAI 三套协议解析后的完整请求地址。 |
| `frontend/src/styles/theme.css` | 全局样式表（含 `paper` 暖纸色与 `ink` 深色主题、出版级单双栏论文纸张 `.pub-paper-sheet`、PDF 阅读器桌面 `.pdf-reader-desk`、聊天 Markdown `.chat-md` 等）。 |

---

## 3. 全量后端 API 路由速查表（`backend/main.py`）

### 3.1 系统、配置与模型中心
- `GET /api/health` -> 健康检查、导出目录与语料技能挂载状态
- `POST /api/system/reveal` -> 在 Windows 资源管理器中选中/打开指定路径
- `POST /api/system/save-export` -> 将导出文件直接写入 `local_data/exports/`（支持「确认修改导出」一键直出，目标文件被 Word/PDF 占用时自动附加时间戳后缀防报错）
- `GET /api/sample` -> 获取示例论文、示例数据集、流程图模板与主题定义
- `GET /api/settings` -> 获取脱敏后的模型配置、角色路由、搜索配置与偏好
- `POST /api/settings/provider` / `DELETE /api/settings/provider/{provider_id}` -> 新增/更新/删除模型服务商
- `POST /api/settings/routing` -> 更新 `writing` / `vision` / `image` 角色路由、联网搜索与翻译偏好
- `POST /api/settings/test-provider` -> 用 API Key 实时探测 `/models` 列表并测速保存

### 3.2 论文导入导出、LaTeX 工作区与双引擎阅读器
- `POST /api/manuscript/import-file` -> 导入 `.pdf` / `.docx` / `.tex` / `.md` / `.txt`（`.pdf` 持久化并返回 `pdf_doc_id`；`.docx` 持久化原版 `source.docx` + `source_map.json` + 内嵌图片与 OMML 公式并返回 `doc_id`；`.tex` / `.md` / `.txt` 记录原换行与 BOM 并返回 `doc_id`/`preamble`/`postamble`）
- `POST /api/manuscript/import-arxiv` -> 通过 arXiv ID 抓取 LaTeXML 论文与公式
- `GET /api/manuscript/export-capabilities` -> 快速探测本机是否具备 Word/WPS/LibreOffice（供 Word→1:1 PDF）及可选本地 TeX 编译器
- `POST /api/manuscript/export-docx` -> 原格式无损导出 Word `.docx`（带 `doc_id` 时在原版 `source.docx` 上原位打补丁，支持原生 `<w:ins>/<w:del>` 修订版与洁净版；LaTeX 跨格式转 Word 时支持 `source_type`/`workspace_root` 结构化转换三线表、工作区插图、列表与 OMML 公式，RFC 5987 中文文件名）
- `POST /api/manuscript/export-docx-pdf` -> **Word 1:1 原排版直出 PDF**（复用本机 Word/WPS/LibreOffice 隔离引擎，带标题书签并优先命中 Word 精读缓存）
- `POST /api/manuscript/export-pdf` -> **PDF 进 → 原排版 PDF 出**（带 `doc_id` 时未改动返回 100% 字节级一致原版 `source.pdf`，有润色或视觉微调时仅原位矢量修补改动区域，完整保留原双栏/插图/公式/书签，RFC 5987 中文文件名）
- `POST /api/manuscript/export-latex` -> 原格式无损导出 `.tex`（LaTeX 源原样拼接 `preamble+body+postamble` 并恢复 CRLF/BOM；Word/MD 跨格式转 `.tex` 时自动转换 `booktabs` 三线表、`equation`/`align`、粗斜体、列表、安全字符转义与中文 `xeCJK`）
- `POST /api/manuscript/export-text` -> 原格式无损导出 `.md` / `.txt`（恢复原换行与 BOM、原扩展名与中文文件名）
- `POST /api/manuscript/outline` / `glossary` / `corpus` / `typography` -> 大纲提取、术语提取、母语语料检索、格式安全标点清理
- `GET /api/doc-assets/{doc_id}/{subpath:path}` -> 读取持久化文档资源（如 `.docx` 提取的 `media/fig_1.png`）
- `GET /api/pdf-reader/info` -> 获取原版 PDF 或 LaTeX `compiled_pdf` 的页数、尺寸与书签目录（参数：`doc_id` 或 `workspace_root` + `rel`）
- `GET /api/pdf-reader/page` -> PyMuPDF 实时渲染指定页高清 PNG（参数：`page`, `dpi`, `doc_id` 或 `workspace_root` + `rel`）
- `POST /api/pdf-reader/blocks` -> 获取指定页可点选微调的 PDF 文本块精确坐标、字体样式及已同步润色/微调状态
- `POST /api/pdf-reader/preview-page` -> 实时渲染单页原位修补后的高清 PNG（供 PDF 微调模式 1:1 所见即所得预览）
- `POST /api/word-reader/info` -> 生成/加载整体 Word 精读分页信息（主引擎 Word/WPS/LibreOffice 静默转带目录分页 PDF，兜底 OOXML 几何分页模型）
- `GET /api/word-reader/page` -> 按页渲染 Word 精读高清 PNG（参数：`doc_id`, `preview_key`, `page`, `dpi`）
- `POST /api/workspace/open-folder` / `import-zip` / `import-files` -> 挂载本机 LaTeX 文件夹或压缩包（自动返回 `compiled_pdf`、`postamble` 与全部 `.tex`/`.bib`/`figures`）
- `POST /api/workspace/activate` -> 切换当前活跃的 LaTeX 工作区根目录
- `GET /api/workspace/full-preview` -> 递归展开主 `.tex` 的全部 `\input` / `\include` 子文件并返回完整正文、作者、`postamble` 与 `compiled_pdf`
- `GET /api/workspace/read-file` / `POST /api/workspace/save-file` -> 读写工作区子文件（支持显式 `root_dir` 与 `postamble`，首次覆盖自动备份 `.bak` 并保持原 CRLF/BOM）
- `GET /api/workspace/asset?ref=...&root=...` -> 预览工作区插图（支持 `.pdf` 矢量图实时转高清 PNG，显式传 `root` 防多工作区串台或重启 404）
- `POST /api/workspace/figure-patcher` / `figure-data-url` -> 将工作区插图送入改图室或转为对话多模态 Data URL
- `POST /api/workspace/export-submission-zip` -> 导出剔除 `.aux/.log/.bak/main.pdf` 的纯净投稿压缩包（支持显式 `root_dir` 与未保存文件的内存 `override_files` 无损打包）

### 3.3 本机状态持久化、三层记忆与 GitHub 增量热更新
- `GET /api/state` / `POST /api/state` -> 读取/保存全量前端工作区状态（`local_data/app_state.json`）
- `GET /api/memory` / `POST /api/memory` / `PATCH /api/memory/{mem_id}` / `DELETE /api/memory/{mem_id}` -> 个人长期记忆 CRUD
- `POST /api/memory/config` -> 开关对话后自动提炼记忆（`auto_extract`）
- `POST /api/memory/paper` / `DELETE /api/memory/paper/{project_id}` -> 单篇论文记忆摘要管理
- `GET /api/update/info` / `GET /api/update/check` -> 查看当前版本/补丁状态、检查 GitHub 最新 Release（防 403 限流）
- `POST /api/update/apply` / `POST /api/update/rollback` / `POST /api/update/restart` -> 下载并原子安装 `PaperHarness_patch.zip`、一键回滚、自重启进程

### 3.4 智能体流式对话与科研专业工具室
- `POST /api/chat/stream` -> **主多模态 Omni-Agent SSE 流**（事件类型：`thinking`、`token`、`tool_start`、`tool_result`、`ui_action`、`need_api_key`、`error`、`done`）
- `POST /api/agent/stream` -> 单项学术润色/双步翻译/审稿 SSE 流
- `POST /api/agent/source-edit` -> **源码悬浮对话条精准改稿 SSE 流**（选区替换或全稿外科手术式补丁，严格按 `source_type` 锁格式）
- `GET /api/glossary` / `POST /api/glossary` / `POST /api/glossary/delete` -> 多模态术语库管理
- `POST /api/search/web` / `POST /api/search/term` -> 联网学术检索与生词地道译法查证
- `POST /api/formula/analyze` / `POST /api/formula/advise` / `POST /api/formula/apply` / `POST /api/formula/rebuild` -> 全文公式结构与符号一致性体检、**基于 3,000 篇顶会语料的全文公式布局顾问 SSE 流**、跨格式公式建议精准导入（含多文件 LaTeX 子文件写回与 PDF 可视化公式补丁）、公式重排与引用同步
- `POST /api/charts/analyze` / `render` / `export` & `POST /api/tables/generate` / `export-docx` -> 智能数据绘图与三线表
- `POST /api/diagrams/render` / `export-pptx` / `export-pdf` / `export-png` / `generate-stream` / `ai-asset` -> 顶刊流程图渲染、多智能体流式绘制与 1:1 PPTX 导出
- `POST /api/patcher/inspect` / `patch-svg` / `patch-raster` -> 安全改图文字
- `POST /api/citations/audit` -> 引用本地审计与 Crossref 在线核验
- `/api/corpus/*` -> 语料包后台接口（供 `manage_knowledge_pack.py` 与检索调用）

---

## 4. 核心子系统关键设计不变量（修改代码时严禁破坏）

1. **第三方多协议自适应路由 (`llm_gateway.py`)**：
   - 当 `protocol == "anthropic_relay"`（即「第三方」统一入口）时，必须根据模型名称自动分流：
     - 含 `gemini` -> 走 Gemini 原生 `POST {base}/v1beta/models/{model}:streamGenerateContent?alt=sse`（开启思考时带 `thinkingConfig: {"includeThoughts": True}`，遇 400 自动回退无 thinking 参数重试）。
     - 含 `claude` / `anthropic` -> 走 Anthropic 官方块数组格式 `POST {base}/v1/messages`（`system: [{"type": "text", ...}]`, `messages[].content: [{"type": "text"|"image", ...}]`；优先试 `/v1/messages` 再试 `/messages`，拦截 `text/html` 防止误中前端 SPA 页面；开启思考时不传 `temperature` 以兼容 Adaptive Thinking 模型）。
     - 其他模型（如 `gpt-*` / `deepseek-*` / `qwen-*`）-> 走 OpenAI `/v1/chat/completions`。
   - 所有流式请求必须保留对 `HTTP 429/502/503/529` 的 3 次指数退避重试。
2. **多会话真并发隔离 (`App.tsx` + `ConversationPane.tsx`)**：
   - 流状态存储在 `streamingMap: Record<sessionId, boolean>` 与 `abortMapRef: Record<sessionId, AbortController>` 中，严禁用单一全局布尔值锁死其他会话输入。
   - `sendMessage` 内部所有回调必须绑定发起时的常量 `targetSid`，后台会话触发 `ui_action` 时不得强行打断用户当前正在阅读的前台会话。
3. **增量热补丁双端高优先级加载 (`launch_desktop.py` + `backend/main.py`)**：
   - `launch_desktop.py` 必须在导入 `backend` 之前检查 `local_data/app_patch/backend` 并插入 `sys.path[0]`。
   - `backend/main.py` 必须优先检查 `local_data/app_patch/frontend/dist/index.html` 作为 `DIST_DIR`。
   - 若某次大版本新增了第三方 Python C 扩展依赖（无法仅靠热补丁更新），在 GitHub Release 正文中加入 `[REQUIRES_FULL_EXE]` 标记，客户端会自动引导下载完整包。
4. **流程图 SVG 与原生 PowerPoint `.pptx` 1:1 几何同构 (`diagram_studio.py` + `DiagramStudio.tsx`)**：
   - 无论后续如何升级流程图视觉效果、布局算法、节点组件或连接线样式，**前端画布预览、后端 SVG/PDF/PNG 导出、以及 `export_diagram_pptx_bytes()` 生成的原生可编辑 PowerPoint 形状与线条必须保持严格一致的视觉还原度**（导出 PPT 后每一个框、文字、子图、折线箭头均可独立选中编辑，且不发生错位重叠）。
5. **论文导入-处理-导出全链路原格式无损保持 (`doc_io.py` + `tex_workspace.py` + `academic_engine.py` + `formula_studio.py` + `App.tsx`)**：
   - **Word (`.docx`)**：导入时必须原样留存 `local_data/doc_assets/<doc_id>/source.docx` 与 `source_map.json`；导出时未改动必须 100% 字节级一致，有改动必须在原 `source.docx` 上做 Run 级原位 XML 补丁（严禁重建空白 `Document()` 覆盖页边距/分栏 `<w:sectPr>`/页眉页脚/字体色号/插图/表格边框底纹/Word 引用域/超链接/书签/未改 OMML 公式；在遍历 `python-docx` 合并单元格时必须用 `cell._tc in seen_tcs` 而非 `id(cell._tc)`，防止 `lxml` 代理回收复用导致跳行）。
   - **LaTeX (`.tex` 与工作区文件夹)**：必须以 `split_tex_document_lossless()` 保持 `preamble + body + postamble == raw`，忽略 `%` 注释行，恢复原 CRLF/LF 与 UTF-8 BOM；严禁重复注入 `\begin{document}` / `\maketitle` 或给 `.tex` 子文件套假 `\documentclass`。
   - **PDF (`.pdf`)**：**严格 PDF 进 → 原排版 PDF 出**。导入时留存原版 `source.pdf` + 双栏阅读顺序映射 `pdf_map.json`；未改动返回 100% 字节级一致原件；用户主动采纳逐句润色或在 `PdfPaperReader`「PDF 原位微调」中改动时，仅对修改块执行不伤图片/矢量线的 `apply_redactions` + `insert_htmlbox` 矢量回填，未改页与图/表/书签零改动。
   - **处理链路防漂移**：`clean_typography()` 严禁破坏图片占位/表格/标题/`%` 注释/行首缩进/CRLF；`formula_studio.py` 严禁丢失章节 `\label{}` 或把 Word `$$...$$` 改成 `\begin{equation}`；LLM 润色/翻译必须按 `source_type` 锁定原始标记格式，英文润色仅逐句推送待确认卡片，绝不未经用户点击私自篡改正文。

---

## 5. 当前演进路线图（Roadmap）

- [x] **v2.0.0 - v2.0.2（已推送到 GitHub `eda69a0`）**：基础桌面工作台、3,000 篇顶会语料包、多模态术语库、免 Key 联网学术检索、多协议中转网关（AnyRouter `claude-fable-5-2` + `gemini-4-neon` 深度思考实测通过）、`.bat` 启动器修复。
- [x] **v2.1.0 前置核心升级（已在本地全部完成并通过编译与端到端测试，尚未打包 EXE / 尚未 git push）**：
  1. 多论文独立工作区 + 对话框 `@论文名` 多选跨论文对比引用 + 工作区删除 + 0.1s 实时思考秒数计时器；
  2. `第三方` API 入口极简化 + 实时回显三套协议完整端点 URL + 429/503 自动重试；
  3. 本机磁盘全量状态持久化（`local_data/app_state.json`：论文、流程图、对话开关机永不丢失）；
  4. 三层自动提炼长期记忆系统（`local_data/memories.json` + 「记忆管理」透明面板）；
  5. 去除最右侧冗余栏 + 聊天完整学术 Markdown / KaTeX / 代码一键复制；
  6. GitHub ~1.5 MB 增量热补丁更新系统（含防 403 限流与国内镜像加速）；
  7. **双引擎专业论文阅读器**（原版/已编译 PDF 高清阅读器 `PdfPaperReader` + 支持 LaTeX 全部插图/嵌套表格/交叉引用/双栏切换及 Word 内嵌图片与 OMML 公式转化的出版级实时排版阅读器）；
  8. **论文导入-处理-导出全链路原格式无损引擎**（Word `.docx` 基于原件 Run 级原位 XML 补丁支持修订版/洁净版、LaTeX `.tex`/工作区无损 `preamble+body+postamble` 与 CRLF/BOM 保持、Markdown/TXT 原格式导出、中文 RFC 5987 文件名、`clean_typography`/`formula_studio`/AI 润色格式防漂移锁）。
- [ ] **下一阶段首要任务（待在新对话中执行）**：**深度重构与精细打磨「顶刊流程图生成引擎」**（聚焦 `backend/services/diagram_studio.py`、`backend/services/omni_agent.py` 与 `frontend/src/components/DiagramStudio.tsx`，解决当前生成效果不够理想、顶刊审美与结构表达深度不足的问题，同时守住 1:1 可编辑 `.pptx` 导出优势）。
- [ ] **后续收尾**：用户验收流程图引擎后，提交全部 v2.1.0 代码推送 GitHub（确认不带 `local_data/`），并按需构建新版便携 `.exe` 与增量热更新包。
