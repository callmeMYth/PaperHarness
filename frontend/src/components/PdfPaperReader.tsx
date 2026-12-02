import React, { useEffect, useRef, useState } from 'react';
import { ChevronLeft, ChevronRight, ExternalLink, Loader2, Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import { api } from '../api';
import { Lang } from '../i18n';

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

interface Props {
  lang: Lang;
  docId?: string;
  workspaceRoot?: string;
  rel?: string;
  onSwitchToTypeset?: () => void;
}

const LazyPdfPage: React.FC<{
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

  const aspect = height && width ? height / width : 1.294;
  const estHeight = Math.round(scalePx * aspect);

  return (
    <div
      ref={holderRef}
      id={`pdf-page-${page}`}
      className="pdf-page-sheet"
      style={{ width: scalePx, minHeight: loaded ? undefined : estHeight }}
    >
      {shouldLoad ? (
        <img
          src={src}
          alt={`Page ${page}`}
          className="pdf-page-img"
          style={{ width: '100%', height: 'auto', display: 'block' }}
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

export const PdfPaperReader: React.FC<Props> = ({ lang, docId, workspaceRoot, rel, onSwitchToTypeset }) => {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [pages, setPages] = useState<PdfPageMeta[]>([]);
  const [toc, setToc] = useState<PdfTocItem[]>([]);
  const [filePath, setFilePath] = useState('');
  const [currentPage, setCurrentPage] = useState(1);
  const [zoomPct, setZoomPct] = useState(100);
  const [fitWidthPx, setFitWidthPx] = useState(780);
  const deskRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setLoading(true);
    setError('');
    setCurrentPage(1);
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
        {onSwitchToTypeset && (
          <button className="btn btn-sm btn-primary" onClick={onSwitchToTypeset}>
            {lang === 'zh' ? '切换为实时排版预览' : 'Switch to Live Typeset Preview'}
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="pdf-reader-shell">
      <div className="pdf-reader-bar">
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

        <div className="pdf-bar-group">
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
              src={buildPageUrl(pg.page)}
              eager={pg.page <= 3}
              scalePx={pageWidthPx}
              onVisible={setCurrentPage}
            />
          ))}
        </div>
      </div>
    </div>
  );
};
