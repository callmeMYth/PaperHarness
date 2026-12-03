import React, { useEffect, useRef, useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileText,
  Loader2,
  Maximize2,
  RefreshCw,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api } from '../api';
import { Lang } from '../i18n';
import { TypesetParagraph } from './MathTex';

interface WordPageMeta {
  page: number;
  width: number;
  height: number;
}

interface WordTocItem {
  level: number;
  title: string;
  page: number;
}

interface Props {
  lang: Lang;
  docId: string;
  title: string;
  revisedText?: string;
  originalContent?: string;
  jumpSectionRequest?: { id: number; section: string } | null;
  onNotify?: (msg: string) => void;
}

const LazyWordPage: React.FC<{
  page: number;
  width: number;
  height: number;
  src: string;
  eager: boolean;
  scalePx: number;
  onVisible: (p: number) => void;
}> = ({ page, width, height, src, eager, scalePx, onVisible }) => {
  const holderRef = useRef<HTMLDivElement>(null);
  const [shouldLoad, setShouldLoad] = useState(eager);
  const [loaded, setLoaded] = useState(false);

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

  const aspect = height && width ? height / width : 1.414;
  const estHeight = Math.round(scalePx * aspect);

  return (
    <div
      ref={holderRef}
      id={`word-page-${page}`}
      className="pdf-page-sheet"
      style={{ width: scalePx, minHeight: loaded ? undefined : estHeight, position: 'relative' }}
    >
      {shouldLoad ? (
        <img
          src={src}
          alt={`Word Page ${page}`}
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
      <span className="pdf-page-num">{page}</span>
    </div>
  );
};

export const WordPaperReader: React.FC<Props> = ({
  lang,
  docId,
  title,
  revisedText,
  originalContent,
  jumpSectionRequest,
  onNotify,
}) => {
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const [mode, setMode] = useState<'pdf_pages' | 'ooxml_fallback'>('pdf_pages');
  const [previewKey, setPreviewKey] = useState('orig');
  const [converter, setConverter] = useState('');
  const [pages, setPages] = useState<WordPageMeta[]>([]);
  const [toc, setToc] = useState<WordTocItem[]>([]);
  const [filePath, setFilePath] = useState('');
  const [fallbackData, setFallbackData] = useState<any>(null);
  const [renderedTextSig, setRenderedTextSig] = useState<string>('');

  const [currentPage, setCurrentPage] = useState(1);
  const [zoomPct, setZoomPct] = useState(100);
  const [fitWidthPx, setFitWidthPx] = useState(780);
  const deskRef = useRef<HTMLDivElement>(null);

  const curTextSig = `${(revisedText || '').length}:${(revisedText || '').slice(0, 48)}:${(revisedText || '').slice(-48)}`;
  const isDirty = Boolean(
    revisedText !== undefined &&
      originalContent !== undefined &&
      revisedText.trim() !== originalContent.trim() &&
      renderedTextSig !== curTextSig,
  );

  const loadWordInfo = async (forceRefresh = false, useRevised = false) => {
    if (forceRefresh) setRefreshing(true);
    else setLoading(true);
    setError('');
    try {
      const sendRevised =
        useRevised ||
        (revisedText !== undefined && originalContent !== undefined && revisedText.trim() !== originalContent.trim())
          ? revisedText
          : undefined;
      const res = await api.wordReaderInfo({
        doc_id: docId,
        title,
        revised_text: sendRevised,
        force_refresh: forceRefresh,
      });
      setMode(res.mode === 'ooxml_fallback' ? 'ooxml_fallback' : 'pdf_pages');
      setPreviewKey(res.preview_key || 'orig');
      setConverter(res.converter || '');
      setPages(res.pages || []);
      setToc(res.toc || []);
      setFilePath(res.file_path || '');
      setFallbackData(res.mode === 'ooxml_fallback' ? res : null);
      setRenderedTextSig(curTextSig);
      if (!forceRefresh) setCurrentPage(1);
      if (forceRefresh) {
        onNotify?.(lang === 'zh' ? '已同步最新修改并重新渲染 Word 整篇分页视图' : 'Refreshed Word paginated view');
      }
    } catch (e: any) {
      setError(e.message || '无法加载原版 Word 精读视图');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    loadWordInfo(false, false);
  }, [docId]);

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
  }, [mode, loading]);

  const jumpToPage = (p: number) => {
    const target = Math.max(1, Math.min(pages.length || 1, p));
    setCurrentPage(target);
    document.getElementById(`word-page-${target}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  useEffect(() => {
    if (!jumpSectionRequest?.section) return;
    const q = jumpSectionRequest.section.trim().toLowerCase();
    if (!q) return;
    if (mode === 'pdf_pages' && toc.length > 0) {
      const hit = toc.find((it) => it.title.toLowerCase().includes(q) || q.includes(it.title.toLowerCase()));
      if (hit) jumpToPage(hit.page);
    } else if (mode === 'ooxml_fallback' && fallbackData?.headings?.length) {
      const hit = fallbackData.headings.find(
        (h: any) => String(h.title || '').toLowerCase().includes(q) || q.includes(String(h.title || '').toLowerCase()),
      );
      if (hit) document.getElementById(`word-blk-${hit.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [jumpSectionRequest?.id]);

  const pageWidthPx = Math.round((fitWidthPx * zoomPct) / 100);
  const renderDpi = zoomPct >= 140 ? 220 : 175;
  const buildPageUrl = (page: number) => {
    const qs = new URLSearchParams({
      doc_id: docId,
      preview_key: previewKey,
      page: String(page),
      dpi: String(renderDpi),
    });
    return `/api/word-reader/page?${qs.toString()}`;
  };

  if (loading) {
    return (
      <div className="pdf-reader-state">
        <Loader2 size={22} className="spin" />
        <span>
          {lang === 'zh'
            ? '正在按原版 Word 排版渲染整篇分页视图（首次载入约需 2–4 秒，后续秒开）…'
            : 'Rendering pixel-faithful Word pagination…'}
        </span>
      </div>
    );
  }

  if (error) {
    return (
      <div className="pdf-reader-state">
        <div style={{ color: 'var(--vermilion)', fontWeight: 500 }}>{error}</div>
        <button className="btn btn-sm btn-primary" onClick={() => loadWordInfo(true, true)}>
          <RefreshCw size={13} /> {lang === 'zh' ? '重试加载' : 'Retry'}
        </button>
      </div>
    );
  }

  return (
    <div className="pdf-reader-shell">
      <div className="pdf-reader-bar" style={{ flexWrap: 'wrap', gap: 6 }}>
        <div className="pdf-bar-group">
          <span className="badge badge-accent" style={{ fontSize: 11.2 }}>
            <FileText size={11.5} /> {lang === 'zh' ? 'Word 精读' : 'Word Reader'}
          </span>
          {mode === 'pdf_pages' && pages.length > 0 && (
            <>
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
            </>
          )}
          {mode === 'ooxml_fallback' && (
            <span className="badge badge-neutral" style={{ fontSize: 11 }}>
              {lang === 'zh' ? '轻量 Word 分页视图（未检测到 Office/WPS）' : 'Lightweight OOXML View'}
            </span>
          )}
          {mode === 'pdf_pages' && converter && converter !== 'cached' && (
            <span style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
              {converter === 'word_com' ? '1:1 Word 原生分页' : converter === 'wps_com' ? 'WPS 原生分页' : 'LibreOffice 原生分页'}
            </span>
          )}
        </div>

        <div className="pdf-bar-group" style={{ flexWrap: 'wrap' }}>
          {isDirty && (
            <button
              className="btn btn-primary btn-sm"
              onClick={() => loadWordInfo(true, true)}
              disabled={refreshing}
              title={lang === 'zh' ? '源码或润色已有新改动，点击同步刷新 Word 整篇排版视图' : 'Sync latest edits into Word view'}
            >
              {refreshing ? <Loader2 size={13} className="spin" /> : <RefreshCw size={13} />}
              {lang === 'zh' ? '同步最新修改' : 'Sync Edits'}
            </button>
          )}
          {!isDirty && (
            <button
              className="btn btn-ghost btn-sm"
              onClick={() => loadWordInfo(true, true)}
              disabled={refreshing}
              title={lang === 'zh' ? '重新渲染原版 Word 分页视图' : 'Refresh Word layout'}
            >
              {refreshing ? <Loader2 size={13} className="spin" /> : <RefreshCw size={13} />}
              {lang === 'zh' ? '刷新视图' : 'Refresh'}
            </button>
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
              title={lang === 'zh' ? '在文件资源管理器中定位原 Word 文件' : 'Reveal .docx in Explorer'}
            >
              <ExternalLink size={13} />
            </button>
          )}
        </div>
      </div>

      {mode === 'pdf_pages' && toc.length > 0 && (
        <div className="pdf-toc-strip">
          {toc.slice(0, 18).map((item, idx) => (
            <button key={idx} type="button" className="preview-toc-chip" onClick={() => jumpToPage(item.page)}>
              {item.title}
              <span style={{ opacity: 0.55, marginLeft: 4 }}>p.{item.page}</span>
            </button>
          ))}
        </div>
      )}

      {mode === 'ooxml_fallback' && fallbackData?.headings?.length > 0 && (
        <div className="pdf-toc-strip">
          {fallbackData.headings.slice(0, 18).map((h: any) => (
            <button
              key={h.id}
              type="button"
              className="preview-toc-chip"
              onClick={() => document.getElementById(`word-blk-${h.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            >
              {h.title}
            </button>
          ))}
        </div>
      )}

      <div ref={deskRef} className="pdf-reader-desk">
        {mode === 'pdf_pages' ? (
          <div className="pdf-pages-col">
            {pages.map((pg) => (
              <LazyWordPage
                key={`${previewKey}-${pg.page}`}
                page={pg.page}
                width={pg.width}
                height={pg.height}
                src={buildPageUrl(pg.page)}
                eager={pg.page <= 3}
                scalePx={pageWidthPx}
                onVisible={setCurrentPage}
              />
            ))}
          </div>
        ) : (
          <div className="pdf-pages-col">
            <article
              className="word-fallback-sheet"
              style={{
                width: pageWidthPx,
                columnCount: fallbackData?.page_setup?.columns > 1 ? fallbackData.page_setup.columns : undefined,
                columnGap: fallbackData?.page_setup?.columns > 1 ? 26 : undefined,
              }}
            >
              {(fallbackData?.blocks || []).map((blk: any) => {
                if (blk.kind === 'page_break') {
                  return <hr key={blk.id} className="word-page-break-rule" />;
                }
                if (blk.kind === 'title') {
                  return (
                    <h1 key={blk.id} id={`word-blk-${blk.id}`} className="pub-title" style={{ textAlign: blk.align || 'center', marginBottom: 16 }}>
                      {blk.text}
                    </h1>
                  );
                }
                if (blk.kind === 'heading') {
                  const Tag = blk.level === 1 ? 'h2' : blk.level === 2 ? 'h3' : 'h4';
                  const cls = blk.level === 1 ? 'pub-h2' : blk.level === 2 ? 'pub-h3' : 'pub-h4';
                  return (
                    <Tag key={blk.id} id={`word-blk-${blk.id}`} className={cls} style={{ textAlign: blk.align || 'left' }}>
                      {blk.text}
                    </Tag>
                  );
                }
                if (blk.kind === 'image') {
                  return (
                    <div key={blk.id} style={{ textAlign: 'center', margin: '14px 0' }}>
                      <img src={blk.url} alt="Word Figure" style={{ maxWidth: '100%', height: 'auto', borderRadius: 4 }} />
                    </div>
                  );
                }
                if (blk.kind === 'table' && Array.isArray(blk.rows)) {
                  return (
                    <div key={blk.id} className="typeset-table-wrap">
                      <table className="typeset-table">
                        <thead>
                          <tr>
                            {(blk.rows[0] || []).map((c: string, ci: number) => (
                              <th key={ci}>{c}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {blk.rows.slice(1).map((r: string[], ri: number) => (
                            <tr key={ri}>
                              {r.map((c: string, ci: number) => (
                                <td key={ci}>{c}</td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  );
                }
                return (
                  <div key={blk.id} style={{ textAlign: blk.align || 'justify' }}>
                    <TypesetParagraph blockId={blk.id} text={blk.text || ''} />
                  </div>
                );
              })}
            </article>
          </div>
        )}
      </div>
    </div>
  );
};
