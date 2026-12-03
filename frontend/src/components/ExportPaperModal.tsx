import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Download,
  FileCode2,
  FileText,
  FolderOpen,
  Info,
  Loader2,
  ShieldCheck,
  X,
} from 'lucide-react';
import { api, downloadBlob, exportBlobToFolder } from '../api';
import { Lang } from '../i18n';
import { PaperProject, TexWorkspaceInfo } from '../types';

export type ExportFormatId = 'pdf' | 'docx_pdf' | 'docx' | 'tex' | 'zip' | 'md' | 'tex_pdf_disabled';

interface ExportFormatOption {
  id: ExportFormatId;
  ext: string;
  labelZh: string;
  labelEn: string;
  descZh: string;
  descEn: string;
  fidelity: 'native' | 'high' | 'warn' | 'disabled';
  badgeZh: string;
  badgeEn: string;
  warningZh?: string;
  warningEn?: string;
  disabledReasonZh?: string;
  disabledReasonEn?: string;
}

interface ExportCapabilities {
  word_to_pdf_engine: string | null;
  has_word_to_pdf: boolean;
  tex_compiler: string | null;
  has_tex_compiler: boolean;
}

interface Props {
  open: boolean;
  lang: Lang;
  project: PaperProject;
  title: string;
  content: string;
  originalContent: string;
  preamble: string;
  postamble: string;
  authorName: string;
  texWorkspace: TexWorkspaceInfo | null;
  exportsDir: string;
  onClose: () => void;
  onSaveWorkspaceBeforeExport?: () => Promise<void>;
  onExported: (info: { path?: string; filename: string; format: ExportFormatId; toFolder: boolean }) => void;
  onNotify: (msg: string, revealPath?: string) => void;
}

const ENGINE_LABEL: Record<string, string> = {
  word_com: 'Microsoft Word',
  wps_com: 'WPS Office',
  libreoffice: 'LibreOffice',
};

