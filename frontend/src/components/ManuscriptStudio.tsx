import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowDown,
  ArrowUp,
  BookOpen,
  Check,
  CheckCheck,
  CheckCircle2,
  ChevronRight,
  Columns2,
  Eye,
  FileCode2,
  FileText,
  FileUp,
  Globe,
  Hash,
  Loader2,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  Search,
  Sigma,
  Sparkles,
  Wand2,
  X,
} from 'lucide-react';
import { api, streamAgent } from '../api';
import { I18nDict, Lang } from '../i18n';
import { EditCard, FormulaBlock, FormulaRecommendation, OutlineItem } from '../types';
import {
  CiteEntry,
  FigureLightbox,
  MathTex,
  PaperRenderCtx,
  TypesetParagraph,
  parseBibtexEntries,
} from './MathTex';
import { PdfPaperReader } from './PdfPaperReader';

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
  content: string;
  originalContent: string;
  venue: string;
  bibtex?: string;
  pdfDocId?: string;
  compiledPdf?: string;
  externalAction?: ExternalManuscriptAction | null;
  hasWorkspace?: boolean;
  workspaceRootDir?: string;
  workspaceMainTex?: string;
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

type CenterView = 'source' | 'preview' | 'formula';
type LeftTab = 'outline' | 'glossary' | 'corpus';

