import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeftRight,
  ArrowUp,
  ArrowUpRight,
  AtSign,
  Brain,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Copy,
  FileText,
  FileUp,
  FolderOpen,
  ImagePlus,
  KeyRound,
  Loader2,
  PanelLeft,
  Presentation,
  Sparkles,
  Square,
  SquarePen,
  X,
} from 'lucide-react';
import { downloadBlob, streamOmniChat } from '../api';
import { Lang } from '../i18n';
import { DiagramBlueprint, PaperProject, StudioId } from '../types';
import { ChatMarkdown } from './MathTex';

export interface ToolRunItem {
  tool: string;
  label?: string;
  summary?: string;
  done: boolean;
  error?: boolean;
  preview_svg?: string;
  preview_png_b64?: string;
  code_snippet?: string;
  blueprint?: DiagramBlueprint;
  target_studio?: StudioId;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  thinking?: string;
  thinkingStartedAt?: number;
  thinkingDurationMs?: number;
  thinkingDone?: boolean;
  citedPapers?: Array<{ id: string; name: string; kind: string }>;
  images?: string[];
  tools?: ToolRunItem[];
  needApiKey?: string;
  meta?: string;
}

export interface AgentTodoItem {
  id: string;
  label: string;
  status: 'running' | 'done' | 'error';
  studio?: StudioId;
}

export interface SessionArtifact {
  id: string;
  kind: 'diagram' | 'chart' | 'table' | 'manuscript' | 'patcher' | 'citation';
  title: string;
  studio: StudioId;
  createdAt: string;
  blueprint?: DiagramBlueprint;
  preview_png_b64?: string;
  code_snippet?: string;
}

interface Props {
  lang: Lang;
  sessionId: string;
  sessionTitle: string;
  messages: ChatMessage[];
  projects: PaperProject[];
  activeProjectId: string;
  isStreaming: boolean;
  runningCount: number;
  sidebarOpen: boolean;
  workspaceOpen: boolean;
  workspaceContext: {
    studio: StudioId;
    source_type?: string;
    title: string;
    venue: string;
    manuscript: string;
    bibtex: string;
    latex_workspace?: { root_dir: string; active_file: string; tex_files: string[]; figures: string[] } | null;
  };
  externalAttachImage?: { id: number; dataUrl: string } | null;
  externalMentionProject?: { id: number; projectId: string } | null;
  onSelectProject: (projectId: string) => void;
  onMessagesChange: (sessionId: string, updater: (prev: ChatMessage[]) => ChatMessage[]) => void;
  onStreamingChange: (sessionId: string, running: boolean, ctrl?: AbortController) => void;
  onAbortSession: (sessionId: string) => void;
  onToggleSidebar: () => void;
  onToggleWorkspace: () => void;
  onNewChat: () => void;
  onImportDocFiles: (files: File[]) => void;
  onPickImportDoc?: () => void;
  onOpenModelHub: () => void;
  onUiAction: (evt: any, sessionId: string) => void;
  onJumpStudio: (studio: StudioId) => void;
  onTodoUpdate?: (sessionId: string, updater: (prev: AgentTodoItem[]) => AgentTodoItem[]) => void;
  onArtifactAdd?: (sessionId: string, art: SessionArtifact) => void;
  onNotify: (msg: string) => void;
}

const TOOL_LABELS: Record<string, string> = {
  draw_diagram: '顶刊流程图引擎',
  refine_diagram: '流程图风格与图示微调',
  draw_chart: '智能数据绘图 (600 DPI)',
  build_table: '顶刊三线表',
  edit_manuscript: '论文润色与双步翻译引擎',
  optimize_formulas: '公式排版与符号一致',
  patch_figure_text: '安全改图文字',
  verify_citations: '引用防幻觉核验',
  web_search: '联网学术检索',
  lookup_term: '多模态术语联网查证',
  save_memory: '长期科研记忆',
  switch_studio: '切换工作台',
};

function readImageAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ''));
    reader.onerror = () => reject(new Error('图片读取失败'));
    reader.readAsDataURL(file);
  });
}

