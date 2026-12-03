import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  BookOpen,
  Brain,
  Check,
  CheckCheck,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  ChevronUp,
  Columns2,
  Copy,
  Eye,
  FileCode2,
  FileText,
  FileUp,
  Globe,
  Hash,
  Loader2,
  MapPin,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  RotateCcw,
  Search,
  Sigma,
  Sparkles,
  Square,
  Wand2,
  X,
} from 'lucide-react';
import { api, streamAgent, streamFormulaAdvisor } from '../api';
import { I18nDict, Lang } from '../i18n';
import {
  CorpusFormulaExemplar,
  EditCard,
  FormulaBlock,
  FormulaDiagnostic,
  FormulaRecommendation,
  OutlineItem,
  PdfVisualPatch,
} from '../types';
import {
  CiteEntry,
  FigureLightbox,
  MathTex,
  PaperRenderCtx,
  TypesetParagraph,
  parseBibtexEntries,
} from './MathTex';
import { PdfPaperReader } from './PdfPaperReader';
import { SourceFloatingAgentBar, SourceSelectionInfo } from './SourceFloatingAgentBar';
import { WordPaperReader } from './WordPaperReader';

export interface PolishScopeInfo {
  current_section: string;
  section_index: number;
  total_sections: number;
  sections: string[];
}

export interface ExternalManuscriptAction {
  id: number;
  center_view?: 'source' | 'preview' | 'formula';
  edits?: EditCard[];
  stream_text?: string;
  polish_scope?: PolishScopeInfo | null;
}

interface Props {
  lang: Lang;
  t: I18nDict;
  title: string;
  author?: string;
  sourceKind?: string;
  sourceDocId?: string;
  content: string;
  originalContent: string;
  venue: string;
  bibtex?: string;
  pdfDocId?: string;
  pdfPatches?: PdfVisualPatch[];
  onPdfPatchesChange?: (patches: PdfVisualPatch[]) => void;
  compiledPdf?: string;
  externalAction?: ExternalManuscriptAction | null;
  hasWorkspace?: boolean;
  workspaceRootDir?: string;
  workspaceMainTex?: string;
  workspaceActiveFile?: string;
  sourceSplitFocus?: boolean;
  onSourceSplitFocusChange?: (expanded: boolean) => void;
  onConfirmExportToFolder?: () => void;
  confirmExporting?: boolean;
  onPatchWorkspaceFigure?: (ref: string) => void;
  onContentChange: (c: string) => void;
  onVenueChange: (v: string) => void;
  onImportLoaded: (doc: {
    title: string;
    author?: string;
    content: string;
    source_type: string;
    filename?: string;
    doc_id?: string;
    preamble?: string;
    postamble?: string;
    pdf_doc_id?: string;
    pdf_page_count?: number;
  }) => void;
  onNotify: (msg: string) => void;
}

type CenterView = 'preview' | 'source' | 'formula';
type LeftTab = 'outline' | 'glossary' | 'corpus';
type FormulaPanelTab = 'advisor' | 'list';

const REC_KIND_LABELS: Record<string, { zh: string; en: string }> = {
  insert_equation: { zh: '推荐新插公式', en: 'Insert Equation' },
  optimize_equation: { zh: '公式排版优化', en: 'Optimize Eq' },
  inline_to_display: { zh: '行内转独立公式', en: 'Promote Display' },
  display_to_inline: { zh: '独立转行内公式', en: 'Simplify Inline' },
  symbol_unify: { zh: '全文符号统一', en: 'Symbol Unify' },
  where_clause: { zh: '符号定义与标点', en: 'Where & Punct' },
};

