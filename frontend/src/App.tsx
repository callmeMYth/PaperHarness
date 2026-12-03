import React, { useEffect, useRef, useState } from 'react';
import {
  Archive,
  AtSign,
  BarChart3,
  BookMarked,
  BookOpen,
  Brain,
  CheckCircle2,
  FileCode2,
  FileText,
  FileUp,
  FolderInput,
  FolderOpen,
  Home,
  ImagePlus,
  Loader2,
  Maximize2,
  Minus,
  Moon,
  Network,
  RefreshCw,
  Save,
  Settings,
  SquarePen,
  Sun,
  Trash2,
  Type,
  X,
} from 'lucide-react';
import { api, downloadBlob, exportBlobToFolder } from './api';
import { CitationStudio } from './components/CitationStudio';
import {
  ChatMessage,
  ConversationPane,
} from './components/ConversationPane';
import { DataTableStudio, ExternalChartPayload } from './components/DataTableStudio';
import { DiagramRefinementPayload, DiagramStudio } from './components/DiagramStudio';
import { FigurePatcherStudio, IncomingRasterPayload } from './components/FigurePatcherStudio';
import { ExternalManuscriptAction, ManuscriptStudio } from './components/ManuscriptStudio';
import { ModelHubModal, TabKey } from './components/ModelHubModal';
import { Lang, T } from './i18n';
import { DiagramBlueprint, PaperProject, PdfVisualPatch, SavedDiagramItem, SettingsPayload, StudioId, TexWorkspaceInfo } from './types';

declare global {
  interface Window {
    pywebview?: {
      api?: {
        is_desktop?: () => Promise<boolean>;
        get_default_dirs?: () => Promise<{ app_dir: string; exports_dir: string; last_dir: string }>;
        save_file_b64?: (filename: string, data_b64: string) => Promise<{ ok: boolean; cancelled?: boolean; path?: string; filename?: string }>;
        pick_workspace_folder?: () => Promise<{ ok: boolean; cancelled?: boolean; path?: string; name?: string }>;
        pick_import_file?: () => Promise<{
          ok: boolean;
          cancelled?: boolean;
          path?: string;
          filename?: string;
          b64?: string;
          files?: Array<{ path: string; filename: string; b64: string }>;
        }>;
        open_file_location?: (path: string) => Promise<{ ok: boolean }>;
        minimize?: () => Promise<void>;
        toggle_maximize?: () => Promise<boolean>;
        close?: () => Promise<void>;
      };
    };
  }
}

const UI_FONT_PRESETS = [
  {
    id: 'default',
    labelZh: '默认现代',
    labelEn: 'Modern Sans',
    sans: "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', 'Microsoft YaHei', sans-serif",
    serif: "'Newsreader', 'Noto Serif SC', Georgia, 'Times New Roman', serif",
  },
  {
    id: 'serif',
    labelZh: '学术衬线 (Times / 宋体)',
    labelEn: 'Academic Serif',
    sans: "'Times New Roman', 'Noto Serif SC', 'SimSun', Georgia, serif",
    serif: "'Times New Roman', 'Noto Serif SC', 'SimSun', Georgia, serif",
  },
  {
    id: 'yahei',
    labelZh: '微软雅黑',
    labelEn: 'Microsoft YaHei',
    sans: "'Microsoft YaHei', 'PingFang SC', 'Segoe UI', sans-serif",
    serif: "'Microsoft YaHei', 'PingFang SC', sans-serif",
  },
  {
    id: 'songti',
    labelZh: '宋体精读',
    labelEn: 'SimSun Serif',
    sans: "'SimSun', 'Songti SC', 'Times New Roman', serif",
    serif: "'SimSun', 'Songti SC', 'Times New Roman', serif",
  },
  {
    id: 'mono',
    labelZh: '清晰等宽',
    labelEn: 'Clean Mono',
    sans: "'Cascadia Code', 'JetBrains Mono', Consolas, 'Microsoft YaHei', monospace",
    serif: "'Cascadia Code', 'JetBrains Mono', Consolas, 'SimSun', monospace",
  },
] as const;

interface ChatSession {
  id: string;
  title: string;
  messages: ChatMessage[];
  updatedAt: number;
}