function buildFilenameStem(project: PaperProject, title: string, texWorkspace: TexWorkspaceInfo | null): string {
  const raw =
    project.kind === 'latex_dir' && texWorkspace?.project_name
      ? texWorkspace.project_name
      : (project.sourceFilename || title || 'manuscript').replace(/\.[^.]+$/, '');
  return raw.replace(/[<>:"/\\|?*\r\n\t]+/g, '_').replace(/^[ .]+|[ .]+$/g, '').slice(0, 64) || 'manuscript';
}

export const ExportPaperModal: React.FC<Props> = ({
  open,
  lang,
  project,
  title,
  content,
  originalContent,
  preamble,
  postamble,
  authorName,
  texWorkspace,
  exportsDir,
  onClose,
  onSaveWorkspaceBeforeExport,
  onExported,
  onNotify,
}) => {
  const [caps, setCaps] = useState<ExportCapabilities | null>(null);
  const [selectedFmt, setSelectedFmt] = useState<ExportFormatId>('docx');
  const [wordTracked, setWordTracked] = useState(false);
  const [targetMode, setTargetMode] = useState<'folder' | 'save_as'>('folder');
  const [filenameStem, setFilenameStem] = useState('');
  const [exporting, setExporting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const hasTextEdits = content !== originalContent;
  const pdfPatchCount = project.pdfPatches?.length || 0;
  const hasAnyEdits = hasTextEdits || pdfPatchCount > 0;
  const origMdExt = (project.sourceFilename || '').toLowerCase().endsWith('.txt') ? '.txt' : '.md';

  // Probe local native engines (Word/WPS/LibreOffice & optional TeX) once when opening
  useEffect(() => {
    if (!open) return;
    setErrorMsg('');
    api
      .exportCapabilities()
      .then((res) => setCaps(res))
      .catch(() =>
        setCaps({
          word_to_pdf_engine: null,
          has_word_to_pdf: false,
          tex_compiler: null,
          has_tex_compiler: false,
        }),
      );
  }, [open]);

  const options = useMemo<ExportFormatOption[]>(() => {
    const hasWordPdf = caps?.has_word_to_pdf ?? false;
    const engineName = caps?.word_to_pdf_engine ? ENGINE_LABEL[caps.word_to_pdf_engine] || caps.word_to_pdf_engine : '';
    const hasPdfSrc = Boolean(project.pdfDocId || (project.kind === 'pdf' && project.sourceDocId));

    if (project.kind === 'pdf' && hasPdfSrc) {
      return [
        {
          id: 'pdf',
          ext: '.pdf',
          labelZh: hasAnyEdits ? '原排版微调 PDF (.pdf)' : '原格式 PDF (.pdf)',
          labelEn: hasAnyEdits ? 'Patched Original PDF (.pdf)' : 'Original PDF (.pdf)',
          descZh: '未改区域 100% 保持原版 PDF，仅在润色与原位微调处矢量更新，保留双栏、插图、公式与书签。',
          descEn: 'Keeps untouched pages byte-identical and applies crisp vector patches only where edited.',
          fidelity: 'native',
          badgeZh: '原格式无损推荐',
          badgeEn: 'Lossless Native',
        },
        {
          id: 'docx',
          ext: '.docx',
          labelZh: 'Word 文档 (.docx)',
          labelEn: 'Word Document (.docx)',
          descZh: '转换为标准单栏学术 Word 文档（公式转原生可编辑 OMML）。',
          descEn: 'Converts extracted text and equations to clean single-column Word (.docx).',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh:
            'PDF 属于固定版面文件：转换为 Word 会重排为标准单栏排版，原 PDF 的双栏布局、内嵌插图与复杂跨列矢量表格不会自动带入。若需保留 100% 原版排版，请选择上方「原格式 PDF」。',
          warningEn:
            'PDF is a fixed-layout format: exporting to Word reflows text into single-column layout without original embedded PDF figures or multi-column tables.',
        },
        {
          id: 'tex',
          ext: '.tex',
          labelZh: 'LaTeX 源码 (.tex)',
          labelEn: 'LaTeX Source (.tex)',
          descZh: '结构化生成通用双栏 article 源码（公式→equation/align、粗斜体、列表与安全字符转义）。',
          descEn: 'Generates clean two-column article LaTeX with math environments and escaped prose.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh:
            '导出为通用双栏 article 模板，不含原 PDF 对应的期刊专属 .cls 模板、图片文件与 BibTeX 参考文献库，适合导入 Overleaf 后进一步套用目标期刊模板。',
          warningEn:
            'Uses a generic two-column article template without original journal .cls styles, figures, or BibTeX files.',
        },
        {
          id: 'md',
          ext: '.md',
          labelZh: 'Markdown 文本 (.md)',
          labelEn: 'Markdown (.md)',
          descZh: '导出纯文本与公式标记，便于笔记整理或二次处理。',
          descEn: 'Exports plain text and math markup without original PDF layout.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh: '仅导出识别出的正文与公式文本，不保留原 PDF 的分页、双栏与插图。',
          warningEn: 'Exports text and math markup only; original PDF layout and images are omitted.',
        },
      ];
    }

    if (project.kind === 'docx') {
      return [
        {
          id: 'docx',
          ext: '.docx',
          labelZh: '原格式 Word (.docx)',
          labelEn: 'Original Format Word (.docx)',
          descZh: '在原版 Word XML 上原位打补丁，100% 保留原有字体、页边距、页眉页脚、分栏、插图、表格与公式。',
          descEn: 'Patches the original Word XML in-place preserving 100% of styles, figures, tables, and OMML equations.',
          fidelity: 'native',
          badgeZh: '原格式无损推荐',
          badgeEn: 'Lossless Native',
        },
        {
          id: 'docx_pdf',
          ext: '.pdf',
          labelZh: '1:1 原排版 PDF (.pdf)',
          labelEn: '1:1 Paginated PDF (.pdf)',
          descZh: hasWordPdf
            ? `调用本机 ${engineName} 隔离进程 1:1 导出原排版分页 PDF（含标题书签；若已打开过 Word 精读则秒级复用缓存）。`
            : '需本机安装 Microsoft Word、WPS Office 或 LibreOffice 方可 1:1 渲染原排版 PDF。',
          descEn: hasWordPdf
            ? `Uses local ${engineName} in an isolated process to export a 1:1 paginated PDF with heading bookmarks.`
            : 'Requires local Microsoft Word, WPS Office, or LibreOffice to render 1:1 paginated PDF.',
          fidelity: hasWordPdf ? 'high' : 'disabled',
          badgeZh: hasWordPdf ? `高保真直出 · ${engineName}` : '需本机 Office 引擎',
          badgeEn: hasWordPdf ? `High-Fidelity · ${engineName}` : 'Office Required',
          disabledReasonZh: '本机未检测到 Microsoft Word / WPS / LibreOffice，请先导出上方「原格式 Word (.docx)」，再用 Word/WPS 另存为 PDF。',
          disabledReasonEn: 'Microsoft Word / WPS / LibreOffice not detected locally. Export .docx first and save as PDF.',
        },
        {
          id: 'tex',
          ext: '.tex',
          labelZh: 'LaTeX 源码 (.tex)',
          labelEn: 'LaTeX Source (.tex)',
          descZh: '已升级结构化转换：自动转换标题、粗斜体、表格→booktabs 三线表、公式→equation/align、列表与中文 xeCJK。',
          descEn: 'Converts headings, bold/italic, Markdown tables to booktabs, display math to equation/align, and detects CJK.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh:
            '已自动转换三线表、数学环境与特殊字符转义；但仍使用通用双栏 article 模板，原 Word 的内嵌图片需从原稿单独放入 figures/ 目录，目标期刊 .cls 模板与 BibTeX 需手动套用。',
          warningEn:
            'Tables, equations, and special chars are converted cleanly, but embedded Word images and venue-specific .cls templates must be added manually.',
        },
        {
          id: 'md',
          ext: '.md',
          labelZh: 'Markdown 文本 (.md)',
          labelEn: 'Markdown (.md)',
          descZh: '导出干净的 Markdown 正文、表格与公式源码。',
          descEn: 'Exports clean Markdown prose, tables, and LaTeX math.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh: '仅保留结构化正文、表格与公式标记，不保留 Word 页面样式、页眉页脚与原位批注。',
          warningEn: 'Strips Word page styling, headers, footers, and native drawings.',
        },
      ];
    }

    if (project.kind === 'latex_dir' && texWorkspace) {
      return [
        {
          id: 'zip',
          ext: '.zip',
          labelZh: '纯净投稿包 (.zip)',
          labelEn: 'Clean Submission Package (.zip)',
          descZh: '自动保存当前 .tex 修改，清理 .aux/.log/.bak 与旧编译 PDF，保留全部子文件、插图与 .bib，直传 Overleaf / arXiv。',
          descEn: 'Auto-saves active .tex edits and packages all sources, figures, and .bib without build clutter.',
          fidelity: 'native',
          badgeZh: '原格式无损推荐',
          badgeEn: 'Lossless Native',
        },
        {
          id: 'tex',
          ext: '.tex',
          labelZh: `当前单文件 (${texWorkspace.active_file || 'main.tex'})`,
          labelEn: `Active TeX File (${texWorkspace.active_file || 'main.tex'})`,
          descZh: '100% 保留当前文件的导言区、宏包、注释、原始换行与 UTF-8 BOM 编码。',
          descEn: 'Losslessly exports the currently open .tex file with original preamble, comments, and line endings.',
          fidelity: 'native',
          badgeZh: '原格式无损',
          badgeEn: 'Lossless Native',
        },
        {
          id: 'docx',
          ext: '.docx',
          labelZh: 'Word 文档 (.docx)',
          labelEn: 'Word Document (.docx)',
          descZh: '已升级结构化转换：支持 abstract、tabular→Word 三线表、工作区插图真实嵌入（含 PDF/SVG 栅格化）、列表与原生 OMML 公式。',
          descEn: 'Structured LaTeX-to-Word conversion with booktabs tables, embedded workspace figures, lists, and native OMML math.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh:
            '已支持三线表、工作区插图嵌入、粗斜体与原生 Word 公式；但输出为标准单栏 Word，自定义复杂宏（如 TikZ、algorithm2e、跨栏浮动体定位）及 \\cite 文献编号不会像 LaTeX 编译器那样完整展开，适合发给习惯 Word 批注的导师审校。',
          warningEn:
            'Tables, workspace figures, formatting, and OMML equations are converted, but custom macros (TikZ/algorithms), two-column floats, and BibTeX numbering are simplified.',
        },
        {
          id: 'tex_pdf_disabled',
          ext: '.pdf',
          labelZh: '编译为 PDF (.pdf)',
          labelEn: 'Compile to PDF (.pdf)',
          descZh: '为保持桌面应用轻量免安装，PaperHarness 不内置数 GB 的 TeX Live 编译器。',
          descEn: 'PaperHarness stays lightweight by not bundling multi-GB TeX distributions.',
          fidelity: 'disabled',
          badgeZh: '需外部 TeX 编译',
          badgeEn: 'External TeX Needed',
          disabledReasonZh: '推荐直接导出上方「纯净投稿包 (.zip)」拖入 Overleaf，或使用本机 TeX Live / MiKTeX 一键编译出期刊原版 PDF。',
          disabledReasonEn: 'Export the Clean Submission .zip above and upload to Overleaf, or compile locally with TeX Live / MiKTeX.',
        },
        {
          id: 'md',
          ext: '.md',
          labelZh: 'Markdown 文本 (.md)',
          labelEn: 'Markdown (.md)',
          descZh: '导出当前文件的纯文本源码。',
          descEn: 'Exports current file text as Markdown.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh: '会直接写出当前 .tex 正文内容，LaTeX 专属命令（如 \\section、\\cite、表格环境）将保持源码形式。',
          warningEn: 'Outputs raw LaTeX body text without converting LaTeX commands to Markdown.',
        },
      ];
    }

    if (project.kind === 'tex' || project.kind === 'sample') {
      const isSample = project.kind === 'sample';
      return [
        {
          id: 'tex',
          ext: '.tex',
          labelZh: isSample ? 'LaTeX 源码 (.tex)' : '原格式 LaTeX (.tex)',
          labelEn: isSample ? 'LaTeX Source (.tex)' : 'Original LaTeX (.tex)',
          descZh: isSample
            ? '示例论文采用 LaTeX 语法编写，自动封装标准双栏 article 导言区并可直接用于 Overleaf 编译。'
            : '100% 保留原始导言区、宏包、注释、换行与 UTF-8 BOM 编码。',
          descEn: isSample
            ? 'Wraps the sample LaTeX paper cleanly in a compilable two-column article template.'
            : 'Losslessly preserves preamble, packages, comments, line endings, and UTF-8 BOM.',
          fidelity: 'native',
          badgeZh: '原格式无损推荐',
          badgeEn: 'Lossless Native',
        },
        {
          id: 'docx',
          ext: '.docx',
          labelZh: 'Word 文档 (.docx)',
          labelEn: 'Word Document (.docx)',
          descZh: '已升级结构化转换：支持 abstract、tabular→三线表、列表、\\textbf/\\textit 与原生 Word OMML 可编辑公式。',
          descEn: 'Converts LaTeX headings, abstract, tabular three-line tables, lists, bold/italic, and native Word OMML equations.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh:
            '单文件 .tex 转换出的 Word 为标准单栏排版；若文中引用了本地外部图片，因未挂载完整工作区文件夹将以 [Figure: ...] 占位显示，自定义复杂宏与 \\cite 文献编号也会简化显示。',
          warningEn:
            'Single-file .tex exports as single-column Word; external \\includegraphics images show placeholders without a mounted workspace folder.',
        },
        {
          id: 'tex_pdf_disabled',
          ext: '.pdf',
          labelZh: '编译为 PDF (.pdf)',
          labelEn: 'Compile to PDF (.pdf)',
          descZh: '为保持桌面应用轻量免安装，不内置数 GB 的 TeX Live 编译器。',
          descEn: 'Does not bundle multi-GB TeX Live to keep the app lightweight.',
          fidelity: 'disabled',
          badgeZh: '需外部 TeX 编译',
          badgeEn: 'External TeX Needed',
          disabledReasonZh: '建议导出上方「.tex」后上传 Overleaf 或使用本机 TeX Live / MiKTeX 编译成最终投稿 PDF。',
          disabledReasonEn: 'Export .tex above and compile on Overleaf or with local TeX Live / MiKTeX.',
        },
        {
          id: 'md',
          ext: '.md',
          labelZh: 'Markdown 文本 (.md)',
          labelEn: 'Markdown (.md)',
          descZh: '导出纯文本源码。',
          descEn: 'Exports raw text source.',
          fidelity: 'warn',
          badgeZh: '跨格式转换',
          badgeEn: 'Cross-Format',
          warningZh: 'LaTeX 命令将以源码形式保留，不会自动转为 Markdown 语法。',
          warningEn: 'LaTeX commands remain as raw markup.',
        },
      ];
    }

    // Markdown / plain text (`kind === 'md'`)
    return [
      {
        id: 'md',
        ext: origMdExt,
        labelZh: origMdExt === '.txt' ? '原格式文本 (.txt)' : '原格式 Markdown (.md)',
        labelEn: origMdExt === '.txt' ? 'Original Text (.txt)' : 'Original Markdown (.md)',
        descZh: '100% 保留原始扩展名、换行格式与 UTF-8 编码。',
        descEn: 'Losslessly preserves original extension, line endings, and encoding.',
        fidelity: 'native',
        badgeZh: '原格式无损推荐',
        badgeEn: 'Lossless Native',
      },
      {
        id: 'docx',
        ext: '.docx',
        labelZh: 'Word 文档 (.docx)',
        labelEn: 'Word Document (.docx)',
        descZh: '自动转换为规范单栏学术 Word：保留标题、粗斜体、列表、三线表与原生 OMML 公式，支持修订红线版。',
        descEn: 'Converts headings, bold/italic, lists, three-line tables, and OMML math into clean or tracked Word.',
        fidelity: 'high',
        badgeZh: '高保真转换',
        badgeEn: 'High-Fidelity',
      },
      {
        id: 'docx_pdf',
        ext: '.pdf',
        labelZh: '学术排版 PDF (.pdf)',
        labelEn: 'Typeset PDF (.pdf)',
        descZh: hasWordPdf
          ? `经学术单栏 Word 排版并调用本机 ${engineName} 输出带书签 PDF。`
          : '需本机安装 Microsoft Word / WPS / LibreOffice 才可直接生成排版 PDF。',
        descEn: hasWordPdf
          ? `Renders via clean academic Word layout using local ${engineName} with bookmarks.`
          : 'Requires local Word / WPS / LibreOffice.',
        fidelity: hasWordPdf ? 'high' : 'disabled',
        badgeZh: hasWordPdf ? `高保真直出 · ${engineName}` : '需本机 Office 引擎',
        badgeEn: hasWordPdf ? `High-Fidelity · ${engineName}` : 'Office Required',
        disabledReasonZh: '本机未检测到 Microsoft Word / WPS / LibreOffice，建议导出 .docx 或 .tex。',
        disabledReasonEn: 'Word / WPS / LibreOffice not found locally.',
      },
      {
        id: 'tex',
        ext: '.tex',
        labelZh: 'LaTeX 源码 (.tex)',
        labelEn: 'LaTeX Source (.tex)',
        descZh: '结构化生成通用双栏 article 源码（标题、粗斜体、booktabs 三线表、equation/align、列表与中文 xeCJK）。',
        descEn: 'Generates compilable two-column LaTeX with booktabs tables, math environments, and CJK support.',
        fidelity: 'warn',
        badgeZh: '跨格式转换',
        badgeEn: 'Cross-Format',
        warningZh: '默认封装为通用双栏 article 模板；投稿前请按目标会议/期刊要求替换对应 .cls 导言区并放入本地图片文件。',
        warningEn: 'Uses a generic two-column article template; swap in your target venue .cls template before submission.',
      },
    ];
  }, [caps, hasAnyEdits, origMdExt, project.kind, project.pdfDocId, project.sourceDocId, texWorkspace]);

  // Reset modal defaults whenever opened or active project switches
  useEffect(() => {
    if (!open) return;
    const defaultOpt = options.find((o) => o.fidelity !== 'disabled') || options[0];
    setSelectedFmt(defaultOpt?.id || 'docx');
    setWordTracked(false);
    setTargetMode('folder');
    const base = buildFilenameStem(project, title, texWorkspace);
    const suffix = hasAnyEdits ? '_已确认修改' : '';
    setFilenameStem(`${base}${suffix}`);
    setErrorMsg('');
  }, [open, project.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const activeOpt = useMemo(
    () => options.find((o) => o.id === selectedFmt) || options[0],
    [options, selectedFmt],
  );

  if (!open) return null;

  const computedFilename = (() => {
    const cleanStem = (filenameStem || buildFilenameStem(project, title, texWorkspace))
      .replace(/[<>:"/\\|?*\r\n\t]+/g, '_')
      .trim() || 'manuscript';
    const ext = activeOpt?.ext || '.docx';
    const stripExt = cleanStem.toLowerCase().endsWith(ext) ? cleanStem.slice(0, -ext.length) : cleanStem;
    if (selectedFmt === 'zip') {
      return stripExt.endsWith('_submission') ? `${stripExt}.zip` : `${stripExt}_submission.zip`;
    }
    if (selectedFmt === 'docx' && wordTracked && hasTextEdits && !stripExt.endsWith('_tracked') && !stripExt.endsWith('_修订版')) {
      return `${stripExt}_修订版.docx`;
    }
    return `${stripExt}${ext}`;
  })();

  const handleConfirmExport = async () => {
    if (!activeOpt || activeOpt.fidelity === 'disabled' || exporting) return;
    setExporting(true);
    setErrorMsg('');
    try {
      let url = '';
      let payload: Record<string, any> = {};

      if (selectedFmt === 'pdf') {
        const pid = project.pdfDocId || project.sourceDocId;
        if (!pid) throw new Error(lang === 'zh' ? '当前论文没有原始 PDF 文件' : 'No original PDF file found');
        url = '/api/manuscript/export-pdf';
        payload = {
          doc_id: pid,
          title,
          revised_text: content,
          pdf_patches: project.pdfPatches || [],
          source_filename: project.sourceFilename || computedFilename,
        };
      } else if (selectedFmt === 'docx_pdf') {
        url = '/api/manuscript/export-docx-pdf';
        payload = {
          title,
          revised_text: content,
          original_text: originalContent,
          track_changes: false,
          author: authorName || 'PaperHarness',
          doc_id: project.kind === 'docx' ? project.sourceDocId || undefined : undefined,
          source_filename: computedFilename,
          source_type: project.kind,
          workspace_root: texWorkspace?.root_dir || undefined,
        };
      } else if (selectedFmt === 'zip') {
        if (!texWorkspace) throw new Error(lang === 'zh' ? '当前未挂载 LaTeX 文件夹工作区' : 'No LaTeX workspace mounted');
        if (onSaveWorkspaceBeforeExport && texWorkspace.active_file && hasTextEdits) {
          await onSaveWorkspaceBeforeExport();
        }
        url = '/api/workspace/export-submission-zip';
        payload = {
          root_dir: texWorkspace.root_dir,
          override_files:
            texWorkspace.active_file && hasTextEdits
              ? { [texWorkspace.active_file]: { content, preamble, postamble } }
              : undefined,
        };
      } else if (selectedFmt === 'tex') {
        url = '/api/manuscript/export-latex';
        payload = {
          title,
          content,
          preamble,
          postamble,
          source_type: project.kind,
          doc_id: project.kind === 'tex' ? project.sourceDocId || undefined : undefined,
          source_filename: computedFilename,
        };
      } else if (selectedFmt === 'md') {
        url = '/api/manuscript/export-text';
        payload = {
          title,
          content,
          doc_id: project.kind === 'md' ? project.sourceDocId || undefined : undefined,
          source_filename: computedFilename,
        };
      } else {
        // docx
        const tracked = Boolean(wordTracked && hasTextEdits);
        url = '/api/manuscript/export-docx';
        payload = {
          title,
          revised_text: content,
          original_text: originalContent,
          track_changes: tracked,
          author: authorName || 'PaperHarness',
          doc_id: project.kind === 'docx' ? project.sourceDocId || undefined : undefined,
          source_filename: computedFilename,
          source_type: project.kind,
          workspace_root: texWorkspace?.root_dir || undefined,
        };
      }

      if (targetMode === 'folder') {
        const res = await exportBlobToFolder(url, payload, computedFilename);
        onExported({ path: res.path, filename: res.filename, format: selectedFmt, toFolder: true });
        onNotify(
          lang === 'zh'
            ? `已确认修改并导出至导出文件夹：${res.filename}`
            : `Exported to exports folder: ${res.filename}`,
          res.path,
        );
        onClose();
      } else {
        const res = await downloadBlob(url, payload, computedFilename);
        if (res.saved) {
          onExported({ path: res.path, filename: res.filename || computedFilename, format: selectedFmt, toFolder: false });
          if (!res.path) {
            onNotify(lang === 'zh' ? `已导出文件：${res.filename || computedFilename}` : `Exported ${res.filename || computedFilename}`);
          }
          onClose();
        }
      }
    } catch (e: any) {
      let msg = e?.message || (lang === 'zh' ? '导出失败，请重试' : 'Export failed');
      try {
        const parsed = JSON.parse(msg);
        if (parsed?.detail) msg = String(parsed.detail);
      } catch {
        // keep plain string
      }
      setErrorMsg(msg);
    } finally {
      setExporting(false);
    }
  };

  const renderIcon = (id: ExportFormatId) => {
    if (id === 'zip') return <Archive size={16} />;
    if (id === 'tex') return <FileCode2 size={16} />;
    return <FileText size={16} />;
  };

  const sourceKindLabel = (() => {
    if (project.kind === 'pdf') return 'PDF (.pdf)';
    if (project.kind === 'docx') return 'Word (.docx)';
    if (project.kind === 'latex_dir') return lang === 'zh' ? 'LaTeX 工作区' : 'LaTeX Workspace';
    if (project.kind === 'tex') return 'LaTeX (.tex)';
    if (project.kind === 'sample') return lang === 'zh' ? '示例论文 (.tex)' : 'Sample (.tex)';
    return origMdExt === '.txt' ? 'Text (.txt)' : 'Markdown (.md)';
  })();

  return (
    <div className="modal-backdrop" onClick={() => !exporting && onClose()}>
      <div
        className="modal-card"
        role="dialog"
        aria-modal="true"
        aria-label={lang === 'zh' ? '确认修改并导出论文' : 'Confirm Edits & Export'}
        style={{ width: 'min(640px, 94vw)', maxHeight: '88vh', display: 'flex', flexDirection: 'column' }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="panel-header" style={{ padding: '14px 20px', flexShrink: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <CheckCircle2 size={18} color="var(--sage)" />
            <div>
              <div style={{ fontFamily: 'var(--font-serif)', fontSize: 18, fontWeight: 600 }}>
                {lang === 'zh' ? '确认修改并选择导出格式' : 'Confirm Edits & Export Format'}
              </div>
              <div style={{ fontSize: 12, color: 'var(--ink-muted)', display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', marginTop: 2 }}>
                <span>
                  {lang === 'zh' ? '原文档格式：' : 'Source: '}
                  <strong style={{ color: 'var(--ink-secondary)' }}>{sourceKindLabel}</strong>
                </span>
                <span>·</span>
                <span>
                  {hasAnyEdits
                    ? lang === 'zh'
                      ? `已包含最新修改${pdfPatchCount > 0 ? `（含 ${pdfPatchCount} 处 PDF 微调）` : ''}`
                      : `Includes edits${pdfPatchCount > 0 ? ` (${pdfPatchCount} PDF patches)` : ''}`
                    : lang === 'zh'
                      ? '当前与原文一致（零改动无损导出）'
                      : 'No edits from original'}
                </span>
              </div>
            </div>
          </div>
          <button className="btn btn-ghost btn-sm" onClick={onClose} disabled={exporting} aria-label="Close">
            <X size={16} />
          </button>
        </div>

        {/* Scrollable Body */}
        <div className="panel-scroll" style={{ padding: '16px 20px', display: 'flex', flexDirection: 'column', gap: 14 }}>
          {/* 1. Format Cards */}
          <div>
            <div className="field-label" style={{ marginBottom: 8 }}>
              {lang === 'zh' ? '选择导出格式（默认已选中最安全的原格式无损方案）' : 'Choose export format (lossless native selected by default)'}
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {options.map((opt) => {
                const isSelected = selectedFmt === opt.id;
                const isDisabled = opt.fidelity === 'disabled';
                const badgeStyle: React.CSSProperties =
                  opt.fidelity === 'native'
                    ? { background: 'var(--sage-soft)', color: 'var(--sage)', borderColor: 'var(--sage-border)' }
                    : opt.fidelity === 'high'
                      ? { background: 'var(--accent-soft)', color: 'var(--accent)', borderColor: 'var(--border-strong)' }
                      : opt.fidelity === 'warn'
                        ? { background: 'rgba(196, 134, 42, 0.12)', color: '#9a6110', borderColor: 'rgba(196, 134, 42, 0.35)' }
                        : { background: 'var(--bg-subtle)', color: 'var(--ink-muted)', borderColor: 'var(--border-hairline)' };

                return (
                  <button
                    key={opt.id}
                    type="button"
                    disabled={isDisabled}
                    onClick={() => {
                      setSelectedFmt(opt.id);
                      setErrorMsg('');
                    }}
                    style={{
                      textAlign: 'left',
                      padding: '11px 13px',
                      borderRadius: 10,
                      border: isSelected ? '1.5px solid var(--accent)' : '1px solid var(--border-hairline)',
                      background: isSelected ? 'var(--accent-soft)' : isDisabled ? 'var(--bg-subtle)' : 'var(--bg-panel)',
                      opacity: isDisabled ? 0.68 : 1,
                      cursor: isDisabled ? 'not-allowed' : 'pointer',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 5,
                      transition: 'border-color 0.14s ease, background 0.14s ease',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 650, fontSize: 13.5, color: 'var(--ink-primary)' }}>
                        <span style={{ color: isSelected ? 'var(--accent)' : 'var(--ink-muted)', display: 'inline-flex' }}>
                          {renderIcon(opt.id)}
                        </span>
                        <span>{lang === 'zh' ? opt.labelZh : opt.labelEn}</span>
                      </div>
                      <span
                        className="badge"
                        style={{
                          fontSize: 11,
                          padding: '2px 8px',
                          border: '1px solid',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 4,
                          ...badgeStyle,
                        }}
                      >
                        {opt.fidelity === 'native' && <ShieldCheck size={11.5} />}
                        {opt.fidelity === 'warn' && <AlertTriangle size={11} />}
                        {lang === 'zh' ? opt.badgeZh : opt.badgeEn}
                      </span>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.5 }}>
                      {lang === 'zh' ? opt.descZh : opt.descEn}
                    </div>
                    {isDisabled && (opt.disabledReasonZh || opt.disabledReasonEn) && (
                      <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', display: 'flex', alignItems: 'flex-start', gap: 5, marginTop: 2 }}>
                        <Info size={13} style={{ flexShrink: 0, marginTop: 2 }} />
                        <span>{lang === 'zh' ? opt.disabledReasonZh : opt.disabledReasonEn}</span>
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          </div>

          {/* 2. Honest Cross-Format Conversion Warning Banner */}
          {activeOpt?.warningZh && (
            <div
              style={{
                padding: '10px 13px',
                borderRadius: 9,
                background: 'rgba(196, 134, 42, 0.10)',
                border: '1px solid rgba(196, 134, 42, 0.36)',
                display: 'flex',
                gap: 9,
                alignItems: 'flex-start',
                fontSize: 12.2,
                lineHeight: 1.6,
                color: 'var(--ink-primary)',
              }}
            >
              <AlertTriangle size={16} color="#b77414" style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <div style={{ fontWeight: 700, color: '#9a6110', marginBottom: 2 }}>
                  {lang === 'zh' ? '跨格式转换提示' : 'Cross-Format Conversion Notice'}
                </div>
                <div>{lang === 'zh' ? activeOpt.warningZh : activeOpt.warningEn}</div>
              </div>
            </div>
          )}

          {/* 3. Word Sub-Option (Clean vs Track Changes) */}
          {selectedFmt === 'docx' && (
            <div className="card" style={{ padding: '10px 13px', display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ fontSize: 12.5, fontWeight: 650, color: 'var(--ink-primary)' }}>
                {lang === 'zh' ? 'Word 输出模式' : 'Word Output Mode'}
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className={`btn btn-sm ${!wordTracked ? 'btn-primary' : ''}`}
                  onClick={() => setWordTracked(false)}
                >
                  {lang === 'zh' ? '洁净定稿版（无红线，推荐）' : 'Clean Final (Recommended)'}
                </button>
                <button
                  type="button"
                  className={`btn btn-sm ${wordTracked ? 'btn-primary' : ''}`}
                  disabled={!hasTextEdits}
                  title={
                    !hasTextEdits
                      ? lang === 'zh'
                        ? '当前无正文修改，无需生成修订红线'
                        : 'No text edits to track'
                      : undefined
                  }
                  onClick={() => setWordTracked(true)}
                >
                  {lang === 'zh' ? '修订红线版 (Track Changes)' : 'Track Changes'}
                </button>
              </div>
            </div>
          )}

          {/* 4. Filename & Destination */}
          <div className="card" style={{ padding: '11px 13px', display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div>
              <label className="field-label" style={{ marginBottom: 4 }}>
                {lang === 'zh' ? '导出文件名' : 'Export Filename'}
              </label>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <input
                  className="input mono"
                  style={{ flex: 1, fontSize: 12.5 }}
                  value={filenameStem}
                  onChange={(e) => setFilenameStem(e.target.value)}
                  placeholder="manuscript"
                />
                <span className="badge badge-neutral mono" style={{ fontSize: 12, padding: '5px 9px' }}>
                  {activeOpt?.ext || '.docx'}
                </span>
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 4 }}>
                {lang === 'zh' ? '最终文件名：' : 'Final file: '}
                <code className="mono">{computedFilename}</code>
              </div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div className="field-label">{lang === 'zh' ? '导出位置' : 'Destination'}</div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className={`btn btn-sm ${targetMode === 'folder' ? 'btn-sage' : ''}`}
                  onClick={() => setTargetMode('folder')}
                >
                  <FolderOpen size={13.5} />
                  {lang === 'zh' ? '直接保存到导出文件夹（默认）' : 'Default Exports Folder'}
                </button>
                <button
                  type="button"
                  className={`btn btn-sm ${targetMode === 'save_as' ? 'btn-primary' : ''}`}
                  onClick={() => setTargetMode('save_as')}
                >
                  <Download size={13.5} />
                  {lang === 'zh' ? '另存为到自定义位置…' : 'Save As…'}
                </button>
              </div>
              {targetMode === 'folder' && (
                <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', wordBreak: 'break-all' }}>
                  {exportsDir || 'local_data/exports'}
                </div>
              )}
            </div>
          </div>

          {errorMsg && (
            <div
              style={{
                padding: '9px 12px',
                borderRadius: 8,
                background: 'rgba(200, 48, 48, 0.08)',
                border: '1px solid rgba(200, 48, 48, 0.35)',
                color: '#b42318',
                fontSize: 12.5,
                lineHeight: 1.5,
              }}
            >
              {errorMsg}
            </div>
          )}
        </div>

        {/* Footer */}
        <div
          style={{
            padding: '12px 20px',
            borderTop: '1px solid var(--border-hairline)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 10,
            flexShrink: 0,
            background: 'var(--bg-subtle)',
          }}
        >
          <div style={{ fontSize: 12, color: 'var(--ink-muted)' }}>
            {activeOpt?.fidelity === 'warn'
              ? lang === 'zh'
                ? '已阅读跨格式提示，可随时切换回原格式无损导出'
                : 'Cross-format mode selected'
              : lang === 'zh'
                ? '原格式/高保真模式，保留论文核心排版结构'
                : 'Lossless / high-fidelity mode'}
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" className="btn" onClick={onClose} disabled={exporting}>
              {lang === 'zh' ? '取消' : 'Cancel'}
            </button>
            <button
              type="button"
              className={`btn ${activeOpt?.fidelity === 'warn' ? 'btn-primary' : 'btn-sage'}`}
              disabled={exporting || !activeOpt || activeOpt.fidelity === 'disabled'}
              onClick={handleConfirmExport}
            >
              {exporting ? <Loader2 size={14} className="spin" /> : <CheckCircle2 size={14} />}
              {exporting
                ? lang === 'zh'
                  ? '正在导出…'
                  : 'Exporting…'
                : targetMode === 'folder'
                  ? lang === 'zh'
                    ? '确认导出到导出文件夹'
                    : 'Export to Folder'
                  : lang === 'zh'
                    ? '确认并另存为…'
                    : 'Save As…'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
