import React, { useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Download,
  ImagePlus,
  KeyRound,
  Layers,
  Loader2,
  Minus,
  Plus,
  Presentation,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
  Type,
  Upload,
  Wand2,
} from 'lucide-react';
import { api, downloadBlob, saveTextFile, streamFrameworkAgents } from '../api';
import { Lang } from '../i18n';
import { DiagramBlueprint, FrameworkBlock, ImageModelOption } from '../types';

interface Props {
  lang: Lang;
  mode: 'framework' | 'ai_draft';
  frameworkTemplates: Record<string, DiagramBlueprint>;
  themes: string[];
  imageModels: ImageModelOption[];
  manuscriptContent: string;
  workspaceFigures: Array<{ rel: string; name: string }>;
  blueprint: DiagramBlueprint;
  onChangeBlueprint: (bp: DiagramBlueprint, persistAsNew?: boolean) => void;
  onSwitchToFramework: () => void;
  onSendSvgToPatcher: (svg: string) => void;
  onSendRasterToPatcher: (imageB64: string, width: number, height: number) => void;
  onOpenModelHub: () => void;
  onNotify: (msg: string) => void;
}

type Selection =
  | { level: 'region'; regionId: string }
  | { level: 'panel'; regionId: string; panelId: string }
  | { level: 'block'; regionId: string; panelId: string; blockId: string }
  | null;

const PANEL_TONES = [
  ['blue', '浅蓝', '#DCEBF7', '#163A5F'],
  ['lavender', '淡紫', '#EAE3FA', '#3B296E'],
  ['mint', '薄荷绿', '#D9F1E4', '#144B30'],
  ['peach', '暖桃橙', '#FCE8D5', '#7A3A12'],
  ['rose', '浅粉', '#FADEE4', '#6E2133'],
  ['neutral', '素灰', '#EEF2F6', '#334155'],
] as const;

const BLOCK_KINDS: Array<[FrameworkBlock['kind'], string]> = [
  ['equation_box', 'OMML 原生公式'],
  ['flow_chain', '横向小流程'],
  ['bullet_list', '要点列表'],
  ['checklist', '绿色核验清单'],
  ['icon_grid', '图标卡片网格'],
  ['tensor_arch', '3D 张量 / Token'],
  ['matrix_grid', '注意力热力图'],
  ['mini_graph', '拓扑 / 路由小图'],
  ['mini_chart', '原生可编辑图表'],
  ['table_mini', '原生可编辑小表'],
  ['metric_cards', '核心指标卡片'],
  ['illustration', '论文真图 / AI插图'],
];

function createDefaultBlock(kind: FrameworkBlock['kind']): FrameworkBlock {
  const id = `blk_${Date.now().toString(36)}`;
  if (kind === 'equation_box') return { id, kind, title: 'Objective', latex: String.raw`\mathcal{L} = \mathcal{L}_{\text{task}} + \lambda \mathcal{L}_{\text{reg}}`, tone: 'blue' };
  if (kind === 'flow_chain') {
    return {
      id,
      kind,
      steps: [
        { label: 'Input', sub: '$X$', shape: 'box', tone: 'neutral' },
        { label: 'Encoder', sub: '×L', shape: 'stack', tone: 'blue', badge: 'frozen' },
        { label: '+', sub: '', shape: 'op', tone: 'peach' },
        { label: 'Head', sub: 'MLP', shape: 'box', tone: 'mint', badge: 'trainable' },
      ],
    };
  }
  if (kind === 'checklist') return { id, kind, items: ['Verified representation output', 'Zero-overlap native PPTX'] };
  if (kind === 'icon_grid') {
    return {
      id,
      kind,
      cols: 2,
      items: [
        { icon: 'vision', title: 'Visual Input', sub: 'H×W×3', tone: 'blue' },
        { icon: 'text', title: 'Text Query', sub: 'D-dim', tone: 'lavender' },
      ],
    };
  }
  if (kind === 'tensor_arch') return { id, kind, variant: 'conv_pyramid', caption: 'Multi-Scale Feature Pyramid', labels: ['C1', 'C2', 'C3', 'C4'], tone: 'lavender' };
  if (kind === 'matrix_grid') return { id, kind, title: 'Attention Grid', rows: 5, cols: 5, legend: ['High', 'Mid', 'Low'], notes: ['Sparse focus'], tone: 'lavender' };
  if (kind === 'mini_graph') {
    return {
      id,
      kind,
      title: 'Cross-Modal Graph',
      nodes: [
        { id: 'a', label: 'V', x: 0.2, y: 0.28, tone: 'blue' },
        { id: 'b', label: 'T', x: 0.2, y: 0.76, tone: 'lavender' },
        { id: 'c', label: 'F', x: 0.8, y: 0.52, tone: 'mint' },
      ],
      edges: [
        { from: 'a', to: 'c', dashed: false },
        { from: 'b', to: 'c', dashed: true },
      ],
      notes: ['Cross-modal fusion'],
      tone: 'mint',
    };
  }
  if (kind === 'mini_chart') {
    return {
      id,
      kind,
      chart_type: 'line',
      title: 'Efficiency Trade-off',
      xlabel: 'Budget (%)',
      ylabel: 'Score',
      series: [{ name: 'Ours', x: [20, 40, 60, 80, 100], y: [78, 84, 87, 88.5, 89], color: '#2563EB' }],
      tone: 'blue',
    };
  }
  if (kind === 'table_mini') {
    return {
      id,
      kind,
      headers: ['Variant', 'Acc', 'FLOPs'],
      rows: [
        ['Baseline', '85.2', '100%'],
        ['Ours', '88.4', '59%'],
      ],
      highlight_last: true,
      tone: 'mint',
    };
  }
  if (kind === 'metric_cards') {
    return {
      id,
      kind,
      items: [
        { label: 'Accuracy', value: '88.4%', sub: '+3.2%', tone: 'mint' },
        { label: 'FLOPs', value: '-41%', sub: '1.7×', tone: 'peach' },
      ],
    };
  }
  if (kind === 'illustration') return { id, kind, caption: 'Visual Sample', tone: 'mint' };
  return { id, kind: 'bullet_list', numbered: true, items: ['**Step 1:** Grounded architectural detail'] };
}