function makeBlankProject(name = '未命名论文'): PaperProject {
  return {
    id: `p-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    name,
    kind: 'md',
    title: name,
    content: '',
    originalContent: '',
    preamble: '',
    venue: 'CVPR / ICCV',
    bibtex: '',
    texWorkspace: null,
    updatedAt: Date.now(),
  };
}

function inferProjectKind(filename: string, sourceType?: string): PaperProject['kind'] {
  const low = (filename || '').toLowerCase();
  if (low.endsWith('.tex') || sourceType === 'latex') return 'tex';
  if (low.endsWith('.docx') || sourceType === 'docx') return 'docx';
  if (low.endsWith('.pdf') || sourceType === 'pdf') return 'pdf';
  return 'md';
}

function shortWorkspaceName(raw: string): string {
  const clean = (raw || '').replace(/\.[^.]+$/, '').trim();
  return clean.slice(0, 26) || '论文工作区';
}

/** Recursively collect files from a dropped FileSystemDirectoryEntry (browser/WebView2 folder drop). */
async function collectEntryFiles(entry: any, prefix = ''): Promise<Array<{ file: File; rel: string }>> {
  if (entry.isFile) {
    const file: File = await new Promise((resolve, reject) => entry.file(resolve, reject));
    return [{ file, rel: prefix ? `${prefix}/${entry.name}` : entry.name }];
  }
  if (entry.isDirectory) {
    const reader = entry.createReader();
    const allChildren: any[] = [];
    while (true) {
      const batch: any[] = await new Promise((resolve, reject) => reader.readEntries(resolve, reject));
      if (!batch.length) break;
      allChildren.push(...batch);
    }
    const out: Array<{ file: File; rel: string }> = [];
    const nextPref = prefix ? `${prefix}/${entry.name}` : entry.name;
    for (const ch of allChildren) {
      out.push(...(await collectEntryFiles(ch, nextPref)));
    }
    return out;
  }
  return [];
}

const SESSIONS_KEY = 'ph_sessions_v1';

function loadInitialSessions(): ChatSession[] {
  try {
    const raw = localStorage.getItem(SESSIONS_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) return parsed;
    }
  } catch {
    // ignore storage parse failure
  }
  return [{ id: `s-${Date.now()}`, title: '新对话', messages: [], updatedAt: Date.now() }];
}

export default function App() {
  const [sessions, setSessions] = useState<ChatSession[]>(loadInitialSessions);
  const [activeSessionId, setActiveSessionId] = useState<string>(() => loadInitialSessions()[0].id);
  const activeSessionIdRef = useRef<string>(activeSessionId);
  activeSessionIdRef.current = activeSessionId;

  // Per-session concurrent streaming state & AbortControllers (multiple chats can run simultaneously!)
  const [streamingMap, setStreamingMap] = useState<Record<string, boolean>>({});
  const abortMapRef = useRef<Record<string, AbortController>>({});

  // Dynamic right-side tool studio: `null` means calm Mrite-style idle stage; Agent auto-opens the exact studio on tool call!
  const [activeTool, setActiveTool] = useState<StudioId | null>(null);
  const [autoOpened, setAutoOpened] = useState(false);

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [workspaceOpen, setWorkspaceOpen] = useState(true);
  const [sourceSplitFocus, setSourceSplitFocus] = useState(false);
  const preSplitSidebarRef = useRef<boolean>(true);

  const handleSourceSplitFocusChange = (expanded: boolean) => {
    setSourceSplitFocus((cur) => {
      if (expanded && !cur) {
        preSplitSidebarRef.current = sidebarOpen;
        setSidebarOpen(false);
      } else if (!expanded && cur) {
        setSidebarOpen(preSplitSidebarRef.current);
      }
      return expanded;
    });
  };

  const [savedDiagrams, setSavedDiagrams] = useState<SavedDiagramItem[]>([]);
  const [activeDiagramId, setActiveDiagramId] = useState<string>('');
  const [updateBadge, setUpdateBadge] = useState<{ version: string; patchMb: number } | null>(null);
  const stateHydratedRef = useRef(false);

  const [theme, setTheme] = useState<'paper' | 'ink'>('paper');
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem('ph_lang') as Lang) || 'zh');
  const [uiZoom, setUiZoom] = useState<number>(() => {
    const raw = Number(localStorage.getItem('ph_zoom') || '100');
    return Number.isFinite(raw) ? Math.max(80, Math.min(140, Math.round(raw))) : 100;
  });
  const [uiFontPreset, setUiFontPreset] = useState<string>(() => localStorage.getItem('ph_font_preset') || 'default');
  const [fontPopoverOpen, setFontPopoverOpen] = useState(false);
  const fontPopoverRef = useRef<HTMLDivElement>(null);
  const [modelHubOpen, setModelHubOpen] = useState(false);
  const [hubInitialTab, setHubInitialTab] = useState<TabKey>('domestic');
  const openModelHub = (tab: TabKey = 'domestic') => {
    setHubInitialTab(tab);
    setModelHubOpen(true);
  };
  const [toast, setToast] = useState<{ msg: string; revealPath?: string } | null>(null);
  const [exportsDir, setExportsDir] = useState('');
  const [lastExportPath, setLastExportPath] = useState('');
  const [confirmExporting, setConfirmExporting] = useState(false);
  const [folderDragOver, setFolderDragOver] = useState(false);
  const [externalAttachImg, setExternalAttachImg] = useState<{ id: number; dataUrl: string } | null>(null);
  const [externalMentionProject, setExternalMentionProject] = useState<{ id: number; projectId: string } | null>(null);
  const nativeDropHandledRef = useRef(0);
  const wsZipInputRef = useRef<HTMLInputElement>(null);

  const [settings, setSettings] = useState<SettingsPayload | null>(null);
  const [sample, setSample] = useState<any>(null);

  // Multi-paper workspaces: every imported paper or LaTeX folder is an independent workspace!
  const [projects, setProjects] = useState<PaperProject[]>(() => [makeBlankProject('示例论文')]);
  const [activeProjectId, setActiveProjectId] = useState<string>(() => '');

  const activeProject = projects.find((p) => p.id === activeProjectId) || projects[0];
  const title = activeProject.title;
  const content = activeProject.content;
  const originalContent = activeProject.originalContent;
  const preamble = activeProject.preamble;
  const postamble = activeProject.postamble || '';
  const venue = activeProject.venue;
  const bibtex = activeProject.bibtex;
  const texWorkspace = activeProject.texWorkspace || null;

  const patchActiveProject = (patch: Partial<PaperProject> | ((prev: PaperProject) => PaperProject)) => {
    const targetId = activeProject.id;
    setProjects((prev) =>
      prev.map((p) => {
        if (p.id !== targetId) return p;
        return typeof patch === 'function' ? patch(p) : { ...p, ...patch, updatedAt: Date.now() };
      }),
    );
  };
  const setContent = (val: string) => patchActiveProject({ content: val });
  const setOriginalContent = (val: string) => patchActiveProject({ originalContent: val });
  const setVenue = (val: string) => patchActiveProject({ venue: val });
  const setBibtex = (val: string) => patchActiveProject({ bibtex: val });
  const setPdfPatches = (patches: PdfVisualPatch[]) => patchActiveProject({ pdfPatches: patches });

  const [patcherSvg, setPatcherSvg] = useState('');
  const [incomingRaster, setIncomingRaster] = useState<IncomingRasterPayload | null>(null);
  const [externalDiagram, setExternalDiagram] = useState<{ id: number; blueprint: DiagramBlueprint } | null>(null);
  const [diagramRefinement, setDiagramRefinement] = useState<DiagramRefinementPayload | null>(null);
  const [externalChart, setExternalChart] = useState<ExternalChartPayload | null>(null);
  const [externalManuscript, setExternalManuscript] = useState<ExternalManuscriptAction | null>(null);

  const quickImportRef = useRef<HTMLInputElement>(null);
  const t = T[lang];

  const activeSession = sessions.find((s) => s.id === activeSessionId) || sessions[0];
  const runningCount = Object.values(streamingMap).filter(Boolean).length;

  const studioMeta: Array<{ id: StudioId; label: string; tag: string; icon: React.FC<any> }> = [
    { id: 'manuscript', label: t.st_manuscript, tag: lang === 'zh' ? '论文' : 'Doc', icon: FileText },
    { id: 'diagrams', label: t.st_diagrams, tag: 'PPT', icon: Network },
    { id: 'charts', label: t.st_charts, tag: lang === 'zh' ? '绘图' : 'Plot', icon: BarChart3 },
    { id: 'patcher', label: t.st_patcher, tag: lang === 'zh' ? '改图' : 'Edit', icon: Type },
    { id: 'citations', label: t.st_citations, tag: 'Bib', icon: BookMarked },
  ];

  const notify = (msg: string, revealPath?: string) => {
    const next = { msg, revealPath };
    setToast(next);
    setTimeout(() => setToast((cur) => (cur?.msg === msg ? null : cur)), revealPath ? 6000 : 3400);
  };

  const refreshSettings = async () => {
    const s = await api.getSettings();
    setSettings(s);
  };

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem('ph_lang', lang);
    document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
  }, [lang]);

  useEffect(() => {
    const clamped = Math.max(80, Math.min(140, Math.round(uiZoom)));
    localStorage.setItem('ph_zoom', String(clamped));
    (document.documentElement.style as any).zoom = clamped === 100 ? '' : String(clamped / 100);
    document.documentElement.style.fontSize = '14.5px';
  }, [uiZoom]);

  useEffect(() => {
    localStorage.setItem('ph_font_preset', uiFontPreset);
    const preset = UI_FONT_PRESETS.find((p) => p.id === uiFontPreset) || UI_FONT_PRESETS[0];
    document.documentElement.style.setProperty('--font-sans', preset.sans);
    document.documentElement.style.setProperty('--font-serif', preset.serif);
  }, [uiFontPreset]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey) {
        if (e.key === '=' || e.key === '+') {
          e.preventDefault();
          setUiZoom((z) => Math.min(140, z + 5));
        } else if (e.key === '-') {
          e.preventDefault();
          setUiZoom((z) => Math.max(80, z - 5));
        } else if (e.key === '0') {
          e.preventDefault();
          setUiZoom(100);
        }
      } else if (e.key === 'Escape' && fontPopoverOpen) {
        setFontPopoverOpen(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [fontPopoverOpen]);

  useEffect(() => {
    if (!fontPopoverOpen) return;
    const onDocDown = (e: MouseEvent) => {
      const target = e.target as HTMLElement | null;
      if (fontPopoverRef.current?.contains(target)) return;
      if (target?.closest('[data-font-trigger="true"]')) return;
      setFontPopoverOpen(false);
    };
    document.addEventListener('mousedown', onDocDown);
    return () => document.removeEventListener('mousedown', onDocDown);
  }, [fontPopoverOpen]);

  // Persist lightweight text-only session history (strip bulky base64 images before saving to localStorage)
  useEffect(() => {
    try {
      const compact = sessions.slice(0, 18).map((s) => ({
        ...s,
        messages: s.messages.map((m) => ({
          ...m,
          images: undefined,
          tools: m.tools?.map((tr) => ({ ...tr, preview_png_b64: undefined })),
        })),
      }));
      localStorage.setItem(SESSIONS_KEY, JSON.stringify(compact));
    } catch {
      // ignore quota error
    }
  }, [sessions]);

  // Persist full app state (papers, diagrams, chats) to local disk `local_data/app_state.json` (survives restarts & port changes!)
  useEffect(() => {
    if (!stateHydratedRef.current) return;
    const timer = window.setTimeout(() => {
      api
        .saveAppState({
          projects,
          activeProjectId: activeProject.id,
          savedDiagrams,
          activeDiagramId,
          sessions: sessions.slice(0, 24),
          activeSessionId: activeSession.id,
        })
        .catch(() => {});
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [projects, activeProjectId, savedDiagrams, activeDiagramId, sessions, activeSessionId]);

  useEffect(() => {
    Promise.all([api.getSettings(), api.sample(), api.health(), api.loadAppState().catch(() => ({ has_state: false }))])
      .then(([s, smp, h, st]) => {
        setSettings(s);
        setSample(smp);
        if (h?.exports_dir) setExportsDir(h.exports_dir);
        if (st?.has_state) {
          if (Array.isArray(st.projects) && st.projects.length > 0) {
            setProjects(st.projects);
            const actId = st.activeProjectId || st.projects[0].id;
            setActiveProjectId(actId);
            const actProj = st.projects.find((p: PaperProject) => p.id === actId) || st.projects[0];
            if (actProj?.texWorkspace?.root_dir) {
              api.workspaceActivate(actProj.texWorkspace.root_dir).catch(() => {});
            }
          } else if (smp?.paper) {
            const sampleProj: PaperProject = {
              id: 'p-sample',
              name: shortWorkspaceName(smp.paper.title || '示例论文'),
              kind: 'sample',
              title: smp.paper.title,
              content: smp.paper.content,
              originalContent: smp.paper.content,
              preamble: '',
              venue: smp.paper.venue || 'CVPR / ICCV',
              bibtex: smp.paper.bibtex || '',
              texWorkspace: null,
              updatedAt: Date.now(),
            };
            setProjects([sampleProj]);
            setActiveProjectId(sampleProj.id);
          }
          if (Array.isArray(st.savedDiagrams)) {
            setSavedDiagrams(st.savedDiagrams);
            setActiveDiagramId(st.activeDiagramId || st.savedDiagrams[0]?.id || '');
          }
          if (Array.isArray(st.sessions) && st.sessions.length > 0) {
            setSessions(st.sessions);
            setActiveSessionId(st.activeSessionId || st.sessions[0].id);
          }
        } else if (smp?.paper) {
          const sampleProj: PaperProject = {
            id: 'p-sample',
            name: shortWorkspaceName(smp.paper.title || '示例论文'),
            kind: 'sample',
            title: smp.paper.title,
            content: smp.paper.content,
            originalContent: smp.paper.content,
            preamble: '',
            venue: smp.paper.venue || 'CVPR / ICCV',
            bibtex: smp.paper.bibtex || '',
            texWorkspace: null,
            updatedAt: Date.now(),
          };
          setProjects([sampleProj]);
          setActiveProjectId(sampleProj.id);
        }
        stateHydratedRef.current = true;
      })
      .catch((err) => {
        stateHydratedRef.current = true;
        notify(err.message);
      });

    // Quietly check GitHub Releases once on startup for 1.5MB incremental hot-patch updates
    api
      .updateCheck()
      .then((res) => {
        if (res?.ok && res.has_update) {
          setUpdateBadge({ version: res.latest_version, patchMb: res.patch_size_mb || 0 });
        }
      })
      .catch(() => {});

    const onFileIo = (e: Event) => {
      const d = (e as CustomEvent<{ kind: 'export' | 'import'; filename: string; path: string }>).detail;
      if (!d?.path) return;
      if (d.kind === 'export') {
        setLastExportPath(d.path);
        notify(`已导出 ${d.filename} → ${d.path}`, d.path);
      }
    };
    const onNativeFolderDrop = (e: Event) => {
      const folderPath = String((e as CustomEvent<string>).detail || '').trim();
      if (!folderPath) return;
      nativeDropHandledRef.current = Date.now();
      setFolderDragOver(false);
      api
        .workspaceOpenFolder(folderPath)
        .then(applyLoadedWorkspace)
        .catch((err) => notify(err.message));
    };
    window.addEventListener('ph:file-io', onFileIo);
    window.addEventListener('ph:native-folder-drop', onNativeFolderDrop);
    return () => {
      window.removeEventListener('ph:file-io', onFileIo);
      window.removeEventListener('ph:native-folder-drop', onNativeFolderDrop);
    };
  }, []);

  const handleSelectProject = (projectId: string, openManuscript = false) => {
    const target = projects.find((p) => p.id === projectId);
    if (!target) return;
    setActiveProjectId(target.id);
    api.workspaceActivate(target.texWorkspace?.root_dir || null).catch(() => {});
    if (openManuscript) openToolStudio('manuscript', false);
  };

  const handleDeleteProject = (projectId: string) => {
    const target = projects.find((p) => p.id === projectId);
    if (!target) return;
    const remaining = projects.filter((p) => p.id !== projectId);
    if (remaining.length === 0) {
      const blank = makeBlankProject(lang === 'zh' ? '空白论文' : 'Untitled');
      setProjects([blank]);
      setActiveProjectId(blank.id);
      api.workspaceActivate(null).catch(() => {});
    } else {
      setProjects(remaining);
      if (activeProject.id === projectId) {
        const next = remaining[0];
        setActiveProjectId(next.id);
        api.workspaceActivate(next.texWorkspace?.root_dir || null).catch(() => {});
      }
    }
    notify(lang === 'zh' ? `已删除论文工作区：${target.name}` : `Removed workspace: ${target.name}`);
  };

  const applyLoadedWorkspace = (ws: any) => {
    const tw: TexWorkspaceInfo = {
      root_dir: ws.root_dir,
      project_name: ws.project_name,
      main_tex: ws.main_tex,
      active_file: ws.active_file || ws.main_tex,
      compiled_pdf: ws.compiled_pdf || '',
      compiled_pdf_pages: ws.compiled_pdf_pages || 0,
      tex_files: ws.tex_files || [],
      bib_files: ws.bib_files || [],
      figures: ws.figures || [],
      data_files: ws.data_files || [],
    };
    const newId = `p-ws-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`;
    const newProj: PaperProject = {
      id: newId,
      name: shortWorkspaceName(ws.project_name || ws.title || 'LaTeX项目'),
      kind: 'latex_dir',
      title: ws.title || ws.project_name || 'LaTeX Project',
      author: ws.author || '',
      content: ws.content ?? '',
      originalContent: ws.content ?? '',
      preamble: ws.preamble || '',
      postamble: ws.postamble || '',
      venue: 'CVPR / ICCV',
      bibtex: ws.bibtex || '',
      sourcePath: ws.root_dir,
      sourceFilename: ws.active_file || ws.main_tex || 'main.tex',
      texWorkspace: tw,
      updatedAt: Date.now(),
    };
    setProjects((prev) => {
      const existing = prev.find((p) => p.texWorkspace?.root_dir === ws.root_dir);
      if (existing) {
        setActiveProjectId(existing.id);
        return prev.map((p) => (p.id === existing.id ? { ...newProj, id: existing.id } : p));
      }
      setActiveProjectId(newId);
      return [newProj, ...prev];
    });
    setActiveTool('manuscript');
    setAutoOpened(false);
    setWorkspaceOpen(true);
    setSidebarOpen(true);
    notify(
      lang === 'zh'
        ? `已新建 LaTeX 论文工作区「${newProj.name}」（${tw.tex_files.length} 个 .tex · ${tw.figures.length} 张图 · 对话中输入 @ 可引用）`
        : `Mounted LaTeX workspace: ${newProj.name}`,
      ws.root_dir,
    );
  };

  const triggerOpenLatexFolder = async () => {
    const pyApi = window.pywebview?.api;
    if (pyApi?.pick_workspace_folder) {
      try {
        const res = await pyApi.pick_workspace_folder();
        if (res?.cancelled || !res?.ok || !res.path) return;
        const ws = await api.workspaceOpenFolder(res.path);
        applyLoadedWorkspace(ws);
        return;
      } catch (e: any) {
        notify(e.message);
        return;
      }
    }
    wsZipInputRef.current?.click();
  };

  const handleGlobalDrop = async (e: React.DragEvent) => {
    setFolderDragOver(false);
    // If native pywebview full-path handler already mounted the dropped folder within the last 800ms, skip duplicate web upload
    if (Date.now() - nativeDropHandledRef.current < 800) return;
    const items = Array.from(e.dataTransfer?.items || []);
    const dirEntry = items.map((it) => (it as any).webkitGetAsEntry?.()).find((en) => en && en.isDirectory);
    if (dirEntry) {
      e.preventDefault();
      e.stopPropagation();
      try {
        notify(lang === 'zh' ? `正在扫描并读取文件夹「${dirEntry.name}」全部 .tex / 图片 / .bib…` : `Loading folder ${dirEntry.name}…`);
        const collected = await collectEntryFiles(dirEntry);
        if (!collected.length) return;
        const ws = await api.workspaceImportFiles(dirEntry.name, collected);
        applyLoadedWorkspace(ws);
      } catch (err: any) {
        notify(err.message);
      }
      return;
    }
    const zipFile = Array.from(e.dataTransfer?.files || []).find((f) => f.name.toLowerCase().endsWith('.zip'));
    if (zipFile) {
      e.preventDefault();
      e.stopPropagation();
      try {
        const ws = await api.workspaceImportZip(zipFile);
        applyLoadedWorkspace(ws);
      } catch (err: any) {
        notify(err.message);
      }
    }
  };

  const handleOpenWorkspaceTex = async (rel: string) => {
    try {
      const res = await api.workspaceReadFile(rel, false, texWorkspace?.root_dir);
      patchActiveProject((p) => ({
        ...p,
        content: res.content,
        originalContent: res.content,
        preamble: res.preamble || '',
        postamble: res.postamble || '',
        sourceFilename: rel,
        texWorkspace: p.texWorkspace ? { ...p.texWorkspace, active_file: rel } : null,
        updatedAt: Date.now(),
      }));
      setActiveTool('manuscript');
      setWorkspaceOpen(true);
      notify(lang === 'zh' ? `已打开工作区文件：${rel}` : `Opened ${rel}`);
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleSaveBackToWorkspace = async () => {
    if (!texWorkspace?.active_file) return;
    try {
      const res = await api.workspaceSaveFile(texWorkspace.active_file, content, preamble, postamble, texWorkspace.root_dir);
      setOriginalContent(content);
      setLastExportPath(res.full_path);
      notify(lang === 'zh' ? `已按原格式保存回工作区（已自动备份 .bak）：${res.full_path}` : `Saved to ${res.full_path}`, res.full_path);
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleOpenWorkspaceFigureInPatcher = async (rel: string) => {
    try {
      const insp = await api.workspaceFigurePatcher(rel);
      if (insp.kind === 'svg') {
        setPatcherSvg(insp.svg);
      } else {
        setIncomingRaster({ id: Date.now(), image_b64: insp.image_b64, width: insp.width, height: insp.height, boxes: insp.boxes || [] });
      }
      openToolStudio('patcher', false);
      notify(
        lang === 'zh'
          ? `已载入工作区图片 ${rel}${insp.boxes?.length ? `（自动识别 ${insp.boxes.length} 个可拖动文字框）` : ''}`
          : `Loaded ${rel} into Figure Patcher`,
      );
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleSendWorkspaceFigureToChat = async (rel: string) => {
    try {
      const res = await api.workspaceFigureDataUrl(rel);
      setExternalAttachImg({ id: Date.now(), dataUrl: res.data_url });
      notify(lang === 'zh' ? `已将工作区图片 ${rel} 附带到左侧对话框` : `Attached ${rel} to chat`);
    } catch (e: any) {
      notify(e.message);
    }
  };

  const openToolStudio = (st: StudioId, byAgent = false) => {
    if (st !== 'manuscript' && sourceSplitFocus) {
      handleSourceSplitFocusChange(false);
    }
    setActiveTool(st);
    setAutoOpened(byAgent);
    setWorkspaceOpen(true);
    if (st === 'diagrams') setSidebarOpen(false);
  };

  const handlePersistDiagram = (bp: DiagramBlueprint, asNew = false) => {
    const titleStr = (bp.title || '未命名流程图').trim();
    if (asNew || !activeDiagramId) {
      const id = `dg-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`;
      const item: SavedDiagramItem = { id, title: titleStr, projectId: activeProject.id, updatedAt: Date.now(), blueprint: bp };
      setSavedDiagrams((prev) => [item, ...prev].slice(0, 30));
      setActiveDiagramId(id);
      return;
    }
    setSavedDiagrams((prev) => {
      const exists = prev.some((d) => d.id === activeDiagramId);
      if (!exists) {
        const item: SavedDiagramItem = { id: activeDiagramId, title: titleStr, projectId: activeProject.id, updatedAt: Date.now(), blueprint: bp };
        return [item, ...prev].slice(0, 30);
      }
      return prev.map((d) => (d.id === activeDiagramId ? { ...d, title: titleStr, updatedAt: Date.now(), blueprint: bp } : d));
    });
  };

  const handleDeleteSavedDiagram = (id: string) => {
    setSavedDiagrams((prev) => {
      const next = prev.filter((d) => d.id !== id);
      if (activeDiagramId === id) setActiveDiagramId(next[0]?.id || '');
      return next;
    });
    notify(lang === 'zh' ? '已删除该流程图记录' : 'Deleted saved diagram');
  };

  const handleNewChat = () => {
    const ns: ChatSession = { id: `s-${Date.now()}`, title: lang === 'zh' ? '新对话' : 'New Chat', messages: [], updatedAt: Date.now() };
    setSessions((prev) => [ns, ...prev]);
    setActiveSessionId(ns.id);
  };

  const handleUpdateSessionMessages = (sessionId: string, updater: (prev: ChatMessage[]) => ChatMessage[]) => {
    setSessions((prev) =>
      prev.map((s) => {
        if (s.id !== sessionId) return s;
        const nextMsgs = updater(s.messages);
        const firstUser = nextMsgs.find((m) => m.role === 'user' && m.content.trim());
        const nextTitle =
          s.title === '新对话' || s.title === 'New Chat'
            ? firstUser
              ? firstUser.content.trim().slice(0, 20)
              : s.title
            : s.title;
        return { ...s, title: nextTitle, messages: nextMsgs, updatedAt: Date.now() };
      }),
    );
  };

  const handleStreamingChange = (sessionId: string, running: boolean, ctrl?: AbortController) => {
    if (running && ctrl) {
      abortMapRef.current[sessionId] = ctrl;
    } else if (!running) {
      delete abortMapRef.current[sessionId];
    }
    setStreamingMap((prev) => {
      if (running) return { ...prev, [sessionId]: true };
      const next = { ...prev };
      delete next[sessionId];
      return next;
    });
  };

  const handleAbortSession = (sessionId: string) => {
    abortMapRef.current[sessionId]?.abort();
    delete abortMapRef.current[sessionId];
  };

  const handleImportFiles = async (files: File[], fullPaths?: string[]) => {
    if (!files.length) return;
    const added: PaperProject[] = [];
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      const fp = fullPaths?.[i];
      try {
        const doc = await api.importFile(file);
        const proj: PaperProject = {
          id: `p-${Date.now()}-${i}-${Math.random().toString(36).slice(2, 5)}`,
          name: shortWorkspaceName(file.name || doc.title),
          kind: inferProjectKind(file.name, doc.source_type),
          title: doc.title || shortWorkspaceName(file.name),
          author: doc.author || '',
          content: doc.content || '',
          originalContent: doc.content || '',
          preamble: doc.preamble || '',
          postamble: doc.postamble || '',
          venue: 'CVPR / ICCV',
          bibtex: '',
          sourcePath: fp || file.name,
          sourceFilename: doc.filename || file.name,
          sourceDocId: doc.doc_id || undefined,
          pdfDocId: doc.pdf_doc_id || undefined,
          pdfPageCount: doc.pdf_page_count || undefined,
          texWorkspace: null,
          updatedAt: Date.now(),
        };
        added.push(proj);
      } catch (e: any) {
        notify(`${file.name}: ${e.message}`);
      }
    }
    if (added.length > 0) {
      setProjects((prev) => [...added, ...prev]);
      setActiveProjectId(added[0].id);
      api.workspaceActivate(null).catch(() => {});
      openToolStudio('manuscript', false);
      notify(
        added.length === 1
          ? (lang === 'zh' ? `已新建论文工作区「${added[0].name}」（对话中输入 @ 可随时引用）` : `Created workspace: ${added[0].name}`)
          : (lang === 'zh' ? `已批量导入 ${added.length} 篇论文工作区（对话中输入 @ 可同时引用对比）` : `Imported ${added.length} paper workspaces`),
        fullPaths?.[0],
      );
    }
  };

  const triggerNativeOrWebImport = async () => {
    const pyApi = window.pywebview?.api;
    if (pyApi?.pick_import_file) {
      try {
        const res = await pyApi.pick_import_file();
        if (res?.cancelled || !res?.ok) return;
        const rawList = res.files?.length
          ? res.files
          : res.b64 && res.filename
            ? [{ path: res.path || res.filename, filename: res.filename, b64: res.b64 }]
            : [];
        if (!rawList.length) return;
        const files: File[] = [];
        const paths: string[] = [];
        for (const item of rawList) {
          const bin = atob(item.b64);
          const arr = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
          files.push(new File([arr], item.filename));
          paths.push(item.path);
        }
        await handleImportFiles(files, paths);
        return;
      } catch (e: any) {
        notify(e.message);
        return;
      }
    }
    quickImportRef.current?.click();
  };

  const handleOmniUiAction = (evt: any, sourceSessionId: string) => {
    const uid = Date.now() + Math.random();
    const isForeground = sourceSessionId === activeSessionIdRef.current;
    const focusStudio = (st: StudioId, bgNote?: string) => {
      if (isForeground) {
        openToolStudio(st, true);
      } else {
        notify(bgNote || (lang === 'zh' ? '后台并发对话已完成任务，可在左侧历史切换查看' : 'Background chat finished its task'));
      }
    };
    if (evt.action === 'load_diagram' && evt.blueprint) {
      setExternalDiagram({ id: uid, blueprint: evt.blueprint });
      handlePersistDiagram(evt.blueprint, true);
      focusStudio('diagrams', lang === 'zh' ? '后台对话已绘成顶刊流程图并自动保存，点击左侧对话或「PPT」标签查看' : 'Background chat finished diagram');
      if (isForeground) notify(lang === 'zh' ? 'Agent 已绘成流程图并自动保存至本机' : 'Agent opened Diagram Studio');
    } else if (evt.action === 'refine_diagram') {
      setDiagramRefinement({
        id: uid,
        venue_theme: evt.venue_theme,
        custom_colors: evt.custom_colors,
        node_updates: evt.node_updates,
      });
      focusStudio('diagrams');
      if (isForeground) notify(lang === 'zh' ? '已按你的要求微调流程图风格与框内图示' : 'Refined diagram styling & nodes');
    } else if (evt.action === 'load_chart' || evt.action === 'load_table') {
      setExternalChart({
        id: uid,
        sub_mode: evt.sub_mode || (evt.action === 'load_table' ? 'table' : 'figure'),
        csv_text: evt.csv_text || '',
        chart_type: evt.chart_type,
        title: evt.title,
        ylabel: evt.ylabel,
        venue: evt.venue,
        caption: evt.caption,
        label: evt.label,
        lower_is_better: evt.lower_is_better,
      });
      focusStudio('charts', lang === 'zh' ? '后台对话已生成图表/三线表，可在「绘图」工作台查看' : 'Background chat finished chart/table');
    } else if (evt.action === 'update_manuscript' && typeof evt.content === 'string') {
      setContent(evt.content);
      focusStudio('manuscript');
    } else if (evt.action === 'push_edits') {
      setExternalManuscript({
        id: uid,
        edits: evt.edits,
        stream_text: evt.stream_text,
        polish_scope: evt.polish_scope,
      });
      focusStudio('manuscript', lang === 'zh' ? '后台对话已生成逐句润色/翻译卡片，可在「论文」工作台审校' : 'Background chat pushed manuscript edits');
    } else if (evt.action === 'open_formula_studio') {
      setExternalManuscript({ id: uid, center_view: 'formula' });
      focusStudio('manuscript');
    } else if (evt.action === 'load_patcher_svg' && evt.svg) {
      setPatcherSvg(evt.svg);
      focusStudio('patcher');
    } else if (evt.action === 'load_patcher_raster' && evt.image_b64) {
      setIncomingRaster({ id: uid, image_b64: evt.image_b64, width: evt.width, height: evt.height, boxes: evt.boxes });
      focusStudio('patcher');
    } else if (evt.action === 'load_citations') {
      if (evt.bibtex) setBibtex(evt.bibtex);
      focusStudio('citations', lang === 'zh' ? '后台对话已完成引用核验，可在「Bib」查看结果' : 'Background chat finished citation audit');
    } else if (evt.action === 'switch_studio' && evt.studio && evt.studio !== 'corpus') {
      if (isForeground) openToolStudio(evt.studio, true);
    }
  };

  const activeRoute = settings?.routing?.writing;
  const activeProv = settings?.providers?.find((p) => p.id === activeRoute?.provider_id);
  const isProviderReady = Boolean(
    activeProv && (activeProv.has_key || activeProv.region === 'local') && (activeRoute?.model || activeProv.default_model),
  );

  const handleExportWord = async (forceClean = false) => {
    try {
      const tracked = !forceClean && content !== originalContent;
      const baseStem = (activeProject.sourceFilename || title || 'manuscript').replace(/\.[^.]+$/, '');
      const fallbackName = `${baseStem}${tracked ? '_tracked' : ''}.docx`;
      const res = await downloadBlob(
        '/api/manuscript/export-docx',
        {
          title,
          revised_text: content,
          original_text: originalContent,
          track_changes: tracked,
          author: settings?.preferences?.author_name || 'PaperHarness',
          doc_id: activeProject.sourceDocId || undefined,
          source_filename: activeProject.sourceFilename || undefined,
        },
        fallbackName,
      );
      if (res.saved && !res.path) {
        notify(
          tracked
            ? (lang === 'zh' ? '已按原格式导出 Word 修订版 .docx' : 'Exported Track Changes .docx')
            : (lang === 'zh' ? '已按原格式导出洁净版 .docx' : 'Exported clean .docx'),
        );
      }
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleExportLatex = async () => {
    try {
      const baseStem = (activeProject.sourceFilename || title || 'manuscript').replace(/\.[^.]+$/, '');
      const res = await downloadBlob(
        '/api/manuscript/export-latex',
        {
          title,
          content,
          preamble,
          postamble,
          source_type: activeProject.kind,
          doc_id: activeProject.sourceDocId || undefined,
          source_filename: activeProject.sourceFilename || undefined,
        },
        `${baseStem}.tex`,
      );
      if (res.saved && !res.path) notify(lang === 'zh' ? '已按原模板导出 LaTeX .tex 源码' : 'Exported .tex');
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleExportPdf = async () => {
    const pid = activeProject.pdfDocId || activeProject.sourceDocId;
    if (!pid) {
      notify(lang === 'zh' ? '当前论文没有原始 PDF 文件，无法导出原排版 PDF' : 'No original PDF available');
      return;
    }
    try {
      const baseStem = (activeProject.sourceFilename || title || 'manuscript').replace(/\.[^.]+$/, '');
      const res = await downloadBlob(
        '/api/manuscript/export-pdf',
        {
          doc_id: pid,
          title,
          revised_text: content,
          pdf_patches: activeProject.pdfPatches || [],
          source_filename: activeProject.sourceFilename || `${baseStem}.pdf`,
        },
        `${baseStem}.pdf`,
      );
      if (res.saved && !res.path) {
        const hasChanges = content !== originalContent || (activeProject.pdfPatches?.length || 0) > 0;
        notify(
          hasChanges
            ? (lang === 'zh' ? '已按原排版原位导出修改后的 .pdf' : 'Exported in-place patched .pdf')
            : (lang === 'zh' ? '已无损导出原版 .pdf（零改动）' : 'Exported original .pdf'),
        );
      }
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleExportText = async () => {
    try {
      const origExt = (activeProject.sourceFilename || '').toLowerCase().endsWith('.txt') ? '.txt' : '.md';
      const baseStem = (activeProject.sourceFilename || title || 'manuscript').replace(/\.[^.]+$/, '');
      const res = await downloadBlob(
        '/api/manuscript/export-text',
        {
          title,
          content,
          doc_id: activeProject.sourceDocId || undefined,
          source_filename: activeProject.sourceFilename || `${baseStem}${origExt}`,
        },
        `${baseStem}${origExt}`,
      );
      if (res.saved && !res.path) notify(lang === 'zh' ? `已按原格式导出 ${origExt}` : `Exported ${origExt}`);
    } catch (e: any) {
      notify(e.message);
    }
  };

  const handleConfirmExportToFolder = async () => {
    if (confirmExporting) return;
    setConfirmExporting(true);
    try {
      const baseStem = (activeProject.sourceFilename || title || 'manuscript').replace(/\.[^.]+$/, '');
      const hasEdits = content !== originalContent || (activeProject.pdfPatches?.length || 0) > 0;
      const suffix = hasEdits ? '_已确认修改' : '';
      let res: { saved: boolean; path: string; filename: string };

      if (activeProject.kind === 'pdf' && (activeProject.pdfDocId || activeProject.sourceDocId)) {
        const pid = activeProject.pdfDocId || activeProject.sourceDocId!;
        res = await exportBlobToFolder(
          '/api/manuscript/export-pdf',
          {
            doc_id: pid,
            title,
            revised_text: content,
            pdf_patches: activeProject.pdfPatches || [],
            source_filename: activeProject.sourceFilename || `${baseStem}.pdf`,
          },
          `${baseStem}${suffix}.pdf`,
        );
      } else if (activeProject.kind === 'latex_dir' && texWorkspace) {
        if (texWorkspace.active_file && content !== originalContent) {
          await api.workspaceSaveFile(texWorkspace.active_file, content, preamble, postamble, texWorkspace.root_dir);
          setOriginalContent(content);
        }
        const safeProj = (texWorkspace.project_name || baseStem || 'paper').replace(/[^\w\u4e00-\u9fa5.-]/g, '_');
        res = await exportBlobToFolder(
          '/api/workspace/export-submission-zip',
          { root_dir: texWorkspace.root_dir },
          `${safeProj}${suffix}_submission.zip`,
        );
      } else if (activeProject.kind === 'tex') {
        res = await exportBlobToFolder(
          '/api/manuscript/export-latex',
          {
            title,
            content,
            preamble,
            postamble,
            source_type: activeProject.kind,
            doc_id: activeProject.sourceDocId || undefined,
            source_filename: activeProject.sourceFilename || `${baseStem}.tex`,
          },
          `${baseStem}${suffix}.tex`,
        );
      } else if (activeProject.kind === 'md') {
        const origExt = (activeProject.sourceFilename || '').toLowerCase().endsWith('.txt') ? '.txt' : '.md';
        res = await exportBlobToFolder(
          '/api/manuscript/export-text',
          {
            title,
            content,
            doc_id: activeProject.sourceDocId || undefined,
            source_filename: activeProject.sourceFilename || `${baseStem}${origExt}`,
          },
          `${baseStem}${suffix}${origExt}`,
        );
      } else {
        // Word (.docx) or sample -> export clean finalized .docx preserving 100% original Word formatting
        res = await exportBlobToFolder(
          '/api/manuscript/export-docx',
          {
            title,
            revised_text: content,
            original_text: originalContent,
            track_changes: false,
            author: settings?.preferences?.author_name || 'PaperHarness',
            doc_id: activeProject.sourceDocId || undefined,
            source_filename: activeProject.sourceFilename || `${baseStem}.docx`,
          },
          `${baseStem}${suffix}.docx`,
        );
      }

      setLastExportPath(res.path);
      notify(
        lang === 'zh'
          ? `已确认修改并直接导出到导出文件夹：${res.filename}`
          : `Confirmed edits & exported to folder: ${res.filename}`,
        res.path,
      );
    } catch (e: any) {
      notify(e?.message || (lang === 'zh' ? '导出到导出文件夹失败' : 'Export to folder failed'));
    } finally {
      setConfirmExporting(false);
    }
  };

  const activeStudioInfo = studioMeta.find((s) => s.id === activeTool);

  return (
    <div
      className="desktop-root"
      onDragOver={(e) => {
        const hasDirOrZip = Array.from(e.dataTransfer?.items || []).some(
          (it) => it.kind === 'file' && ((it as any).webkitGetAsEntry?.()?.isDirectory || it.type === 'application/zip' || it.type === 'application/x-zip-compressed'),
        );
        if (hasDirOrZip) {
          e.preventDefault();
          setFolderDragOver(true);
        }
      }}
      onDragLeave={(e) => {
        if (e.currentTarget === e.target) setFolderDragOver(false);
      }}
      onDrop={handleGlobalDrop}
    >
      <input
        ref={wsZipInputRef}
        type="file"
        accept=".zip"
        style={{ display: 'none' }}
        onChange={async (e) => {
          const f = e.target.files?.[0];
          if (f) {
            try {
              applyLoadedWorkspace(await api.workspaceImportZip(f));
            } catch (err: any) {
              notify(err.message);
            }
          }
          e.target.value = '';
        }}
      />
      {folderDragOver && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 300,
            background: 'rgba(30, 58, 95, 0.14)',
            backdropFilter: 'blur(3px)',
            border: '3px dashed var(--accent)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            pointerEvents: 'none',
          }}
        >
          <div className="card" style={{ padding: '22px 32px', textAlign: 'center', boxShadow: 'var(--shadow-md)' }}>
            <FolderInput size={34} color="var(--accent)" style={{ marginBottom: 8 }} />
            <div style={{ fontFamily: 'var(--font-serif)', fontSize: 19, fontWeight: 600 }}>
              {lang === 'zh' ? '松开鼠标，直接导入整个 LaTeX 论文工作区' : 'Drop to Mount Full LaTeX Workspace'}
            </div>
            <div style={{ fontSize: 12.5, color: 'var(--ink-muted)', marginTop: 4 }}>
              {lang === 'zh' ? '自动读取所有 .tex 章节、figures/ 论文图片（含 PDF/SVG/PNG）与 .bib 文献库' : 'Auto-indexes all .tex sections, figures, and .bib references'}
            </div>
          </div>
        </div>
      )}
      {/* NATIVE FRAMELESS DESKTOP TITLEBAR (Mrite-style clean top bar, draggable in pywebview) */}
      <header className="desktop-titlebar pywebview-drag-region">
        <div className="titlebar-brand">
          <span className="brand-wordmark">PaperHarness</span>
          <span className="titlebar-sep">/</span>
          <span className="titlebar-doc" title={title}>
            {title}
          </span>
        </div>

        <div className="titlebar-right no-drag">
          {updateBadge && (
            <button
              className="titlebar-chip"
              onClick={() => openModelHub('updates')}
              style={{ borderColor: 'var(--sage-border)', color: 'var(--sage)', background: 'var(--sage-soft)', fontWeight: 600 }}
              title={lang === 'zh' ? `发现 GitHub 新版本 v${updateBadge.version}，点击一键增量热更新` : `Update available: v${updateBadge.version}`}
            >
              <RefreshCw size={12.5} /> {lang === 'zh' ? `新版 v${updateBadge.version}` : `v${updateBadge.version}`}
            </button>
          )}
          <button className="titlebar-pill" onClick={() => openModelHub('domestic')}>
            <span className={`dot-inline ${isProviderReady ? 'online' : 'offline'}`} />
            <span>
              {isProviderReady
                ? `${activeProv?.name.split(' ')[0]} · ${activeRoute?.model || activeProv?.default_model}`
                : t.cfg_api}
            </span>
          </button>

          <button className="titlebar-chip" onClick={() => setLang((l) => (l === 'zh' ? 'en' : 'zh'))} title={t.switch_lang_title}>
            {lang === 'zh' ? 'EN' : '中文'}
          </button>

          {texWorkspace && (
            <>
              <button
                className="titlebar-chip"
                onClick={handleSaveBackToWorkspace}
                title={`写回原文件：${texWorkspace.root_dir}\\${texWorkspace.active_file}`}
                style={{ borderColor: 'var(--sage-border)', color: 'var(--sage)', background: 'var(--sage-soft)' }}
              >
                <Save size={13} /> {lang === 'zh' ? `保存 ${texWorkspace.active_file}` : 'Save TeX'}
              </button>
              <button
                className="titlebar-chip"
                onClick={async () => {
                  try {
                    const fname = `${(texWorkspace.project_name || 'paper').replace(/[^\w\u4e00-\u9fa5.-]/g, '_')}_submission.zip`;
                    const overrideFiles =
                      texWorkspace.active_file && content !== originalContent
                        ? { [texWorkspace.active_file]: { content, preamble, postamble } }
                        : undefined;
                    const res = await downloadBlob(
                      '/api/workspace/export-submission-zip',
                      { root_dir: texWorkspace.root_dir, override_files: overrideFiles },
                      fname,
                    );
                    if (res.saved && !res.path) notify(lang === 'zh' ? `已打包干净投稿压缩包：${fname}` : `Exported ${fname}`);
                  } catch (e: any) {
                    notify(e.message);
                  }
                }}
                title={lang === 'zh' ? '一键清理 .aux/.log/.bak/编译PDF，打包干净的 Overleaf / arXiv 投稿包 (.zip，自动包含当前未保存修改)' : 'Export clean submission.zip (strips .aux/.log/.bak/compiled PDF)'}
              >
                <Archive size={13} /> {lang === 'zh' ? '打包投稿 .zip' : 'Submit .zip'}
              </button>
            </>
          )}

          <button
            className="titlebar-chip"
            onClick={handleConfirmExportToFolder}
            disabled={confirmExporting}
            style={{
              borderColor: 'var(--sage-border)',
              color: 'var(--sage)',
              background: 'var(--sage-soft)',
              fontWeight: 700,
            }}
            title={
              lang === 'zh'
                ? `一键确认当前修改，按原格式直接导出到默认导出文件夹（${exportsDir || 'local_data/exports'}），无需弹窗选目录`
                : `Confirm edits and export directly into default exports folder (${exportsDir || 'local_data/exports'})`
            }
          >
            {confirmExporting ? <Loader2 size={13} className="spin" /> : <CheckCircle2 size={13} />}
            {lang === 'zh' ? '确认修改导出' : 'Confirm & Export'}
          </button>

          <button
            className="titlebar-chip"
            onClick={() => api.revealPath(lastExportPath || exportsDir)}
            title={lastExportPath ? `最近导出：${lastExportPath}` : `默认导出目录：${exportsDir}`}
          >
            <FolderOpen size={13} /> {lang === 'zh' ? '导出位置' : 'Exports'}
          </button>

          {activeProject.kind === 'pdf' && activeProject.pdfDocId && (
            <button
              className="titlebar-chip accent"
              onClick={handleExportPdf}
              title={
                lang === 'zh'
                  ? 'PDF 进 → 原排版 PDF 出：未改区域 100% 保持原版 PDF，仅在主动修改/微调处原位矢量更新'
                  : 'Lossless PDF-in / PDF-out export (patches only edited regions in place)'
              }
            >
              <FileText size={13} />{' '}
              {content !== originalContent || (activeProject.pdfPatches?.length || 0) > 0
                ? (lang === 'zh' ? '原排版微调 .pdf' : 'Patched .pdf')
                : (lang === 'zh' ? '原格式 .pdf' : '.pdf')}
            </button>
          )}

          {activeProject.kind === 'md' && (
            <button
              className="titlebar-chip accent"
              onClick={handleExportText}
              title={lang === 'zh' ? '按原格式无损导出 Markdown / 文本文件（保留原始换行与编码）' : 'Export lossless original .md / .txt'}
            >
              <FileText size={13} />{' '}
              {(activeProject.sourceFilename || '').toLowerCase().endsWith('.txt')
                ? (lang === 'zh' ? '原格式 .txt' : '.txt')
                : (lang === 'zh' ? '原格式 .md' : '.md')}
            </button>
          )}

          <button
            className={`titlebar-chip ${activeProject.kind === 'tex' || activeProject.kind === 'latex_dir' ? 'accent' : ''}`}
            onClick={handleExportLatex}
            title={
              activeProject.kind === 'tex' || activeProject.kind === 'latex_dir'
                ? (lang === 'zh' ? '原格式无损导出 .tex（100% 保留原始导言区、宏包、注释、换行与编码）' : 'Lossless original-template .tex export')
                : (lang === 'zh' ? '另存为 LaTeX .tex（跨格式转换）' : t.export_tex)
            }
          >
            <FileCode2 size={13} /> {activeProject.kind === 'tex' || activeProject.kind === 'latex_dir' ? (lang === 'zh' ? '原格式 .tex' : '.tex') : '.tex'}
          </button>

          {activeProject.kind === 'docx' && content !== originalContent && (
            <button
              className="titlebar-chip"
              onClick={() => handleExportWord(true)}
              title={lang === 'zh' ? '导出洁净版 Word（不含修订红线，100% 保留原文档字体、页边距、页眉页脚、分栏、插图、表格与公式）' : 'Export clean .docx preserving 100% original formatting'}
            >
              <FileText size={13} /> {lang === 'zh' ? '洁净 .docx' : 'Clean .docx'}
            </button>
          )}

          <button
            className={`titlebar-chip ${activeProject.kind === 'docx' || activeProject.kind === 'sample' ? 'accent' : ''}`}
            onClick={() => handleExportWord(false)}
            title={
              activeProject.kind === 'docx'
                ? (lang === 'zh' ? '基于原 Word 模板原位更新（100% 保留原字体、页边距、页眉页脚、分栏、插图、表格、引用域与公式）' : 'Lossless in-place .docx export preserving 100% original layout')
                : activeProject.kind === 'pdf'
                  ? (lang === 'zh' ? '另存为单栏 Word（跨格式转换；如需 100% 保持原 PDF 排版请点左侧「原格式 .pdf」）' : 'Convert to clean .docx (use .pdf export for exact original PDF layout)')
                  : t.export_docx
            }
          >
            <FileText size={13} />{' '}
            {activeProject.kind === 'docx'
              ? content !== originalContent
                ? (lang === 'zh' ? '原格式修订 .docx' : 'Tracked .docx')
                : (lang === 'zh' ? '原格式 .docx' : '.docx')
              : content !== originalContent
                ? (lang === 'zh' ? '修订 .docx' : 'Tracked')
                : '.docx'}
          </button>

          <div className="win-controls">
            <button className="win-btn" title="最小化" onClick={() => window.pywebview?.api?.minimize?.()}>
              <Minus size={13.5} />
            </button>
            <button className="win-btn" title="最大化 / 还原" onClick={() => window.pywebview?.api?.toggle_maximize?.()}>
              <Maximize2 size={12} />
            </button>
            <button className="win-btn close" title="关闭" onClick={() => window.pywebview?.api?.close?.()}>
              <X size={14} />
            </button>
          </div>
        </div>
      </header>

      {/* MAIN 4-COLUMN MRITE-INSPIRED DESKTOP BODY */}
      <div className="desktop-body">
        {/* 1. FAR-LEFT SLIM ICON RAIL */}
        <nav className="icon-rail" aria-label="Workspace Navigation">
          <button
            className={`rail-icon-btn ${activeTool === null ? 'active' : ''}`}
            title={lang === 'zh' ? '对话主页' : 'Conversation Home'}
            onClick={() => {
              if (sourceSplitFocus) handleSourceSplitFocusChange(false);
              setActiveTool(null);
              setWorkspaceOpen(true);
              setSidebarOpen(true);
            }}
          >
            <Home size={18} strokeWidth={1.85} />
          </button>

          {studioMeta.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={`rail-icon-btn ${activeTool === id ? 'active' : ''}`}
              title={label}
              onClick={() => openToolStudio(id, false)}
            >
              <Icon size={17.5} strokeWidth={1.8} />
            </button>
          ))}

          <div className="rail-spacer" />

          <button
            className="rail-icon-btn"
            title={lang === 'zh' ? '长期科研记忆管理' : 'Research Memory'}
            onClick={() => openModelHub('memory')}
          >
            <Brain size={17} />
          </button>

          <button
            className="rail-icon-btn"
            title={lang === 'zh' ? '多模态术语库与联网搜索设置' : 'Glossary & Web Search'}
            onClick={() => openModelHub('glossary_search')}
          >
            <BookOpen size={17} />
          </button>

          <button
            className="rail-icon-btn"
            title={lang === 'zh' ? '检查 GitHub 新版本与增量热更新' : 'Check Updates'}
            onClick={() => openModelHub('updates')}
            style={{ position: 'relative' }}
          >
            <RefreshCw size={16} />
            {updateBadge && <span className="status-dot online" />}
          </button>

          <button
            data-font-trigger="true"
            className={`rail-text-chip ${fontPopoverOpen || uiZoom !== 100 || uiFontPreset !== 'default' ? 'active' : ''}`}
            title={lang === 'zh' ? `字体与字号调节 (${uiZoom}%)` : `Font & Zoom (${uiZoom}%)`}
            onClick={() => setFontPopoverOpen((v) => !v)}
          >
            {uiZoom === 100 ? 'Aa' : `${uiZoom}%`}
          </button>

          {fontPopoverOpen && (
            <div ref={fontPopoverRef} className="font-zoom-popover view-fade" role="dialog" aria-label={lang === 'zh' ? '字体与字号调节' : 'Font & Zoom'}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
                <span style={{ fontWeight: 700, fontSize: 13, color: 'var(--ink-primary)' }}>
                  {lang === 'zh' ? '字体与字号调节' : 'Font & Scale'}
                </span>
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  style={{ height: 24, padding: '0 6px', fontSize: 11.5 }}
                  onClick={() => {
                    setUiZoom(100);
                    setUiFontPreset('default');
                  }}
                >
                  {lang === 'zh' ? '恢复默认' : 'Reset'}
                </button>
              </div>

              <div className="field-label" style={{ marginBottom: 6 }}>
                {lang === 'zh' ? `全局字号缩放 (${uiZoom}%)` : `UI Scale (${uiZoom}%)`}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ flex: 1, height: 30 }}
                  onClick={() => setUiZoom((z) => Math.max(80, z - 5))}
                  disabled={uiZoom <= 80}
                >
                  A-
                </button>
                <span className="mono" style={{ minWidth: 46, textAlign: 'center', fontWeight: 700, fontSize: 13 }}>
                  {uiZoom}%
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  style={{ flex: 1, height: 30 }}
                  onClick={() => setUiZoom((z) => Math.min(140, z + 5))}
                  disabled={uiZoom >= 140}
                >
                  A+
                </button>
              </div>
              <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap', marginBottom: 12 }}>
                {[85, 90, 100, 110, 120, 130].map((pct) => (
                  <button
                    key={pct}
                    type="button"
                    className={`font-preset-chip ${uiZoom === pct ? 'active' : ''}`}
                    onClick={() => setUiZoom(pct)}
                  >
                    {pct}%
                  </button>
                ))}
              </div>

              <div className="field-label" style={{ marginBottom: 6 }}>
                {lang === 'zh' ? '界面与阅读字体' : 'Font Family'}
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {UI_FONT_PRESETS.map((fp) => (
                  <button
                    key={fp.id}
                    type="button"
                    className={`font-family-option ${uiFontPreset === fp.id ? 'active' : ''}`}
                    style={{ fontFamily: fp.sans }}
                    onClick={() => setUiFontPreset(fp.id)}
                  >
                    <span>{lang === 'zh' ? fp.labelZh : fp.labelEn}</span>
                    {uiFontPreset === fp.id && <span style={{ fontSize: 11, fontWeight: 700 }}>✓</span>}
                  </button>
                ))}
              </div>

              <div style={{ marginTop: 9, fontSize: 11, color: 'var(--ink-muted)' }}>
                {lang === 'zh' ? '快捷键：Ctrl + / - 缩放，Ctrl + 0 复位' : 'Shortcuts: Ctrl + / - zoom, Ctrl + 0 reset'}
              </div>
            </div>
          )}

          <button
            className="rail-icon-btn"
            title={theme === 'paper' ? t.switch_theme_dark : t.switch_theme_light}
            onClick={() => setTheme((cur) => (cur === 'paper' ? 'ink' : 'paper'))}
          >
            {theme === 'paper' ? <Moon size={16.5} /> : <Sun size={16.5} />}
          </button>

          <button className="rail-icon-btn" title={t.hub_title} onClick={() => openModelHub('domestic')} style={{ position: 'relative' }}>
            <Settings size={17} />
            <span className={`status-dot ${isProviderReady ? 'online' : 'offline'}`} />
          </button>
        </nav>

        {/* 2. LEFT PROJECTS & CONVERSATION HISTORY SIDEBAR (Mrite style) */}
        {sidebarOpen && (
          <aside className="history-sidebar">
            <div className="history-head">
              <span className="history-brand">PaperHarness</span>
              <input
                ref={quickImportRef}
                type="file"
                accept=".docx,.tex,.pdf,.md,.txt"
                multiple
                style={{ display: 'none' }}
                onChange={(e) => {
                  if (e.target.files?.length) handleImportFiles(Array.from(e.target.files));
                  e.target.value = '';
                }}
              />
              <div style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                <button className="icon-flat-btn" title={lang === 'zh' ? '导入整个 LaTeX 论文文件夹（新建工作区）' : 'Open LaTeX Folder'} onClick={triggerOpenLatexFolder}>
                  <FolderInput size={15} />
                </button>
                <button className="icon-flat-btn" title={lang === 'zh' ? '导入一篇或多篇论文 (.docx/.tex/.pdf)' : 'Import paper files (multi-select)'} onClick={triggerNativeOrWebImport}>
                  <FileUp size={15} />
                </button>
              </div>
            </div>

            <button className="new-chat-row" onClick={handleNewChat}>
              <SquarePen size={14.5} />
              <span>{lang === 'zh' ? '新对话' : 'New Chat'}</span>
            </button>

            <div className="history-scroll">
              <div className="history-group-title" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span>{lang === 'zh' ? `论文工作区 (${projects.length})` : `Papers (${projects.length})`}</span>
                <div style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}>
                  <button
                    className="icon-flat-btn"
                    style={{ width: 20, height: 20 }}
                    title={lang === 'zh' ? '导入多篇论文文件（每篇新建独立工作区）' : 'Import paper files'}
                    onClick={triggerNativeOrWebImport}
                  >
                    <FileUp size={12} />
                  </button>
                  <button
                    className="icon-flat-btn"
                    style={{ width: 20, height: 20 }}
                    title={lang === 'zh' ? '导入整个 LaTeX 论文目录' : 'Import LaTeX folder'}
                    onClick={triggerOpenLatexFolder}
                  >
                    <FolderInput size={12} />
                  </button>
                </div>
              </div>
              {projects.map((p) => {
                const isActive = p.id === activeProject.id;
                const tagText =
                  p.kind === 'latex_dir'
                    ? 'LaTeX'
                    : p.kind === 'pdf'
                      ? 'PDF'
                      : p.kind === 'docx'
                        ? 'Word'
                        : p.kind === 'tex'
                          ? 'TeX'
                          : p.kind === 'sample'
                            ? (lang === 'zh' ? '示例' : 'Demo')
                            : (lang === 'zh' ? '文档' : 'Doc');
                return (
                  <React.Fragment key={p.id}>
                    <div
                      className={`history-item ${isActive ? 'active' : ''}`}
                      title={`${p.title}${p.sourcePath ? `\n路径：${p.sourcePath}` : ''}\n${lang === 'zh' ? '点击切换工作区；点 @ 在对话中引用；点垃圾桶删除' : 'Click to open, @ to cite, trash to delete'}`}
                      onClick={() => handleSelectProject(p.id, true)}
                    >
                      <span className="history-item-text">{p.name}</span>
                      <span className="mini-tag">{tagText}</span>
                      <button
                        className="icon-flat-btn"
                        style={{ width: 20, height: 20, flexShrink: 0 }}
                        title={lang === 'zh' ? `在对话中 @引用「${p.name}」` : `Cite @${p.name} in chat`}
                        onClick={(e) => {
                          e.stopPropagation();
                          setExternalMentionProject({ id: Date.now() + Math.random(), projectId: p.id });
                          notify(lang === 'zh' ? `已添加 @${p.name} 到对话框引用` : `Cited @${p.name}`);
                        }}
                      >
                        <AtSign size={11.5} />
                      </button>
                      <button
                        className="history-del"
                        title={lang === 'zh' ? `删除论文工作区「${p.name}」` : `Delete workspace ${p.name}`}
                        onClick={(e) => {
                          e.stopPropagation();
                          handleDeleteProject(p.id);
                        }}
                      >
                        <Trash2 size={12} />
                      </button>
                    </div>
                    {/* Nested LaTeX Workspace File Tree directly beneath the active LaTeX project */}
                    {isActive && p.texWorkspace && (
                      <div className="sidebar-subfiles">
                        {p.texWorkspace.tex_files.map((f) => (
                          <button
                            key={f.rel}
                            className="tree-row"
                            style={{
                              fontWeight: p.texWorkspace?.active_file === f.rel ? 700 : 400,
                              color: p.texWorkspace?.active_file === f.rel ? 'var(--accent)' : undefined,
                            }}
                            onClick={() => handleOpenWorkspaceTex(f.rel)}
                          >
                            <FileText size={11.5} color="var(--accent)" style={{ flexShrink: 0 }} />
                            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{f.rel}</span>
                          </button>
                        ))}
                        {p.texWorkspace.bib_files.map((bf) => (
                          <button key={bf.rel} className="tree-row" onClick={() => openToolStudio('citations', false)}>
                            <BookMarked size={11.5} color="var(--sage)" style={{ flexShrink: 0 }} />
                            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{bf.rel}</span>
                          </button>
                        ))}
                        {p.texWorkspace.data_files.map((df) => (
                          <button
                            key={df.rel}
                            className="tree-row"
                            onClick={async () => {
                              const r = await api.workspaceReadFile(df.rel);
                              setExternalChart({ id: Date.now(), sub_mode: 'figure', csv_text: r.content, title: df.name });
                              openToolStudio('charts', false);
                            }}
                          >
                            <BarChart3 size={11.5} color="var(--amber)" style={{ flexShrink: 0 }} />
                            <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{df.rel}</span>
                          </button>
                        ))}
                        {p.texWorkspace.figures.map((fg) => (
                          <div key={fg.rel} style={{ display: 'flex', alignItems: 'center', gap: 2 }}>
                            <button
                              className="tree-row"
                              style={{ flex: 1, minWidth: 0 }}
                              title={lang === 'zh' ? `点名称在「安全改图文字」打开 ${fg.rel}` : `Edit text in ${fg.rel}`}
                              onClick={() => handleOpenWorkspaceFigureInPatcher(fg.rel)}
                            >
                              <Type size={11} color="var(--violet)" style={{ flexShrink: 0 }} />
                              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{fg.rel}</span>
                            </button>
                            <button
                              className="icon-flat-btn"
                              style={{ width: 20, height: 20, flexShrink: 0 }}
                              title={lang === 'zh' ? `把 ${fg.name} 附带到对话框` : `Send ${fg.name} to chat`}
                              onClick={() => handleSendWorkspaceFigureToChat(fg.rel)}
                            >
                              <ImagePlus size={11} />
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </React.Fragment>
                );
              })}

              <div className="history-group-title" style={{ marginTop: 14 }}>
                {lang === 'zh' ? '科研工作台' : 'Tools'}
              </div>
              {studioMeta.map((st) => (
                <button key={st.id} className={`history-item ${activeTool === st.id ? 'active' : ''}`} onClick={() => openToolStudio(st.id, false)}>
                  <span className="history-item-text">{st.label}</span>
                  <span className="mini-tag">{st.tag}</span>
                </button>
              ))}
              <button className="history-item" onClick={() => openModelHub('glossary_search')}>
                <span className="history-item-text">{lang === 'zh' ? '术语库与联网搜索' : 'Glossary & Search'}</span>
                <span className="mini-tag">{lang === 'zh' ? '查词' : 'Web'}</span>
              </button>

              <div className="history-group-title" style={{ marginTop: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <span>{lang === 'zh' ? '对话历史' : 'History'}</span>
                {runningCount > 0 && (
                  <span style={{ fontSize: 10.5, color: 'var(--accent)', fontWeight: 600 }}>
                    {lang === 'zh' ? `${runningCount} 并发中` : `${runningCount} running`}
                  </span>
                )}
              </div>
              {sessions.map((s) => (
                <div
                  key={s.id}
                  className={`history-item ${s.id === activeSession.id ? 'active' : ''}`}
                  onClick={() => setActiveSessionId(s.id)}
                >
                  {streamingMap[s.id] && <Loader2 size={12.5} className="spin" color="var(--accent)" style={{ flexShrink: 0 }} />}
                  <span className="history-item-text">{s.title}</span>
                  {sessions.length > 1 && (
                    <button
                      className="history-del"
                      title="删除"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleAbortSession(s.id);
                        const rest = sessions.filter((x) => x.id !== s.id);
                        setSessions(rest);
                        if (activeSessionId === s.id && rest[0]) setActiveSessionId(rest[0].id);
                      }}
                    >
                      <Trash2 size={12} />
                    </button>
                  )}
                </div>
              ))}
            </div>
          </aside>
        )}

        {/* 3. PRIMARY CONVERSATION PANE (Auto-collapses when Source 50/50 Split Preview is expanded!) */}
        {!sourceSplitFocus && (
          <ConversationPane
            lang={lang}
            sessionId={activeSession.id}
            sessionTitle={activeSession.title}
            messages={activeSession.messages}
            projects={projects}
            activeProjectId={activeProject.id}
            isStreaming={Boolean(streamingMap[activeSession.id])}
            runningCount={runningCount}
            sidebarOpen={sidebarOpen}
            workspaceOpen={workspaceOpen}
            workspaceContext={{
              studio: activeTool || 'manuscript',
              source_type: activeProject.kind,
              title,
              venue,
              manuscript: content,
              bibtex,
              latex_workspace: texWorkspace
                ? {
                    root_dir: texWorkspace.root_dir,
                    active_file: texWorkspace.active_file,
                    tex_files: texWorkspace.tex_files.map((f) => f.rel),
                    figures: texWorkspace.figures.map((f) => f.rel),
                  }
                : null,
            }}
            externalAttachImage={externalAttachImg}
            externalMentionProject={externalMentionProject}
            onSelectProject={(pid) => handleSelectProject(pid, true)}
            onMessagesChange={handleUpdateSessionMessages}
            onStreamingChange={handleStreamingChange}
            onAbortSession={handleAbortSession}
            onToggleSidebar={() => setSidebarOpen((v) => !v)}
            onToggleWorkspace={() => setWorkspaceOpen((v) => !v)}
            onNewChat={handleNewChat}
            onImportDocFiles={(files) => handleImportFiles(files)}
            onPickImportDoc={triggerNativeOrWebImport}
            onOpenModelHub={() => openModelHub('domestic')}
            onUiAction={handleOmniUiAction}
            onJumpStudio={(st) => openToolStudio(st, false)}
            onNotify={notify}
          />
        )}

        {/* 4. DYNAMIC AUTO-OPEN TOOL WORKSPACE STAGE */}
        {workspaceOpen && (
          <main className="dynamic-workspace">
            {activeTool === null ? (
              /* Calm Mrite-style Idle Canvas — Agent auto-opens the exact right studio when you chat! */
              <div className="idle-stage view-fade">
                <div className="hero-watermark" aria-hidden="true">
                  PaperHarness
                </div>
                <div className="idle-stage-inner">
                  <div className="idle-caption">
                    {lang === 'zh'
                      ? '在左侧直接对话，Agent 会自动决定并打开对应工具页面；也可从下方快速进入'
                      : 'Chat on the left — the Agent automatically opens the right tool here, or pick one below'}
                  </div>
                  <div className="idle-pills">
                    <button className="idle-pill" onClick={triggerOpenLatexFolder}>
                      <FolderInput size={16} color="var(--accent)" />
                      <span>{lang === 'zh' ? '打开 / 拖入整个 LaTeX 论文文件夹（含图片与 Bib）' : 'Open / Drop Full LaTeX Folder'}</span>
                    </button>
                    <button className="idle-pill" onClick={triggerNativeOrWebImport}>
                      <FileUp size={16} color="var(--accent)" />
                      <span>{lang === 'zh' ? '导入单个文档 (.docx / .tex / .pdf)' : 'Import Single Manuscript'}</span>
                    </button>
                    <button className="idle-pill" onClick={() => openToolStudio('diagrams', false)}>
                      <Network size={16} color="var(--accent)" />
                      <span>{lang === 'zh' ? '顶刊流程图 · 多智能体绘 PPT' : 'Architecture Diagram · PPTX'}</span>
                    </button>
                    <button className="idle-pill" onClick={() => openToolStudio('charts', false)}>
                      <BarChart3 size={16} color="var(--accent)" />
                      <span>{lang === 'zh' ? '智能数据绘图与三线表 (600 DPI)' : 'Smart Data Figures & Tables'}</span>
                    </button>
                    <button className="idle-pill" onClick={() => openToolStudio('patcher', false)}>
                      <Type size={16} color="var(--accent)" />
                      <span>{lang === 'zh' ? '安全改图文字（拖拽定位校验）' : 'Safe Text-Only Figure Patcher'}</span>
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              /* Auto-Opened Full Interactive Tool Studio */
              <div className="active-studio-wrap">
                <div className="studio-strip">
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0, overflow: 'hidden' }}>
                    <span className="studio-badge">
                      {autoOpened ? (lang === 'zh' ? 'Agent 自动打开 · ' : 'Auto · ') : ''}
                      {activeStudioInfo?.label}
                    </span>
                    <div className="studio-mini-tabs">
                      {studioMeta.map((st) => (
                        <button
                          key={st.id}
                          className={`mini-tab ${activeTool === st.id ? 'active' : ''}`}
                          onClick={() => {
                            if (st.id !== 'manuscript' && sourceSplitFocus) handleSourceSplitFocusChange(false);
                            setActiveTool(st.id);
                            setAutoOpened(false);
                          }}
                        >
                          {st.tag}
                        </button>
                      ))}
                    </div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexShrink: 0 }}>
                    {sourceSplitFocus && (
                      <button
                        className="btn btn-sm"
                        style={{ height: 26, fontSize: 11.5 }}
                        onClick={() => handleSourceSplitFocusChange(false)}
                        title={lang === 'zh' ? '恢复左侧对话栏与论文列表' : 'Restore chat & sidebar'}
                      >
                        {lang === 'zh' ? '恢复对话栏' : 'Show Chat'}
                      </button>
                    )}
                    <button
                      className="icon-flat-btn"
                      onClick={() => {
                        if (sourceSplitFocus) handleSourceSplitFocusChange(false);
                        setActiveTool(null);
                      }}
                      title={lang === 'zh' ? '收起工作台返回简洁画布' : 'Return to clean canvas'}
                    >
                      <X size={15.5} />
                    </button>
                  </div>
                </div>

                <div key={activeTool} className="studio-enter">
                  {activeTool === 'manuscript' && (
                    <ManuscriptStudio
                      lang={lang}
                      t={t}
                      title={title}
                      author={activeProject.author}
                      sourceKind={activeProject.kind}
                      sourceDocId={activeProject.sourceDocId}
                      content={content}
                      originalContent={originalContent}
                      venue={venue}
                      bibtex={bibtex}
                      pdfDocId={activeProject.pdfDocId}
                      pdfPatches={activeProject.pdfPatches || []}
                      onPdfPatchesChange={setPdfPatches}
                      compiledPdf={texWorkspace?.compiled_pdf}
                      externalAction={externalManuscript}
                      hasWorkspace={Boolean(texWorkspace)}
                      workspaceRootDir={texWorkspace?.root_dir}
                      workspaceMainTex={texWorkspace?.main_tex}
                      workspaceActiveFile={texWorkspace?.active_file}
                      sourceSplitFocus={sourceSplitFocus}
                      onSourceSplitFocusChange={handleSourceSplitFocusChange}
                      onConfirmExportToFolder={handleConfirmExportToFolder}
                      confirmExporting={confirmExporting}
                      onPatchWorkspaceFigure={handleOpenWorkspaceFigureInPatcher}
                      onContentChange={setContent}
                      onVenueChange={setVenue}
                      onImportLoaded={(doc: any) => {
                        const np: PaperProject = {
                          id: `p-${Date.now()}-${Math.random().toString(36).slice(2, 5)}`,
                          name: shortWorkspaceName(doc.filename || doc.title || '导入论文'),
                          kind: inferProjectKind(doc.filename || doc.title || '', doc.source_type),
                          title: doc.title,
                          author: doc.author || '',
                          content: doc.content,
                          originalContent: doc.content,
                          preamble: doc.preamble || '',
                          postamble: doc.postamble || '',
                          venue: 'CVPR / ICCV',
                          bibtex: '',
                          sourceFilename: doc.filename || undefined,
                          sourceDocId: doc.doc_id || undefined,
                          pdfDocId: doc.pdf_doc_id || undefined,
                          pdfPageCount: doc.pdf_page_count || undefined,
                          texWorkspace: null,
                          updatedAt: Date.now(),
                        };
                        setProjects((prev) => [np, ...prev]);
                        setActiveProjectId(np.id);
                        api.workspaceActivate(null).catch(() => {});
                      }}
                      onNotify={notify}
                    />
                  )}

                  {activeTool === 'charts' && sample && (
                    <DataTableStudio
                      lang={lang}
                      t={t}
                      sampleDatasets={sample.datasets}
                      palettes={sample.chart_palettes}
                      venuePresets={sample.venue_presets}
                      externalChart={externalChart}
                      onSendSvgToPatcher={(svg) => {
                        setPatcherSvg(svg);
                        openToolStudio('patcher', false);
                      }}
                      onNotify={notify}
                    />
                  )}

                  {activeTool === 'diagrams' && sample && (
                    <DiagramStudio
                      lang={lang}
                      t={t}
                      templates={sample.diagram_templates}
                      frameworkTemplates={sample.framework_templates}
                      themes={sample.diagram_themes}
                      themeDefs={sample.diagram_theme_defs}
                      imageModels={sample.image_models}
                      manuscriptContent={content}
                      workspaceFigures={texWorkspace?.figures || []}
                      savedDiagrams={savedDiagrams}
                      activeDiagramId={activeDiagramId}
                      onSelectSavedDiagram={setActiveDiagramId}
                      onDeleteSavedDiagram={handleDeleteSavedDiagram}
                      onPersistDiagram={handlePersistDiagram}
                      externalDiagram={externalDiagram}
                      externalRefinement={diagramRefinement}
                      onSendSvgToPatcher={(svg) => {
                        setPatcherSvg(svg);
                        openToolStudio('patcher', false);
                      }}
                      onSendRasterToPatcher={(image_b64, width, height) => {
                        setIncomingRaster({ id: Date.now(), image_b64, width, height, boxes: [] });
                        openToolStudio('patcher', false);
                        notify(lang === 'zh' ? '已将 AI 草图送入「安全改图文字」，框选即可 0 损修改局部文字' : 'Sent AI draft to Safe Figure Patcher');
                      }}
                      onOpenModelHub={() => openModelHub('routing')}
                      onNotify={notify}
                    />
                  )}

                  {activeTool === 'patcher' && (
                    <FigurePatcherStudio
                      lang={lang}
                      t={t}
                      incomingSvg={patcherSvg}
                      incomingRaster={incomingRaster}
                      onNotify={notify}
                    />
                  )}

                  {activeTool === 'citations' && (
                    <CitationStudio lang={lang} t={t} manuscript={content} bibtex={bibtex} onBibtexChange={setBibtex} onNotify={notify} />
                  )}
                </div>
              </div>
            )}
          </main>
        )}
      </div>

      {settings && (
        <ModelHubModal
          open={modelHubOpen}
          initialTab={hubInitialTab}
          lang={lang}
          t={t}
          settings={settings}
          onClose={() => setModelHubOpen(false)}
          onRefresh={refreshSettings}
          onNotify={notify}
        />
      )}

      {toast && (
        <div className="toast">
          <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{toast.msg}</span>
          {toast.revealPath && (
            <button
              className="btn btn-sm"
              style={{ height: 24, padding: '0 8px', fontSize: 11.5, background: 'rgba(255,255,255,0.16)', borderColor: 'rgba(255,255,255,0.28)', color: 'inherit' }}
              onClick={() => api.revealPath(toast.revealPath!)}
            >
              <FolderOpen size={12} /> {lang === 'zh' ? '打开所在文件夹' : 'Open Folder'}
            </button>
          )}
        </div>
      )}
    </div>
  );
}
