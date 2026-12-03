import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlignCenter,
  AlignJustify,
  AlignLeft,
  AlignRight,
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  Bold,
  Check,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  Italic,
  Loader2,
  Maximize2,
  Pencil,
  Plus,
  RotateCcw,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api } from '../api';
import { Lang } from '../i18n';
import { PdfVisualPatch } from '../types';

interface PdfPageMeta {
  page: number;
  width: number;
  height: number;
}

interface PdfTocItem {
  level: number;
  title: string;
  page: number;
}

interface PdfPageBlock {
  id: string;
  page: number;
  bbox: [number, number, number, number];
  orig_bbox?: [number, number, number, number];
  text: string;
  orig_text?: string;
  font_family: 'serif' | 'sans' | 'mono' | 'cjk';
  font_size: number;
  line_height: number;
  bold: boolean;
  italic: boolean;
  color: string;
  bg_color: string;
  align: 'left' | 'center' | 'right' | 'justify';
  first_line_indent?: number;
  modified?: boolean;
}

interface Props {
  lang: Lang;
  docId?: string;
  workspaceRoot?: string;
  rel?: string;
  revisedText?: string;
  originalContent?: string;
  pdfPatches?: PdfVisualPatch[];
  onPdfPatchesChange?: (patches: PdfVisualPatch[]) => void;
  jumpPageRequest?: { id: number; page: number } | null;
  onNotify?: (msg: string) => void;
}

interface PageProps {
  page: number;
  width: number;
  height: number;
  staticSrc: string;
  docId?: string;
  renderDpi: number;
  usePatchedPreview: boolean;
  revisedText?: string;
  pdfPatches: PdfVisualPatch[];
  patchVersion: string;
  eager: boolean;
  scalePx: number;
  editMode: boolean;
  pageBlocks: PdfPageBlock[];
  selectedDraft: PdfVisualPatch | null;
  onSelectBlock: (blk: PdfPageBlock) => void;
  onSelectExtra: (patch: PdfVisualPatch) => void;
  onDraftBboxChange: (nextBbox: [number, number, number, number]) => void;
  onVisible: (p: number) => void;
}