export const ManuscriptStudio: React.FC<Props> = ({
  lang,
  t,
  title,
  author,
  sourceKind,
  sourceDocId,
  content,
  originalContent,
  venue,
  bibtex = '',
  pdfDocId,
  pdfPatches,
  onPdfPatchesChange,
  compiledPdf,
  externalAction,
  hasWorkspace,
  workspaceRootDir,
  workspaceMainTex,
  workspaceActiveFile,
  onSourceSplitFocusChange,
  onConfirmExportToFolder,
  confirmExporting,
  onPatchWorkspaceFigure,
  onContentChange,
  onVenueChange,
  onImportLoaded,
  onNotify,
}) => {
  const hasWordDoc = Boolean(sourceKind === 'docx' && sourceDocId);
  const [detectedCompiledPdf, setDetectedCompiledPdf] = useState<string>('');
  const [detectedAuthor, setDetectedAuthor] = useState<string>('');
  const effectiveCompiledPdf = compiledPdf || detectedCompiledPdf;
  const hasNativePdf = Boolean(pdfDocId || (hasWorkspace && workspaceRootDir && effectiveCompiledPdf));
  const effectiveAuthor = author || detectedAuthor;

  const [centerView, setCenterView] = useState<CenterView>(() => (pdfDocId || compiledPdf || hasWordDoc ? 'preview' : 'source'));
  const [leftTab, setLeftTab] = useState<LeftTab>('outline');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);

  // Source Editor 50/50 Live Split Preview + Floating Agent Bar state
  const [sourcePreviewOpen, setSourcePreviewOpen] = useState(false);
  const [splitRatio, setSplitRatio] = useState(50);
  const [splitTwoCol, setSplitTwoCol] = useState(false);
  const [splitPreviewScale, setSplitPreviewScale] = useState(96);
  const [livePreviewBlocks, setLivePreviewBlocks] = useState<FormulaBlock[]>([]);
  const [sourceSelection, setSourceSelection] = useState<SourceSelectionInfo | null>(null);
  const [cursorLine, setCursorLine] = useState(1);
  const editorTextareaRef = useRef<HTMLTextAreaElement>(null);
  const splitContainerRef = useRef<HTMLDivElement>(null);
  const draggingSplitRef = useRef(false);

  // Whole-paper Formula Advisor (grounded in 3,000-paper corpus) state
  const [fullPaperContent, setFullPaperContent] = useState<string>('');
  const [wholePaperBlocks, setWholePaperBlocks] = useState<FormulaBlock[]>([]);
  const [formulaBlocks, setFormulaBlocks] = useState<FormulaBlock[]>([]);
  const [symbolConflicts, setSymbolConflicts] = useState<any[]>([]);
  const [formulaDiagnostics, setFormulaDiagnostics] = useState<FormulaDiagnostic[]>([]);
  const [formulaRecs, setFormulaRecs] = useState<FormulaRecommendation[]>([]);
  const [formulaPanelTab, setFormulaPanelTab] = useState<FormulaPanelTab>('advisor');
  const [advisorInstruction, setAdvisorInstruction] = useState('');
  const [advisorRunning, setAdvisorRunning] = useState(false);
  const [advisorStatus, setAdvisorStatus] = useState('');
  const [advisorThinking, setAdvisorThinking] = useState('');
  const [advisorThinkingOpen, setAdvisorThinkingOpen] = useState(false);
  const [advisorOverview, setAdvisorOverview] = useState('');
  const [advisorCorpusSize, setAdvisorCorpusSize] = useState(0);
  const [advisorCorpusExamples, setAdvisorCorpusExamples] = useState<CorpusFormulaExemplar[]>([]);
  const [corpusExamplesOpen, setCorpusExamplesOpen] = useState(false);
  const [editingEqId, setEditingEqId] = useState<string | null>(null);
  const [formulaUndoSnapshot, setFormulaUndoSnapshot] = useState<{ content: string; pdfPatches?: PdfVisualPatch[] } | null>(null);
  const [applyingRecId, setApplyingRecId] = useState<string | null>(null);
  const advisorAbortRef = useRef<AbortController | null>(null);

  // Cross-reader jump requests (clicking a formula suggestion jumps PDF / Word / Whole-Paper view!)
  const [pdfJumpReq, setPdfJumpReq] = useState<{ id: number; page: number } | null>(null);
  const [wordJumpReq, setWordJumpReq] = useState<{ id: number; section: string } | null>(null);
  const [highlightedBlockIdx, setHighlightedBlockIdx] = useState<number | null>(null);

  const [outline, setOutline] = useState<OutlineItem[]>([]);
  const [lightbox, setLightbox] = useState<{ src: string; caption: string } | null>(null);
  const [glossary, setGlossary] = useState<any>(null);
  const [corpusQuery, setCorpusQuery] = useState('token pruning high-resolution vision language');
  const [corpusRes, setCorpusRes] = useState<any>(null);
  const [arxivId, setArxivId] = useState('');
  const [importing, setImporting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const [streamText, setStreamText] = useState('');
  const [editCards, setEditCards] = useState<EditCard[]>([]);
  const [polishSectionIdx, setPolishSectionIdx] = useState<number>(0);
  const [polishScope, setPolishScope] = useState<PolishScopeInfo | null>(null);
  const [polishingSection, setPolishingSection] = useState(false);
  const [polishStatusText, setPolishStatusText] = useState('');
  const [editingCardId, setEditingCardId] = useState<string | null>(null);

  const toggleSourceSplitPreview = (next?: boolean) => {
    const target = next !== undefined ? next : !sourcePreviewOpen;
    setSourcePreviewOpen(target);
    onSourceSplitFocusChange?.(target);
  };

  const switchCenterView = (next: CenterView) => {
    setCenterView(next);
    if (next !== 'source' && sourcePreviewOpen) {
      setSourcePreviewOpen(false);
      onSourceSplitFocusChange?.(false);
    }
  };

  // Keyboard shortcut Ctrl+\ to toggle 50/50 split live preview while in Source Editor
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === '\\' && centerView === 'source') {
        e.preventDefault();
        toggleSourceSplitPreview();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [centerView, sourcePreviewOpen]);

  // Draggable divider for 50/50 split screen
  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      if (!draggingSplitRef.current || !splitContainerRef.current) return;
      const rect = splitContainerRef.current.getBoundingClientRect();
      if (rect.width <= 0) return;
      const pct = ((e.clientX - rect.left) / rect.width) * 100;
      setSplitRatio(Math.max(28, Math.min(72, Math.round(pct * 10) / 10)));
    };
    const onUp = () => {
      draggingSplitRef.current = false;
    };
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, []);

  // Automatically pick the right default view when switching paper workspaces
  useEffect(() => {
    setDetectedCompiledPdf('');
    setDetectedAuthor('');
    setFormulaRecs([]);
    setAdvisorOverview('');
    setAdvisorThinking('');
    setAdvisorCorpusExamples([]);
    setFormulaUndoSnapshot(null);
    setSourceSelection(null);
    if (pdfDocId || compiledPdf || (sourceKind === 'docx' && sourceDocId)) {
      setCenterView('preview');
      if (sourcePreviewOpen) {
        setSourcePreviewOpen(false);
        onSourceSplitFocusChange?.(false);
      }
    } else {
      setCenterView('source');
    }
  }, [pdfDocId, compiledPdf, sourceDocId, sourceKind, workspaceRootDir]);

  // Discover compiled_pdf / author & full unfolded text for LaTeX folders
  useEffect(() => {
    if (!hasWorkspace || !workspaceRootDir) {
      setFullPaperContent('');
      return;
    }
    api
      .workspaceFullPreview(workspaceRootDir, workspaceMainTex)
      .then((res) => {
        if (res?.content) setFullPaperContent(res.content);
        if (res?.compiled_pdf) setDetectedCompiledPdf(res.compiled_pdf);
        if (res?.author) setDetectedAuthor(res.author);
      })
      .catch(() => {
        setFullPaperContent('');
      });
  }, [hasWorkspace, workspaceRootDir, workspaceMainTex]);

  // Live debounced block parsing for Source Editor 50/50 Real-Time Preview
  useEffect(() => {
    if (centerView !== 'source' || !sourcePreviewOpen) return;
    const timer = window.setTimeout(() => {
      api
        .formulaAnalyze(content)
        .then((res) => {
          setLivePreviewBlocks(res.blocks || []);
        })
        .catch(() => {});
    }, 240);
    return () => window.clearTimeout(timer);
  }, [centerView, sourcePreviewOpen, content]);

  // Whole-paper formula & symbol analysis when Formula Studio is open
  useEffect(() => {
    if (centerView !== 'formula') return;
    const wholeText = hasWorkspace && fullPaperContent.length > content.length + 20 ? fullPaperContent : content;
    api
      .formulaAnalyze(wholeText, pdfDocId)
      .then((res) => {
        setWholePaperBlocks(res.blocks || []);
        setSymbolConflicts(res.symbol_conflicts || []);
        setFormulaDiagnostics(res.diagnostics || []);
        // Editable formula list stays scoped to active content when editing a single subfile so commitFormulaLayout never overwrites subfile with whole paper
        if (wholeText === content) {
          setFormulaBlocks(res.blocks || []);
        } else {
          api.formulaAnalyze(content, pdfDocId).then((subRes) => setFormulaBlocks(subRes.blocks || [])).catch(() => {});
        }
      })
      .catch(() => {});
  }, [centerView, content, fullPaperContent, hasWorkspace, pdfDocId]);

  const sectionList = useMemo<string[]>(() => {
    const src = (content || '').replace(/\r\n/g, '\n').trim();
    if (!src) return [];
    const re = /^(?:\\(?:sub)?section\*?\{((?:[^{}]|\{[^{}]*\})*)\}|#{1,3}\s+([^\n]+))$/gm;
    const names: string[] = [];
    let firstIdx = -1;
    let m: RegExpExecArray | null;
    while ((m = re.exec(src)) !== null) {
      if (firstIdx === -1) firstIdx = m.index;
      names.push((m[1] || m[2] || '').trim());
    }
    if (names.length > 0) {
      if (firstIdx > 0 && src.slice(0, firstIdx).trim().split(/\s+/).length >= 12) {
        names.unshift(lang === 'zh' ? '开篇 / Abstract' : 'Opening / Abstract');
      }
      return names;
    }
    const paras = src.split(/\n[ \t]*\n+/).filter((p) => p.trim());
    if (paras.length <= 1) return [lang === 'zh' ? '当前正文' : 'Current Text'];
    const chunks: string[] = [];
    let wc = 0;
    let idx = 1;
    for (const p of paras) {
      const pw = p.split(/\s+/).length;
      if (wc > 0 && wc + pw > 480) {
        chunks.push(lang === 'zh' ? `片段 ${idx}` : `Chunk ${idx}`);
        idx += 1;
        wc = pw;
      } else {
        wc += pw;
      }
    }
    chunks.push(chunks.length > 0 ? (lang === 'zh' ? `片段 ${idx}` : `Chunk ${idx}`) : (lang === 'zh' ? '当前正文' : 'Current Text'));
    return chunks;
  }, [content, lang]);

  const docStats = useMemo(() => {
    const words = content.trim() ? content.trim().split(/\s+/).length : 0;
    const paras = content.trim() ? content.trim().split(/\n\s*\n/).filter(Boolean).length : 0;
    return { words, paras };
  }, [content]);

  useEffect(() => {
    if (!externalAction) return;
    if (externalAction.center_view) switchCenterView(externalAction.center_view);
    if (externalAction.polish_scope) {
      setPolishScope(externalAction.polish_scope);
      setPolishSectionIdx(externalAction.polish_scope.section_index);
    }
    if (externalAction.edits) {
      setEditCards(externalAction.edits);
      if (externalAction.edits.length > 0) setAgentOpen(true);
    }
    if (externalAction.stream_text) {
      setStreamText(externalAction.stream_text);
      setAgentOpen(true);
    }
  }, [externalAction?.id]);

  // Lightweight structure outline only
  const initialLoadedRef = useRef(false);
  useEffect(() => {
    if (!content.trim()) return;
    const run = () => api.outline(content).then((o) => { setOutline(o.outline || []); initialLoadedRef.current = true; }).catch(() => {});
    if (!initialLoadedRef.current) { run(); return; }
    const timer = setTimeout(run, 300);
    return () => clearTimeout(timer);
  }, [content]);

  useEffect(() => {
    if (leftTab === 'glossary' && content.trim()) api.glossary(content).then(setGlossary).catch(() => {});
    if (leftTab === 'corpus' && !corpusRes) api.corpus(corpusQuery, undefined, 5).then(setCorpusRes).catch(() => {});
  }, [leftTab, content]);

  const activeBlocksForRender = centerView === 'source' ? livePreviewBlocks : wholePaperBlocks;

  // Build publication cross-reference, section numbering, figure/table numbering & citation context
  const bibEntries = useMemo<CiteEntry[]>(() => parseBibtexEntries(bibtex), [bibtex]);
  const { renderCtx, headingNumbers } = useMemo(() => {
    const refNumbers: Record<string, string> = {};
    const figNumbers: Record<string, number> = {};
    const tabNumbers: Record<string, number> = {};
    const hNums: Record<string, string> = {};
    const citeMap: Record<string, CiteEntry> = {};
    for (const e of bibEntries) citeMap[e.key] = e;

    let s1 = 0;
    let s2 = 0;
    let s3 = 0;
    let figIdx = 0;
    let tabIdx = 0;

    for (const blk of activeBlocksForRender) {
      if (blk.kind === 'heading') {
        const raw = blk.text || '';
        const isStarred = /^\\(?:sub)*section\*\{/.test(raw);
        if (!isStarred && !/^#{1,4}\s+\d+/.test(raw)) {
          if (raw.startsWith('\\subsubsection') || raw.startsWith('#### ')) {
            s3++;
            const numStr = `${Math.max(1, s1)}.${Math.max(1, s2)}.${s3}`;
            hNums[blk.id] = numStr;
            if (blk.label) refNumbers[blk.label] = numStr;
          } else if (raw.startsWith('\\subsection') || raw.startsWith('### ')) {
            s2++;
            s3 = 0;
            const numStr = `${Math.max(1, s1)}.${s2}`;
            hNums[blk.id] = numStr;
            if (blk.label) refNumbers[blk.label] = numStr;
          } else {
            s1++;
            s2 = 0;
            s3 = 0;
            const numStr = `${s1}`;
            hNums[blk.id] = numStr;
            if (blk.label) refNumbers[blk.label] = numStr;
          }
        }
      } else if (blk.kind === 'equation') {
        if (blk.label && blk.number) refNumbers[blk.label] = String(blk.number);
      } else if (blk.kind === 'paragraph') {
        const txt = blk.text || '';
        if (/\\includegraphics/.test(txt)) {
          figIdx++;
          figNumbers[blk.id] = figIdx;
          const lm = txt.match(/\\label\{([^}]+)\}/);
          if (lm) refNumbers[lm[1].trim()] = String(figIdx);
        } else if (/\\begin\{tabular\*?\}/.test(txt)) {
          tabIdx++;
          tabNumbers[blk.id] = tabIdx;
          const lm = txt.match(/\\label\{([^}]+)\}/);
          if (lm) refNumbers[lm[1].trim()] = String(tabIdx);
        }
      }
    }

    const ctx: PaperRenderCtx = {
      workspaceRoot: workspaceRootDir,
      hasWorkspace,
      refNumbers,
      figNumbers,
      tabNumbers,
      citeMap,
      onOpenLightbox: (src, caption) => setLightbox({ src, caption }),
      onPatchWorkspaceFigure,
    };
    return { renderCtx: ctx, headingNumbers: hNums };
  }, [activeBlocksForRender, bibEntries, workspaceRootDir, hasWorkspace, onPatchWorkspaceFigure]);

  const syncEditorCursorAndSelection = () => {
    const el = editorTextareaRef.current;
    if (!el) return;
    const start = el.selectionStart ?? 0;
    const end = el.selectionEnd ?? start;
    const lineStart = content.slice(0, start).split('\n').length;
    setCursorLine(lineStart);
    if (end > start) {
      const selTxt = content.slice(start, end);
      if (selTxt.trim().length > 0) {
        const lineEnd = content.slice(0, end).split('\n').length;
        setSourceSelection({ text: selTxt, start, end, lineStart, lineEnd });
        return;
      }
    }
    setSourceSelection(null);
  };

  const runSectionSentencePolish = async (targetIdx = polishSectionIdx) => {
    if (!content.trim() || polishingSection) return;
    setAgentOpen(true);
    setPolishingSection(true);
    setPolishStatusText(lang === 'zh' ? '正在通读本节上下文并逐句分析…' : 'Reading section context & analyzing sentence by sentence…');
    setStreamText('');
    setEditCards([]);
    setEditingCardId(null);
    let accText = '';
    try {
      await streamAgent(
        {
          mode: 'polish',
          text: content,
          venue,
          source_type: sourceKind || 'auto',
          section_index: targetIdx,
        },
        (evt) => {
          if (evt.type === 'polish_scope') {
            setPolishScope(evt);
            setPolishSectionIdx(evt.section_index);
          } else if (evt.type === 'tool_start') {
            setPolishStatusText(evt.label || '');
          } else if (evt.type === 'tool_result') {
            setPolishStatusText(evt.summary || '');
          } else if (evt.type === 'token') {
            accText += evt.text || '';
            setStreamText(accText);
          } else if (evt.type === 'edits' && Array.isArray(evt.edits)) {
            setEditCards(evt.edits);
          } else if (evt.type === 'need_api_key' || evt.type === 'error') {
            onNotify(evt.message || '润色调用失败');
          }
        },
      );
    } catch (e: any) {
      onNotify(e.message || '逐句润色失败');
    } finally {
      setPolishingSection(false);
    }
  };

  // Run Whole-Paper 3,000-Paper-Corpus Formula Advisor Agent
  const runCorpusFormulaAdvisor = async () => {
    const wholeText = hasWorkspace && fullPaperContent.length > content.length + 20 ? fullPaperContent : content;
    if (!wholeText.trim() || advisorRunning) return;
    const ctrl = new AbortController();
    advisorAbortRef.current = ctrl;
    setAdvisorRunning(true);
    setAdvisorStatus(lang === 'zh' ? '正在检索 3,000 篇顶会语料库并通读整篇论文…' : 'Consulting 3,000-paper corpus & reading whole paper…');
    setAdvisorThinking('');
    setAdvisorThinkingOpen(true);
    setAdvisorOverview('');
    setFormulaRecs([]);
    setFormulaPanelTab('advisor');

    try {
      await streamFormulaAdvisor(
        {
          text: wholeText,
          venue,
          source_type: sourceKind || 'auto',
          pdf_doc_id: pdfDocId,
          instruction: advisorInstruction,
        },
        (evt) => {
          if (evt.type === 'tool_start') {
            setAdvisorStatus(evt.label || '');
          } else if (evt.type === 'corpus_hits') {
            setAdvisorCorpusSize(Number(evt.corpus_size || 0));
            setAdvisorCorpusExamples(Array.isArray(evt.examples) ? evt.examples : []);
          } else if (evt.type === 'thinking') {
            setAdvisorThinking((prev) => prev + (evt.text || ''));
          } else if (evt.type === 'result') {
            setAdvisorOverview(evt.overview || '');
            if (evt.corpus_size) setAdvisorCorpusSize(Number(evt.corpus_size));
            if (Array.isArray(evt.corpus_examples)) setAdvisorCorpusExamples(evt.corpus_examples);
            setFormulaRecs(Array.isArray(evt.recommendations) ? evt.recommendations : []);
            setAdvisorThinkingOpen(false);
          } else if (evt.type === 'need_api_key' || evt.type === 'error') {
            onNotify(evt.message || '公式排版智能体调用失败');
          }
        },
        ctrl.signal,
      );
    } catch (e: any) {
      if (e?.name !== 'AbortError') {
        onNotify(e?.message || '公式排版建议生成失败');
      }
    } finally {
      advisorAbortRef.current = null;
      setAdvisorRunning(false);
      setAdvisorStatus('');
    }
  };

  const jumpToPaperLocation = (opts: { page?: number; section?: string; blockIndex?: number }) => {
    if (hasNativePdf && opts.page && opts.page >= 1) {
      setPdfJumpReq({ id: Date.now() + Math.random(), page: opts.page });
      return;
    }
    if (hasWordDoc && opts.section) {
      setWordJumpReq({ id: Date.now() + Math.random(), section: opts.section });
      return;
    }
    if (opts.blockIndex !== undefined && opts.blockIndex >= 0) {
      setHighlightedBlockIdx(opts.blockIndex);
      document.getElementById(`formula-whole-blk-${opts.blockIndex}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      window.setTimeout(() => setHighlightedBlockIdx((cur) => (cur === opts.blockIndex ? null : cur)), 2400);
    }
  };

  const applyFormulaRecommendation = async (rec: FormulaRecommendation) => {
    if (applyingRecId) return;
    setApplyingRecId(rec.id);
    const prevSnapshot = { content, pdfPatches: pdfPatches ? [...pdfPatches] : undefined };
    const targetBlk = wholePaperBlocks[rec.block_index ?? rec.after_block_index];
    const anchorText = (rec.anchor_text || targetBlk?.raw || targetBlk?.text || '').trim();

    try {
      const res = await api.formulaApply({
        content,
        recommendation: { ...rec, anchor_text: anchorText },
        source_type: sourceKind || 'auto',
        workspace_root: hasWorkspace ? workspaceRootDir : undefined,
        active_file: hasWorkspace ? workspaceActiveFile : undefined,
        pdf_doc_id: pdfDocId,
      });
      if (!res?.ok) {
        onNotify(res?.message || (lang === 'zh' ? '该条为结构提醒，请点击「定位原文」查看' : 'Advisory note only'));
        return;
      }

      setFormulaUndoSnapshot(prevSnapshot);

      if (typeof res.content === 'string' && res.content !== content) {
        onContentChange(res.content);
      }

      // If PDF paper, also add the live visual patch box onto the PDF page & jump straight to it!
      if (res.pdf_visual_patch && pdfDocId && onPdfPatchesChange) {
        const vp = res.pdf_visual_patch as PdfVisualPatch;
        const nextPatches = [...(pdfPatches || []).filter((p) => p.id !== vp.id), vp];
        onPdfPatchesChange(nextPatches);
        if (vp.page >= 1) {
          setPdfJumpReq({ id: Date.now() + Math.random(), page: vp.page });
        }
      }

      // If multi-file LaTeX workspace wrote directly into a subfile, refresh whole-paper preview!
      if (res.saved_to_workspace_file && hasWorkspace && workspaceRootDir) {
        api
          .workspaceFullPreview(workspaceRootDir, workspaceMainTex)
          .then((fp) => {
            if (fp?.content) setFullPaperContent(fp.content);
          })
          .catch(() => {});
      }

      setFormulaRecs((prev) => prev.map((r) => (r.id === rec.id ? { ...r, status: 'accepted' } : r)));
      onNotify(res.message || (lang === 'zh' ? '已成功导入推荐公式' : 'Formula recommendation applied'));
    } catch (e: any) {
      onNotify(e?.message || (lang === 'zh' ? '导入公式失败，请重试' : 'Failed to apply formula'));
    } finally {
      setApplyingRecId(null);
    }
  };

  const handleFileImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setImporting(true);
    try {
      const doc = await api.importFile(file);
      onImportLoaded(doc);
      onNotify(lang === 'zh' ? `已导入 ${doc.filename}` : `Imported ${doc.filename}`);
    } catch (err: any) {
      onNotify(err.message);
    } finally {
      setImporting(false);
      e.target.value = '';
    }
  };

  const handleArxivImport = async () => {
    if (!arxivId.trim()) return;
    setImporting(true);
    try {
      const doc = await api.importArxiv(arxivId.trim());
      onImportLoaded(doc);
      setArxivId('');
      onNotify(lang === 'zh' ? `已拉取 arXiv 论文：${doc.title.slice(0, 42)}` : `Imported arXiv: ${doc.title.slice(0, 42)}`);
    } catch (err: any) {
      onNotify(err.message);
    } finally {
      setImporting(false);
    }
  };

  const handleCleanTypography = async () => {
    try {
      const res = await api.typography(content, 'auto', false);
      if (res.changed) {
        onContentChange(res.cleaned);
        onNotify(lang === 'zh' ? `标点与空格已规范化：${res.changes[0]}` : `Cleaned: ${res.changes[0]}`);
      } else {
        onNotify(lang === 'zh' ? '当前标点与空格已符合学术规范' : 'Typography is already clean');
      }
    } catch (err: any) {
      onNotify(err.message);
    }
  };

  const sanitizeEditReplacement = (original: string, revised: string): string => {
    let out = revised;
    const mH = original.match(/^(#{1,4}\s+)/);
    if (mH && !/^#{1,4}\s+/.test(out)) {
      out = `${mH[1]}${out.trimStart()}`;
    }
    if (!/\n\s*\n/.test(original) && /\n\s*\n/.test(out)) {
      out = out.replace(/\n\s*\n+/g, '\n');
    }
    const origImgs = original.match(/!\[[^\]]*\]\([^)\n]+\)/g) || [];
    for (const imgTag of origImgs) {
      if (!out.includes(imgTag)) {
        out = `${imgTag}\n${out}`;
      }
    }
    return out;
  };

  const applyEditCard = (card: EditCard) => {
    if (card.status === 'accepted') return;
    if (!content.includes(card.original)) {
      onNotify(lang === 'zh' ? '原句已被手动改动，无法定位替换区间' : 'Original sentence was already modified');
      return;
    }
    const safeRevised = sanitizeEditReplacement(card.original, card.revised);
    onContentChange(content.replace(card.original, safeRevised));
    setEditCards((prev) => prev.map((c) => (c.id === card.id ? { ...c, status: 'accepted' } : c)));
    api.recordFeedback({ original: card.original, revised: safeRevised, tag: card.tag, reason: card.reason, decision: 'accepted', venue, mode: 'chat' });
    onNotify(lang === 'zh' ? `已采纳 [${card.tag}] 修改（原格式已保留）` : `Applied [${card.tag}] edit`);
  };

  const rejectEditCard = (card: EditCard) => {
    setEditCards((prev) => prev.map((c) => (c.id === card.id ? { ...c, status: 'rejected' } : c)));
    api.recordFeedback({ original: card.original, revised: card.revised, tag: card.tag, reason: card.reason, decision: 'rejected', venue, mode: 'chat' });
  };

  const acceptAllEdits = () => {
    let next = content;
    let applied = 0;
    const updated = editCards.map((c) => {
      if (c.status === 'pending' && next.includes(c.original)) {
        const safeRevised = sanitizeEditReplacement(c.original, c.revised);
        next = next.replace(c.original, safeRevised);
        applied += 1;
        api.recordFeedback({ original: c.original, revised: safeRevised, tag: c.tag, reason: c.reason, decision: 'accepted', venue, mode: 'chat' });
        return { ...c, status: 'accepted' as const };
      }
      return c;
    });
    if (applied > 0) {
      onContentChange(next);
      setEditCards(updated);
      onNotify(lang === 'zh' ? `已批量采纳 ${applied} 处修改，可直接按原格式导出` : `Accepted ${applied} edits`);
    }
  };

  const moveBlock = (index: number, delta: number) => {
    const target = index + delta;
    if (target < 0 || target >= formulaBlocks.length) return;
    const copy = [...formulaBlocks];
    const [item] = copy.splice(index, 1);
    copy.splice(target, 0, item);
    setFormulaBlocks(copy);
  };

  const commitFormulaLayout = async () => {
    const res = await api.formulaRebuild(formulaBlocks, true, sourceKind || 'auto');
    onContentChange(res.content);
    onNotify(lang === 'zh' ? `已同步 ${res.equation_count} 个公式及 ${res.synced_references} 处上下文引用编号` : `Synced ${res.equation_count} equations`);
  };

  const acceptedCount = editCards.filter((c) => c.status === 'accepted').length;
  const actionableCount = editCards.filter((c) => c.status !== 'keep' && !c.keep).length;
  const keepCount = editCards.filter((c) => c.status === 'keep' || c.keep).length;
  const effectiveSections = polishScope?.sections?.length ? polishScope.sections : sectionList;
  const changedFromOriginal = content !== originalContent;
  const equationList = useMemo(() => formulaBlocks.map((b, i) => ({ blk: b, idx: i })).filter((x) => x.blk.kind === 'equation'), [formulaBlocks]);

  const readerTabLabel = hasNativePdf
    ? lang === 'zh' ? 'PDF 精读' : 'PDF Reader'
    : hasWordDoc
      ? lang === 'zh' ? 'Word 精读' : 'Word Reader'
      : t.view_preview;

  // Shared live publication renderer (used ONLY in Source 50/50 split preview & pure-text Formula whole-paper context!)
  const renderPublicationBlocks = (
    blocksToRender: FormulaBlock[],
    opts: { twoCol: boolean; scalePct: number; anchorPrefix?: string; highlightIdx?: number | null },
  ) => (
    <article
      className={`pub-paper-sheet view-fade ${opts.twoCol ? 'pub-paper-wide' : ''}`}
      style={{ fontSize: `${(14.8 * opts.scalePct) / 100}px` }}
    >
      <header className="pub-header">
        <div className="pub-venue-tag">{venue}</div>
        <h1 className="pub-title">{title}</h1>
        {effectiveAuthor && <div className="pub-author">{effectiveAuthor}</div>}
      </header>

      <div className={opts.twoCol ? 'pub-body pub-two-col' : 'pub-body'}>
        {blocksToRender.map((blk, idx) => {
          const prevKind = idx > 0 ? blocksToRender[idx - 1].kind : 'heading';
          const isHl = opts.highlightIdx !== undefined && opts.highlightIdx === idx;
          const wrapId = opts.anchorPrefix ? `${opts.anchorPrefix}-${idx}` : undefined;
          const hlClass = isHl ? 'formula-blk-highlight' : '';

          if (blk.kind === 'heading') {
            const raw = blk.text || '';
            const cleanHead = raw.replace(/^\\(?:sub)*section\*?\{((?:[^{}]|\{[^{}]*\})*)\}/, '$1').replace(/^#{1,4}\s+/, '');
            const num = headingNumbers[blk.id];
            const isSubSub = raw.startsWith('\\subsubsection') || raw.startsWith('#### ');
            const isSub = !isSubSub && (raw.startsWith('\\subsection') || raw.startsWith('### '));
            if (isSubSub) {
              return (
                <h4 key={blk.id} id={wrapId || `sec-${blk.id}`} className={`pub-h4 ${hlClass}`}>
                  {num ? `${num} ` : ''}
                  {cleanHead}
                </h4>
              );
            }
            if (isSub) {
              return (
                <h3 key={blk.id} id={wrapId || `sec-${blk.id}`} className={`pub-h3 ${hlClass}`}>
                  {num ? `${num} ` : ''}
                  {cleanHead}
                </h3>
              );
            }
            return (
              <h2 key={blk.id} id={wrapId || `sec-${blk.id}`} className={`pub-h2 ${hlClass}`}>
                {num ? `${num}. ` : ''}
                {cleanHead}
              </h2>
            );
          }

          if (blk.kind === 'equation') {
            return (
              <div key={blk.id} id={wrapId} className={`equation-box ${hlClass}`}>
                <div style={{ flex: 1, textAlign: 'center', overflowX: 'auto' }}>
                  <MathTex tex={blk.latex || ''} display={true} />
                </div>
                {blk.number != null && <span className="equation-num">({blk.number})</span>}
              </div>
            );
          }

          return (
            <div key={blk.id} id={wrapId} className={hlClass}>
              <TypesetParagraph
                blockId={blk.id}
                text={blk.text || ''}
                hasWorkspace={hasWorkspace}
                ctx={renderCtx}
                onPatchWorkspaceFigure={onPatchWorkspaceFigure}
                firstAfterHeading={prevKind === 'heading'}
              />
            </div>
          );
        })}

        {bibEntries.length > 0 && (
          <section className="pub-references typeset-span-all">
            <h2 className="pub-h2">References</h2>
            <ol className="pub-ref-list">
              {bibEntries.map((entry) => (
                <li key={entry.key}>
                  <span className="pub-ref-num">[{entry.num}]</span>
                  <span>{entry.formatted}</span>
                </li>
              ))}
            </ol>
          </section>
        )}
      </div>
    </article>
  );

  return (
    <div className="studio-body">
      {drawerOpen && (
        <aside className="left-drawer view-fade">
          <div style={{ padding: '10px 10px 8px', borderBottom: '1px solid var(--border-hairline)' }}>
            <div className="segmented" style={{ width: '100%' }}>
              {(
                [
                  ['outline', t.tab_outline],
                  ['glossary', t.tab_glossary],
                  ['corpus', t.tab_corpus],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  className={`seg-btn ${leftTab === k ? 'active' : ''}`}
                  style={{ flex: 1, justifyContent: 'center', padding: '0 4px', fontSize: 12 }}
                  onClick={() => setLeftTab(k)}
                >
                  {lbl}
                </button>
              ))}
            </div>
          </div>

          <div className="panel-scroll" style={{ padding: 11 }}>
            {leftTab === 'outline' && (
              <div className="view-fade" style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
                  <span className="eyebrow">{t.import_title}</span>
                  <input ref={fileRef} type="file" accept=".docx,.tex,.md,.txt,.pdf" style={{ display: 'none' }} onChange={handleFileImport} />
                  <button className="btn" style={{ width: '100%' }} onClick={() => fileRef.current?.click()} disabled={importing}>
                    {importing ? <Loader2 size={14} className="spin" /> : <FileUp size={14} />}
                    {t.open_file}
                  </button>
                  <div style={{ display: 'flex', gap: 5 }}>
                    <input
                      className="input mono"
                      style={{ fontSize: 12, padding: '6px 8px' }}
                      value={arxivId}
                      onChange={(e) => setArxivId(e.target.value)}
                      placeholder={t.arxiv_ph}
                      onKeyDown={(e) => e.key === 'Enter' && handleArxivImport()}
                    />
                    <button className="btn btn-sm" style={{ height: 36 }} onClick={handleArxivImport} disabled={importing}>
                      <Globe size={14} />
                    </button>
                  </div>
                </div>

                <div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 6 }}>
                    <span className="eyebrow">{t.doc_outline}</span>
                    <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                      {outline.length} {t.nodes}
                    </span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                    {outline.map((item, i) => (
                      <button
                        key={i}
                        className="outline-item"
                        style={{ paddingLeft: 8 + (item.level - 1) * 12 }}
                        onClick={() => switchCenterView(item.kind === 'equation' ? 'formula' : hasNativePdf || hasWordDoc ? 'preview' : 'source')}
                      >
                        {item.kind === 'equation' ? <Sigma size={13} color="var(--violet)" /> : <Hash size={13} color="var(--accent)" />}
                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.title}</span>
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="field-label">{t.target_venue}</label>
                  <select className="select" value={venue} onChange={(e) => onVenueChange(e.target.value)}>
                    <option>CVPR / ICCV</option>
                    <option>NeurIPS / ICML</option>
                    <option>ACL / EMNLP</option>
                    <option>IEEE TPAMI</option>
                    <option>Nature / Science</option>
                    <option>中文核心期刊 / 学位论文</option>
                  </select>
                </div>
              </div>
            )}

            {leftTab === 'glossary' && (
              <div className="view-fade" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <span className="eyebrow">
                  {t.locked_acr} ({glossary?.acronyms?.length || 0})
                </span>
                {(glossary?.acronyms || []).map((a: any) => (
                  <div key={a.acr} className="card" style={{ padding: '8px 10px' }}>
                    <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--accent)', fontFamily: 'var(--font-mono)' }}>{a.acr}</div>
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>{a.full}</div>
                  </div>
                ))}
                <span className="eyebrow" style={{ marginTop: 4 }}>
                  {t.matched_terms} ({glossary?.terms?.length || 0})
                </span>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                  {(glossary?.terms || []).slice(0, 18).map((tm: any) => (
                    <span key={tm.en} className="badge badge-neutral">
                      {tm.en} · {tm.zh}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {leftTab === 'corpus' && (
              <div className="view-fade" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <span className="eyebrow">{t.corpus_search}</span>
                <div style={{ display: 'flex', gap: 5 }}>
                  <input
                    className="input"
                    value={corpusQuery}
                    onChange={(e) => setCorpusQuery(e.target.value)}
                    onKeyDown={(e) => e.key === 'Enter' && api.corpus(corpusQuery, undefined, 5).then(setCorpusRes)}
                    placeholder={t.corpus_ph}
                  />
                  <button className="btn btn-sm" style={{ height: 36 }} onClick={() => api.corpus(corpusQuery, undefined, 5).then(setCorpusRes)}>
                    <Search size={14} />
                  </button>
                </div>
                {corpusRes && (
                  <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                    {corpusRes.corpus_size?.toLocaleString()} 句 · {corpusRes.active_packs || 1} 个语料包
                  </div>
                )}
                {(corpusRes?.results || []).map((r: any, idx: number) => (
                  <div key={idx} className="card" style={{ padding: '10px 11px' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 4, marginBottom: 4 }}>
                      <span className="badge badge-accent">
                        {r.venue} {r.year}
                      </span>
                      <span style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{r.pack_name || r.section}</span>
                    </div>
                    <div style={{ fontFamily: 'var(--font-serif)', fontSize: 13.5, lineHeight: 1.55 }}>“{r.text}”</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </aside>
      )}

      {/* CENTER STAGE */}
      <section className="center-stage">
        <div className="stage-toolbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn btn-ghost btn-sm" style={{ padding: '0 6px' }} onClick={() => setDrawerOpen((v) => !v)}>
              {drawerOpen ? <PanelLeftClose size={16} /> : <PanelLeftOpen size={16} />}
            </button>
            <div className="segmented">
              {(
                [
                  ['preview', readerTabLabel, Eye],
                  ['source', t.view_source, FileCode2],
                  ['formula', t.view_formula, Sigma],
                ] as const
              ).map(([k, lbl, Icon]) => (
                <button key={k} className={`seg-btn ${centerView === k ? 'active' : ''}`} onClick={() => switchCenterView(k)}>
                  <Icon size={13.5} /> {lbl}
                </button>
              ))}
            </div>

            {/* Source Editor Split-Screen Preview Toggle (50% Source | 50% Real-Time Render) */}
            {centerView === 'source' && (
              <button
                type="button"
                className={`btn btn-sm ${sourcePreviewOpen ? 'btn-primary' : ''}`}
                onClick={() => toggleSourceSplitPreview()}
                title={lang === 'zh' ? '展开对半实时预览：自动收起侧栏，左 50% 源码 · 右 50% 实时渲染效果 (Ctrl+\\)' : 'Toggle 50/50 Split Live Preview (Ctrl+\\)'}
              >
                <Columns2 size={13.5} />
                {sourcePreviewOpen
                  ? lang === 'zh' ? '收起对半预览' : 'Close Split Preview'
                  : lang === 'zh' ? '展开预览 (对半分屏)' : 'Split Live Preview'}
              </button>
            )}
          </div>

          <div className="audit-hud">
            <span className="badge badge-neutral">
              {docStats.paras} {lang === 'zh' ? '段' : 'paras'} · {docStats.words} {lang === 'zh' ? '词' : 'words'}
            </span>
            <button className="btn btn-sm" onClick={handleCleanTypography}>
              <Wand2 size={13} /> {t.clean_typo}
            </button>
            <button className={`btn btn-sm ${agentOpen ? 'btn-primary' : ''}`} onClick={() => setAgentOpen((v) => !v)}>
              <Sparkles size={13} /> {lang === 'zh' ? `润色卡片${editCards.length ? ` (${editCards.length})` : ''}` : `Edits${editCards.length ? ` (${editCards.length})` : ''}`}
            </button>
            {onConfirmExportToFolder && (
              <button
                type="button"
                className="btn btn-sage btn-sm"
                onClick={onConfirmExportToFolder}
                disabled={confirmExporting}
                title={
                  lang === 'zh'
                    ? '点击弹窗选择导出格式（默认原格式无损，支持直出到导出文件夹或另存为）'
                    : 'Choose export format (lossless native default; export to folder or Save As)'
                }
              >
                {confirmExporting ? <Loader2 size={13} className="spin" /> : <CheckCircle2 size={13} />}
                {lang === 'zh' ? '确认修改导出' : 'Confirm & Export'}
              </button>
            )}
          </div>
        </div>

        {/* VIEW 1: WHOLE-PAPER FAITHFUL READER (PDF 精读 / Word 精读 ONLY — NO simulated live typeset reader!) */}
        {centerView === 'preview' && (
          <div className="reader-stage-wrap">
            {hasNativePdf ? (
              <PdfPaperReader
                lang={lang}
                docId={pdfDocId}
                workspaceRoot={!pdfDocId ? workspaceRootDir : undefined}
                rel={!pdfDocId ? effectiveCompiledPdf : undefined}
                revisedText={pdfDocId ? content : undefined}
                originalContent={pdfDocId ? originalContent : undefined}
                pdfPatches={pdfPatches}
                onPdfPatchesChange={pdfDocId ? onPdfPatchesChange : undefined}
                jumpPageRequest={pdfJumpReq}
                onNotify={onNotify}
              />
            ) : hasWordDoc && sourceDocId ? (
              <WordPaperReader
                lang={lang}
                docId={sourceDocId}
                title={title}
                revisedText={content}
                originalContent={originalContent}
                jumpSectionRequest={wordJumpReq}
                onNotify={onNotify}
              />
            ) : (
              <div className="pdf-reader-state" style={{ padding: 32, textAlign: 'center' }}>
                <FileText size={34} color="var(--accent)" style={{ opacity: 0.65 }} />
                <div style={{ fontFamily: 'var(--font-serif)', fontSize: 19, fontWeight: 600, color: 'var(--ink-primary)' }}>
                  {lang === 'zh' ? '论文精读专注原版 PDF 与 Word 整篇阅读' : 'Whole-Paper Reader supports PDF & Word'}
                </div>
                <div style={{ fontSize: 13, color: 'var(--ink-secondary)', maxWidth: 460, lineHeight: 1.7 }}>
                  {lang === 'zh'
                    ? '当前工作区为纯源码文档（尚无原版 .pdf 或 .docx 渲染件）。你可以直接进入「源码编辑」并展开 50/50 对半实时渲染预览，或导入原版 PDF / Word 论文进行整体精读。'
                    : 'This workspace is pure source without a compiled PDF or Word file. Open Source Edit with 50/50 split live preview, or import a .pdf / .docx manuscript.'}
                </div>
                <div style={{ display: 'flex', gap: 10, marginTop: 6, flexWrap: 'wrap', justifyContent: 'center' }}>
                  <button
                    className="btn btn-primary"
                    onClick={() => {
                      setCenterView('source');
                      toggleSourceSplitPreview(true);
                    }}
                  >
                    <Columns2 size={14} /> {lang === 'zh' ? '前往源码编辑并展开对半预览' : 'Source Edit + 50/50 Live Preview'}
                  </button>
                  <button className="btn" onClick={() => fileRef.current?.click()}>
                    <FileUp size={14} /> {lang === 'zh' ? '导入 PDF / Word' : 'Import PDF / Word'}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* VIEW 2: SOURCE EDITOR (Optional 50/50 Split Screen + Floating Agent Command Bar!) */}
        {centerView === 'source' && (
          <div ref={splitContainerRef} className={`source-split-shell ${sourcePreviewOpen ? 'is-split' : ''}`}>
            {/* Left Half (or Full when preview collapsed): Source Editor + Floating Agent Bar */}
            <div
              className="source-split-left"
              style={sourcePreviewOpen ? { flex: `0 0 ${splitRatio}%`, width: `${splitRatio}%` } : { flex: 1 }}
            >
              <div className="source-pane-bar">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                  <span style={{ fontWeight: 600, fontSize: 12.5, color: 'var(--ink-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {title}
                  </span>
                  {changedFromOriginal && <span className="badge badge-sage" style={{ fontSize: 10.5 }}>{t.track_active}</span>}
                </div>
                <span className="mono" style={{ fontSize: 11.5, color: 'var(--ink-muted)', flexShrink: 0 }}>
                  Ln {cursorLine} · {content.split('\n').length} {lang === 'zh' ? '行' : 'lines'}
                </span>
              </div>

              <div className="source-editor-scroll">
                <textarea
                  ref={editorTextareaRef}
                  className="manuscript-editor source-split-textarea"
                  value={content}
                  onChange={(e) => {
                    onContentChange(e.target.value);
                    setSourceSelection(null);
                  }}
                  onSelect={syncEditorCursorAndSelection}
                  onKeyUp={syncEditorCursorAndSelection}
                  onMouseUp={syncEditorCursorAndSelection}
                  spellCheck={false}
                />
              </div>

              {/* Floating Agent Command Bar anchored cleanly to Source Editor half */}
              <SourceFloatingAgentBar
                lang={lang}
                content={content}
                sourceType={sourceKind || 'auto'}
                venue={venue}
                selection={sourceSelection}
                cursorLine={cursorLine}
                onClearSelection={() => setSourceSelection(null)}
                onApplyContent={(nextContent) => onContentChange(nextContent)}
                onNotify={onNotify}
              />
            </div>

            {/* Center Draggable Divider + Right 50% Real-Time Rendered Preview */}
            {sourcePreviewOpen && (
              <>
                <div
                  className="source-split-divider"
                  title={lang === 'zh' ? '拖动调整左右分屏比例（双击复位 50:50）' : 'Drag to resize split (double-click to reset 50:50)'}
                  onMouseDown={() => {
                    draggingSplitRef.current = true;
                  }}
                  onDoubleClick={() => setSplitRatio(50)}
                />

                <div className="source-split-right">
                  <div className="source-pane-bar">
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                      <span className="badge badge-accent" style={{ fontSize: 11 }}>
                        <Eye size={11.5} /> {lang === 'zh' ? '实时渲染效果' : 'Live Render'}
                      </span>
                      <div className="segmented" style={{ height: 26 }}>
                        <button type="button" className={`seg-btn ${!splitTwoCol ? 'active' : ''}`} style={{ height: 22, padding: '0 7px', fontSize: 11.5 }} onClick={() => setSplitTwoCol(false)}>
                          {lang === 'zh' ? '单栏' : '1-Col'}
                        </button>
                        <button type="button" className={`seg-btn ${splitTwoCol ? 'active' : ''}`} style={{ height: 22, padding: '0 7px', fontSize: 11.5 }} onClick={() => setSplitTwoCol(true)}>
                          {lang === 'zh' ? '双栏' : '2-Col'}
                        </button>
                      </div>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 3 }}>
                      <button type="button" className="btn btn-ghost btn-sm" style={{ height: 24, padding: '0 6px', fontSize: 11.5 }} onClick={() => setSplitPreviewScale((s) => Math.max(80, s - 8))}>
                        A-
                      </button>
                      <span className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)', minWidth: 34, textAlign: 'center' }}>
                        {splitPreviewScale}%
                      </span>
                      <button type="button" className="btn btn-ghost btn-sm" style={{ height: 24, padding: '0 6px', fontSize: 11.5 }} onClick={() => setSplitPreviewScale((s) => Math.min(128, s + 8))}>
                        A+
                      </button>
                    </div>
                  </div>

                  <div className="reader-desk-bg" style={{ padding: '16px 18px 40px' }}>
                    {renderPublicationBlocks(livePreviewBlocks, {
                      twoCol: splitTwoCol,
                      scalePct: splitPreviewScale,
                    })}
                  </div>
                </div>
              </>
            )}
          </div>
        )}

        {/* VIEW 3: WHOLE-PAPER FORMULA STUDIO (Whole Paper Left + 3,000-Paper Corpus Formula Advisor Right!) */}
        {centerView === 'formula' && (
          <div className="formula-whole-shell">
            {/* Left Main Area: Always show the WHOLE PAPER! */}
            <div className="formula-whole-paper">
              {hasNativePdf ? (
                <PdfPaperReader
                  lang={lang}
                  docId={pdfDocId}
                  workspaceRoot={!pdfDocId ? workspaceRootDir : undefined}
                  rel={!pdfDocId ? effectiveCompiledPdf : undefined}
                  revisedText={pdfDocId ? content : undefined}
                  originalContent={pdfDocId ? originalContent : undefined}
                  pdfPatches={pdfPatches}
                  onPdfPatchesChange={pdfDocId ? onPdfPatchesChange : undefined}
                  jumpPageRequest={pdfJumpReq}
                  onNotify={onNotify}
                />
              ) : hasWordDoc && sourceDocId ? (
                <WordPaperReader
                  lang={lang}
                  docId={sourceDocId}
                  title={title}
                  revisedText={content}
                  originalContent={originalContent}
                  jumpSectionRequest={wordJumpReq}
                  onNotify={onNotify}
                />
              ) : (
                <div className="reader-desk-bg" style={{ padding: '18px 20px 44px' }}>
                  {renderPublicationBlocks(wholePaperBlocks, {
                    twoCol: false,
                    scalePct: 95,
                    anchorPrefix: 'formula-whole-blk',
                    highlightIdx: highlightedBlockIdx,
                  })}
                </div>
              )}
            </div>

            {/* Right Docked Panel: Whole-Paper 3,000-Corpus Formula Advisor & Equation Manager */}
            <aside className="formula-advisor-panel">
              <div className="panel-header" style={{ flexWrap: 'wrap', gap: 6 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Sigma size={15.5} color="var(--accent)" />
                  <span style={{ fontWeight: 700, fontSize: 13.5 }}>
                    {lang === 'zh' ? '整体公式排版与建议' : 'Whole-Paper Formula Advisor'}
                  </span>
                </div>
                <div className="segmented" style={{ height: 28 }}>
                  <button
                    type="button"
                    className={`seg-btn ${formulaPanelTab === 'advisor' ? 'active' : ''}`}
                    style={{ height: 24, padding: '0 8px', fontSize: 11.5 }}
                    onClick={() => setFormulaPanelTab('advisor')}
                  >
                    {lang === 'zh' ? '3千篇语料建议' : '3k-Corpus Advice'}
                  </button>
                  <button
                    type="button"
                    className={`seg-btn ${formulaPanelTab === 'list' ? 'active' : ''}`}
                    style={{ height: 24, padding: '0 8px', fontSize: 11.5 }}
                    onClick={() => setFormulaPanelTab('list')}
                  >
                    {lang === 'zh' ? `公式清单 (${equationList.length})` : `List (${equationList.length})`}
                  </button>
                </div>
              </div>

              {formulaPanelTab === 'advisor' ? (
                <div className="panel-scroll" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {/* 3,000-Paper Corpus AI Formula Advisor Trigger */}
                  <div className="card" style={{ padding: '11px 12px', background: 'var(--bg-subtle)', display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <div style={{ fontSize: 12, color: 'var(--ink-secondary)', lineHeight: 1.5 }}>
                      {lang === 'zh'
                        ? '结合左侧整篇论文上下文与内置 3,000 篇顶会母语语料库（CVPR / NeurIPS / ICML / ACL / TPAMI），智能体深度思考最佳公式插入位置、行内/独立选择与符号规范。'
                        : 'Reads the entire paper against our 3,000-paper top-venue corpus to recommend grounded equation placements & notation fixes.'}
                    </div>
                    <input
                      className="input"
                      style={{ fontSize: 12, padding: '6px 9px' }}
                      value={advisorInstruction}
                      onChange={(e) => setAdvisorInstruction(e.target.value)}
                      onKeyDown={(e) => e.key === 'Enter' && runCorpusFormulaAdvisor()}
                      placeholder={lang === 'zh' ? '可选侧重点（如：重点看 Method 损失函数与双栏溢出）…' : 'Optional focus (e.g., Method loss & 2-col overflow)…'}
                      disabled={advisorRunning}
                    />
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        style={{ flex: 1, height: 32 }}
                        onClick={runCorpusFormulaAdvisor}
                        disabled={advisorRunning || !content.trim()}
                      >
                        {advisorRunning ? <Loader2 size={13.5} className="spin" /> : <Sparkles size={13.5} />}
                        {advisorRunning
                          ? lang === 'zh' ? '智能体结合 3,000 篇语料思考中…' : 'Analyzing with 3k corpus…'
                          : lang === 'zh' ? '基于 3,000 篇语料生成全文建议' : 'Advise from 3,000-Paper Corpus'}
                      </button>
                      {advisorRunning && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ height: 32, color: 'var(--vermilion)' }}
                          onClick={() => advisorAbortRef.current?.abort()}
                        >
                          <Square size={12} />
                        </button>
                      )}
                      {formulaUndoSnapshot !== null && !advisorRunning && (
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ height: 32 }}
                          onClick={() => {
                            onContentChange(formulaUndoSnapshot.content);
                            if (formulaUndoSnapshot.pdfPatches && onPdfPatchesChange) {
                              onPdfPatchesChange(formulaUndoSnapshot.pdfPatches);
                            }
                            setFormulaUndoSnapshot(null);
                            onNotify(lang === 'zh' ? '已撤销上次公式写入' : 'Undid last formula edit');
                          }}
                          title={lang === 'zh' ? '撤销上次公式采纳写入' : 'Undo last formula insert'}
                        >
                          <RotateCcw size={12.5} />
                        </button>
                      )}
                    </div>
                    {advisorStatus && (
                      <div style={{ fontSize: 11.5, color: 'var(--accent)', lineHeight: 1.4 }}>{advisorStatus}</div>
                    )}
                  </div>

                  {/* Transparent 3,000-Paper Corpus Evidence Drawer */}
                  {advisorCorpusExamples.length > 0 && (
                    <div className="formula-corpus-box">
                      <button
                        type="button"
                        className="formula-collapse-btn"
                        onClick={() => setCorpusExamplesOpen((v) => !v)}
                      >
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontWeight: 600, fontSize: 12, color: 'var(--accent)' }}>
                          <BookOpen size={13} />
                          {lang === 'zh'
                            ? `已参考 3,000 篇顶会语料（${advisorCorpusSize.toLocaleString()} 句 · 命中 ${advisorCorpusExamples.length} 条写法范例）`
                            : `Consulted 3k corpus (${advisorCorpusSize.toLocaleString()} sentences)`}
                        </span>
                        {corpusExamplesOpen ? <ChevronUp size={13.5} /> : <ChevronDown size={13.5} />}
                      </button>
                      {corpusExamplesOpen && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 8 }}>
                          {advisorCorpusExamples.map((ex, i) => (
                            <div key={i} style={{ fontSize: 11.5, lineHeight: 1.5, padding: '6px 8px', borderRadius: 6, background: 'var(--bg-paper)', border: '1px solid var(--border-hairline)' }}>
                              <span className="badge badge-accent" style={{ fontSize: 10, padding: '1px 6px', marginRight: 6 }}>
                                {ex.venue} {ex.year} · {ex.section}
                              </span>
                              <span style={{ color: 'var(--ink-secondary)', fontFamily: 'var(--font-serif)' }}>{ex.text}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Agent Live Reasoning Trace */}
                  {advisorThinking && (
                    <div className="formula-thinking-box">
                      <button
                        type="button"
                        className="formula-collapse-btn"
                        onClick={() => setAdvisorThinkingOpen((v) => !v)}
                      >
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontWeight: 600, fontSize: 12, color: 'var(--ink-secondary)' }}>
                          <Brain size={13} />
                          {advisorRunning
                            ? lang === 'zh' ? '智能体正在深度思考公式布局…' : 'Reasoning…'
                            : lang === 'zh' ? '查看智能体思考过程' : 'View Reasoning'}
                        </span>
                        {advisorThinkingOpen ? <ChevronUp size={13.5} /> : <ChevronDown size={13.5} />}
                      </button>
                      {advisorThinkingOpen && (
                        <div className="formula-thinking-text">{advisorThinking}</div>
                      )}
                    </div>
                  )}

                  {/* Whole-Paper Evaluation Overview */}
                  {advisorOverview && (
                    <div className="card" style={{ padding: '10px 12px', borderColor: 'var(--accent-border)', background: 'var(--accent-soft)' }}>
                      <div style={{ fontWeight: 700, fontSize: 12, color: 'var(--accent)', marginBottom: 4 }}>
                        {lang === 'zh' ? '全文公式整体评估（对照 3,000 篇顶会基线）' : 'Whole-Paper Mathematical Assessment'}
                      </div>
                      <div style={{ fontSize: 12.5, lineHeight: 1.6, color: 'var(--ink-primary)' }}>{advisorOverview}</div>
                    </div>
                  )}

                  {/* Corpus-Grounded Formula Recommendation Cards */}
                  {formulaRecs.length > 0 && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      <span className="eyebrow">
                        {lang === 'zh' ? `智能体推荐建议 (${formulaRecs.length} 条)` : `Agent Recommendations (${formulaRecs.length})`}
                      </span>
                      {formulaRecs.map((rec) => {
                        const kindLbl = REC_KIND_LABELS[rec.kind || 'insert_equation']?.[lang] || (rec.kind || '建议');
                        const isDone = rec.status === 'accepted' || rec.status === 'dismissed';
                        return (
                          <div key={rec.id} className={`formula-rec-card ${isDone ? 'done' : ''}`}>
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, flexWrap: 'wrap', marginBottom: 5 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                                <span className={`badge ${rec.priority === 'high' ? 'badge-accent' : 'badge-neutral'}`} style={{ fontSize: 10.5 }}>
                                  {kindLbl}
                                </span>
                                <button
                                  type="button"
                                  className="formula-loc-chip"
                                  onClick={() => jumpToPaperLocation({ page: rec.page, section: rec.section, blockIndex: rec.block_index })}
                                  title={lang === 'zh' ? '点击在左侧整篇论文中定位' : 'Locate in whole paper'}
                                >
                                  <MapPin size={10.5} />
                                  {rec.section || '正文'}
                                  {rec.page ? ` · p.${rec.page}` : ''}
                                  {rec.equation_number ? ` · Eq.(${rec.equation_number})` : ''}
                                </button>
                              </div>
                              {rec.status === 'accepted' && <span className="badge badge-sage" style={{ fontSize: 10.5 }}>✓ 已写入</span>}
                              {rec.status === 'dismissed' && <span className="badge badge-neutral" style={{ fontSize: 10.5 }}>已忽略</span>}
                            </div>

                            <div style={{ fontWeight: 700, fontSize: 13, color: 'var(--ink-primary)', marginBottom: 4 }}>
                              {rec.title}
                            </div>
                            <div style={{ fontSize: 12.2, lineHeight: 1.55, color: 'var(--ink-secondary)', marginBottom: 6 }}>
                              {rec.rationale}
                            </div>

                            {rec.corpus_basis && (
                              <div className="formula-corpus-basis">
                                <strong>{lang === 'zh' ? '3千篇语料依据：' : '3k-Corpus Basis: '}</strong>
                                {rec.corpus_basis}
                              </div>
                            )}

                            {rec.suggested_latex && (
                              <div style={{ background: 'var(--bg-subtle)', padding: '8px 10px', borderRadius: 7, border: '1px solid var(--border-hairline)', textAlign: 'center', overflowX: 'auto', margin: '7px 0' }}>
                                <MathTex tex={rec.suggested_latex} display={true} />
                              </div>
                            )}

                            {rec.suggested_where && (
                              <div style={{ fontSize: 11.8, color: 'var(--ink-secondary)', fontStyle: 'italic', marginBottom: 7 }}>
                                {rec.suggested_where}
                              </div>
                            )}

                            {!isDone && (
                              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 6, flexWrap: 'wrap' }}>
                                {(rec.suggested_latex || rec.can_replace) && (
                                  <button
                                    type="button"
                                    className="btn btn-primary btn-sm"
                                    style={{ height: 27, fontSize: 11.5 }}
                                    disabled={applyingRecId === rec.id}
                                    onClick={() => applyFormulaRecommendation(rec)}
                                  >
                                    {applyingRecId === rec.id ? <Loader2 size={12.5} className="spin" /> : <Plus size={12.5} />}
                                    {rec.can_replace ? (lang === 'zh' ? '采纳替换源码' : 'Apply Edit') : (lang === 'zh' ? '采纳导入公式' : 'Insert Eq')}
                                  </button>
                                )}
                                {rec.suggested_latex && (
                                  <button
                                    type="button"
                                    className="btn btn-sm"
                                    style={{ height: 27, fontSize: 11.5 }}
                                    onClick={() => {
                                      navigator.clipboard?.writeText(rec.suggested_latex).catch(() => {});
                                      onNotify(lang === 'zh' ? '已复制公式 LaTeX 代码' : 'Copied LaTeX');
                                    }}
                                    title={lang === 'zh' ? '复制纯 LaTeX 公式代码' : 'Copy LaTeX'}
                                  >
                                    <Copy size={11.5} /> {lang === 'zh' ? '复制' : 'Copy'}
                                  </button>
                                )}
                                <button
                                  type="button"
                                  className="btn btn-sm"
                                  style={{ height: 27, fontSize: 11.5 }}
                                  onClick={() => jumpToPaperLocation({ page: rec.page, section: rec.section, blockIndex: rec.block_index })}
                                >
                                  <MapPin size={12} /> {lang === 'zh' ? '定位原文' : 'Locate'}
                                </button>
                                <button
                                  type="button"
                                  className="btn btn-ghost btn-sm"
                                  style={{ height: 27, fontSize: 11.5, marginLeft: 'auto' }}
                                  onClick={() => setFormulaRecs((prev) => prev.map((r) => (r.id === rec.id ? { ...r, status: 'dismissed' } : r)))}
                                >
                                  {lang === 'zh' ? '忽略' : 'Dismiss'}
                                </button>
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Instant Whole-Paper Symbol Conflicts */}
                  {symbolConflicts.length > 0 && (
                    <div className="card" style={{ background: 'var(--amber-soft)', borderColor: 'var(--amber-border)', padding: '10px 12px' }}>
                      <div style={{ fontWeight: 700, fontSize: 12.2, color: 'var(--amber)', marginBottom: 5, display: 'flex', alignItems: 'center', gap: 5 }}>
                        <AlertTriangle size={13} /> {t.symbol_audit} ({symbolConflicts.length})
                      </div>
                      {symbolConflicts.map((sc, i) => (
                        <div key={i} style={{ fontSize: 12, lineHeight: 1.5, marginBottom: 3 }}>
                          • <code>{sc.variants.join(' vs ')}</code> — {sc.suggestion}
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Instant Whole-Paper Structural Diagnostics */}
                  {formulaDiagnostics.length > 0 && (
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
                      <span className="eyebrow">
                        {lang === 'zh' ? `全文即时排版预检 (${formulaDiagnostics.length})` : `Instant Structural Checks (${formulaDiagnostics.length})`}
                      </span>
                      {formulaDiagnostics.map((d) => (
                        <div key={d.id} className="card" style={{ padding: '9px 11px', display: 'flex', flexDirection: 'column', gap: 4 }}>
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                            <span style={{ fontWeight: 600, fontSize: 12.2, color: 'var(--ink-primary)' }}>{d.title}</span>
                            <button
                              type="button"
                              className="formula-loc-chip"
                              onClick={() => jumpToPaperLocation({ page: d.page, section: d.section, blockIndex: d.block_index })}
                            >
                              <MapPin size={10} /> {d.section}{d.page ? ` · p.${d.page}` : ''}
                            </button>
                          </div>
                          <div style={{ fontSize: 11.8, color: 'var(--ink-secondary)', lineHeight: 1.5 }}>{d.detail}</div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ) : (
                /* Formula List & Manual Ordering / Reference Sync Tab */
                <div className="panel-scroll" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                    <span style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                      {lang === 'zh' ? `共检出 ${equationList.length} 个独立公式` : `${equationList.length} display equations`}
                    </span>
                    <button className="btn btn-primary btn-sm" onClick={commitFormulaLayout}>
                      <CheckCircle2 size={13} /> {t.sync_refs}
                    </button>
                  </div>

                  {equationList.length === 0 ? (
                    <div style={{ textAlign: 'center', padding: '32px 14px', color: 'var(--ink-muted)', fontSize: 12.5 }}>
                      {lang === 'zh' ? '当前源码尚未包含独立编号公式，可切回「3千篇语料建议」让智能体推荐插入位置。' : 'No display equations yet.'}
                    </div>
                  ) : (
                    equationList.map(({ blk, idx }, eqIdx) => (
                      <div key={blk.id} className="formula-card" style={{ padding: '10px 11px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6, marginBottom: 8 }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                            <span className="badge badge-accent" style={{ fontSize: 11 }}>
                              Eq. ({eqIdx + 1})
                            </span>
                            {blk.section && (
                              <button
                                type="button"
                                className="formula-loc-chip"
                                onClick={() => jumpToPaperLocation({ page: blk.page, section: blk.section, blockIndex: idx })}
                              >
                                <MapPin size={10} /> {blk.section}{blk.page ? ` · p.${blk.page}` : ''}
                              </button>
                            )}
                          </div>
                          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
                            <button className="btn btn-ghost btn-sm" style={{ height: 24, padding: '0 5px' }} onClick={() => moveBlock(idx, -1)} title={t.move_up}>
                              <ArrowUp size={12} />
                            </button>
                            <button className="btn btn-ghost btn-sm" style={{ height: 24, padding: '0 5px' }} onClick={() => moveBlock(idx, 1)} title={t.move_down}>
                              <ArrowDown size={12} />
                            </button>
                            <button
                              className="btn btn-sm"
                              style={{ height: 24, padding: '0 7px', fontSize: 11 }}
                              onClick={() => setFormulaBlocks((prev) => prev.map((b) => (b.id === blk.id ? { ...b, display: !b.display } : b)))}
                            >
                              {blk.display ? t.to_inline : t.to_display}
                            </button>
                            <button
                              className="btn btn-sm"
                              style={{ height: 24, padding: '0 7px', fontSize: 11 }}
                              onClick={() => setEditingEqId(editingEqId === blk.id ? null : blk.id)}
                            >
                              {editingEqId === blk.id ? t.done : t.edit_tex}
                            </button>
                          </div>
                        </div>

                        <div style={{ textAlign: 'center', padding: '8px 6px', background: 'var(--bg-subtle)', borderRadius: 6, overflowX: 'auto' }}>
                          <MathTex tex={blk.latex || ''} display={true} />
                        </div>

                        {editingEqId === blk.id && (
                          <textarea
                            className="textarea mono"
                            rows={3}
                            style={{ marginTop: 7, fontSize: 12 }}
                            value={blk.latex || ''}
                            onChange={(e) => setFormulaBlocks((prev) => prev.map((x) => (x.id === blk.id ? { ...x, latex: e.target.value } : x)))}
                          />
                        )}
                      </div>
                    ))
                  )}
                </div>
              )}
            </aside>
          </div>
        )}

        {lightbox && <FigureLightbox src={lightbox.src} caption={lightbox.caption} onClose={() => setLightbox(null)} />}
      </section>

      {/* RIGHT DIFF ACCEPT/REJECT CARDS PANEL (Sentence-by-Sentence Guided Polishing) */}
      {agentOpen && (
        <aside className="right-panel">
          <div className="panel-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
              <Sparkles size={16} color="var(--accent)" />
              <span style={{ fontWeight: 600, fontSize: 14 }}>{lang === 'zh' ? '逐句润色建议卡片' : 'Sentence-by-Sentence Edits'}</span>
            </div>
            <button className="icon-flat-btn" onClick={() => setAgentOpen(false)} title={lang === 'zh' ? '收起' : 'Close'}>
              <X size={14} />
            </button>
          </div>

          <div style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-hairline)', display: 'flex', flexDirection: 'column', gap: 7, background: 'var(--bg-subtle)' }}>
            <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)', lineHeight: 1.45 }}>
              {lang === 'zh'
                ? '按章节逐句给出润色建议（结合上下文语境，绝不一次性盲改全文）'
                : 'Section-by-section sentence advice with context awareness (never overwrites the whole paper at once)'}
            </div>
            <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
              <select
                className="select"
                style={{ flex: 1, height: 32, fontSize: 12, padding: '0 8px' }}
                value={Math.min(polishSectionIdx, Math.max(0, effectiveSections.length - 1))}
                onChange={(e) => setPolishSectionIdx(Number(e.target.value))}
                disabled={polishingSection || effectiveSections.length === 0}
              >
                {effectiveSections.map((secName, idx) => (
                  <option key={idx} value={idx}>
                    {`${idx + 1}/${effectiveSections.length} · ${secName.slice(0, 28)}`}
                  </option>
                ))}
              </select>
              <button
                className="btn btn-primary btn-sm"
                style={{ height: 32, flexShrink: 0 }}
                onClick={() => runSectionSentencePolish(polishSectionIdx)}
                disabled={polishingSection || !content.trim()}
              >
                {polishingSection ? <Loader2 size={13} className="spin" /> : <Sparkles size={13} />}
                {lang === 'zh' ? '逐句润色' : 'Polish'}
              </button>
              {effectiveSections.length > 1 && polishSectionIdx + 1 < effectiveSections.length && (
                <button
                  className="btn btn-sm"
                  style={{ height: 32, flexShrink: 0, padding: '0 8px' }}
                  title={lang === 'zh' ? '切换到下一节并逐句润色' : 'Polish next section'}
                  onClick={() => {
                    const nxt = polishSectionIdx + 1;
                    setPolishSectionIdx(nxt);
                    runSectionSentencePolish(nxt);
                  }}
                  disabled={polishingSection}
                >
                  {lang === 'zh' ? '下一节' : 'Next'} <ChevronRight size={13} />
                </button>
              )}
            </div>
            {polishStatusText && <div style={{ fontSize: 11.5, color: 'var(--accent)', lineHeight: 1.4 }}>{polishStatusText}</div>}
          </div>

          <div className="panel-scroll">
            {!streamText && editCards.length === 0 && (
              <div style={{ textAlign: 'center', padding: '36px 18px', color: 'var(--ink-muted)' }}>
                <BookOpen size={28} style={{ opacity: 0.45, marginBottom: 10 }} />
                <div style={{ fontFamily: 'var(--font-serif)', fontSize: 17, color: 'var(--ink-primary)', marginBottom: 6 }}>
                  {lang === 'zh' ? '逐句把关，不一口气瞎改全文' : 'Review every sentence carefully'}
                </div>
                <div style={{ fontSize: 13, lineHeight: 1.7 }}>
                  {lang === 'zh'
                    ? '点击上方「逐句润色」，或在左侧对话框指定章节（如「逐句润色 Introduction」）。每句话都会单独给出修改建议、上下文衔接理由，支持微调后再采纳或保留原句。'
                    : 'Click "Polish" above or ask the Agent to polish a specific section. Every sentence gets its own editable suggestion card with context rationale.'}
                </div>
              </div>
            )}

            {editCards.length > 0 && (
              <div style={{ marginBottom: 14 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginBottom: 8, flexWrap: 'wrap' }}>
                  <span className="eyebrow">
                    {lang === 'zh'
                      ? `建议修改 ${acceptedCount}/${actionableCount} 句${keepCount ? ` · 原句地道 ${keepCount} 句` : ''}`
                      : `Edits ${acceptedCount}/${actionableCount}${keepCount ? ` · Keep ${keepCount}` : ''}`}
                  </span>
                  {actionableCount > 0 && (
                    <button className="btn btn-sage btn-sm" onClick={acceptAllEdits} title={lang === 'zh' ? '仅采纳当前审校章节的待确认建议' : 'Accept pending cards in this section'}>
                      <CheckCheck size={13.5} /> {lang === 'zh' ? '采纳本节剩余' : t.accept_all}
                    </button>
                  )}
                </div>
                {editCards.map((card) => {
                  const isKeep = card.status === 'keep' || Boolean(card.keep);
                  const isEditing = editingCardId === card.id;
                  return (
                    <div key={card.id} className={`edit-card ${card.status}`}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 5, marginBottom: 6, flexWrap: 'wrap' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                          {card.location && <span className="badge badge-neutral mono" style={{ fontSize: 10.5 }}>{card.location}</span>}
                          <span className={`badge ${isKeep ? 'badge-sage' : 'badge-accent'}`}>{card.tag}</span>
                        </div>
                        <div style={{ display: 'flex', gap: 4 }}>
                          {isKeep ? (
                            <span className="badge badge-sage">{lang === 'zh' ? '✓ 建议保留原句' : '✓ Keep Original'}</span>
                          ) : card.status === 'pending' ? (
                            <>
                              <button
                                className="btn btn-ghost btn-sm"
                                style={{ padding: '0 6px' }}
                                title={lang === 'zh' ? '手动微调建议句' : 'Edit suggestion'}
                                onClick={() => setEditingCardId(isEditing ? null : card.id)}
                              >
                                <Pencil size={12} />
                              </button>
                              <button className="btn btn-sage btn-sm" onClick={() => { setEditingCardId(null); applyEditCard(card); }}>
                                <Check size={12.5} /> {lang === 'zh' ? '采纳' : t.accept}
                              </button>
                              <button className="btn btn-ghost btn-sm" title={lang === 'zh' ? '保留原句' : 'Keep original'} onClick={() => { setEditingCardId(null); rejectEditCard(card); }}>
                                <X size={12.5} />
                              </button>
                            </>
                          ) : (
                            <span className={`badge ${card.status === 'accepted' ? 'badge-sage' : 'badge-neutral'}`}>
                              {card.status === 'accepted' ? t.applied : (lang === 'zh' ? '已保留原句' : t.dismissed)}
                            </span>
                          )}
                        </div>
                      </div>
                      {isKeep ? (
                        <div style={{ fontSize: 13, lineHeight: 1.55, color: 'var(--ink-primary)', padding: '4px 6px', background: 'var(--bg-subtle)', borderRadius: 5 }}>
                          {card.original}
                        </div>
                      ) : (
                        <>
                          <span className="diff-del">{card.original}</span>
                          {isEditing ? (
                            <textarea
                              className="textarea"
                              rows={3}
                              style={{ marginTop: 6, fontSize: 12.5, lineHeight: 1.55 }}
                              value={card.revised}
                              onChange={(e) => {
                                const v = e.target.value;
                                setEditCards((prev) => prev.map((c) => (c.id === card.id ? { ...c, revised: v } : c)));
                              }}
                            />
                          ) : (
                            <span className="diff-ins">{card.revised}</span>
                          )}
                        </>
                      )}
                      <div style={{ fontSize: 12, color: 'var(--ink-secondary)', marginTop: 6, lineHeight: 1.5 }}>{card.reason}</div>
                    </div>
                  );
                })}
              </div>
            )}

            {streamText && (
              <div className="card view-fade" style={{ padding: '12px 14px', fontSize: 13, lineHeight: 1.7, whiteSpace: 'pre-wrap' }}>
                {streamText.replace(/```json_edits[\s\S]*?```/g, '').trim()}
              </div>
            )}
          </div>
        </aside>
      )}
    </div>
  );
};