export const ManuscriptStudio: React.FC<Props> = ({
  lang,
  t,
  title,
  author,
  sourceKind,
  content,
  originalContent,
  venue,
  bibtex = '',
  pdfDocId,
  compiledPdf,
  externalAction,
  hasWorkspace,
  workspaceRootDir,
  workspaceMainTex,
  onPatchWorkspaceFigure,
  onContentChange,
  onVenueChange,
  onImportLoaded,
  onNotify,
}) => {
  const [centerView, setCenterView] = useState<CenterView>(() => (pdfDocId ? 'preview' : 'source'));
  const [leftTab, setLeftTab] = useState<LeftTab>('outline');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [agentOpen, setAgentOpen] = useState(false);

  const [outline, setOutline] = useState<OutlineItem[]>([]);
  const [fullPreviewContent, setFullPreviewContent] = useState<string>('');
  const [fullPreviewExpanded, setFullPreviewExpanded] = useState(false);
  const [detectedCompiledPdf, setDetectedCompiledPdf] = useState<string>('');
  const [detectedAuthor, setDetectedAuthor] = useState<string>('');
  const [previewEngine, setPreviewEngine] = useState<'pdf' | 'typeset'>('pdf');
  const [twoColumn, setTwoColumn] = useState<boolean>(false);
  const [readerScale, setReaderScale] = useState<number>(100);
  const [lightbox, setLightbox] = useState<{ src: string; caption: string } | null>(null);

  const [glossary, setGlossary] = useState<any>(null);
  const [corpusQuery, setCorpusQuery] = useState('token pruning high-resolution vision language');
  const [corpusRes, setCorpusRes] = useState<any>(null);

  const [arxivId, setArxivId] = useState('');
  const [importing, setImporting] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const [formulaBlocks, setFormulaBlocks] = useState<FormulaBlock[]>([]);
  const [formulaRecs, setFormulaRecs] = useState<FormulaRecommendation[]>([]);
  const [symbolConflicts, setSymbolConflicts] = useState<any[]>([]);
  const [editingEqId, setEditingEqId] = useState<string | null>(null);

  const [streamText, setStreamText] = useState('');
  const [editCards, setEditCards] = useState<EditCard[]>([]);
  const [polishSectionIdx, setPolishSectionIdx] = useState<number>(0);
  const [polishScope, setPolishScope] = useState<PolishScopeInfo | null>(null);
  const [polishingSection, setPolishingSection] = useState(false);
  const [polishStatusText, setPolishStatusText] = useState('');
  const [editingCardId, setEditingCardId] = useState<string | null>(null);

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
    if (externalAction.center_view) setCenterView(externalAction.center_view);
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

  // Lightweight structure outline only (zero premature diagnosis!)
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

  const effectiveCompiledPdf = compiledPdf || detectedCompiledPdf;
  const hasNativePdf = Boolean(pdfDocId || (hasWorkspace && workspaceRootDir && effectiveCompiledPdf));
  const effectiveAuthor = author || detectedAuthor;

  // Automatically open Preview when user switches to a PDF paper
  useEffect(() => {
    setDetectedCompiledPdf('');
    setDetectedAuthor('');
    if (pdfDocId) {
      setPreviewEngine('pdf');
      setCenterView('preview');
    } else if (compiledPdf) {
      setPreviewEngine('pdf');
    } else {
      setPreviewEngine('typeset');
    }
  }, [pdfDocId, compiledPdf, workspaceRootDir]);

  useEffect(() => {
    if (centerView === 'preview' && hasWorkspace && workspaceRootDir) {
      api
        .workspaceFullPreview(workspaceRootDir, workspaceMainTex)
        .then((res) => {
          const fullTxt = res?.content || content;
          setFullPreviewContent(fullTxt);
          setFullPreviewExpanded(fullTxt.length > content.length + 20);
          if (res?.compiled_pdf) {
            setDetectedCompiledPdf(res.compiled_pdf);
            setPreviewEngine((cur) => (cur === 'typeset' && !compiledPdf ? 'pdf' : cur));
          }
          if (res?.author) setDetectedAuthor(res.author);
          return api.formulaAnalyze(fullTxt);
        })
        .then((res) => {
          setFormulaBlocks(res.blocks || []);
          setFormulaRecs(res.recommendations || []);
          setSymbolConflicts(res.symbol_conflicts || []);
        })
        .catch(() => {
          setFullPreviewExpanded(false);
          api.formulaAnalyze(content).then((res) => {
            setFormulaBlocks(res.blocks || []);
            setFormulaRecs(res.recommendations || []);
            setSymbolConflicts(res.symbol_conflicts || []);
          }).catch(() => {});
        });
      return;
    }
    if (centerView === 'formula' || centerView === 'preview') {
      setFullPreviewContent('');
      setFullPreviewExpanded(false);
      api
        .formulaAnalyze(content)
        .then((res) => {
          setFormulaBlocks(res.blocks || []);
          setFormulaRecs(res.recommendations || []);
          setSymbolConflicts(res.symbol_conflicts || []);
        })
        .catch(() => {});
    }
  }, [centerView, content, hasWorkspace, workspaceRootDir, workspaceMainTex]);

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

    for (const blk of formulaBlocks) {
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
  }, [formulaBlocks, bibEntries, workspaceRootDir, hasWorkspace, onPatchWorkspaceFigure]);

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
    // Preserve leading Markdown heading prefix (`## `, `### `, `#### `) if AI accidentally stripped it
    const mH = original.match(/^(#{1,4}\s+)/);
    if (mH && !/^#{1,4}\s+/.test(out)) {
      out = `${mH[1]}${out.trimStart()}`;
    }
    // Preserve single-paragraph boundary so Word 1-to-1 paragraph styles stay intact unless original already had blank lines
    if (!/\n\s*\n/.test(original) && /\n\s*\n/.test(out)) {
      out = out.replace(/\n\s*\n+/g, '\n');
    }
    // Never let an edit card accidentally drop embedded image placeholders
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

  const insertRecommendedEquation = (rec: FormulaRecommendation) => {
    const newEq: FormulaBlock = {
      id: `eq-rec-${Date.now()}`,
      kind: 'equation',
      display: rec.recommended_mode === 'display',
      number: formulaBlocks.filter((b) => b.kind === 'equation').length + 1,
      label: rec.suggested_label,
      latex: rec.suggested_latex,
    };
    const copy = [...formulaBlocks];
    copy.splice(rec.after_block_index + 1, 0, newEq);
    setFormulaBlocks(copy);
    setFormulaRecs((prev) => prev.filter((r) => r.id !== rec.id));
    onNotify(lang === 'zh' ? '已插入推荐公式，可自由上下调整位置后点「应用排版并同步引用」' : 'Inserted recommended equation');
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
                        onClick={() => setCenterView(item.kind === 'equation' ? 'formula' : 'preview')}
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
                  ['source', t.view_source, FileCode2],
                  ['preview', t.view_preview, Eye],
                  ['formula', t.view_formula, Sigma],
                ] as const
              ).map(([k, lbl, Icon]) => (
                <button key={k} className={`seg-btn ${centerView === k ? 'active' : ''}`} onClick={() => setCenterView(k)}>
                  <Icon size={13.5} /> {lbl}
                </button>
              ))}
            </div>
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
          </div>
        </div>

        {centerView === 'preview' ? (
          <div className="reader-stage-wrap">
            {/* Professional Paper Reader Mode Switcher */}
            <div className="reader-subbar">
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                {hasNativePdf && (
                  <div className="segmented">
                    <button
                      type="button"
                      className={`seg-btn ${previewEngine === 'pdf' ? 'active' : ''}`}
                      onClick={() => setPreviewEngine('pdf')}
                    >
                      <FileText size={13} /> {lang === 'zh' ? '原版 PDF 精读' : 'Original PDF'}
                    </button>
                    <button
                      type="button"
                      className={`seg-btn ${previewEngine === 'typeset' ? 'active' : ''}`}
                      onClick={() => setPreviewEngine('typeset')}
                    >
                      <BookOpen size={13} /> {lang === 'zh' ? '实时排版阅读' : 'Live Typeset'}
                    </button>
                  </div>
                )}
                {(!hasNativePdf || previewEngine === 'typeset') && (
                  <>
                    <div className="segmented">
                      <button type="button" className={`seg-btn ${!twoColumn ? 'active' : ''}`} onClick={() => setTwoColumn(false)}>
                        {lang === 'zh' ? '单栏精读' : '1-Col'}
                      </button>
                      <button type="button" className={`seg-btn ${twoColumn ? 'active' : ''}`} onClick={() => setTwoColumn(true)}>
                        <Columns2 size={13} /> {lang === 'zh' ? '顶刊双栏' : '2-Col'}
                      </button>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 12, color: 'var(--ink-muted)' }}>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setReaderScale((s) => Math.max(85, s - 10))}>
                        A-
                      </button>
                      <span className="mono" style={{ minWidth: 36, textAlign: 'center', fontSize: 11.5 }}>
                        {readerScale}%
                      </span>
                      <button type="button" className="btn btn-ghost btn-sm" onClick={() => setReaderScale((s) => Math.min(130, s + 10))}>
                        A+
                      </button>
                    </div>
                  </>
                )}
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>
                {hasNativePdf && previewEngine === 'pdf'
                  ? lang === 'zh'
                    ? '原版高分渲染 · 字体/分栏/插图/公式 1:1 还原'
                    : 'Pixel-perfect original PDF'
                  : fullPreviewExpanded
                    ? lang === 'zh'
                      ? '已自动展开全部 \\input 章节 · 实时同步源码改动'
                      : 'All \\input sections expanded'
                    : lang === 'zh'
                      ? '学术出版级实时排版 · 点击插图可放大'
                      : 'Publication-grade live preview'}
              </div>
            </div>

            {hasNativePdf && previewEngine === 'pdf' ? (
              <PdfPaperReader
                lang={lang}
                docId={pdfDocId}
                workspaceRoot={!pdfDocId ? workspaceRootDir : undefined}
                rel={!pdfDocId ? effectiveCompiledPdf : undefined}
                onSwitchToTypeset={() => setPreviewEngine('typeset')}
              />
            ) : (
              <div className="paper-scroll reader-desk-bg">
                <article
                  className={`pub-paper-sheet view-fade ${twoColumn ? 'pub-paper-wide' : ''}`}
                  style={{ fontSize: `${(15.2 * readerScale) / 100}px` }}
                >
                  {/* Academic Paper Title & Author Header */}
                  <header className="pub-header">
                    <div className="pub-venue-tag">{venue}</div>
                    <h1 className="pub-title">{title}</h1>
                    {effectiveAuthor && <div className="pub-author">{effectiveAuthor}</div>}
                  </header>

                  {/* Quick Table of Contents Jump Strip */}
                  {(() => {
                    const headings = formulaBlocks.filter((b) => b.kind === 'heading');
                    if (headings.length < 2) return null;
                    return (
                      <nav className="preview-toc" aria-label="Paper sections">
                        {headings.map((h) => {
                          const raw = h.text || '';
                          const clean = raw.replace(/^\\(?:sub)*section\*?\{((?:[^{}]|\{[^{}]*\})*)\}/, '$1').replace(/^#{1,4}\s+/, '');
                          const num = headingNumbers[h.id];
                          return (
                            <button
                              key={h.id}
                              type="button"
                              className="preview-toc-chip"
                              onClick={() => document.getElementById(`sec-${h.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
                            >
                              {num ? `${num} ` : ''}
                              {clean}
                            </button>
                          );
                        })}
                      </nav>
                    );
                  })()}

                  <div className={twoColumn ? 'pub-body pub-two-col' : 'pub-body'}>
                    {formulaBlocks.map((blk, idx) => {
                      const prevKind = idx > 0 ? formulaBlocks[idx - 1].kind : 'heading';
                      if (blk.kind === 'heading') {
                        const raw = blk.text || '';
                        const cleanHead = raw.replace(/^\\(?:sub)*section\*?\{((?:[^{}]|\{[^{}]*\})*)\}/, '$1').replace(/^#{1,4}\s+/, '');
                        const num = headingNumbers[blk.id];
                        const isSubSub = raw.startsWith('\\subsubsection') || raw.startsWith('#### ');
                        const isSub = !isSubSub && (raw.startsWith('\\subsection') || raw.startsWith('### '));
                        if (isSubSub) {
                          return (
                            <h4 key={blk.id} id={`sec-${blk.id}`} className="pub-h4">
                              {num ? `${num} ` : ''}
                              {cleanHead}
                            </h4>
                          );
                        }
                        if (isSub) {
                          return (
                            <h3 key={blk.id} id={`sec-${blk.id}`} className="pub-h3">
                              {num ? `${num} ` : ''}
                              {cleanHead}
                            </h3>
                          );
                        }
                        return (
                          <h2 key={blk.id} id={`sec-${blk.id}`} className="pub-h2">
                            {num ? `${num}. ` : ''}
                            {cleanHead}
                          </h2>
                        );
                      }
                      if (blk.kind === 'equation') {
                        return (
                          <div key={blk.id} className="equation-box">
                            <div style={{ flex: 1, textAlign: 'center', overflowX: 'auto' }}>
                              <MathTex tex={blk.latex || ''} display={true} />
                            </div>
                            {blk.number != null && <span className="equation-num">({blk.number})</span>}
                          </div>
                        );
                      }
                      return (
                        <TypesetParagraph
                          key={blk.id}
                          blockId={blk.id}
                          text={blk.text || ''}
                          hasWorkspace={hasWorkspace}
                          ctx={renderCtx}
                          onPatchWorkspaceFigure={onPatchWorkspaceFigure}
                          firstAfterHeading={prevKind === 'heading'}
                        />
                      );
                    })}
                    {fullPreviewContent && formulaBlocks.length === 0 && (
                      <TypesetParagraph text={fullPreviewContent} hasWorkspace={hasWorkspace} ctx={renderCtx} onPatchWorkspaceFigure={onPatchWorkspaceFigure} />
                    )}

                    {/* Cleanly Rendered References Section from BibTeX */}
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
              </div>
            )}

            {lightbox && <FigureLightbox src={lightbox.src} caption={lightbox.caption} onClose={() => setLightbox(null)} />}
          </div>
        ) : (
        <div className="paper-scroll">
          <div key={centerView} className="paper-sheet view-fade">
            {centerView === 'source' && (
              <>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, marginBottom: 14 }}>
                  <div style={{ fontFamily: 'var(--font-serif)', fontSize: 23, fontWeight: 600, lineHeight: 1.3 }}>{title}</div>
                  {changedFromOriginal && <span className="badge badge-sage">{t.track_active}</span>}
                </div>
                <textarea className="manuscript-editor" value={content} onChange={(e) => onContentChange(e.target.value)} spellCheck={false} rows={32} />
              </>
            )}

            {centerView === 'formula' && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
                  <div>
                    <h2 style={{ margin: 0, fontFamily: 'var(--font-serif)', fontSize: 21 }}>{t.formula_title}</h2>
                    <div style={{ fontSize: 13, color: 'var(--ink-secondary)', marginTop: 2 }}>{t.formula_sub}</div>
                  </div>
                  <button className="btn btn-primary" onClick={commitFormulaLayout}>
                    <CheckCircle2 size={14} /> {t.sync_refs}
                  </button>
                </div>

                {symbolConflicts.length > 0 && (
                  <div className="card" style={{ background: 'var(--amber-soft)', borderColor: 'var(--amber-border)', padding: '10px 14px' }}>
                    <div style={{ fontWeight: 600, fontSize: 13, color: 'var(--amber)', marginBottom: 4 }}>
                      {t.symbol_audit} ({symbolConflicts.length})
                    </div>
                    {symbolConflicts.map((sc, i) => (
                      <div key={i} style={{ fontSize: 13 }}>
                        • <code>{sc.variants.join(' vs ')}</code> — {sc.suggestion}
                      </div>
                    ))}
                  </div>
                )}

                {(() => {
                  let eqSeq = 0;
                  return formulaBlocks.map((blk, idx) => {
                    const recAfter = formulaRecs.find((r) => r.after_block_index === idx);
                    const curEqNum = blk.kind === 'equation' ? ++eqSeq : 0;
                    return (
                      <React.Fragment key={blk.id}>
                        {blk.kind === 'equation' ? (
                          <div className="formula-card">
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                                <span className="badge badge-accent">
                                  Eq. ({curEqNum}) · {blk.display ? t.to_display : t.to_inline}
                                </span>
                                <span style={{ fontFamily: 'var(--font-mono)', fontSize: 12, color: 'var(--ink-muted)' }}>
                                  \label&#123;{blk.label}&#125;
                                </span>
                              </div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                                <button className="btn btn-sm" onClick={() => moveBlock(idx, -1)}>
                                  <ArrowUp size={13} /> {t.move_up}
                                </button>
                                <button className="btn btn-sm" onClick={() => moveBlock(idx, 1)}>
                                  <ArrowDown size={13} /> {t.move_down}
                                </button>
                                <button
                                  className="btn btn-sm"
                                  onClick={() => setFormulaBlocks((prev) => prev.map((b) => (b.id === blk.id ? { ...b, display: !b.display } : b)))}
                                >
                                  {blk.display ? t.to_inline : t.to_display}
                                </button>
                                <button className="btn btn-sm" onClick={() => setEditingEqId(editingEqId === blk.id ? null : blk.id)}>
                                  {editingEqId === blk.id ? t.done : t.edit_tex}
                                </button>
                              </div>
                            </div>

                            <div style={{ textAlign: 'center', padding: '10px 8px', background: 'var(--bg-subtle)', borderRadius: 7, overflowX: 'auto' }}>
                              <MathTex tex={blk.latex || ''} display={true} />
                            </div>

                            {editingEqId === blk.id && (
                              <textarea
                                className="textarea mono"
                                rows={3}
                                style={{ marginTop: 8 }}
                                value={blk.latex || ''}
                                onChange={(e) => setFormulaBlocks((prev) => prev.map((x) => (x.id === blk.id ? { ...x, latex: e.target.value } : x)))}
                              />
                            )}
                          </div>
                        ) : blk.kind === 'heading' ? (
                          <div style={{ fontFamily: 'var(--font-serif)', fontSize: 18, fontWeight: 600, color: 'var(--accent)', marginTop: 8 }}>
                            {(blk.text || '').replace(/^\\(?:sub)*section\*?\{([^}]+)\}/, '$1').replace(/^#+\s+/, '')}
                          </div>
                        ) : (
                          <div style={{ padding: '10px 14px', borderRadius: 8, border: '1px solid var(--border-hairline)', background: 'var(--bg-subtle)', fontFamily: 'var(--font-serif)', fontSize: 15, lineHeight: 1.7, color: 'var(--ink-secondary)' }}>
                            <TypesetParagraph blockId={blk.id} text={blk.text || ''} ctx={renderCtx} />
                          </div>
                        )}

                        {recAfter && (
                          <div className="formula-anchor">
                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                                <Sparkles size={14} color="var(--accent)" />
                                <strong style={{ fontSize: 13, color: 'var(--accent)' }}>{t.rec_anchor}</strong>
                              </div>
                              <button className="btn btn-primary btn-sm" onClick={() => insertRecommendedEquation(recAfter)}>
                                <Plus size={13} /> {t.insert_here}
                              </button>
                            </div>
                            <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)' }}>{recAfter.rationale}</div>
                            <div style={{ background: 'var(--bg-paper)', padding: '6px 10px', borderRadius: 6, border: '1px solid var(--accent-border)', textAlign: 'center', overflowX: 'auto' }}>
                              <MathTex tex={recAfter.suggested_latex} display={false} />
                            </div>
                          </div>
                        )}
                      </React.Fragment>
                    );
                  });
                })()}
              </div>
            )}
          </div>
        </div>
        )}
      </section>

      {/* RIGHT DIFF ACCEPT/REJECT CARDS PANEL (Sentence-by-Sentence Guided Polishing) */}
      {agentOpen && <aside className="right-panel">
        <div className="panel-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
            <Sparkles size={16} color="var(--accent)" />
            <span style={{ fontWeight: 600, fontSize: 14 }}>{lang === 'zh' ? '逐句润色建议卡片' : 'Sentence-by-Sentence Edits'}</span>
          </div>
          <button className="icon-flat-btn" onClick={() => setAgentOpen(false)} title={lang === 'zh' ? '收起' : 'Close'}>
            <X size={14} />
          </button>
        </div>

        {/* Section-by-Section Sentence Polish Bar (prevents chaotic one-shot full-article rewrites!) */}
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
          {polishStatusText && (
            <div style={{ fontSize: 11.5, color: 'var(--accent)', lineHeight: 1.4 }}>{polishStatusText}</div>
          )}
        </div>

        <div className="panel-scroll">
          {!streamText && editCards.length === 0 && (
            <div style={{ textAlign: 'center', padding: '36px 18px', color: 'var(--ink-muted)' }}>
              <BookOpen size={28} style={{ opacity: 0.45, marginBottom: 10 }} />
              <div style={{ fontFamily: 'var(--font-serif)', fontSize: 17, color: 'var(--ink-primary)', marginBottom: 6 }}>{lang === 'zh' ? '逐句把关，不一口气瞎改全文' : 'Review every sentence carefully'}</div>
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
      </aside>}
    </div>
  );
};
