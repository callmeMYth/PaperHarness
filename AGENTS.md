# PaperHarness AI 开发协作与架构文档同步强制规范 (`AGENTS.md`)

欢迎进入 **PaperHarness** 项目（`e:\transfer\paper-harness`）。为节省上下文窗口并杜绝盲目全库扫描或破坏既有设计，你在本项目中执行任何问答、排查或代码修改时，**必须严格遵守以下铁律**：

## 1. 修改前：先读技术文档，禁止盲目全库遍历
1. **第一步必读**：开始任何开发或分析任务前，先读取项目架构总纲 `e:\transfer\paper-harness\ARCHITECTURE.md`。
2. **精准按需读取**：根据 `ARCHITECTURE.md` 中的「文件职责速查表」「全量 API 路由表」和「核心设计不变量」，**只精准读取本次任务直接相关的那 1–3 个源码文件**，严禁无目的地遍历整个前后端代码库。

## 2. 修改后：代码与技术文档必须同步更新（强制闭环）
每次修改代码（在运行构建/测试验证的同时），你**必须检查并同步维护 `e:\transfer\paper-harness\ARCHITECTURE.md`**：
- 新增、重命名或删除任何前后端文件/脚本 -> 同步更新 **第 2 节「目录结构与文件职责速查表」**；
- 新增、修改或删除任何 FastAPI `/api/*` 路由或参数契约 -> 同步更新 **第 3 节「全量后端 API 路由速查表」**；
- 变更核心机制、全局状态结构（`types.ts` / `local_data/*.json`）或设计不变量 -> 同步更新 **第 4 节「核心子系统关键设计不变量」**；
- 完成阶段性功能或推进里程碑 -> 同步更新 **第 5 节「当前演进路线图」**。

> **验收标准**：绝不允许出现「代码已改但 `ARCHITECTURE.md` 仍停留在旧逻辑」的情况，确保下一个新对话只读 `ARCHITECTURE.md` 即可无缝接手。

## 3. 本机环境与安全铁律
1. **Python 环境**：本机系统 PATH 中的 `C:\Python314` 缺少项目依赖；运行后端测试、脚本或打包命令时，**必须显式使用 `E:\ac\python.exe`**（Conda Python 3.12，已装全量依赖）。
2. **前端编译验证**：修改前端代码后，必须在 `e:\transfer\paper-harness\frontend` 下运行 `npm run build`（开启了严格 `noUnusedLocals` / `noUnusedParameters`，必须 0 报错通过，且构建产物由 FastAPI 直接托管）。
3. **密钥与本地数据隔离**：`e:\transfer\paper-harness\local_data\` 存放用户的真实 API Key（`settings.json`）、持久化工作区（`app_state.json`）与长期记忆（`memories.json`）。**严禁读取后在对话/文档中明文输出 API Key，严禁将 `local_data/` 提交到 Git 或打入分享压缩包**。
4. **打包与推送节奏**：除非用户明确要求打包 `.exe` 或推送到 GitHub，平时本地修改仅需完成 `npm run build` 与后端验证即可（用户直接双击 `启动_PaperHarness.bat` 测试）。
