import React, { useEffect, useRef, useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Loader2,
  Minimize2,
  RotateCcw,
  Send,
  Sparkles,
  Square,
  X,
} from 'lucide-react';
import { streamSourceEditAgent } from '../api';
import { Lang } from '../i18n';

export interface SourceSelectionInfo {
  text: string;
  start: number;
  end: number;
  lineStart: number;
  lineEnd: number;
}

interface SourceChangeItem {
  id: string;
  location: string;
  original: string;
  revised: string;
  reason: string;
}

interface LastAppliedRecord {
  prevContent: string;
  summary: string;
  changes: SourceChangeItem[];
  missedCount: number;
  model?: string;
}

interface Props {
  lang: Lang;
  content: string;
  sourceType: string;
  venue: string;
  selection: SourceSelectionInfo | null;
  cursorLine: number;
  onClearSelection: () => void;
  onApplyContent: (nextContent: string) => void;
  onNotify: (msg: string) => void;
}

export const SourceFloatingAgentBar: React.FC<Props> = ({
  lang,
  content,
  sourceType,
  venue,
  selection,
  cursorLine,
  onClearSelection,
  onApplyContent,
  onNotify,
}) => {
  const [collapsed, setCollapsed] = useState(false);
  const [instruction, setInstruction] = useState('');
  const [running, setRunning] = useState(false);
  const [statusText, setStatusText] = useState('');
  const [lastApplied, setLastApplied] = useState<LastAppliedRecord | null>(null);
  const [diffExpanded, setDiffExpanded] = useState(false);
  const [undoStack, setUndoStack] = useState<string[]>([]);
  const abortRef = useRef<AbortController | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCollapsed(false);
        setTimeout(() => inputRef.current?.focus(), 30);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const handleStop = () => {
    abortRef.current?.abort();
    abortRef.current = null;
    setRunning(false);
    setStatusText('');
  };

  const handleSubmit = async () => {
    const q = instruction.trim();
    if (!q || running) return;
    if (!content.trim()) {
      onNotify(lang === 'zh' ? '当前源码为空，请先导入或输入论文内容' : 'Source editor is empty');
      return;
    }

    const prevSnapshot = content;
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    setRunning(true);
    setStatusText(lang === 'zh' ? '正在安排智能体定位源码并生成精准修改…' : 'Dispatching agent to edit source…');
    setDiffExpanded(false);

    try {
      await streamSourceEditAgent(
        {
          content,
          instruction: q,
          source_type: sourceType || 'auto',
          venue,
          selected_text: selection?.text || '',
          selection_start: selection?.start,
          selection_end: selection?.end,
          cursor_line: cursorLine,
        },
        (evt) => {
          if (evt.type === 'tool_start') {
            setStatusText(evt.label || '');
          } else if (evt.type === 'result' && typeof evt.updated_content === 'string') {
            // Option B: Apply immediately into source editor so right-hand live render updates instantly,
            // while surfacing a clear "Keep / One-Click Undo" review strip!
            onApplyContent(evt.updated_content);
            setUndoStack((prev) => [prevSnapshot, ...prev].slice(0, 12));
            setLastApplied({
              prevContent: prevSnapshot,
              summary: evt.summary || (lang === 'zh' ? '已完成源码修改' : 'Applied source edit'),
              changes: Array.isArray(evt.changes) ? evt.changes : [],
              missedCount: Number(evt.missed_count || 0),
              model: evt.model,
            });
            setInstruction('');
            onClearSelection();
          } else if (evt.type === 'need_api_key' || evt.type === 'error') {
            onNotify(evt.message || '智能体修改失败');
          }
        },
        ctrl.signal,
      );
    } catch (e: any) {
      if (e?.name !== 'AbortError') {
        onNotify(e?.message || '智能体调用失败');
      }
    } finally {
      abortRef.current = null;
      setRunning(false);
      setStatusText('');
    }
  };

  const handleUndoLast = () => {
    if (lastApplied) {
      onApplyContent(lastApplied.prevContent);
      setUndoStack((prev) => prev.slice(1));
      setLastApplied(null);
      setDiffExpanded(false);
      onNotify(lang === 'zh' ? '已一键撤销智能体本次修改，右侧预览已还原' : 'Undid agent edit');
      return;
    }
    if (undoStack.length > 0) {
      const [latest, ...rest] = undoStack;
      onApplyContent(latest);
      setUndoStack(rest);
      onNotify(lang === 'zh' ? '已撤销上一次智能体修改' : 'Reverted previous agent edit');
    }
  };

  if (collapsed) {
    return (
      <div className="source-float-collapsed">
        <button
          type="button"
          className="btn btn-primary btn-sm source-float-pill"
          onClick={() => {
            setCollapsed(false);
            setTimeout(() => inputRef.current?.focus(), 30);
          }}
          title={lang === 'zh' ? '展开智能体悬浮改稿条 (Ctrl+K)' : 'Open Agent Edit Bar (Ctrl+K)'}
        >
          <Sparkles size={13.5} /> {lang === 'zh' ? '需要更改什么？(Ctrl+K)' : 'Edit with Agent (Ctrl+K)'}
        </button>
      </div>
    );
  }

  return (
    <div className="source-float-wrap">
      {/* Keep / One-Click Undo Confirmation Banner (Option B) */}
      {lastApplied && !running && (
        <div className="source-float-review view-fade">
          <div className="source-float-review-head">
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0, flex: 1 }}>
              <span className="badge badge-sage" style={{ fontSize: 11, flexShrink: 0 }}>
                ✓ {lang === 'zh' ? `已写入源码 (${lastApplied.changes.length} 处)` : `Applied (${lastApplied.changes.length})`}
              </span>
              <span style={{ fontSize: 12, color: 'var(--ink-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={lastApplied.summary}>
                {lastApplied.summary}
              </span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexShrink: 0 }}>
              {lastApplied.changes.length > 0 && (
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ height: 25, padding: '0 7px', fontSize: 11.5 }}
                  onClick={() => setDiffExpanded((v) => !v)}
                >
                  {diffExpanded ? <ChevronDown size={12.5} /> : <ChevronUp size={12.5} />}
                  {lang === 'zh' ? '改动详情' : 'Diff'}
                </button>
              )}
              <button
                type="button"
                className="btn btn-sm"
                style={{ height: 25, padding: '0 8px', fontSize: 11.5, borderColor: 'var(--vermilion-border)', color: 'var(--vermilion)' }}
                onClick={handleUndoLast}
              >
                <RotateCcw size={12} /> {lang === 'zh' ? '一键撤销' : 'Undo'}
              </button>
              <button
                type="button"
                className="btn btn-sage btn-sm"
                style={{ height: 25, padding: '0 9px', fontSize: 11.5 }}
                onClick={() => {
                  setLastApplied(null);
                  setDiffExpanded(false);
                }}
              >
                <Check size={12.5} /> {lang === 'zh' ? '保留' : 'Keep'}
              </button>
            </div>
          </div>

          {diffExpanded && lastApplied.changes.length > 0 && (
            <div className="source-float-diff-list">
              {lastApplied.changes.map((ch) => (
                <div key={ch.id} className="source-float-diff-item">
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, marginBottom: 4 }}>
                    <span className="badge badge-neutral mono" style={{ fontSize: 10.5 }}>{ch.location}</span>
                    {ch.reason && <span style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{ch.reason}</span>}
                  </div>
                  {ch.original && <div className="diff-del" style={{ fontSize: 11.5 }}>{ch.original.slice(0, 260)}{ch.original.length > 260 ? '…' : ''}</div>}
                  {ch.revised && <div className="diff-ins" style={{ fontSize: 11.5 }}>{ch.revised.slice(0, 260)}{ch.revised.length > 260 ? '…' : ''}</div>}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Live Streaming Progress Strip */}
      {running && (
        <div className="source-float-status view-fade">
          <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
            <Loader2 size={13.5} className="spin" color="var(--accent)" />
            <span style={{ fontSize: 12, color: 'var(--ink-primary)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
              {statusText || (lang === 'zh' ? '智能体正在修改源码…' : 'Agent editing source…')}
            </span>
          </div>
          <button type="button" className="btn btn-ghost btn-sm" style={{ height: 24, padding: '0 7px', color: 'var(--vermilion)' }} onClick={handleStop}>
            <Square size={11} /> {lang === 'zh' ? '停止' : 'Stop'}
          </button>
        </div>
      )}

      {/* Main Floating Command Bar ("需要更改什么？" -> "安排智能体更改") */}
      <div className="source-float-card">
        <div className="source-float-top">
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, fontWeight: 700, color: 'var(--accent)' }}>
              <Sparkles size={12.5} /> {lang === 'zh' ? '需要更改什么？' : 'What would you like to change?'}
            </span>
            {selection ? (
              <span className="badge badge-accent" style={{ fontSize: 10.8, padding: '2px 7px' }}>
                {lang === 'zh'
                  ? `已选中 第 ${selection.lineStart}–${selection.lineEnd} 行 (${selection.text.length} 字)`
                  : `Lines ${selection.lineStart}–${selection.lineEnd} (${selection.text.length} chars)`}
                <button
                  type="button"
                  onClick={onClearSelection}
                  style={{ border: 'none', background: 'transparent', color: 'inherit', cursor: 'pointer', padding: 0, marginLeft: 3, display: 'inline-flex' }}
                  title={lang === 'zh' ? '取消选区限定，改为全文定位' : 'Clear selection scope'}
                >
                  <X size={11} />
                </button>
              </span>
            ) : (
              <span style={{ fontSize: 11, color: 'var(--ink-muted)' }}>
                {lang === 'zh' ? `当前源码 · 第 ${cursorLine} 行附近（划选文本可精准局部改）` : `Full source · near line ${cursorLine}`}
              </span>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
            {!lastApplied && undoStack.length > 0 && (
              <button
                type="button"
                className="btn btn-ghost btn-sm"
                style={{ height: 22, padding: '0 6px', fontSize: 11 }}
                onClick={handleUndoLast}
                title={lang === 'zh' ? '撤销上一次智能体源码修改' : 'Undo last agent edit'}
              >
                <RotateCcw size={11} /> {lang === 'zh' ? `撤销 (${undoStack.length})` : `Undo (${undoStack.length})`}
              </button>
            )}
            <button
              type="button"
              className="icon-flat-btn"
              style={{ width: 22, height: 22 }}
              onClick={() => setCollapsed(true)}
              title={lang === 'zh' ? '收起悬浮条 (Ctrl+K 呼出)' : 'Minimize bar (Ctrl+K)'}
            >
              <Minimize2 size={12} />
            </button>
          </div>
        </div>

        <div className="source-float-input-row">
          <input
            ref={inputRef}
            className="source-float-input"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                handleSubmit();
              }
            }}
            disabled={running}
            placeholder={
              lang === 'zh'
                ? '需要更改什么？（如：精简这段表述、把公式(1)改为 align 双行对齐、补充消融实验分析…）'
                : 'What needs to be changed? (e.g., tighten this paragraph, split Eq. (1) into align...)'
            }
          />
          <button
            type="button"
            className="btn btn-primary btn-sm"
            style={{ height: 32, flexShrink: 0, padding: '0 12px' }}
            onClick={handleSubmit}
            disabled={running || !instruction.trim()}
          >
            {running ? <Loader2 size={13} className="spin" /> : <Send size={13} />}
            {lang === 'zh' ? '安排智能体更改' : 'Apply via Agent'}
          </button>
        </div>
      </div>
    </div>
  );
};
