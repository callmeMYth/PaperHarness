# Changelog

All notable changes to **PaperHarness** are documented in this file.

## [2.2.2] - 2026-12-03

### Added & Improved
- **Unified Export Format Modal (`ExportPaperModal`) & Titlebar Cleanup**: Consolidated all scattered format export buttons (`.pdf`, `.md`, `.tex`, clean `.docx`, tracked `.docx`, submission `.zip`) into a single `确认修改导出` modal. Always pre-selects the lossless original format by default, surfaces honest cross-format conversion warnings, toggles Word Clean vs. Track Changes output, lets users edit the filename, and supports both direct export to `local_data/exports/` and custom Save-As.
- **Word (`.docx`) → 1:1 Paginated PDF Direct Export**: Added `GET /api/manuscript/export-capabilities` and `POST /api/manuscript/export-docx-pdf`, reusing the isolated Word/WPS/LibreOffice engine (and cached Word Reader previews) to export 1:1 original-layout PDFs with heading bookmarks.
- **Upgraded Structured Cross-Format Converters (`doc_io.py`)**:
  - **Word / Markdown → LaTeX (`.tex`)**: Converts bold/italic/inline code, Markdown pipe tables → `booktabs` three-line tables, `$$...$$` → `equation`/`align`, lists → `itemize`/`enumerate`, safely escapes LaTeX reserved characters outside math, and auto-detects CJK (`\usepackage{xeCJK}`).
  - **LaTeX → Word (`.docx`)**: Converts `\begin{abstract}`, `tabular` → native Word three-line tables, `\begin{itemize}`/`enumerate`, inline `\textbf`/`\textit`/`\emph`/`\cite`/`\ref`, preserves native editable OMML equations, and embeds real workspace `\includegraphics` figures (including rasterized `.pdf`/`.svg` assets).

## [2.2.1] - 2026-12-03

### Added
- **One-Click Confirm & Export to Exports Folder (`确认修改导出`)**: Added a dedicated `确认修改导出` button in both the desktop titlebar and the Manuscript Studio toolbar. Automatically exports the active paper in its native lossless format (`.pdf` with visual patches, clean finalized `.docx`, `.tex`, `.md`/`.txt`, or LaTeX workspace `_submission.zip`) directly into `local_data/exports/` without Save-As popups, with 1-click Explorer reveal and automatic timestamp suffix fallback if the destination file is currently open.

## [2.2.0] - 2026-12-03

### Added & Improved
- **Whole-Paper PDF & Word Reader**: Removed standalone simulated live typeset reader; focused Paper Reader strictly on whole-document original **PDF 精读** and native paginated **Word 精读** (isolated Word/WPS/LibreOffice pagination with heading bookmarks + zero-dependency OOXML fallback).
- **Whole-Paper 3,000-Paper-Corpus Formula Advisor & Reliable Import**: Refactored Formula Studio to keep the entire paper visible on the left while docking a 3,000-paper corpus-grounded Formula Advisor panel on the right; added LaTeX-safe JSON repair, cross-format `POST /api/formula/apply` (single/multi-file LaTeX write-back with `.bak`, Word `$$...$$` lock, and live PDF visual equation patches).
- **Source Editor 50/50 Split Live Preview + Floating Agent Bar**: Expandable 50/50 split preview (`Ctrl+\`) that auto-collapses sidebar/chat for full-width editing, paired with a floating `需要更改什么？` command bar (`Ctrl+K`) that directly applies surgical agent edits with instant Keep / One-Click Undo + Diff view.
- **Global Font & Zoom Controls + PDF Micro-Edit Sizing Fix**: Fixed global UI scale (`Aa` popover: 80%–140% zero-deadlock CSS zoom, 5 font presets, `Ctrl +/-/0`) and PDF micro-edit live font/size rendering.
- **91.7% Corpus & Bundle Slimming**: Losslessly compressed 104,474-sentence 3,000-paper corpus (`79.48 MB → 6.58 MB`) and added portable bundle binary/asset pruning in `build_exe.py`.

## [2.0.0] - 2026-11-25

### Added
- **Conversational-First Native Desktop Workbench**: Mrite-inspired 4-column frameless Windows WebView2 desktop app (`launch_desktop.py`) with native Windows Open / Save-As / Folder dialogs and exact file path display + 1-click Explorer reveal.
- **True Multi-Conversation Concurrency**: Independent per-session streaming (`sessionId`-scoped messages, todos, artifacts, drafts, and per-session `AbortController` stop buttons) so multiple chats can draw diagrams, translate sections, and verify citations simultaneously.
- **Full LaTeX Workspace Support & Clean Submission Export**: Drag-and-drop an entire LaTeX project folder (`.tex` + `figures/` + `.bib`), live `\includegraphics` preview, direct write-back with `.bak` backup, and 1-click `submission.zip` export (strips `.aux/.log/.bak/compiled root PDF`).
- **Diagram Studio 2.0**: 4-phase collaborative multi-agent PPTX architecture generator (`Architect → Parallel Stage Builders → Anti-Hallucination Edge Auditor → Deterministic Grid + Obstacle-Aware Lane Router + VLM Self-Critique`), 13 built-in 2.5D deep-learning vector illustrations (`conv_stack_3d`, `conv_pyramid`, `patch_grid`, `cross_attn`, `unet_trapezoid`, `moe_router`, `diffusion_steps`, etc.), 4 top-venue layout archetypes, custom hex color pickers, 4-way in-box image controls, conversational `refine_diagram`, and 1:1 native editable `.pptx` export.
- **Multimodal DL Glossary + Multi-Provider Web Search + Anti-Translationese Pipeline**: Built-in 44-term Multimodal Deep Learning glossary, zero-key arXiv + Bing CN search (plus optional Bocha / Tavily / Serper keys), `en2zh` English-corpus isolation, similarity threshold gating + style-strength control, and two-step Faithful Draft → De-Translationese Smooth Pass with post-translation consistency check.
- **Hot-Swap External Knowledge Pack**: Priority loading from `local_data/knowledge_pack/` and maintainer CLI `manage_knowledge_pack.py` so corpus/rules/embeddings can be updated without rebuilding `.exe`.
- **Smart Data Figures, Safe Figure Patcher & Citation Verifier**: 600/1200 DPI collision-free Matplotlib figures (8 venue presets, 7 chart types), LaTeX `booktabs` + Word three-line tables, vector SVG/PDF & raster text patching with 0.0000% outside-box pixel integrity check, and Crossref citation verification.