export const ConversationPane: React.FC<Props> = ({
  lang,
  sessionId,
  sessionTitle,
  messages,
  projects,
  activeProjectId,
  isStreaming,
  runningCount,
  sidebarOpen,
  workspaceOpen,
  workspaceContext,
  externalAttachImage,
  externalMentionProject,
  onSelectProject,
  onMessagesChange,
  onStreamingChange,
  onAbortSession,
  onToggleSidebar,
  onToggleWorkspace,
  onNewChat,
  onImportDocFiles,
  onPickImportDoc,
  onOpenModelHub,
  onUiAction,
  onJumpStudio,
  onTodoUpdate,
  onArtifactAdd,
  onNotify,
}) => {
  const [input, setInput] = useState('');
  const [pendingImages, setPendingImages] = useState<string[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const [showQuickBar, setShowQuickBar] = useState(true);
  const [enableThinking, setEnableThinking] = useState(true);
  const [collapsedThinking, setCollapsedThinking] = useState<Record<string, boolean>>({});
  const [referencedIds, setReferencedIds] = useState<string[]>([]);
  const [mentionOpen, setMentionOpen] = useState(false);
  const [mentionQuery, setMentionQuery] = useState('');
  const [mentionIdx, setMentionIdx] = useState(0);
  const [nowTick, setNowTick] = useState(() => Date.now());

  const draftsRef = useRef<Record<string, string>>({});
  const prevSidRef = useRef<string>(sessionId);
  const imgInputRef = useRef<HTMLInputElement>(null);
  const docInputRef = useRef<HTMLInputElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const hasActiveThinking = useMemo(
    () => isStreaming && messages.some((m) => m.role === 'assistant' && Boolean(m.thinking) && !m.thinkingDone),
    [isStreaming, messages],
  );

  useEffect(() => {
    if (!hasActiveThinking) return;
    setNowTick(Date.now());
    const id = window.setInterval(() => setNowTick(Date.now()), 100);
    return () => window.clearInterval(id);
  }, [hasActiveThinking]);

  useEffect(() => {
    if (prevSidRef.current !== sessionId) {
      draftsRef.current[prevSidRef.current] = input;
      setInput(draftsRef.current[sessionId] || '');
      prevSidRef.current = sessionId;
    }
  }, [sessionId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, isStreaming, sessionId]);

  useEffect(() => {
    if (!externalAttachImage?.dataUrl) return;
    setPendingImages((prev) => [...prev, externalAttachImage.dataUrl].slice(0, 4));
  }, [externalAttachImage?.id]);

  useEffect(() => {
    if (!externalMentionProject?.projectId) return;
    setReferencedIds((prev) => (prev.includes(externalMentionProject.projectId) ? prev : [...prev, externalMentionProject.projectId]));
  }, [externalMentionProject?.id]);

  // Drop stale referenced IDs if a workspace was deleted
  useEffect(() => {
    const valid = new Set(projects.map((p) => p.id));
    setReferencedIds((prev) => prev.filter((id) => valid.has(id)));
  }, [projects]);

  const filteredMentionProjects = useMemo(() => {
    const q = mentionQuery.trim().toLowerCase();
    if (!q) return projects;
    return projects.filter((p) => p.name.toLowerCase().includes(q) || p.title.toLowerCase().includes(q));
  }, [projects, mentionQuery]);

  const addReferenceProject = (proj: PaperProject) => {
    setReferencedIds((prev) => (prev.includes(proj.id) ? prev : [...prev, proj.id]));
    // Strip trailing `@query` if triggered via typing
    setInput((prev) => prev.replace(/(?:^|\s)@[^\s@]*$/, (m) => (m.startsWith(' ') ? ' ' : '')));
    setMentionOpen(false);
    setMentionQuery('');
    setMentionIdx(0);
  };

  const handleInputChange = (val: string) => {
    setInput(val);
    const m = val.match(/(?:^|\s)@([^\s@]*)$/);
    if (m && projects.length > 0) {
      setMentionOpen(true);
      setMentionQuery(m[1] || '');
      setMentionIdx(0);
    } else if (mentionOpen) {
      setMentionOpen(false);
      setMentionQuery('');
    }
  };

  const attachImages = async (files: FileList | File[]) => {
    const imgs = Array.from(files).filter((f) => f.type.startsWith('image/'));
    if (!imgs.length) return;
    try {
      const urls = await Promise.all(imgs.slice(0, 4).map(readImageAsDataUrl));
      setPendingImages((prev) => [...prev, ...urls].slice(0, 4));
    } catch (e: any) {
      onNotify(e.message);
    }
  };

  const handlePaste = async (e: React.ClipboardEvent) => {
    const items = Array.from(e.clipboardData?.items || []);
    const imgFiles = items.filter((it) => it.type.startsWith('image/')).map((it) => it.getAsFile()).filter(Boolean) as File[];
    if (imgFiles.length) {
      e.preventDefault();
      await attachImages(imgFiles);
    }
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    const allFiles = Array.from(e.dataTransfer.files || []);
    const imgs = allFiles.filter((f) => f.type.startsWith('image/'));
    const docs = allFiles.filter((f) => /\.(docx|tex|pdf|md|txt)$/i.test(f.name));
    if (imgs.length) await attachImages(imgs);
    if (docs.length) onImportDocFiles(docs);
  };

  const sendMessage = async (overrideText?: string) => {
    const text = (overrideText ?? input).trim();
    const imgs = [...pendingImages];
    if ((!text && imgs.length === 0) || isStreaming) return;

    // Bind every callback strictly to targetSid so switching sessions or launching parallel chats never crosstalks!
    const targetSid = sessionId;
    const ctrl = new AbortController();

    // Collect all explicitly referenced paper workspaces (via chips OR typed `@PaperName`)
    const pickedIds = new Set(referencedIds);
    for (const p of projects) {
      if (text.includes(`@${p.name}`) || (p.title && text.includes(`@${p.title}`))) {
        pickedIds.add(p.id);
      }
    }
    const citedList = projects.filter((p) => pickedIds.has(p.id));
    const citedPapersPayload = citedList.map((p) => ({
      id: p.id,
      name: p.name,
      title: p.title,
      venue: p.venue,
      kind: p.kind,
      content: p.content,
      bibtex: p.bibtex,
      root_dir: p.texWorkspace?.root_dir || '',
      tex_files: (p.texWorkspace?.tex_files || []).map((f) => f.rel),
      figures: (p.texWorkspace?.figures || []).map((f) => f.rel),
    }));
    const allProjectsSummary = projects.map((p) => ({
      id: p.id,
      name: p.name,
      kind: p.kind,
      words: p.content.trim() ? p.content.trim().split(/\s+/).length : 0,
      active: p.id === activeProjectId,
    }));

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: text,
      citedPapers: citedList.length ? citedList.map((p) => ({ id: p.id, name: p.name, kind: p.kind })) : undefined,
      images: imgs.length ? imgs : undefined,
    };
    const asstId = `a-${Date.now() + 1}`;
    const asstPlaceholder: ChatMessage = { id: asstId, role: 'assistant', content: '', tools: [] };

    const historyPayload = [...messages, userMsg].map((m) => ({
      role: m.role,
      content: m.content,
      ...(m.images?.length ? { images: m.images } : {}),
    }));

    onMessagesChange(targetSid, (prev) => [...prev, userMsg, asstPlaceholder]);
    draftsRef.current[targetSid] = '';
    setInput('');
    setPendingImages([]);
    setReferencedIds([]);
    setMentionOpen(false);
    onStreamingChange(targetSid, true, ctrl);

    let thinkStart = 0;
    let thinkFinalMs = 0;

    const patchAsst = (updater: (m: ChatMessage) => ChatMessage) =>
      onMessagesChange(targetSid, (prev) => prev.map((m) => (m.id === asstId ? updater(m) : m)));

    try {
      await streamOmniChat(
        {
          messages: historyPayload,
          context: {
            ...workspaceContext,
            active_project_id: activeProjectId,
            referenced_papers: citedPapersPayload,
            all_projects: allProjectsSummary,
          },
          enable_thinking: enableThinking,
        },
        (evt) => {
          if (evt.type === 'need_api_key') {
            patchAsst((m) => ({ ...m, needApiKey: evt.message }));
          } else if (evt.type === 'thinking') {
            if (!thinkStart) thinkStart = Date.now();
            patchAsst((m) => ({
              ...m,
              thinking: (m.thinking || '') + (evt.text || ''),
              thinkingStartedAt: m.thinkingStartedAt || thinkStart,
              thinkingDone: false,
            }));
          } else if (evt.type === 'token') {
            if (thinkStart && !thinkFinalMs) thinkFinalMs = Math.max(100, Date.now() - thinkStart);
            patchAsst((m) => ({
              ...m,
              content: m.content + (evt.text || ''),
              ...(m.thinking ? { thinkingDone: true, thinkingDurationMs: m.thinkingDurationMs || thinkFinalMs } : {}),
            }));
          } else if (evt.type === 'tool_start') {
            const todoId = `${asstId}-${evt.tool}`;
            onTodoUpdate?.(targetSid, (prev) => {
              const exists = prev.find((x) => x.id === todoId);
              if (exists) return prev.map((x) => (x.id === todoId ? { ...x, label: evt.label || x.label, status: 'running' } : x));
              return [...prev, { id: todoId, label: evt.label || TOOL_LABELS[evt.tool] || evt.tool, status: 'running' }];
            });
            patchAsst((m) => {
              const list = [...(m.tools || [])];
              const runningIdx = list.findIndex((x) => x.tool === evt.tool && !x.done);
              if (runningIdx >= 0) {
                list[runningIdx] = { ...list[runningIdx], label: evt.label };
                return { ...m, tools: list };
              }
              return { ...m, tools: [...list, { tool: evt.tool, label: evt.label, done: false }] };
            });
          } else if (evt.type === 'tool_result') {
            const todoId = `${asstId}-${evt.tool}`;
            onTodoUpdate?.(targetSid, (prev) =>
              prev.map((x) =>
                x.id === todoId ? { ...x, label: evt.summary || x.label, status: evt.error ? 'error' : 'done', studio: evt.target_studio } : x,
              ),
            );
            if (!evt.error && evt.target_studio) {
              const nowStr = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
              const kindMap: Record<string, SessionArtifact['kind']> = {
                draw_diagram: 'diagram',
                draw_chart: 'chart',
                build_table: 'table',
                edit_manuscript: 'manuscript',
                patch_figure_text: 'patcher',
                verify_citations: 'citation',
              };
              if (kindMap[evt.tool]) {
                onArtifactAdd?.(targetSid, {
                  id: `art-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
                  kind: kindMap[evt.tool],
                  title: evt.blueprint?.title || TOOL_LABELS[evt.tool] || evt.tool,
                  studio: evt.target_studio,
                  createdAt: nowStr,
                  blueprint: evt.blueprint,
                  preview_png_b64: evt.preview_png_b64,
                  code_snippet: evt.code_snippet,
                });
              }
            }
            patchAsst((m) => {
              const list = [...(m.tools || [])];
              const idx = list.map((x) => x.tool).lastIndexOf(evt.tool);
              const item: ToolRunItem = {
                tool: evt.tool,
                label: idx >= 0 ? list[idx].label : evt.tool,
                summary: evt.summary,
                done: true,
                error: evt.error,
                preview_svg: evt.preview_svg,
                preview_png_b64: evt.preview_png_b64,
                code_snippet: evt.code_snippet,
                blueprint: evt.blueprint,
                target_studio: evt.target_studio,
              };
              if (idx >= 0) list[idx] = item;
              else list.push(item);
              return { ...m, tools: list };
            });
          } else if (evt.type === 'ui_action') {
            onUiAction(evt, targetSid);
          } else if (evt.type === 'error') {
            patchAsst((m) => ({ ...m, content: m.content + (m.content ? '\n\n' : '') + `⚠ ${evt.message}` }));
          } else if (evt.type === 'done') {
            if (thinkStart && !thinkFinalMs) thinkFinalMs = Math.max(100, Date.now() - thinkStart);
            patchAsst((m) => ({
              ...m,
              ...(m.thinking ? { thinkingDone: true, thinkingDurationMs: m.thinkingDurationMs || thinkFinalMs } : {}),
              meta: `${evt.provider} · ${evt.model}`,
            }));
          }
        },
        ctrl.signal,
      );
    } catch (e: any) {
      if (e?.name === 'AbortError') {
        patchAsst((m) => ({
          ...m,
          content: m.content + (m.content ? '\n\n' : '') + (lang === 'zh' ? '（已手动停止当前对话生成）' : '(Stopped by user)'),
        }));
      } else {
        patchAsst((m) => ({ ...m, content: m.content || `⚠ ${e.message}` }));
      }
    } finally {
      onStreamingChange(targetSid, false);
    }
  };

  const quickPrompts =
    pendingImages.length > 0
      ? lang === 'zh'
        ? [
            '把这张图载入「安全改图文字」并帮我定位可编辑文字',
            '读取这张表图数据，画 600 DPI CVPR 柱状图并生成三线表',
            '按这张草图，用多智能体协同画一张可导出 PPT 的流程图',
          ]
        : [
            'Load this image into Figure Patcher to edit text labels',
            'Extract table data from this image and plot a 600 DPI chart',
            'Turn this sketch into a multi-agent editable PPTX flowchart',
          ]
      : lang === 'zh'
        ? [
            '用多智能体协同画一张 CVPR 顶刊流程图并导出 PPT',
            '帮我用对比实验数据画 600 DPI 柱状图与三线表',
            '通读当前论文润色、防过度声称并生成差异修改卡片',
            '整理当前论文公式排版位置并联网核验引用真实性',
          ]
        : [
            'Use collaborative agents to draw a CVPR PPTX flowchart',
            'Plot a 600 DPI benchmark chart and LaTeX three-line table',
            'Polish the active manuscript and propose Accept/Reject diffs',
            'Optimize equation placement and verify citations via Crossref',
          ];

  const isEmpty = messages.length === 0;

  const composerCard = (
    <div className={`composer-card ${dragOver ? 'drag-over' : ''}`} style={{ position: 'relative' }}>
      {/* Interactive `@` Paper Workspace Mention Popover */}
      {mentionOpen && (
        <div className="mention-popover view-fade">
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--ink-muted)', padding: '3px 8px 4px', display: 'flex', justifyContent: 'space-between' }}>
            <span>{lang === 'zh' ? '选择要引用的论文工作区（支持同时引用多篇）' : 'Cite paper workspaces (multi-select)'}</span>
            <span>Enter / Esc</span>
          </div>
          {filteredMentionProjects.length === 0 ? (
            <div style={{ fontSize: 12, color: 'var(--ink-muted)', padding: '8px 10px' }}>
              {lang === 'zh' ? '暂无匹配的论文工作区，先导入论文或文件夹即可引用' : 'No matching paper workspace'}
            </div>
          ) : (
            filteredMentionProjects.map((p, idx) => {
              const already = referencedIds.includes(p.id);
              const wCount = p.content.trim() ? p.content.trim().split(/\s+/).length : 0;
              return (
                <button
                  key={p.id}
                  type="button"
                  className={`mention-item ${idx === mentionIdx ? 'active' : ''}`}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    addReferenceProject(p);
                  }}
                >
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                    {p.kind === 'latex_dir' ? <FolderOpen size={13.5} style={{ flexShrink: 0 }} /> : <FileText size={13.5} style={{ flexShrink: 0 }} />}
                    <span style={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>@{p.name}</span>
                  </span>
                  <span style={{ fontSize: 11, color: 'var(--ink-muted)', flexShrink: 0 }}>
                    {p.kind === 'latex_dir' ? `LaTeX · ${p.texWorkspace?.figures?.length || 0}图` : `${wCount}词`}
                    {already ? ' ✓' : ''}
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}

      {/* Selected @Referenced Paper Workspace Pills */}
      {referencedIds.length > 0 && (
        <div className="ref-chips-row">
          {referencedIds.map((rid) => {
            const p = projects.find((x) => x.id === rid);
            if (!p) return null;
            return (
              <span key={rid} className="ref-chip" title={p.title}>
                <AtSign size={11.5} style={{ flexShrink: 0 }} />
                <span>{p.name}</span>
                <button type="button" onClick={() => setReferencedIds((prev) => prev.filter((x) => x !== rid))}>
                  <X size={11} />
                </button>
              </span>
            );
          })}
        </div>
      )}

      {pendingImages.length > 0 && (
        <div className="omni-thumb-row" style={{ marginBottom: 8 }}>
          {pendingImages.map((src, idx) => (
            <div key={idx} className="omni-thumb">
              <img src={src} alt={`upload-${idx}`} />
              <button className="omni-thumb-rm" onClick={() => setPendingImages((prev) => prev.filter((_, i) => i !== idx))}>
                <X size={11} />
              </button>
            </div>
          ))}
        </div>
      )}

      <textarea
        className="composer-input"
        rows={isEmpty ? 3 : 2}
        value={input}
        onChange={(e) => handleInputChange(e.target.value)}
        onPaste={handlePaste}
        onKeyDown={(e) => {
          if (mentionOpen && filteredMentionProjects.length > 0) {
            if (e.key === 'ArrowDown') {
              e.preventDefault();
              setMentionIdx((i) => (i + 1) % filteredMentionProjects.length);
              return;
            }
            if (e.key === 'ArrowUp') {
              e.preventDefault();
              setMentionIdx((i) => (i - 1 + filteredMentionProjects.length) % filteredMentionProjects.length);
              return;
            }
            if (e.key === 'Enter' || e.key === 'Tab') {
              e.preventDefault();
              addReferenceProject(filteredMentionProjects[mentionIdx] || filteredMentionProjects[0]);
              return;
            }
            if (e.key === 'Escape') {
              e.preventDefault();
              setMentionOpen(false);
              return;
            }
          }
          if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
          }
        }}
        placeholder={
          lang === 'zh'
            ? '输入消息、键入 @ 引用任意论文工作区，或拖入多篇论文 / Ctrl+V 贴图…'
            : 'Ask anything, type @ to cite paper workspaces, or drop files/images…'
        }
      />

      <div className="composer-actions">
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <input
            ref={imgInputRef}
            type="file"
            accept="image/*"
            multiple
            style={{ display: 'none' }}
            onChange={(e) => {
              if (e.target.files?.length) attachImages(e.target.files);
              e.target.value = '';
            }}
          />
          <input
            ref={docInputRef}
            type="file"
            accept=".docx,.tex,.pdf,.md,.txt"
            multiple
            style={{ display: 'none' }}
            onChange={(e) => {
              if (e.target.files?.length) onImportDocFiles(Array.from(e.target.files));
              e.target.value = '';
            }}
          />
          <button
            className={`circle-tool-btn ${mentionOpen || referencedIds.length > 0 ? 'active' : ''}`}
            title={lang === 'zh' ? '引用论文工作区（也可直接输入 @ 唤出）' : 'Cite paper workspaces (@)'}
            onClick={() => {
              setMentionOpen((v) => !v);
              setMentionQuery('');
              setMentionIdx(0);
            }}
          >
            <AtSign size={15.5} />
          </button>
          <button
            className="circle-tool-btn"
            title={lang === 'zh' ? '发送图片（也支持拖入或 Ctrl+V 粘贴截图）' : 'Attach image (Ctrl+V supported)'}
            onClick={() => imgInputRef.current?.click()}
          >
            <ImagePlus size={15.5} />
          </button>
          <button
            className="circle-tool-btn"
            title={lang === 'zh' ? '导入多篇 Word / LaTeX / PDF 论文（每篇独立工作区）' : 'Import multiple Word / LaTeX / PDF papers'}
            onClick={() => (onPickImportDoc ? onPickImportDoc() : docInputRef.current?.click())}
          >
            <FileUp size={15.5} />
          </button>
          <button
            className={`circle-tool-btn ${showQuickBar && isEmpty ? 'active' : ''}`}
            title={lang === 'zh' ? '显示/隐藏快捷学术指令' : 'Toggle quick prompts'}
            onClick={() => setShowQuickBar((v) => !v)}
          >
            <Sparkles size={15.5} />
          </button>
          <button
            className={`think-pill ${enableThinking ? 'active' : ''}`}
            title={
              lang === 'zh'
                ? '开启后主动请求模型展示深度思考过程（推理模型如 DeepSeek-R1 / QwQ / Gemini-Thinking 默认自动展示）'
                : 'Request extended thinking / reasoning trace when supported'
            }
            onClick={() => setEnableThinking((v) => !v)}
          >
            <Brain size={13.5} />
            <span>{lang === 'zh' ? '深度思考' : 'Think'}</span>
          </button>
        </div>

        {isStreaming ? (
          <button
            className="send-circle-btn"
            style={{ background: 'var(--vermilion)' }}
            onClick={() => onAbortSession(sessionId)}
            title={lang === 'zh' ? '停止当前对话（不影响其它后台并发对话）' : 'Stop this chat (other chats keep running)'}
          >
            <Square size={13} fill="currentColor" />
          </button>
        ) : (
          <button
            className="send-circle-btn"
            disabled={!input.trim() && pendingImages.length === 0}
            onClick={() => sendMessage()}
            title={lang === 'zh' ? '发送 (Enter)' : 'Send (Enter)'}
          >
            <ArrowUp size={16} strokeWidth={2.4} />
          </button>
        )}
      </div>
    </div>
  );

  return (
    <section
      className={`conv-pane ${workspaceOpen ? 'split' : 'wide'} ${dragOver ? 'drag-over' : ''}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragOver(true);
      }}
      onDragLeave={() => setDragOver(false)}
      onDrop={handleDrop}
    >
      {/* Mrite-style Minimal Conversation Header */}
      <header className="pane-header">
        <button className="icon-flat-btn" onClick={onToggleSidebar} title={sidebarOpen ? '收起历史栏' : '展开历史栏'}>
          <PanelLeft size={16} />
        </button>
        <div className="pane-title" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 7 }}>
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{sessionTitle}</span>
          {runningCount > 0 && (
            <span className="badge badge-accent" style={{ fontSize: 10.5, padding: '1px 7px', flexShrink: 0, gap: 4 }}>
              <Loader2 size={10.5} className="spin" />
              {lang === 'zh' ? `${runningCount} 路并发中` : `${runningCount} active`}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
          <button className="icon-flat-btn" onClick={onNewChat} title={lang === 'zh' ? '新建并发对话（可与当前对话同时运行）' : 'New Concurrent Chat'}>
            <SquarePen size={15.5} />
          </button>
          <button
            className={`icon-flat-btn ${workspaceOpen ? 'active' : ''}`}
            onClick={onToggleWorkspace}
            title={workspaceOpen ? '收起右侧工作台' : '展开右侧工作台'}
          >
            <ArrowLeftRight size={15.5} />
          </button>
        </div>
      </header>

      {isEmpty ? (
        /* Mrite-inspired Centered Editorial Hero + Floating Rounded Composer */
        <div className="conv-hero view-fade">
          <div className="hero-watermark" aria-hidden="true">
            PaperHarness
          </div>
          <div className="conv-hero-inner">
            <h1 className="hero-greeting">
              {lang === 'zh' ? '今天想要和 PaperHarness 一起做什么？' : 'What would you like to work on today?'}
            </h1>
            {composerCard}
            {showQuickBar && (
              <div className="hero-chips">
                {quickPrompts.map((p) => (
                  <button key={p} className="hero-chip" onClick={() => sendMessage(p)}>
                    <Sparkles size={13} color="var(--accent)" style={{ flexShrink: 0 }} />
                    <span>{p}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : (
        <>
          <div className="conv-stream">
            {messages.map((m) => (
              <div key={m.id} style={{ display: 'flex', flexDirection: 'column', gap: 7, alignItems: m.role === 'user' ? 'flex-end' : 'flex-start' }}>
                {m.citedPapers && m.citedPapers.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, justifyContent: 'flex-end', maxWidth: '92%' }}>
                    {m.citedPapers.map((cp) => (
                      <button
                        key={cp.id}
                        type="button"
                        className="ref-chip"
                        style={{ cursor: 'pointer' }}
                        title={lang === 'zh' ? `点击切换到论文工作区：${cp.name}` : `Switch to workspace: ${cp.name}`}
                        onClick={() => onSelectProject(cp.id)}
                      >
                        <AtSign size={11} />
                        <span>{cp.name}</span>
                      </button>
                    ))}
                  </div>
                )}

                {m.images && m.images.length > 0 && (
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, justifyContent: 'flex-end', maxWidth: '90%' }}>
                    {m.images.map((src, idx) => (
                      <img
                        key={idx}
                        src={src}
                        alt="attached"
                        style={{ maxWidth: 168, maxHeight: 124, borderRadius: 10, border: '1px solid var(--border-strong)', objectFit: 'cover' }}
                      />
                    ))}
                  </div>
                )}

                {m.needApiKey && (
                  <div className="card view-fade" style={{ width: '100%', padding: '12px 14px', background: 'var(--amber-soft)', borderColor: 'var(--amber)' }}>
                    <div style={{ fontSize: 13, lineHeight: 1.55, marginBottom: 9 }}>{m.needApiKey}</div>
                    <button className="btn btn-primary btn-sm" onClick={onOpenModelHub}>
                      <KeyRound size={13.5} /> {lang === 'zh' ? '立即配置 API Key' : 'Configure API Key'}
                    </button>
                  </div>
                )}

                {m.thinking && m.thinking.trim() && (() => {
                  const elapsedSec = m.thinkingDurationMs
                    ? (m.thinkingDurationMs / 1000).toFixed(1)
                    : m.thinkingStartedAt
                      ? (Math.max(100, nowTick - m.thinkingStartedAt) / 1000).toFixed(1)
                      : null;
                  const liveThinking = !m.thinkingDone && isStreaming;
                  return (
                    <div className="thinking-card view-fade">
                      <button
                        type="button"
                        className="thinking-head"
                        onClick={() => setCollapsedThinking((prev) => ({ ...prev, [m.id]: !prev[m.id] }))}
                      >
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                          {liveThinking ? (
                            <Loader2 size={13} className="spin" color="var(--accent)" />
                          ) : (
                            <Brain size={13} color="var(--accent)" />
                          )}
                          <strong>
                            {liveThinking
                              ? (lang === 'zh' ? `正在深度思考…${elapsedSec ? ` ${elapsedSec}s` : ''}` : `Thinking…${elapsedSec ? ` ${elapsedSec}s` : ''}`)
                              : (lang === 'zh'
                                  ? `已深度思考${elapsedSec ? ` ${elapsedSec} 秒` : ''} · ${m.thinking.trim().length} 字`
                                  : `Thought for ${elapsedSec ? `${elapsedSec}s` : ''} · ${m.thinking.trim().length} chars`)}
                          </strong>
                        </span>
                        {collapsedThinking[m.id] ? <ChevronRight size={14} /> : <ChevronDown size={14} />}
                      </button>
                      {!collapsedThinking[m.id] && <div className="thinking-body">{m.thinking.trim()}</div>}
                    </div>
                  );
                })()}

                {(m.content.trim() || (m.role === 'assistant' && isStreaming && !m.needApiKey && !m.thinking && !(m.tools && m.tools.length))) && (
                  <div className={`omni-bubble ${m.role}`}>
                    {m.content.trim() ? (
                      m.role === 'assistant' ? <ChatMarkdown content={m.content} /> : <span style={{ whiteSpace: 'pre-wrap' }}>{m.content.trim()}</span>
                    ) : (
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, color: 'var(--ink-muted)' }}>
                        <Loader2 size={13.5} className="spin" /> {lang === 'zh' ? '正在规划并按需调用工作台工具…' : 'Planning tools…'}
                      </span>
                    )}
                  </div>
                )}

                {m.tools &&
                  m.tools.map((tr, i) => (
                    <div key={`${tr.tool}-${i}`} className="card view-fade" style={{ width: '100%', padding: '11px 13px', display: 'flex', flexDirection: 'column', gap: 8 }}>
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 12.8, fontWeight: 600, color: tr.error ? 'var(--vermilion)' : 'var(--accent)' }}>
                          {tr.done ? <CheckCircle2 size={14} color={tr.error ? 'var(--vermilion)' : 'var(--sage)'} /> : <Loader2 size={14} className="spin" />}
                          {TOOL_LABELS[tr.tool] || tr.tool}
                        </span>
                        {tr.target_studio && tr.done && (
                          <button className="btn btn-ghost btn-sm" style={{ height: 24, padding: '0 7px', fontSize: 11.5 }} onClick={() => onJumpStudio(tr.target_studio!)}>
                            {lang === 'zh' ? '右侧展开' : 'Open'} <ArrowUpRight size={12.5} />
                          </button>
                        )}
                      </div>

                      <div style={{ fontSize: 12.4, color: 'var(--ink-secondary)', lineHeight: 1.5 }}>{tr.summary || tr.label}</div>

                      {tr.preview_svg && (
                        <div style={{ background: '#fff', border: '1px solid var(--border-hairline)', borderRadius: 8, padding: 8 }}>
                          <div className="svg-responsive" dangerouslySetInnerHTML={{ __html: tr.preview_svg }} />
                          {tr.blueprint && (
                            <div style={{ display: 'flex', gap: 6, marginTop: 8 }}>
                              <button className="btn btn-sm" style={{ flex: 1 }} onClick={() => onJumpStudio('diagrams')}>
                                {lang === 'zh' ? '在右侧拖动精调' : 'Edit on Right'}
                              </button>
                              <button
                                className="btn btn-primary btn-sm"
                                style={{ flex: 1 }}
                                onClick={() => downloadBlob('/api/diagrams/export-pptx', { blueprint: tr.blueprint }, 'paper_architecture.pptx')}
                              >
                                <Presentation size={13} /> {lang === 'zh' ? '1:1 导出 .pptx' : 'Export .pptx'}
                              </button>
                            </div>
                          )}
                        </div>
                      )}

                      {tr.preview_png_b64 && (
                        <div style={{ background: '#fff', border: '1px solid var(--border-hairline)', borderRadius: 8, padding: 6 }}>
                          <img src={`data:image/png;base64,${tr.preview_png_b64}`} alt="Chart preview" style={{ width: '100%', height: 'auto', borderRadius: 5, display: 'block' }} />
                        </div>
                      )}

                      {tr.code_snippet && (
                        <div>
                          <div style={{ display: 'flex', justifyContent: 'flex-end', marginBottom: 4 }}>
                            <button
                              className="btn btn-sm"
                              style={{ height: 24, fontSize: 11.5 }}
                              onClick={() => {
                                navigator.clipboard.writeText(tr.code_snippet || '');
                                onNotify(lang === 'zh' ? '已复制 LaTeX 三线表源码' : 'Copied LaTeX');
                              }}
                            >
                              <Copy size={12} /> {lang === 'zh' ? '复制 LaTeX' : 'Copy LaTeX'}
                            </button>
                          </div>
                          <div className="code-block" style={{ maxHeight: 140, fontSize: 11 }}>{tr.code_snippet}</div>
                        </div>
                      )}
                    </div>
                  ))}

                {m.meta && <div style={{ fontSize: 11, color: 'var(--ink-muted)', paddingLeft: 4 }}>{m.meta}</div>}
              </div>
            ))}
            <div ref={endRef} />
          </div>

          <div className="conv-dock">{composerCard}</div>
        </>
      )}
    </section>
  );
};