const LazyPdfPage: React.FC<PageProps> = ({
  page,
  width,
  height,
  staticSrc,
  docId,
  renderDpi,
  usePatchedPreview,
  revisedText,
  pdfPatches,
  patchVersion,
  eager,
  scalePx,
  editMode,
  pageBlocks,
  selectedDraft,
  onSelectBlock,
  onSelectExtra,
  onDraftBboxChange,
  onVisible,
}) => {
  const holderRef = useRef<HTMLDivElement>(null);
  const [shouldLoad, setShouldLoad] = useState(eager);
  const [loaded, setLoaded] = useState(false);
  const [patchedUrl, setPatchedUrl] = useState<string>('');
  const [dragState, setDragState] = useState<{
    mode: 'move' | 'resize';
    startX: number;
    startY: number;
    origBbox: [number, number, number, number];
  } | null>(null);

  useEffect(() => {
    const el = holderRef.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (entries) => {
        for (const en of entries) {
          if (en.isIntersecting) {
            setShouldLoad(true);
            if (en.intersectionRatio >= 0.35) onVisible(page);
          }
        }
      },
      { rootMargin: '600px 0px', threshold: [0.05, 0.35] },
    );
    io.observe(el);
    return () => io.disconnect();
  }, [page]);

  // Fetch live-patched PNG whenever the user accepted polish edits or applied visual PDF patches
  useEffect(() => {
    if (!shouldLoad || !usePatchedPreview || !docId) {
      setPatchedUrl('');
      return;
    }
    let alive = true;
    let objUrl = '';
    const timer = window.setTimeout(() => {
      api
        .pdfPreviewPageBlob({
          doc_id: docId,
          page,
          dpi: renderDpi,
          revised_text: revisedText,
          pdf_patches: pdfPatches,
        })
        .then((blob) => {
          if (!alive) return;
          objUrl = URL.createObjectURL(blob);
          setPatchedUrl((prev) => {
            if (prev) URL.revokeObjectURL(prev);
            return objUrl;
          });
        })
        .catch(() => {});
    }, 120);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [shouldLoad, usePatchedPreview, docId, page, renderDpi, patchVersion]);

  useEffect(() => {
    return () => {
      if (patchedUrl) URL.revokeObjectURL(patchedUrl);
    };
  }, [patchedUrl]);

  const aspect = height && width ? height / width : 1.294;
  const estHeight = Math.round(scalePx * aspect);
  const ptToPx = width ? scalePx / width : 1;

  // Handle interactive drag-to-move / drag-to-resize in exact PDF point coordinates
  useEffect(() => {
    if (!dragState) return;
    const onMove = (e: MouseEvent) => {
      const dxPt = (e.clientX - dragState.startX) / Math.max(0.1, ptToPx);
      const dyPt = (e.clientY - dragState.startY) / Math.max(0.1, ptToPx);
      const [x0, y0, x1, y1] = dragState.origBbox;
      if (dragState.mode === 'move') {
        const bw = x1 - x0;
        const bh = y1 - y0;
        const nx0 = Math.max(0, Math.min(width - bw, x0 + dxPt));
        const ny0 = Math.max(0, Math.min(height - bh, y0 + dyPt));
        onDraftBboxChange([
          Math.round(nx0 * 10) / 10,
          Math.round(ny0 * 10) / 10,
          Math.round((nx0 + bw) * 10) / 10,
          Math.round((ny0 + bh) * 10) / 10,
        ]);
      } else {
        const nx1 = Math.max(x0 + 24, Math.min(width, x1 + dxPt));
        const ny1 = Math.max(y0 + 14, Math.min(height, y1 + dyPt));
        onDraftBboxChange([
          Math.round(x0 * 10) / 10,
          Math.round(y0 * 10) / 10,
          Math.round(nx1 * 10) / 10,
          Math.round(ny1 * 10) / 10,
        ]);
      }
    };
    const onUp = () => setDragState(null);
    window.addEventListener('mousemove', onMove);
    window.addEventListener('mouseup', onUp);
    return () => {
      window.removeEventListener('mousemove', onMove);
      window.removeEventListener('mouseup', onUp);
    };
  }, [dragState, ptToPx, width, height, onDraftBboxChange]);

  const activeSrc = usePatchedPreview && patchedUrl ? patchedUrl : staticSrc;
  const pageExtraPatches = pdfPatches.filter((p) => !p.block_id && p.page === page);

  return (
    <div
      ref={holderRef}
      id={`pdf-page-${page}`}
      className="pdf-page-sheet"
      style={{ width: scalePx, minHeight: loaded ? undefined : estHeight, position: 'relative' }}
    >
      {shouldLoad ? (
        <img
          src={activeSrc}
          alt={`Page ${page}`}
          className="pdf-page-img"
          style={{ width: '100%', height: 'auto', display: 'block', userSelect: 'none' }}
          onLoad={() => setLoaded(true)}
          draggable={false}
        />
      ) : (
        <div className="pdf-page-placeholder">
          <Loader2 size={18} className="spin" />
          <span>第 {page} 页</span>
        </div>
      )}

      {/* Interactive Micro-Edit Overlay Boxes */}
      {editMode && shouldLoad && (
        <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
          {pageBlocks.map((blk) => {
            const isSel = selectedDraft && selectedDraft.block_id === blk.id && selectedDraft.page === page;
            const bb = isSel ? selectedDraft.bbox : blk.bbox;
            const left = bb[0] * ptToPx;
            const top = bb[1] * ptToPx;
            const w = Math.max(12, (bb[2] - bb[0]) * ptToPx);
            const h = Math.max(10, (bb[3] - bb[1]) * ptToPx);
            return (
              <div
                key={blk.id}
                title={blk.text.slice(0, 90)}
                style={{
                  position: 'absolute',
                  left,
                  top,
                  width: w,
                  height: h,
                  pointerEvents: 'auto',
                  cursor: isSel ? 'move' : 'pointer',
                  border: isSel
                    ? '2px solid var(--accent)'
                    : blk.modified
                      ? '1.5px dashed var(--sage)'
                      : '1px solid rgba(30, 58, 95, 0.22)',
                  background: isSel
                    ? 'rgba(30, 58, 95, 0.10)'
                    : blk.modified
                      ? 'rgba(46, 125, 92, 0.08)'
                      : 'rgba(30, 58, 95, 0.02)',
                  borderRadius: 2,
                  boxSizing: 'border-box',
                }}
                onMouseDown={(e) => {
                  e.stopPropagation();
                  if (isSel) {
                    setDragState({ mode: 'move', startX: e.clientX, startY: e.clientY, origBbox: [...selectedDraft.bbox] as [number, number, number, number] });
                  } else {
                    onSelectBlock(blk);
                  }
                }}
              >
                {isSel && (
                  <div
                    title="拖动调整文本框大小"
                    style={{
                      position: 'absolute',
                      right: -5,
                      bottom: -5,
                      width: 10,
                      height: 10,
                      borderRadius: 2,
                      background: 'var(--accent)',
                      border: '1.5px solid #fff',
                      cursor: 'nwse-resize',
                    }}
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setDragState({ mode: 'resize', startX: e.clientX, startY: e.clientY, origBbox: [...selectedDraft.bbox] as [number, number, number, number] });
                    }}
                  />
                )}
              </div>
            );
          })}

          {/* Newly added custom text boxes on this page */}
          {pageExtraPatches.map((ep) => {
            const isSel = selectedDraft && selectedDraft.id === ep.id;
            const bb = isSel ? selectedDraft.bbox : ep.bbox;
            const left = bb[0] * ptToPx;
            const top = bb[1] * ptToPx;
            const w = Math.max(18, (bb[2] - bb[0]) * ptToPx);
            const h = Math.max(14, (bb[3] - bb[1]) * ptToPx);
            return (
              <div
                key={ep.id}
                style={{
                  position: 'absolute',
                  left,
                  top,
                  width: w,
                  height: h,
                  pointerEvents: 'auto',
                  cursor: isSel ? 'move' : 'pointer',
                  border: isSel ? '2px solid var(--accent)' : '1.5px dashed var(--amber)',
                  background: isSel ? 'rgba(30, 58, 95, 0.12)' : 'rgba(217, 119, 6, 0.08)',
                  borderRadius: 2,
                  boxSizing: 'border-box',
                }}
                onMouseDown={(e) => {
                  e.stopPropagation();
                  if (isSel) {
                    setDragState({ mode: 'move', startX: e.clientX, startY: e.clientY, origBbox: [...selectedDraft.bbox] as [number, number, number, number] });
                  } else {
                    onSelectExtra(ep);
                  }
                }}
              >
                {isSel && (
                  <div
                    title="拖动调整文本框大小"
                    style={{
                      position: 'absolute',
                      right: -5,
                      bottom: -5,
                      width: 10,
                      height: 10,
                      borderRadius: 2,
                      background: 'var(--accent)',
                      border: '1.5px solid #fff',
                      cursor: 'nwse-resize',
                    }}
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setDragState({ mode: 'resize', startX: e.clientX, startY: e.clientY, origBbox: [...selectedDraft.bbox] as [number, number, number, number] });
                    }}
                  />
                )}
              </div>
            );
          })}
        </div>
      )}

      <span className="pdf-page-num">{page}</span>
    </div>
  );
};