export const FrameworkStudioPane: React.FC<Props> = ({
  lang,
  mode,
  frameworkTemplates,
  themes,
  imageModels,
  manuscriptContent,
  workspaceFigures,
  blueprint,
  onChangeBlueprint,
  onSwitchToFramework,
  onSendSvgToPatcher,
  onSendRasterToPatcher,
  onOpenModelHub,
  onNotify,
}) => {
  // ---------- Track B (V3 Editable Framework) State ----------
  const [renderedSvg, setRenderedSvg] = useState<string>('');
  const [resolvedBp, setResolvedBp] = useState<DiagramBlueprint>(blueprint);
  const [rendering, setRendering] = useState(false);
  const [sel, setSel] = useState<Selection>(null);
  const [dpi, setDpi] = useState<number>(600);
  const [tplKey, setTplKey] = useState<string>('multimodal_vlm_mosaic');
  const [genCellIllust, setGenCellIllust] = useState<boolean>(false);
  const [generatingFw, setGeneratingFw] = useState(false);
  const [needApiMsg, setNeedApiMsg] = useState('');
  const [workers, setWorkers] = useState<Array<{ id: string; name: string; detail?: string; status: 'running' | 'done' | 'error'; error?: string }>>([]);
  const [auditNote, setAuditNote] = useState('');
  const [cellAiBusy, setCellAiBusy] = useState(false);
  const [jsonEditorVal, setJsonEditorVal] = useState('');
  const cellImgInputRef = useRef<HTMLInputElement>(null);

  // ---------- Image Model Selection (Shared by Track A & Track B single-cell AI art) ----------
  const [liveImgModels, setLiveImgModels] = useState<ImageModelOption[]>(imageModels || []);
  const [selectedImgKey, setSelectedImgKey] = useState<string>('');

  useEffect(() => {
    api
      .diagramImageModels()
      .then((res) => {
        const list: ImageModelOption[] = res.models || [];
        if (list.length > 0) setLiveImgModels(list);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedImgKey && liveImgModels.length > 0) {
      // Prefer gpt-image-2.6 (highest fidelity with ref image) or first configured model
      const preferred =
        liveImgModels.find((m) => m.model.toLowerCase() === 'gpt-image-2.6') ||
        liveImgModels.find((m) => m.model.toLowerCase().includes('qwen-image-3.0-pro')) ||
        liveImgModels[0];
      if (preferred) setSelectedImgKey(`${preferred.provider_id}::${preferred.model}`);
    }
  }, [liveImgModels, selectedImgKey]);

  const parsedImgChoice = (() => {
    const [provider_id, model] = selectedImgKey.split('::');
    return { provider_id: provider_id || undefined, model: model || undefined };
  })();

  // ---------- Track A (AI Quick Draft) State ----------
  const [draftAspect, setDraftAspect] = useState<'16:9' | '4:3'>('16:9');
  const [draftDensity, setDraftDensity] = useState<'paper_clean' | 'balanced' | 'dense_mosaic'>('paper_clean');
  const [draftTitleBanner, setDraftTitleBanner] = useState(false);
  const [draftFooter, setDraftFooter] = useState(false);
  const [draftExtra, setDraftExtra] = useState('');
  const [draftUseStyleRef, setDraftUseStyleRef] = useState(false);
  const [customStyleRefB64, setCustomStyleRefB64] = useState('');
  const [analyzingDraft, setAnalyzingDraft] = useState(false);
  const [renderingDraft, setRenderingDraft] = useState(false);
  const [editingDraft, setEditingDraft] = useState(false);
  const [autoFixingDraft, setAutoFixingDraft] = useState(false);
  const [verifyingDraft, setVerifyingDraft] = useState(false);
  const [editInstruction, setEditInstruction] = useState('');
  const [draftPlan, setDraftPlan] = useState<{
    region_count: number;
    layout_strategy: string;
    title: string;
    part_a_analysis: string;
    part_b_blueprint: string;
    part_c_prompt: string;
  } | null>(null);
  const [draftPromptText, setDraftPromptText] = useState('');
  const [draftHistory, setDraftHistory] = useState<Array<{ id: string; b64: string; model: string; provider: string; tag?: string; ts: number }>>([]);
  const [activeDraftIdx, setActiveDraftIdx] = useState(0);
  const [draftVerifyRes, setDraftVerifyRes] = useState<any>(null);
  const styleRefInputRef = useRef<HTMLInputElement>(null);

  // Live backend SVG render for Track B (Single Source of Truth -> 0 drift!)
  useEffect(() => {
    if (mode !== 'framework') return;
    let alive = true;
    const timer = window.setTimeout(async () => {
      setRendering(true);
      try {
        const res = await api.frameworkRender(blueprint);
        if (alive) {
          setRenderedSvg(res.svg);
          setResolvedBp(res.blueprint);
        }
      } catch {
        // ignore transient errors
      } finally {
        if (alive) setRendering(false);
      }
    }, 100);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [blueprint, mode]);

  const regions = resolvedBp.regions || [];
  const selRegion = sel ? regions.find((r) => r.id === sel.regionId) : undefined;
  const selPanel = sel && sel.level !== 'region' ? selRegion?.panels.find((p) => p.id === sel.panelId) : undefined;
  const selBlock = sel && sel.level === 'block' ? selPanel?.blocks.find((b) => b.id === sel.blockId) : undefined;

  useEffect(() => {
    if (selBlock) {
      if (['flow_chain', 'icon_grid', 'metric_cards', 'mini_chart', 'mini_graph', 'matrix_grid'].includes(selBlock.kind)) {
        const clone = { ...selBlock };
        delete clone.x;
        delete clone.y;
        delete clone.w;
        delete clone.h;
        setJsonEditorVal(JSON.stringify(clone, null, 2));
      }
    }
  }, [sel?.level === 'block' ? sel.blockId : '']);

  const mutateRegions = (updater: (regs: NonNullable<DiagramBlueprint['regions']>) => NonNullable<DiagramBlueprint['regions']>) => {
    const nextRegs = updater(JSON.parse(JSON.stringify(blueprint.regions || [])));
    onChangeBlueprint({ ...blueprint, schema_version: 'framework_v3', regions: nextRegs }, false);
  };

  const updateSelectedBlock = (patch: Partial<FrameworkBlock>) => {
    if (!sel || sel.level !== 'block') return;
    mutateRegions((regs) =>
      regs.map((r) =>
        r.id !== sel.regionId
          ? r
          : {
              ...r,
              panels: r.panels.map((p) =>
                p.id !== sel.panelId
                  ? p
                  : {
                      ...p,
                      blocks: p.blocks.map((b) => (b.id === sel.blockId ? { ...b, ...patch } : b)),
                    },
              ),
            },
      ),
    );
  };

  const handleGenerateFramework = async (draftContextStr = '') => {
    setGeneratingFw(true);
    setNeedApiMsg('');
    setWorkers([]);
    setAuditNote('');
    try {
      await streamFrameworkAgents(
        {
          method_text: manuscriptContent,
          venue_theme: blueprint.venue_theme || 'SCI Pastel Mosaic',
          layout_preset: blueprint.layout_preset || 'auto',
          aspect: blueprint.aspect || '4:3',
          custom_colors: blueprint.custom_colors,
          show_title_banner: Boolean(blueprint.show_title_banner),
          show_footer_legend: Boolean(blueprint.show_footer_legend),
          generate_cell_illustrations: genCellIllust,
          image_provider_id: parsedImgChoice.provider_id,
          image_model: parsedImgChoice.model,
          workspace_figures: workspaceFigures.map((f) => f.rel),
          draft_context: draftContextStr,
        },
        (evt) => {
          if (evt.type === 'need_api_key') setNeedApiMsg(evt.message);
          else if (evt.type === 'worker_start') setWorkers((prev) => [...prev.filter((w) => w.id !== evt.id), { id: evt.id, name: evt.name, status: 'running' }]);
          else if (evt.type === 'worker_done') setWorkers((prev) => prev.map((w) => (w.id === evt.id ? { ...w, name: evt.name || w.name, detail: evt.detail, status: 'done' } : w)));
          else if (evt.type === 'worker_error') setWorkers((prev) => prev.map((w) => (w.id === evt.id ? { ...w, status: 'error', error: evt.error } : w)));
          else if (evt.type === 'candidate') {
            onChangeBlueprint(evt.blueprint, true);
            if (evt.svg) setRenderedSvg(evt.svg);
            setResolvedBp(evt.blueprint);
            setSel(null);
            if (evt.audit_note) setAuditNote(evt.audit_note);
          } else if (evt.type === 'done') {
            onNotify(lang === 'zh' ? 'V3 顶刊科研框架图已生成！全部形状、OMML 公式与图表均可 1:1 导出为原生可编辑 .pptx' : 'V3 Editable Framework ready for 1:1 PPTX export');
          }
        },
      );
    } catch (e: any) {
      onNotify(e.message);
    } finally {
      setGeneratingFw(false);
    }
  };

  // ---------- Track A Handlers ----------
  const handleDraftAnalyze = async () => {
    setAnalyzingDraft(true);
    setNeedApiMsg('');
    setDraftVerifyRes(null);
    try {
      const res = await api.draftAnalyze({
        method_text: manuscriptContent,
        aspect: draftAspect,
        include_title_banner: draftTitleBanner,
        include_footer: draftFooter,
        venue_theme: blueprint.venue_theme || 'SCI Pastel Mosaic',
        density: draftDensity,
        custom_instruction: draftExtra,
        workspace_figures: workspaceFigures.map((f) => f.rel),
      });
      if (res.need_api_key) {
        setNeedApiMsg(res.message);
        return;
      }
      if (!res.ok) {
        onNotify(res.message || '提示词生成失败');
        return;
      }
      setDraftPlan(res);
      setDraftPromptText(res.part_c_prompt || '');
      onNotify(lang === 'zh' ? `论文解析完成：共 ${res.region_count} 个大区（${res.layout_strategy}），已生成专属英文提示词` : 'Paper analyzed & prompt ready');
    } catch (e: any) {
      onNotify(e.message);
    } finally {
      setAnalyzingDraft(false);
    }
  };

  const handleDraftRender = async () => {
    if (!draftPromptText.trim()) {
      onNotify(lang === 'zh' ? '请先点击「1. 解析论文生成提示词」或直接填写英文绘图提示词' : 'Generate or enter a prompt first');
      return;
    }
    setRenderingDraft(true);
    setDraftVerifyRes(null);
    try {
      const res = await api.draftRender({
        prompt: draftPromptText,
        provider_id: parsedImgChoice.provider_id,
        model: parsedImgChoice.model,
        aspect: draftAspect,
        use_builtin_style_ref: draftUseStyleRef && !customStyleRefB64,
        reference_image_b64: customStyleRefB64 || undefined,
      });
      if (!res.ok || !res.b64) {
        onNotify(res.reason === 'no_image_api_key' ? '请先在「配置 API → 角色分配」配置千问或 GPT-Image 生图密钥' : `生图失败：${res.reason || '未知错误'}`);
        return;
      }
      const item = {
        id: `draft_${Date.now().toString(36)}`,
        b64: res.b64,
        model: res.model || parsedImgChoice.model || 'AI Image',
        provider: res.provider || '',
        ts: Date.now(),
      };
      setDraftHistory((prev) => [item, ...prev].slice(0, 8));
      setActiveDraftIdx(0);
      onNotify(lang === 'zh' ? `草图渲染完成（${item.model}），可进行 VLM 质检、送入安全改图或一键转原生 PPTX` : `Draft rendered via ${item.model}`);
    } catch (e: any) {
      onNotify(e.message);
    } finally {
      setRenderingDraft(false);
    }
  };

  const activeDraft = draftHistory[activeDraftIdx];

  const handleDraftVerify = async () => {
    if (!activeDraft) return;
    setVerifyingDraft(true);
    try {
      const res = await api.draftVerify({
        image_b64: activeDraft.b64,
        region_count: draftPlan?.region_count || 4,
        part_a: draftPlan?.part_a_analysis || '',
        part_b: draftPlan?.part_b_blueprint || '',
        part_c_prompt: draftPromptText,
      });
      setDraftVerifyRes(res);
      if (!res.ok) onNotify(res.message || '质检失败');
    } catch (e: any) {
      onNotify(e.message);
    } finally {
      setVerifyingDraft(false);
    }
  };

  const handleDraftEdit = async () => {
    if (!activeDraft || !editInstruction.trim()) return;
    setEditingDraft(true);
    try {
      const res = await api.draftEdit({
        image_b64: activeDraft.b64,
        edit_instruction: editInstruction.trim(),
        provider_id: parsedImgChoice.provider_id,
        model: parsedImgChoice.model,
        aspect: draftAspect,
      });
      if (!res.ok || !res.b64) {
        onNotify(`局部修改失败：${res.reason || '未知错误'}`);
        return;
      }
      const item = {
        id: `edit_${Date.now().toString(36)}`,
        b64: res.b64,
        model: res.model || activeDraft.model,
        provider: res.provider || activeDraft.provider,
        tag: `改: ${editInstruction.trim().slice(0, 10)}`,
        ts: Date.now(),
      };
      setDraftHistory((prev) => [item, ...prev].slice(0, 10));
      setActiveDraftIdx(0);
      setEditInstruction('');
      onNotify(lang === 'zh' ? '局部修改完成！已保留旧版本，可在上方随时切换对比' : 'Iterative edit complete');
    } catch (e: any) {
      onNotify(e.message);
    } finally {
      setEditingDraft(false);
    }
  };

  const handleAutoFixTypos = async () => {
    if (!activeDraft) return;
    setAutoFixingDraft(true);
    try {
      const res = await api.draftAutoFix({
        image_b64: activeDraft.b64,
        part_a: draftPlan?.part_a_analysis || '',
        part_b: draftPlan?.part_b_blueprint || '',
        provider_id: parsedImgChoice.provider_id,
        model: parsedImgChoice.model,
        aspect: draftAspect,
      });
      if (!res.ok) {
        onNotify(`自动修字失败：${res.reason || '未知错误'}`);
        return;
      }
      if (res.no_changes) {
        onNotify(res.summary_zh || '视觉复核未发现明显错别字或断线');
        return;
      }
      if (res.b64) {
        const item = {
          id: `fix_${Date.now().toString(36)}`,
          b64: res.b64,
          model: res.model || activeDraft.model,
          provider: res.provider || activeDraft.provider,
          tag: '自动修字',
          ts: Date.now(),
        };
        setDraftHistory((prev) => [item, ...prev].slice(0, 10));
        setActiveDraftIdx(0);
        onNotify(res.summary_zh || '已自动修复错别字与清晰度');
      }
    } catch (e: any) {
      onNotify(e.message);
    } finally {
      setAutoFixingDraft(false);
    }
  };

  const handleSendDraftToPatcher = () => {
    if (!activeDraft) return;
    const img = new window.Image();
    img.onload = () => {
      onSendRasterToPatcher(activeDraft.b64, img.naturalWidth || 1536, img.naturalHeight || 1024);
    };
    img.onerror = () => onSendRasterToPatcher(activeDraft.b64, 1536, 1024);
    img.src = `data:image/png;base64,${activeDraft.b64}`;
  };

  const handleDownloadDraftPng = () => {
    if (!activeDraft) return;
    const bin = atob(activeDraft.b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    const url = URL.createObjectURL(new Blob([bytes], { type: 'image/png' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `ai_framework_draft_${activeDraft.model.replace(/[^a-zA-Z0-9._-]/g, '_')}.png`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // ==================== TRACK A: AI QUICK DRAFT VIEW ====================
  if (mode === 'ai_draft') {
    return (
      <div style={{ flex: 1, minHeight: 0, display: 'flex', overflow: 'hidden', background: 'var(--bg-canvas)' }}>
        {/* Left Control Column: Part A-C Prompt Engineer & Model Selector */}
        <div
          style={{
            width: 410,
            flexShrink: 0,
            borderRight: '1px solid var(--border-hairline)',
            background: 'var(--bg-paper)',
            display: 'flex',
            flexDirection: 'column',
            overflowY: 'auto',
            padding: '14px 16px',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
            <span style={{ fontWeight: 700, fontSize: 13.5, color: 'var(--ink-primary)' }}>
              {lang === 'zh' ? 'Part A–C · 论文解析与提示词' : 'Part A-C · Paper Analysis'}
            </span>
            <select className="select" style={{ width: 82, height: 28, fontSize: 12 }} value={draftAspect} onChange={(e) => setDraftAspect(e.target.value as '16:9' | '4:3')}>
              <option value="16:9">16:9 宽图</option>
              <option value="4:3">4:3 标准</option>
            </select>
          </div>

          <select
            className="select"
            style={{ height: 32, fontSize: 12.5 }}
            value={draftDensity}
            onChange={(e) => setDraftDensity(e.target.value as 'paper_clean' | 'balanced' | 'dense_mosaic')}
            title="控制信息密度与公式数量"
          >
            <option value="paper_clean">★ 论文精简架构风（无冗长公式 · 大字粗线 · 防错字）</option>
            <option value="balanced">均衡学术风（最多 1–2 处短符号）</option>
            <option value="dense_mosaic">高密度科研海报风（偏原 Skill 满版细节）</option>
          </select>

          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', fontSize: 12, color: 'var(--ink-secondary)' }}>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, cursor: 'pointer' }}>
              <input type="checkbox" checked={draftTitleBanner} onChange={(e) => setDraftTitleBanner(e.target.checked)} />
              含顶部总标题条
            </label>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, cursor: 'pointer' }}>
              <input type="checkbox" checked={draftFooter} onChange={(e) => setDraftFooter(e.target.checked)} />
              含底部符号图例
            </label>
          </div>

          <input
            className="input"
            style={{ fontSize: 12.5 }}
            value={draftExtra}
            onChange={(e) => setDraftExtra(e.target.value)}
            placeholder={lang === 'zh' ? '可选补充要求（如：重点突出双分支融合与五折交叉验证）' : 'Optional guidance...'}
          />

          <button className="btn btn-primary" onClick={handleDraftAnalyze} disabled={analyzingDraft} style={{ justifyContent: 'center' }}>
            {analyzingDraft ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
            {lang === 'zh' ? '1. 解析论文全文 → 生成非对称提示词 (Part A-C)' : '1. Analyze Paper → Prompt (A-C)'}
          </button>

          {needApiMsg && (
            <div className="card" style={{ padding: 10, borderColor: 'var(--amber)', fontSize: 12.5 }}>
              <div style={{ color: 'var(--amber)', marginBottom: 6 }}>{needApiMsg}</div>
              <button className="btn btn-primary btn-sm" onClick={onOpenModelHub}>
                <KeyRound size={12} /> 配置 API Key
              </button>
            </div>
          )}

          {draftPlan && (
            <div className="card" style={{ padding: 10, background: 'var(--bg-subtle)', fontSize: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <span className="badge badge-accent">N = {draftPlan.region_count} 大区</span>
                <span className="badge badge-sage">{draftPlan.layout_strategy}</span>
              </div>
              <div style={{ color: 'var(--ink-primary)', lineHeight: 1.5 }}>{draftPlan.part_a_analysis}</div>
              {draftPlan.part_b_blueprint && (
                <details>
                  <summary style={{ cursor: 'pointer', color: 'var(--accent)', fontWeight: 600 }}>展开 Part B 分面蓝图明细</summary>
                  <pre style={{ whiteSpace: 'pre-wrap', fontSize: 11.5, margin: '6px 0 0', color: 'var(--ink-secondary)', fontFamily: 'inherit' }}>{draftPlan.part_b_blueprint}</pre>
                </details>
              )}
            </div>
          )}

          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            <label className="field-label" style={{ margin: 0 }}>
              {lang === 'zh' ? 'Part C · 专属英文绘图母提示词（可直接修改后重画）' : 'Part C · Editable Master Drawing Prompt'}
            </label>
            <textarea
              className="textarea"
              rows={7}
              style={{ fontSize: 11.5, lineHeight: 1.45, fontFamily: 'var(--font-mono)' }}
              value={draftPromptText}
              onChange={(e) => setDraftPromptText(e.target.value)}
              placeholder={lang === 'zh' ? '点击上方按钮自动从当前论文提取全文并生成专属英文提示词，或直接粘贴你的绘图提示词...' : 'Click Analyze above or paste prompt...'}
            />
          </div>

          <div style={{ borderTop: '1px solid var(--border-hairline)', paddingTop: 10, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <span style={{ fontWeight: 700, fontSize: 13, color: 'var(--ink-primary)' }}>
              {lang === 'zh' ? 'Part D · 生图模型与风格参考' : 'Part D · Image Model & Style Ref'}
            </span>
            <select
              className="select"
              value={selectedImgKey}
              onChange={(e) => setSelectedImgKey(e.target.value)}
              title="选择生图服务商与模型"
            >
              {liveImgModels.length === 0 ? (
                <option value="">请先在「配置 API」配置千问 / GPT-Image</option>
              ) : (
                liveImgModels.map((m) => (
                  <option key={`${m.provider_id}::${m.model}`} value={`${m.provider_id}::${m.model}`}>
                    {m.provider_name} · {m.model}
                  </option>
                ))
              )}
            </select>

            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--ink-secondary)', cursor: 'pointer' }}>
                <input type="checkbox" checked={draftUseStyleRef} onChange={(e) => setDraftUseStyleRef(e.target.checked)} />
                附带粉彩风格参考图 (GPT-Image)
              </label>
              <input
                ref={styleRefInputRef}
                type="file"
                accept="image/*"
                style={{ display: 'none' }}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (!f) return;
                  const rd = new FileReader();
                  rd.onload = () => {
                    setCustomStyleRefB64(String(rd.result || ''));
                    onNotify(`已载入自定义风格参考图：${f.name}`);
                  };
                  rd.readAsDataURL(f);
                  e.target.value = '';
                }}
              />
              <button className="btn btn-sm" onClick={() => styleRefInputRef.current?.click()} title="上传你自己的顶刊参考图">
                <Upload size={12} /> {customStyleRefB64 ? '已选参考图' : '自传参考图'}
              </button>
            </div>
            {customStyleRefB64 && (
              <button className="btn btn-ghost btn-sm" style={{ alignSelf: 'flex-start', fontSize: 11 }} onClick={() => setCustomStyleRefB64('')}>
                清除自定义参考图（改用内置粉彩参考）
              </button>
            )}

            <button className="btn btn-primary" onClick={handleDraftRender} disabled={renderingDraft} style={{ justifyContent: 'center' }}>
              {renderingDraft ? <Loader2 size={14} className="spin" /> : <Wand2 size={14} />}
              {renderingDraft ? '正在调用生图模型绘制（约 30–90 秒）...' : '2. 生成高密度科研框架草图 (Part D)'}
            </button>
          </div>
        </div>

        {/* Right Preview Column: Draft Gallery + VLM Part E + Bridge to Patcher / Editable PPTX */}
        <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden' }}>
          <div style={{ padding: '10px 18px', background: 'var(--bg-paper)', borderBottom: '1px solid var(--border-hairline)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ fontSize: 13, fontWeight: 600 }}>
                {activeDraft ? `${activeDraft.model} 草图预览` : '草图画布（可同时用 GPT-Image 与千问出图对比）'}
              </span>
              {draftHistory.length > 1 && (
                <div style={{ display: 'inline-flex', gap: 4 }}>
                  {draftHistory.map((d, i) => (
                    <button
                      key={d.id}
                      className={`btn btn-sm ${i === activeDraftIdx ? 'btn-primary' : ''}`}
                      style={{ height: 26, fontSize: 11.5 }}
                      onClick={() => setActiveDraftIdx(i)}
                    >
                      v{draftHistory.length - i} {d.tag || d.model.slice(0, 12)}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
              <button className="btn btn-sm" disabled={!activeDraft || autoFixingDraft} onClick={handleAutoFixTypos} title="视觉模型自动定位所有错别字和断线，并局部精修">
                {autoFixingDraft ? <Loader2 size={13} className="spin" /> : <Sparkles size={13} />} 自动修错字/线条
              </button>
              <button className="btn btn-sm" disabled={!activeDraft || verifyingDraft} onClick={handleDraftVerify}>
                {verifyingDraft ? <Loader2 size={13} className="spin" /> : <ShieldCheck size={13} />} 视觉质检
              </button>
              <button className="btn btn-sm" disabled={!activeDraft} onClick={handleSendDraftToPatcher} title="框选任意区域 0.00% 框外改动精准改字">
                <Type size={13} /> 0损改字
              </button>
              <button
                className="btn btn-sm"
                disabled={generatingFw || (!draftPlan && !draftPromptText)}
                onClick={() => {
                  const ctxStr = draftPlan
                    ? `Part A: ${draftPlan.part_a_analysis}\nPart B: ${draftPlan.part_b_blueprint}\nPart C: ${draftPromptText}`
                    : draftPromptText;
                  onSwitchToFramework();
                  handleGenerateFramework(ctxStr);
                }}
                title="转成原生可编辑 PPTX 矢量框架图"
              >
                <Presentation size={13} /> 转 PPTX
              </button>
              <button className="btn btn-sm" disabled={!activeDraft} onClick={handleDownloadDraftPng}>
                <Download size={13} /> 下载 PNG
              </button>
            </div>
          </div>

          {/* POST-GENERATION ITERATIVE NATURAL-LANGUAGE EDITING BAR */}
          {activeDraft && (
            <div style={{ padding: '8px 18px', background: 'var(--bg-subtle)', borderBottom: '1px solid var(--border-hairline)', display: 'flex', alignItems: 'center', gap: 8 }}>
              <input
                className="input"
                style={{ flex: 1, fontSize: 12.5 }}
                value={editInstruction}
                onChange={(e) => setEditInstruction(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !editingDraft && editInstruction.trim()) handleDraftEdit();
                }}
                placeholder="生成后继续改图：直接用中文输入修改要求（如：去掉 Stage 2 里的公式、把所有箭头加粗变清晰、把右下角折线图换成结果卡片）"
              />
              <button className="btn btn-primary btn-sm" disabled={editingDraft || !editInstruction.trim()} onClick={handleDraftEdit}>
                {editingDraft ? <Loader2 size={13} className="spin" /> : <Wand2 size={13} />}
                {editingDraft ? '局部精修中...' : '局部修改此图'}
              </button>
            </div>
          )}

          <div style={{ flex: 1, overflowY: 'auto', padding: 20, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14 }}>
            {activeDraft ? (
              <div className="card" style={{ width: '100%', maxWidth: 1180, padding: 12, background: '#fff', boxShadow: 'var(--shadow-paper)' }}>
                <img
                  src={`data:image/png;base64,${activeDraft.b64}`}
                  alt="AI Framework Draft"
                  style={{ width: '100%', height: 'auto', display: 'block', borderRadius: 6 }}
                />
              </div>
            ) : (
              <div className="card" style={{ maxWidth: 560, marginTop: 48, padding: 28, textAlign: 'center', color: 'var(--ink-secondary)' }}>
                <Sparkles size={28} color="var(--accent)" style={{ marginBottom: 10 }} />
                <div style={{ fontWeight: 700, fontSize: 15, color: 'var(--ink-primary)', marginBottom: 8 }}>
                  AI 快速草图（对齐 paper-framework-illustrator 深度学习版）
                </div>
                <p style={{ fontSize: 13, lineHeight: 1.6, margin: 0 }}>
                  第一步先通读当前论文 Method、公式与实验指标，生成严格遵循「精确 N 分区 + 非对称满版矩形」的英文提示词；第二步支持自由切换 <b>GPT-Image 2.6</b>（支持风格参考图）与 <b>千问 Image 3.0 Pro</b> 直接出图，出图后可送入「安全改图文字」修局部文字，或一键转为 100% 原生可编辑 PPTX。
                </p>
              </div>
            )}

            {draftVerifyRes && draftVerifyRes.ok && (
              <div className="card" style={{ width: '100%', maxWidth: 1180, padding: 14, background: 'var(--bg-paper)', fontSize: 12.5 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 8 }}>
                  <span style={{ fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                    <ShieldCheck size={15} color="var(--sage)" /> Part E 视觉模型质检报告（{draftVerifyRes.model} · 评分 {draftVerifyRes.score}/10）
                  </span>
                  {draftVerifyRes.prompt_fix_hint && (
                    <button
                      className="btn btn-sm"
                      onClick={() => {
                        setDraftPromptText((p) => `${p.trim()}\n\nREFINEMENT FIX: ${draftVerifyRes.prompt_fix_hint}`);
                        onNotify('已将视觉修复建议追加到 Part C 提示词，可直接重新出图');
                      }}
                    >
                      + 把修正建议追加到提示词
                    </button>
                  )}
                </div>
                <div style={{ color: 'var(--ink-primary)', marginBottom: 8 }}>{draftVerifyRes.summary}</div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 6 }}>
                  {(draftVerifyRes.checks || []).map((ck: any, idx: number) => (
                    <div key={idx} style={{ padding: '6px 9px', borderRadius: 6, background: 'var(--bg-subtle)', border: '1px solid var(--border-hairline)' }}>
                      <div style={{ fontWeight: 600, color: ck.ok ? 'var(--sage)' : 'var(--amber)' }}>
                        {ck.ok ? '✓' : '⚠'} {ck.item}
                      </div>
                      <div style={{ fontSize: 11.5, color: 'var(--ink-secondary)' }}>{ck.note}</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    );
  }

  // ==================== TRACK B: V3 100% NATIVE EDITABLE FRAMEWORK STUDIO ====================
  return (
    <div style={{ flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'hidden', background: 'var(--bg-canvas)' }}>
      {/* V3 TOOLBAR */}
      <div style={{ padding: '8px 18px', background: 'var(--bg-paper)', borderBottom: '1px solid var(--border-hairline)', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
          <select
            className="select"
            style={{ width: 176, height: 32 }}
            value={tplKey}
            onChange={(e) => {
              const k = e.target.value;
              setTplKey(k);
              if (frameworkTemplates[k]) {
                onChangeBlueprint(frameworkTemplates[k], false);
                setSel(null);
              }
            }}
          >
            <option value="multimodal_vlm_mosaic">模板: 多模态 VLM 拼图 (4区)</option>
            <option value="diffusion_control_mosaic">模板: 扩散 Flow 拼图 (3区)</option>
          </select>

          <select
            className="select"
            style={{ width: 152, height: 32 }}
            value={blueprint.venue_theme || 'SCI Pastel Mosaic'}
            onChange={(e) => onChangeBlueprint({ ...blueprint, venue_theme: e.target.value }, false)}
          >
            {(themes.length ? themes : ['SCI Pastel Mosaic', 'CVPR Clean Slate', 'NeurIPS Editorial', 'Nature Scientific', 'IEEE Classic', 'Minimal Monochrome']).map((th) => (
              <option key={th} value={th}>
                {th}
              </option>
            ))}
          </select>

          <select
            className="select"
            style={{ width: 132, height: 32 }}
            value={blueprint.layout_preset || 'auto'}
            onChange={(e) => onChangeBlueprint({ ...blueprint, layout_preset: e.target.value }, false)}
            title="非对称满版拼图骨架"
          >
            <option value="auto">拼图: 自动非对称</option>
            <option value="left1_right3">拼图: 左1右3</option>
            <option value="top2_bottom1">拼图: 上2下1</option>
            <option value="offset_2x2">拼图: 错缝 2×2</option>
            <option value="left2_right1">拼图: 左2右1</option>
            <option value="left1_right2">拼图: 左1右2</option>
            <option value="top3_bottom1">拼图: 上3下1</option>
          </select>

          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 4, padding: '2px 6px', borderRadius: 6, border: '1px solid var(--border-hairline)', background: 'var(--bg-subtle)' }}>
            <span style={{ fontSize: 11, color: 'var(--ink-muted)' }}>色板</span>
            <input
              type="color"
              value={blueprint.custom_colors?.primary || '#2563EB'}
              onChange={(e) => onChangeBlueprint({ ...blueprint, custom_colors: { ...(blueprint.custom_colors || {}), primary: e.target.value } }, false)}
              style={{ width: 20, height: 20, padding: 0, border: '1px solid var(--border-hairline)', borderRadius: 4, cursor: 'pointer', background: 'none' }}
              title="主色调 (Primary)"
            />
            <input
              type="color"
              value={blueprint.custom_colors?.accent || '#E06D67'}
              onChange={(e) => onChangeBlueprint({ ...blueprint, custom_colors: { ...(blueprint.custom_colors || {}), accent: e.target.value } }, false)}
              style={{ width: 20, height: 20, padding: 0, border: '1px solid var(--border-hairline)', borderRadius: 4, cursor: 'pointer', background: 'none' }}
              title="徽章强调色 (Badge / Accent)"
            />
            {blueprint.custom_colors && (
              <button className="btn btn-ghost btn-sm" style={{ padding: '0 3px', height: 20 }} onClick={() => onChangeBlueprint({ ...blueprint, custom_colors: undefined }, false)}>
                <RotateCcw size={11} />
              </button>
            )}
          </div>

          <div className="segmented">
            <button className="seg-btn" style={{ padding: '0 7px' }} onClick={() => onChangeBlueprint({ ...blueprint, font_size: Math.max(10, (blueprint.font_size || 13) - 0.5) }, false)}>
              <Minus size={12} />
            </button>
            <span style={{ fontSize: 12, fontFamily: 'var(--font-mono)', padding: '0 5px', fontWeight: 600 }}>{blueprint.font_size || 13}px</span>
            <button className="seg-btn" style={{ padding: '0 7px' }} onClick={() => onChangeBlueprint({ ...blueprint, font_size: Math.min(16, (blueprint.font_size || 13) + 0.5) }, false)}>
              <Plus size={12} />
            </button>
          </div>

          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, color: 'var(--ink-secondary)', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={Boolean(blueprint.show_title_banner)}
              onChange={(e) => onChangeBlueprint({ ...blueprint, show_title_banner: e.target.checked }, false)}
            />
            标题条
          </label>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, color: 'var(--ink-secondary)', cursor: 'pointer' }} title="自动为论文中的插图格调用千问/GPT-Image 生成单格视觉插图">
            <input type="checkbox" checked={genCellIllust} onChange={(e) => setGenCellIllust(e.target.checked)} />
            单格AI图
          </label>

          <button className="btn btn-primary btn-sm" onClick={() => handleGenerateFramework('')} disabled={generatingFw}>
            {generatingFw ? <Loader2 size={13} className="spin" /> : <Wand2 size={13} />}
            V3 智能体生成可编辑框架图
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
          <select className="select mono" style={{ width: 96, height: 32 }} value={dpi} onChange={(e) => setDpi(Number(e.target.value))}>
            <option value={600}>600 DPI</option>
            <option value={1200}>1200 DPI</option>
            <option value={300}>300 DPI</option>
          </select>
          <button className="btn btn-sm" onClick={() => renderedSvg && onSendSvgToPatcher(renderedSvg)}>
            <Type size={13} /> 改图文字
          </button>
          <button
            className="btn btn-sm"
            onClick={async () => {
              if (!renderedSvg) return;
              const saved = await saveTextFile(renderedSvg, 'image/svg+xml;charset=utf-8', 'paper_framework.svg');
              if (saved.saved && saved.path) onNotify(`已导出 SVG：${saved.path}`);
            }}
          >
            <Download size={13} /> SVG
          </button>
          <button className="btn btn-sm" onClick={() => downloadBlob('/api/diagrams/export-png', { blueprint: resolvedBp, dpi }, `framework_${dpi}dpi.png`)}>
            <Download size={13} /> PNG
          </button>
          <button className="btn btn-sm" onClick={() => downloadBlob('/api/diagrams/export-pdf', { blueprint: resolvedBp }, 'paper_framework.pdf')}>
            <Download size={13} /> PDF
          </button>
          <button className="btn btn-primary btn-sm" onClick={() => downloadBlob('/api/diagrams/export-pptx', { blueprint: resolvedBp }, 'paper_framework_editable.pptx')} title="全部形状、LaTeX OMML 原生公式、原生图表与原生表格均可直接在 PowerPoint 中双击编辑！">
            <Presentation size={14} /> 1:1 导出全原生 .pptx
          </button>
        </div>
      </div>

      {/* PIPELINE PROGRESS STRIP */}
      {(needApiMsg || workers.length > 0) && (
        <div className="view-fade" style={{ padding: '8px 18px', background: 'var(--bg-paper)', borderBottom: '1px solid var(--border-hairline)', display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          {needApiMsg ? (
            <>
              <span style={{ fontSize: 12.5, color: 'var(--amber)' }}>{needApiMsg}</span>
              <button className="btn btn-primary btn-sm" onClick={onOpenModelHub}>
                <KeyRound size={12} /> 配置 API Key
              </button>
            </>
          ) : (
            <>
              <span className="eyebrow" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <Layers size={13} color="var(--accent)" /> V3 引擎
              </span>
              {workers.map((w) => (
                <span key={w.id} className={`badge ${w.status === 'done' ? 'badge-sage' : w.status === 'error' ? 'badge-vermilion' : 'badge-accent'}`} title={w.error || w.detail || w.name} style={{ gap: 5, padding: '3px 9px' }}>
                  {w.status === 'running' ? <Loader2 size={11} className="spin" /> : w.status === 'done' ? <CheckCircle2 size={11} /> : null}
                  {w.name}
                </span>
              ))}
              {auditNote && <span style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>· {auditNote}</span>}
            </>
          )}
        </div>
      )}

      {/* CONTEXTUAL INSPECTOR FOR SELECTED REGION / PANEL / BLOCK */}
      <div style={{ padding: '8px 18px', background: 'var(--bg-subtle)', borderBottom: '1px solid var(--border-hairline)', display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', minHeight: 48 }}>
        {sel?.level === 'region' && selRegion ? (
          <>
            <span className="badge badge-accent">大区 {selRegion.badge}</span>
            <input
              className="input"
              style={{ width: 92 }}
              value={selRegion.badge}
              onChange={(e) => mutateRegions((rs) => rs.map((r) => (r.id === selRegion.id ? { ...r, badge: e.target.value } : r)))}
              title="大区编号徽章（如 Stage 1 / Task 1）"
            />
            <input
              className="input"
              style={{ width: 260 }}
              value={selRegion.title}
              onChange={(e) => mutateRegions((rs) => rs.map((r) => (r.id === selRegion.id ? { ...r, title: e.target.value } : r)))}
            />
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, color: 'var(--ink-secondary)' }}>
              面积权重 {(selRegion.weight || 1).toFixed(2)}
              <input
                type="range"
                min={0.6}
                max={2.0}
                step={0.05}
                value={selRegion.weight || 1.0}
                onChange={(e) => mutateRegions((rs) => rs.map((r) => (r.id === selRegion.id ? { ...r, weight: Number(e.target.value) } : r)))}
                style={{ width: 90 }}
              />
            </label>
            <button
              className="btn btn-sm"
              onClick={() =>
                mutateRegions((rs) =>
                  rs.map((r) =>
                    r.id !== selRegion.id
                      ? r
                      : {
                          ...r,
                          panels: [
                            ...r.panels,
                            {
                              id: `p_${Date.now().toString(36)}`,
                              code: `${rs.indexOf(r) + 1}.${r.panels.length + 1}`,
                              title: 'New Sub-Panel',
                              header_tone: 'blue',
                              blocks: [createDefaultBlock('bullet_list')],
                            },
                          ],
                        },
                  ),
                )
              }
            >
              <Plus size={12} /> 新增子面板
            </button>
            {regions.length > 1 && (
              <button
                className="btn btn-danger btn-sm"
                onClick={() => {
                  mutateRegions((rs) => rs.filter((r) => r.id !== selRegion.id));
                  setSel(null);
                }}
              >
                <Trash2 size={12} />
              </button>
            )}
          </>
        ) : sel?.level === 'panel' && selPanel && selRegion ? (
          <>
            <span className="badge badge-sage">子面板 {selPanel.code}</span>
            <input
              className="input"
              style={{ width: 64 }}
              value={selPanel.code}
              onChange={(e) =>
                mutateRegions((rs) =>
                  rs.map((r) => (r.id !== selRegion.id ? r : { ...r, panels: r.panels.map((p) => (p.id === selPanel.id ? { ...p, code: e.target.value } : p)) })),
                )
              }
            />
            <input
              className="input"
              style={{ width: 240 }}
              value={selPanel.title}
              onChange={(e) =>
                mutateRegions((rs) =>
                  rs.map((r) => (r.id !== selRegion.id ? r : { ...r, panels: r.panels.map((p) => (p.id === selPanel.id ? { ...p, title: e.target.value } : p)) })),
                )
              }
            />
            <div style={{ display: 'inline-flex', gap: 4 }}>
              {PANEL_TONES.map(([tk, label, bg, fg]) => (
                <button
                  key={tk}
                  title={label}
                  onClick={() =>
                    mutateRegions((rs) =>
                      rs.map((r) => (r.id !== selRegion.id ? r : { ...r, panels: r.panels.map((p) => (p.id === selPanel.id ? { ...p, header_tone: tk } : p)) })),
                    )
                  }
                  style={{
                    width: 20,
                    height: 20,
                    borderRadius: 999,
                    background: bg,
                    border: selPanel.header_tone === tk ? `2.5px solid ${fg}` : `1px solid ${fg}`,
                    cursor: 'pointer',
                  }}
                />
              ))}
            </div>
            <select
              className="select"
              style={{ width: 145, height: 30 }}
              value=""
              onChange={(e) => {
                const k = e.target.value as FrameworkBlock['kind'];
                if (!k) return;
                const nb = createDefaultBlock(k);
                mutateRegions((rs) =>
                  rs.map((r) => (r.id !== selRegion.id ? r : { ...r, panels: r.panels.map((p) => (p.id === selPanel.id ? { ...p, blocks: [...p.blocks, nb] } : p)) })),
                );
                setSel({ level: 'block', regionId: selRegion.id, panelId: selPanel.id, blockId: nb.id });
              }}
            >
              <option value="">+ 添加内容积木…</option>
              {BLOCK_KINDS.map(([k, l]) => (
                <option key={k} value={k}>
                  {l}
                </option>
              ))}
            </select>
            <button
              className="btn btn-danger btn-sm"
              onClick={() => {
                mutateRegions((rs) => rs.map((r) => (r.id !== selRegion.id ? r : { ...r, panels: r.panels.filter((p) => p.id !== selPanel.id) })));
                setSel(null);
              }}
            >
              <Trash2 size={12} />
            </button>
          </>
        ) : sel?.level === 'block' && selBlock && selPanel && selRegion ? (
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap', width: '100%' }}>
            <span className="badge badge-accent">积木 · {BLOCK_KINDS.find((x) => x[0] === selBlock.kind)?.[1] || selBlock.kind}</span>
            {selBlock.kind === 'equation_box' && (
              <>
                <input className="input" style={{ width: 150 }} placeholder="公式标题" value={selBlock.title || ''} onChange={(e) => updateSelectedBlock({ title: e.target.value })} />
                <input
                  className="input mono"
                  style={{ flex: 1, minWidth: 260 }}
                  placeholder="LaTeX 源码（导出 PPTX 自动转原生可编辑 OMML）"
                  value={selBlock.latex || ''}
                  onChange={(e) => updateSelectedBlock({ latex: e.target.value })}
                />
              </>
            )}
            {(selBlock.kind === 'bullet_list' || selBlock.kind === 'checklist') && (
              <textarea
                className="textarea"
                rows={2}
                style={{ flex: 1, minWidth: 320, fontSize: 12, padding: '4px 8px' }}
                value={(selBlock.items || []).join('\n')}
                onChange={(e) => updateSelectedBlock({ items: e.target.value.split('\n') })}
                placeholder="每行一条，支持 **加粗:** 与 $LaTeX$ 行内公式"
              />
            )}
            {selBlock.kind === 'tensor_arch' && (
              <>
                <select className="select" style={{ width: 130 }} value={selBlock.variant || 'conv_pyramid'} onChange={(e) => updateSelectedBlock({ variant: e.target.value })}>
                  <option value="conv_pyramid">3D 特征金字塔</option>
                  <option value="conv_stack">3D 卷积层叠</option>
                  <option value="token_strip">彩色 Token 条</option>
                  <option value="unet">U-Net 编解码</option>
                </select>
                <input className="input" style={{ width: 230 }} value={selBlock.caption || ''} onChange={(e) => updateSelectedBlock({ caption: e.target.value })} placeholder="底注（支持 $math$）" />
                <input
                  className="input mono"
                  style={{ width: 180 }}
                  value={(selBlock.labels || []).join(', ')}
                  onChange={(e) => updateSelectedBlock({ labels: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) })}
                  placeholder="层标签逗号分隔"
                />
              </>
            )}
            {selBlock.kind === 'table_mini' && (
              <>
                <input
                  className="input mono"
                  style={{ width: 200 }}
                  value={(selBlock.headers || []).join(', ')}
                  onChange={(e) => updateSelectedBlock({ headers: e.target.value.split(',').map((s) => s.trim()) })}
                  placeholder="表头逗号分隔"
                />
                <textarea
                  className="textarea mono"
                  rows={2}
                  style={{ flex: 1, minWidth: 220, fontSize: 11.5, padding: '4px 8px' }}
                  value={(selBlock.rows || []).map((r: string[]) => r.join(', ')).join('\n')}
                  onChange={(e) =>
                    updateSelectedBlock({
                      rows: e.target.value
                        .split('\n')
                        .filter((l) => l.trim())
                        .map((l) => l.split(',').map((c) => c.trim())),
                    })
                  }
                />
              </>
            )}
            {selBlock.kind === 'illustration' && (
              <>
                <input className="input" style={{ width: 180 }} value={selBlock.caption || ''} onChange={(e) => updateSelectedBlock({ caption: e.target.value })} placeholder="插图说明" />
                {workspaceFigures.length > 0 && (
                  <select
                    className="select"
                    style={{ width: 145 }}
                    value=""
                    onChange={async (e) => {
                      const rel = e.target.value;
                      if (!rel) return;
                      try {
                        const res = await api.workspaceFigureDataUrl(rel);
                        const b64 = (res.data_url || '').split(',')[1] || '';
                        if (b64) {
                          updateSelectedBlock({ image_b64: b64, workspace_figure: rel });
                          onNotify(`已嵌入论文真图 ${rel}`);
                        }
                      } catch (err: any) {
                        onNotify(err.message);
                      }
                    }}
                  >
                    <option value="">嵌入工作区真图…</option>
                    {workspaceFigures.map((f) => (
                      <option key={f.rel} value={f.rel}>
                        {f.name}
                      </option>
                    ))}
                  </select>
                )}
                <input
                  ref={cellImgInputRef}
                  type="file"
                  accept="image/*"
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    const rd = new FileReader();
                    rd.onload = () => {
                      const b64 = String(rd.result || '').split(',')[1] || '';
                      if (b64) updateSelectedBlock({ image_b64: b64 });
                    };
                    rd.readAsDataURL(f);
                    e.target.value = '';
                  }}
                />
                <button className="btn btn-sm" onClick={() => cellImgInputRef.current?.click()}>
                  <Upload size={12} /> 本地图
                </button>
                <button
                  className="btn btn-sm"
                  disabled={cellAiBusy}
                  onClick={async () => {
                    setCellAiBusy(true);
                    try {
                      const res = await api.diagramAiAsset(selBlock.ai_prompt || selBlock.caption || blueprint.title, parsedImgChoice.provider_id, parsedImgChoice.model);
                      if (res.ok && res.b64) {
                        updateSelectedBlock({ image_b64: res.b64 });
                        onNotify(`单格 AI 插图已生成（${res.model || ''}）`);
                      } else {
                        onNotify(res.reason || '生图失败');
                      }
                    } finally {
                      setCellAiBusy(false);
                    }
                  }}
                >
                  {cellAiBusy ? <Loader2 size={12} className="spin" /> : <ImagePlus size={12} />} 单格 AI 生图
                </button>
              </>
            )}
            {['flow_chain', 'icon_grid', 'metric_cards', 'mini_chart', 'mini_graph', 'matrix_grid'].includes(selBlock.kind) && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flex: 1, minWidth: 300 }}>
                <textarea
                  className="textarea mono"
                  rows={2}
                  style={{ flex: 1, fontSize: 11, padding: '4px 8px' }}
                  value={jsonEditorVal}
                  onChange={(e) => setJsonEditorVal(e.target.value)}
                />
                <button
                  className="btn btn-sm"
                  onClick={() => {
                    try {
                      const parsed = JSON.parse(jsonEditorVal);
                      updateSelectedBlock(parsed);
                      onNotify('已更新积木数据');
                    } catch {
                      onNotify('JSON 格式有误，请检查引号与逗号');
                    }
                  }}
                >
                  应用
                </button>
              </div>
            )}
            <button
              className="btn btn-danger btn-sm"
              style={{ marginLeft: 'auto' }}
              onClick={() => {
                mutateRegions((rs) =>
                  rs.map((r) =>
                    r.id !== selRegion.id
                      ? r
                      : { ...r, panels: r.panels.map((p) => (p.id !== selPanel.id ? p : { ...p, blocks: p.blocks.filter((b) => b.id !== selBlock.id) })) },
                  ),
                );
                setSel(null);
              }}
            >
              <Trash2 size={12} />
            </button>
          </div>
        ) : (
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, width: '100%', fontSize: 12.5, color: 'var(--ink-secondary)' }}>
            <Sparkles size={14} color="var(--accent)" />
            <span>
              点击画布中任意 <b>大区标题</b>、<b>子面板标题</b> 或 <b>公式 / 图表 / 流程 / 表格积木</b> 即可实时编辑；导出的 <code>.pptx</code> 100% 原生可编辑（含 PowerPoint 原生 OMML 公式、原生图表与原生表格）。
            </span>
            {rendering && <Loader2 size={13} className="spin" style={{ marginLeft: 'auto' }} />}
          </div>
        )}
      </div>

      {/* LIVE SVG CANVAS WITH INTERACTIVE CLICK-TO-EDIT HIT OVERLAY */}
      <main className="canvas-area" style={{ padding: '16px 22px', alignItems: 'center', overflowY: 'auto' }}>
        <div
          className="card"
          style={{ width: '100%', maxWidth: 1320, padding: 14, background: '#fff', boxShadow: 'var(--shadow-paper)', position: 'relative' }}
          onClick={() => setSel(null)}
        >
          <div style={{ position: 'relative', width: '100%' }}>
            {renderedSvg ? (
              <div style={{ width: '100%', lineHeight: 0 }} dangerouslySetInnerHTML={{ __html: renderedSvg.replace(/<svg\b/, '<svg style="width:100%;height:auto;display:block;"') }} />
            ) : (
              <div style={{ padding: 60, textAlign: 'center', color: 'var(--ink-muted)' }}>
                <Loader2 size={20} className="spin" /> 正在渲染 V3 非对称框架图…
              </div>
            )}

            {/* Transparent Hit-Target Overlay matching exact backend geometry 1:1 */}
            {resolvedBp.width && resolvedBp.height && (
              <svg
                viewBox={`0 0 ${resolvedBp.width} ${resolvedBp.height}`}
                style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}
              >
                {regions.map((r) => {
                  const rSel = sel?.level === 'region' && sel.regionId === r.id;
                  return (
                    <g key={r.id}>
                      {/* Region Header Hit Area */}
                      <rect
                        x={(r.x || 0) + 6}
                        y={(r.y || 0) + 4}
                        width={Math.max(20, (r.w || 100) - 12)}
                        height={34}
                        rx={6}
                        fill={rSel ? 'rgba(224,109,103,0.12)' : 'transparent'}
                        stroke={rSel ? '#E06D67' : 'transparent'}
                        strokeWidth={2.2}
                        style={{ pointerEvents: 'all', cursor: 'pointer' }}
                        onClick={(e) => {
                          e.stopPropagation();
                          setSel({ level: 'region', regionId: r.id });
                        }}
                      />
                      {r.panels.map((p) => {
                        const pSel = sel?.level === 'panel' && sel.panelId === p.id;
                        return (
                          <g key={p.id}>
                            {/* Panel Header Hit Area */}
                            <rect
                              x={p.x || 0}
                              y={p.y || 0}
                              width={p.w || 80}
                              height={26}
                              rx={5}
                              fill={pSel ? 'rgba(37,99,235,0.12)' : 'transparent'}
                              stroke={pSel ? '#2563EB' : 'transparent'}
                              strokeWidth={2}
                              style={{ pointerEvents: 'all', cursor: 'pointer' }}
                              onClick={(e) => {
                                e.stopPropagation();
                                setSel({ level: 'panel', regionId: r.id, panelId: p.id });
                              }}
                            />
                            {/* Block Hit Areas */}
                            {p.blocks.map((b) => {
                              const bSel = sel?.level === 'block' && sel.blockId === b.id;
                              return (
                                <rect
                                  key={b.id}
                                  x={b.x || 0}
                                  y={b.y || 0}
                                  width={b.w || 40}
                                  height={b.h || 24}
                                  rx={5}
                                  fill={bSel ? 'rgba(37,99,235,0.08)' : 'transparent'}
                                  stroke={bSel ? '#2563EB' : 'transparent'}
                                  strokeWidth={2}
                                  strokeDasharray={bSel ? '4,3' : undefined}
                                  style={{ pointerEvents: 'all', cursor: 'pointer' }}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setSel({ level: 'block', regionId: r.id, panelId: p.id, blockId: b.id });
                                  }}
                                />
                              );
                            })}
                          </g>
                        );
                      })}
                    </g>
                  );
                })}
              </svg>
            )}
          </div>
        </div>
      </main>
    </div>
  );
};