export const PdfPaperReader: React.FC<Props> = ({
  lang,
  docId,
  workspaceRoot,
  rel,
  revisedText,
  originalContent,
  pdfPatches = [],
  onPdfPatchesChange,
  jumpPageRequest,
  onNotify,
}) => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [pages, setPages] = useState<PdfPageMeta[]>([]);
  const [toc, setToc] = useState<PdfTocItem[]>([]);
  const [filePath, setFilePath] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [zoomPct, setZoomPct] = useState(100);
  const [fitWidthPx, setFitWidthPx] = useState(780);
  const [editMode, setEditMode] = useState(false);
  const [blocksByPage, setBlocksByPage] = useState<Record<number, PdfPageBlock[]>>({});
  const [selectedDraft, setSelectedDraft] = useState<PdfVisualPatch | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const deskRef = useRef<HTMLDivElement>(null);

  const canMicroEdit = Boolean(docId && onPdfPatchesChange);
  const hasTextDiff = Boolean(
    docId && revisedText !== undefined && originalContent !== undefined && revisedText.trim() !== originalContent.trim(),
  );
  const usePatchedPreview = Boolean(docId && (hasTextDiff || pdfPatches.length > 0));
  const patchVersion = useMemo(
    () => `${refreshTick}:${pdfPatches.length}:${JSON.stringify(pdfPatches).length}:${(revisedText || '').length}:${(revisedText || '').slice(0, 64)}:${(revisedText || '').slice(-64)}`,
    [refreshTick, pdfPatches, revisedText],
  );

  useEffect(() => {
    setLoading(true);
    setError('');
    setCurrentPage(1);
    setEditMode(false);
    setSelectedDraft(null);
    setBlocksByPage({});
    api
      .pdfReaderInfo({ doc_id: docId, workspace_root: workspaceRoot, rel })
      .then((res) => {
        setPages(res.pages || []);
        setToc(res.toc || []);
        setFilePath(res.file_path || '');
      })
      .catch((e) => setError(e.message || '无法加载原版 PDF'))
      .finally(() => setLoading(false));
  }, [docId, workspaceRoot, rel]);

  // Load clickable blocks for current page (and adjacent page) when PDF micro-edit mode is active
  useEffect(() => {
    if (!editMode || !docId) return;
    const toLoad = [currentPage, currentPage + 1].filter((p) => p >= 1 && p <= pages.length);
    for (const pg of toLoad) {
      api
        .pdfReaderBlocks({
          doc_id: docId,
          page: pg,
          revised_text: revisedText,
          pdf_patches: pdfPatches,
        })
        .then((res) => {
          if (res?.ok && Array.isArray(res.blocks)) {
            setBlocksByPage((prev) => ({ ...prev, [pg]: res.blocks }));
          }
        })
        .catch(() => {});
    }
  }, [editMode, docId, currentPage, pages.length, patchVersion]);

  useEffect(() => {
    const el = deskRef.current;
    if (!el) return;
    const measure = () => {
      const w = Math.max(460, Math.min(920, el.clientWidth - 48));
      setFitWidthPx(w);
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const jumpToPage = (p: number) => {
    const target = Math.max(1, Math.min(pages.length || 1, p));
    setCurrentPage(target);
    document.getElementById(`pdf-page-${target}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  useEffect(() => {
    if (!jumpPageRequest || !pages.length) return;
    jumpToPage(jumpPageRequest.page);
  }, [jumpPageRequest?.id]);

  const handleSelectBlock = (blk: PdfPageBlock) => {
    const existing = pdfPatches.find((p) => p.block_id === blk.id);
    if (existing) {
      setSelectedDraft({ ...existing, bbox: [...existing.bbox] as [number, number, number, number] });
      return;
    }
    setSelectedDraft({
      id: `vp-${blk.id}`,
      block_id: blk.id,
      page: blk.page,
      orig_bbox: [...(blk.orig_bbox || blk.bbox)] as [number, number, number, number],
      bbox: [...blk.bbox] as [number, number, number, number],
      text: blk.text,
      orig_text: blk.orig_text || blk.text,
      font_family: blk.font_family || 'serif',
      font_size: blk.font_size || 10.0,
      line_height: blk.line_height || 1.22,
      bold: Boolean(blk.bold),
      italic: Boolean(blk.italic),
      color: blk.color || '#000000',
      bg_color: blk.bg_color || '#FFFFFF',
      align: blk.align || 'left',
      first_line_indent: blk.first_line_indent || 0,
    });
  };

  const handleAddNewTextBox = () => {
    if (!onPdfPatchesChange) return;
    const pgMeta = pages.find((p) => p.page === currentPage) || { width: 595, height: 842 };
    const newBox: PdfVisualPatch = {
      id: `vp-new-${Date.now()}`,
      block_id: null,
      page: currentPage,
      orig_bbox: null,
      bbox: [Math.round(pgMeta.width * 0.14), Math.round(pgMeta.height * 0.18), Math.round(pgMeta.width * 0.56), Math.round(pgMeta.height * 0.25)],
      text: lang === 'zh' ? '在此输入新增文本' : 'New text note',
      font_family: 'serif',
      font_size: 10.5,
      line_height: 1.25,
      bold: false,
      italic: false,
      color: '#000000',
      bg_color: '#FFFFFF',
      align: 'left',
      first_line_indent: 0,
    };
    onPdfPatchesChange([...pdfPatches, newBox]);
    setSelectedDraft(newBox);
    setEditMode(true);
    setRefreshTick((t) => t + 1);
  };

  const commitSelectedDraft = (draftToSave: PdfVisualPatch | null = selectedDraft, silent = false) => {
    if (!draftToSave || !onPdfPatchesChange) return;
    const next = pdfPatches.filter((p) =>
      draftToSave.block_id ? p.block_id !== draftToSave.block_id : p.id !== draftToSave.id,
    );
    next.push(draftToSave);
    onPdfPatchesChange(next);
    setRefreshTick((t) => t + 1);
    if (!silent) {
      onNotify?.(lang === 'zh' ? `已将第 ${draftToSave.page} 页微调应用到原排版 PDF 预览` : `Applied patch on page ${draftToSave.page}`);
    }
  };

  const applyStyleChange = (patch: Partial<PdfVisualPatch>) => {
    if (!selectedDraft) return;
    const nextFs = patch.font_size ?? selectedDraft.font_size;
    const nextLh = patch.line_height ?? selectedDraft.line_height;
    let nextBbox: [number, number, number, number] = [...selectedDraft.bbox] as [number, number, number, number];
    if (patch.font_size !== undefined && nextFs > selectedDraft.font_size) {
      const pgMeta = pages.find((p) => p.page === selectedDraft.page);
      const curH = Math.max(10, nextBbox[3] - nextBbox[1]);
      const ratio = nextFs / Math.max(6, selectedDraft.font_size);
      const targetH = Math.max(curH * ratio, nextFs * nextLh + 6);
      const maxY = pgMeta ? pgMeta.height - 6 : nextBbox[1] + targetH;
      nextBbox = [nextBbox[0], nextBbox[1], nextBbox[2], Math.round(Math.min(maxY, nextBbox[1] + targetH) * 10) / 10];
    }
    const updated: PdfVisualPatch = { ...selectedDraft, ...patch, bbox: nextBbox };
    setSelectedDraft(updated);
    commitSelectedDraft(updated, true);
  };

  const revertSelectedDraft = () => {
    if (!selectedDraft || !onPdfPatchesChange) return;
    const next = pdfPatches.filter((p) =>
      selectedDraft.block_id ? p.block_id !== selectedDraft.block_id : p.id !== selectedDraft.id,
    );
    onPdfPatchesChange(next);
    setSelectedDraft(null);
    setRefreshTick((t) => t + 1);
    onNotify?.(lang === 'zh' ? '已恢复该区域为原版 PDF 外观' : 'Reverted region to original PDF');
  };

  const nudgeDraft = (dx: number, dy: number) => {
    if (!selectedDraft) return;
    const [x0, y0, x1, y1] = selectedDraft.bbox;
    const updated: PdfVisualPatch = {
      ...selectedDraft,
      bbox: [
        Math.round((x0 + dx) * 10) / 10,
        Math.round((y0 + dy) * 10) / 10,
        Math.round((x1 + dx) * 10) / 10,
        Math.round((y1 + dy) * 10) / 10,
      ],
    };
    setSelectedDraft(updated);
    commitSelectedDraft(updated, true);
  };

  const pageWidthPx = Math.round((fitWidthPx * zoomPct) / 100);
  const renderDpi = zoomPct >= 140 ? 220 : 175;

  const buildPageUrl = (page: number) => {
    const qs = new URLSearchParams({ page: String(page), dpi: String(renderDpi) });
    if (docId) qs.set('doc_id', docId);
    if (workspaceRoot) qs.set('workspace_root', workspaceRoot);
    if (rel) qs.set('rel', rel);
    return `/api/pdf-reader/page?${qs.toString()}`;
  };

  if (loading) {
    return (
      <div className="pdf-reader-state">
        <Loader2 size={22} className="spin" />
        <span>{lang === 'zh' ? '正在载入高清原版 PDF 论文…' : 'Loading publication PDF…'}</span>
      </div>
    );
  }

  if (error || !pages.length) {
    return (
      <div className="pdf-reader-state">
        <div style={{ color: 'var(--crimson)', fontWeight: 500 }}>{error || '暂无可渲染页面'}</div>
      </div>
    );
  }

  return (
    <div className="pdf-reader-shell">
      <div className="pdf-reader-bar" style={{ flexWrap: 'wrap', gap: 6 }}>
        <div className="pdf-bar-group">
          <button className="btn btn-ghost btn-sm" onClick={() => jumpToPage(currentPage - 1)} disabled={currentPage <= 1} title="上一页">
            <ChevronLeft size={14} />
          </button>
          <span className="pdf-page-counter">
            <input
              type="number"
              min={1}
              max={pages.length}
              value={currentPage}
              onChange={(e) => {
                const v = Number(e.target.value);
                if (v >= 1 && v <= pages.length) jumpToPage(v);
              }}
              className="pdf-page-input"
            />
            <span>/ {pages.length}</span>
          </span>
          <button className="btn btn-ghost btn-sm" onClick={() => jumpToPage(currentPage + 1)} disabled={currentPage >= pages.length} title="下一页">
            <ChevronRight size={14} />
          </button>
        </div>

        <div className="pdf-bar-group" style={{ flexWrap: 'wrap' }}>
          {canMicroEdit && (
            <>
              <button
                className={`btn btn-sm ${editMode ? 'btn-primary' : ''}`}
                onClick={() => {
                  setEditMode((v) => !v);
                  if (editMode) setSelectedDraft(null);
                }}
                title={lang === 'zh' ? '直接在原版 PDF 页面上点选段落微调文字、字号、行距、颜色与位置（PDF 进 → 原排版 PDF 出）' : 'Micro-edit text, font, size & position directly on the PDF'}
              >
                <Pencil size={13} /> {editMode ? (lang === 'zh' ? '退出 PDF 微调' : 'Exit PDF Edit') : (lang === 'zh' ? 'PDF 原位微调' : 'Fine-Tune PDF')}
              </button>
              {editMode && (
                <button className="btn btn-sm" onClick={handleAddNewTextBox} title={lang === 'zh' ? '在当前页新增一个可拖动文本框' : 'Add text box on current page'}>
                  <Plus size={13} /> {lang === 'zh' ? '新增文本框' : 'Add Box'}
                </button>
              )}
              {pdfPatches.length > 0 && (
                <>
                  <span className="badge badge-sage" style={{ fontSize: 11 }}>
                    {lang === 'zh' ? `已微调 ${pdfPatches.length} 处` : `${pdfPatches.length} patches`}
                  </span>
                  <button
                    className="btn btn-ghost btn-sm"
                    title={lang === 'zh' ? '清空全部 PDF 视觉微调，恢复原版 PDF' : 'Clear all visual PDF patches'}
                    onClick={() => {
                      onPdfPatchesChange?.([]);
                      setSelectedDraft(null);
                      setRefreshTick((t) => t + 1);
                      onNotify?.(lang === 'zh' ? '已重置全部 PDF 微调' : 'Reset all PDF patches');
                    }}
                  >
                    <RotateCcw size={12.5} />
                  </button>
                </>
              )}
            </>
          )}
          <button className="btn btn-ghost btn-sm" onClick={() => setZoomPct((z) => Math.max(70, z - 15))} title="缩小">
            <ZoomOut size={14} />
          </button>
          <span className="pdf-zoom-val">{zoomPct}%</span>
          <button className="btn btn-ghost btn-sm" onClick={() => setZoomPct((z) => Math.min(180, z + 15))} title="放大">
            <ZoomIn size={14} />
          </button>
          <button className="btn btn-ghost btn-sm" onClick={() => setZoomPct(100)} title="适应宽度">
            <Maximize2 size={13} /> {lang === 'zh' ? '适宽' : 'Fit'}
          </button>
          {filePath && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => api.revealPath(filePath)}
              title={lang === 'zh' ? '在文件资源管理器中定位原 PDF' : 'Reveal PDF in Explorer'}
            >
              <ExternalLink size={13} />
            </button>
          )}
        </div>
      </div>

      {/* Docked Interactive PDF Visual Fine-Tuning Bar */}
      {editMode && (
        <div
          style={{
            padding: '9px 12px',
            borderBottom: '1px solid var(--border-hairline)',
            background: 'var(--bg-subtle)',
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
          }}
        >
          {!selectedDraft ? (
            <div style={{ fontSize: 12, color: 'var(--ink-secondary)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 6 }}>
              <span>
                {lang === 'zh'
                  ? '点击下方 PDF 页面中的任意段落/标题框即可原地修改文字、字号、行距、字体与拖动微调位置；未修改区域 100% 保持原版 PDF 像素。'
                  : 'Click any text block on the PDF below to edit wording, font, size, color, or drag/resize its box. Untouched regions stay 100% original.'}
              </span>
              {hasTextDiff && (
                <span className="badge badge-accent">{lang === 'zh' ? '已自动同步润色改动到原版 PDF（点绿虚线框可微调）' : 'Polished text synced live (click green boxes to adjust)'}</span>
              )}
            </div>
          ) : (
            <>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <span className="badge badge-accent">
                  {lang === 'zh' ? `第 ${selectedDraft.page} 页` : `Page ${selectedDraft.page}`}
                </span>
                <select
                  className="select"
                  style={{ width: 112, height: 28, fontSize: 11.5, padding: '0 6px' }}
                  value={selectedDraft.font_family}
                  onChange={(e) => applyStyleChange({ font_family: e.target.value as any })}
                >
                  <option value="serif">Times 衬线</option>
                  <option value="sans">Arial 无衬线</option>
                  <option value="cjk">宋体 中文</option>
                  <option value="mono">Courier 等宽</option>
                </select>
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}>
                  <button className="btn btn-sm" style={{ height: 28, padding: '0 6px' }} onClick={() => applyStyleChange({ font_size: Math.max(5.5, Math.round((selectedDraft.font_size - 0.5) * 10) / 10) })}>
                    A-
                  </button>
                  <input
                    type="number"
                    step={0.5}
                    min={5.5}
                    max={48}
                    value={selectedDraft.font_size}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      if (Number.isFinite(val) && val >= 5.5 && val <= 48) {
                        applyStyleChange({ font_size: Math.round(val * 10) / 10 });
                      }
                    }}
                    title={lang === 'zh' ? '直接输入字号 (pt)' : 'Font size (pt)'}
                    className="mono"
                    style={{ width: 52, height: 28, fontSize: 11.5, textAlign: 'center', padding: '0 4px', border: '1px solid var(--border-subtle)', borderRadius: 5, background: 'var(--bg-paper)', color: 'var(--ink-primary)' }}
                  />
                  <button className="btn btn-sm" style={{ height: 28, padding: '0 6px' }} onClick={() => applyStyleChange({ font_size: Math.min(48, Math.round((selectedDraft.font_size + 0.5) * 10) / 10) })}>
                    A+
                  </button>
                </div>
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, color: 'var(--ink-secondary)' }}>
                  {lang === 'zh' ? '行距' : 'LH'}
                  <input
                    type="number"
                    step={0.05}
                    min={1.0}
                    max={2.0}
                    value={selectedDraft.line_height}
                    onChange={(e) => applyStyleChange({ line_height: Math.max(1.0, Math.min(2.0, Number(e.target.value) || 1.2)) })}
                    style={{ width: 52, height: 28, fontSize: 11.5, padding: '0 5px', border: '1px solid var(--border-subtle)', borderRadius: 5, background: 'var(--bg-paper)', color: 'var(--ink-primary)' }}
                  />
                </label>
                <button
                  className={`btn btn-sm ${selectedDraft.bold ? 'btn-primary' : ''}`}
                  style={{ height: 28, padding: '0 7px' }}
                  title="粗体"
                  onClick={() => applyStyleChange({ bold: !selectedDraft.bold })}
                >
                  <Bold size={12.5} />
                </button>
                <button
                  className={`btn btn-sm ${selectedDraft.italic ? 'btn-primary' : ''}`}
                  style={{ height: 28, padding: '0 7px' }}
                  title="斜体"
                  onClick={() => applyStyleChange({ italic: !selectedDraft.italic })}
                >
                  <Italic size={12.5} />
                </button>
                <div className="segmented" style={{ height: 28 }}>
                  {(
                    [
                      ['left', AlignLeft],
                      ['center', AlignCenter],
                      ['right', AlignRight],
                      ['justify', AlignJustify],
                    ] as const
                  ).map(([al, Icon]) => (
                    <button
                      key={al}
                      type="button"
                      className={`seg-btn ${selectedDraft.align === al ? 'active' : ''}`}
                      style={{ padding: '0 6px' }}
                      onClick={() => applyStyleChange({ align: al })}
                    >
                      <Icon size={12} />
                    </button>
                  ))}
                </div>
                <input
                  type="color"
                  value={selectedDraft.color || '#000000'}
                  onChange={(e) => applyStyleChange({ color: e.target.value })}
                  title={lang === 'zh' ? '文字颜色' : 'Text color'}
                  style={{ width: 26, height: 26, padding: 1, border: '1px solid var(--border-subtle)', borderRadius: 5, cursor: 'pointer' }}
                />
                <select
                  className="select"
                  style={{ width: 82, height: 28, fontSize: 11.5, padding: '0 6px' }}
                  value={selectedDraft.bg_color === 'transparent' ? 'transparent' : selectedDraft.bg_color === '#FFFFFF' ? '#FFFFFF' : 'orig'}
                  onChange={(e) => {
                    const v = e.target.value;
                    applyStyleChange({ bg_color: v === 'orig' ? (selectedDraft.bg_color || '#FFFFFF') : v });
                  }}
                  title={lang === 'zh' ? '覆盖底色' : 'Background fill'}
                >
                  <option value="#FFFFFF">白底覆盖</option>
                  <option value="orig">原样底色</option>
                  <option value="transparent">透明背景</option>
                </select>
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }} title={lang === 'zh' ? '1pt 精细位置微调（也可直接在 PDF 上拖动蓝框）' : '1pt fine position nudge'}>
                  <button className="btn btn-ghost btn-sm" style={{ height: 26, padding: '0 4px' }} onClick={() => nudgeDraft(-1, 0)}><ArrowLeft size={12} /></button>
                  <button className="btn btn-ghost btn-sm" style={{ height: 26, padding: '0 4px' }} onClick={() => nudgeDraft(0, -1)}><ArrowUp size={12} /></button>
                  <button className="btn btn-ghost btn-sm" style={{ height: 26, padding: '0 4px' }} onClick={() => nudgeDraft(0, 1)}><ArrowDown size={12} /></button>
                  <button className="btn btn-ghost btn-sm" style={{ height: 26, padding: '0 4px' }} onClick={() => nudgeDraft(1, 0)}><ArrowRight size={12} /></button>
                </div>
                <div style={{ marginLeft: 'auto', display: 'flex', gap: 5 }}>
                  <button className="btn btn-sage btn-sm" style={{ height: 28 }} onClick={() => commitSelectedDraft(selectedDraft)}>
                    <Check size={13} /> {lang === 'zh' ? '应用到 PDF' : 'Apply'}
                  </button>
                  <button className="btn btn-ghost btn-sm" style={{ height: 28 }} onClick={revertSelectedDraft} title={lang === 'zh' ? '撤销此框微调，恢复原版 PDF' : 'Revert this box'}>
                    <Trash2 size={12.5} /> {lang === 'zh' ? '恢复' : 'Revert'}
                  </button>
                  <button className="btn btn-ghost btn-sm" style={{ height: 28, padding: '0 5px' }} onClick={() => setSelectedDraft(null)}>
                    <X size={13} />
                  </button>
                </div>
              </div>
              <textarea
                className="textarea"
                rows={3}
                style={{ fontSize: 12.5, lineHeight: 1.5, padding: '6px 9px' }}
                value={selectedDraft.text}
                onChange={(e) => setSelectedDraft({ ...selectedDraft, text: e.target.value })}
                placeholder={lang === 'zh' ? '在此直接修改该 PDF 区域的文字（留空点应用可抹除该段文字，保留附近插图与线条）…' : 'Edit text for this PDF box…'}
              />
            </>
          )}
        </div>
      )}

      {toc.length > 0 && (
        <div className="pdf-toc-strip">
          {toc.slice(0, 16).map((item, idx) => (
            <button key={idx} type="button" className="preview-toc-chip" onClick={() => jumpToPage(item.page)}>
              {item.title}
              <span style={{ opacity: 0.55, marginLeft: 4 }}>p.{item.page}</span>
            </button>
          ))}
        </div>
      )}

      <div ref={deskRef} className="pdf-reader-desk">
        <div className="pdf-pages-col">
          {pages.map((pg) => (
            <LazyPdfPage
              key={pg.page}
              page={pg.page}
              width={pg.width}
              height={pg.height}
              staticSrc={buildPageUrl(pg.page)}
              docId={docId}
              renderDpi={renderDpi}
              usePatchedPreview={usePatchedPreview}
              revisedText={revisedText}
              pdfPatches={pdfPatches}
              patchVersion={patchVersion}
              eager={pg.page <= 3}
              scalePx={pageWidthPx}
              editMode={editMode}
              pageBlocks={blocksByPage[pg.page] || []}
              selectedDraft={selectedDraft}
              onSelectBlock={handleSelectBlock}
              onSelectExtra={(ep) => setSelectedDraft({ ...ep, bbox: [...ep.bbox] as [number, number, number, number] })}
              onDraftBboxChange={(nb) => setSelectedDraft((cur) => (cur ? { ...cur, bbox: nb } : cur))}
              onVisible={setCurrentPage}
            />
          ))}
        </div>
      </div>
    </div>
  );
};
