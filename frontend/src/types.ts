export type StudioId = 'manuscript' | 'charts' | 'diagrams' | 'patcher' | 'citations';

export interface TexWorkspaceInfo {
  root_dir: string;
  project_name: string;
  main_tex: string;
  active_file: string;
  compiled_pdf?: string;
  compiled_pdf_pages?: number;
  tex_files: Array<{ rel: string; name: string; size_kb: number; is_entry: boolean }>;
  bib_files: Array<{ rel: string; name: string; size_kb: number }>;
  figures: Array<{ rel: string; name: string; ext: string; size_kb: number }>;
  data_files: Array<{ rel: string; name: string; size_kb: number }>;
}

export interface PdfVisualPatch {
  id: string;
  block_id?: string | null;
  page: number;
  orig_bbox?: [number, number, number, number] | null;
  bbox: [number, number, number, number];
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
}

export interface PaperProject {
  id: string;
  name: string;
  kind: 'latex_dir' | 'tex' | 'docx' | 'pdf' | 'md' | 'sample';
  title: string;
  author?: string;
  content: string;
  originalContent: string;
  preamble: string;
  postamble?: string;
  venue: string;
  bibtex: string;
  sourcePath?: string;
  sourceFilename?: string;
  sourceDocId?: string;
  pdfDocId?: string;
  pdfPageCount?: number;
  pdfPatches?: PdfVisualPatch[];
  texWorkspace?: TexWorkspaceInfo | null;
  updatedAt: number;
}

export interface ProviderConfig {
  id: string;
  name: string;
  region: 'domestic' | 'international' | 'local' | 'custom';
  protocol: 'openai' | 'anthropic' | 'anthropic_relay' | 'gemini_native';
  base_url: string;
  has_key: boolean;
  api_key_masked: string;
  models: string[];
  default_model: string;
}

export interface SettingsPayload {
  providers: ProviderConfig[];
  routing: {
    writing: { provider_id: string; model: string };
    vision: { provider_id: string; model: string };
    image: { provider_id: string; model: string };
  };
  search?: {
    provider: 'builtin_free' | 'bocha' | 'tavily' | 'serper';
    has_key: boolean;
    api_key_masked: string;
  };
  preferences: {
    default_venue: string;
    cjk_latin_space: boolean;
    author_name: string;
    theme: 'paper' | 'ink';
    lang?: 'zh' | 'en';
    style_strength?: 'natural' | 'balanced' | 'venue_strict';
    first_mention_en?: boolean;
  };
}

export interface EditCard {
  id: string;
  location?: string;
  original: string;
  revised: string;
  tag: string;
  reason: string;
  keep?: boolean;
  status: 'pending' | 'accepted' | 'rejected' | 'keep';
}

export interface OutlineItem {
  kind: 'section' | 'equation';
  level: number;
  title: string;
  line: number;
}

export interface FormulaBlock {
  id: string;
  kind: 'heading' | 'paragraph' | 'equation';
  text?: string;
  section?: string;
  page?: number;
  display?: boolean;
  number?: number;
  label?: string;
  latex?: string;
  orig_latex?: string;
  orig_env?: string;
  wrapped_aligned?: boolean;
  raw?: string;
}

export interface FormulaDiagnostic {
  id: string;
  kind: string;
  severity: 'high' | 'medium' | 'low';
  block_index: number;
  section: string;
  page?: number;
  equation_number?: number | null;
  title: string;
  detail: string;
  matched_latex?: string;
}

export interface FormulaRecommendation {
  id: string;
  kind?: 'insert_equation' | 'optimize_equation' | 'inline_to_display' | 'display_to_inline' | 'symbol_unify' | 'where_clause' | string;
  priority?: 'high' | 'medium';
  block_index?: number;
  after_block_index: number;
  anchor_text?: string;
  section?: string;
  page?: number;
  equation_number?: number | null;
  recommended_mode?: 'display' | 'inline';
  title?: string;
  trigger?: string;
  rationale: string;
  corpus_basis?: string;
  suggested_latex: string;
  suggested_label: string;
  suggested_where: string;
  original_snippet?: string;
  revised_snippet?: string;
  can_replace?: boolean;
  status?: 'pending' | 'accepted' | 'dismissed';
}

export interface CorpusFormulaExemplar {
  venue: string;
  year?: string | number;
  section?: string;
  pack_name?: string;
  text: string;
}

export interface SavedDiagramItem {
  id: string;
  title: string;
  projectId?: string;
  updatedAt: number;
  blueprint: DiagramBlueprint;
}

export interface UserMemoryItem {
  id: string;
  content: string;
  category: string;
  source?: 'auto' | 'manual';
  updatedAt: number;
}

export interface PaperMemoryItem {
  project_id: string;
  name: string;
  summary: string;
  updatedAt: number;
}

export interface MemoryStorePayload {
  auto_extract: boolean;
  user_memories: UserMemoryItem[];
  paper_memories: Record<string, PaperMemoryItem>;
}

export interface FrameworkBlock {
  id: string;
  kind:
    | 'icon_grid'
    | 'flow_chain'
    | 'equation_box'
    | 'bullet_list'
    | 'checklist'
    | 'metric_cards'
    | 'tensor_arch'
    | 'matrix_grid'
    | 'mini_graph'
    | 'mini_chart'
    | 'table_mini'
    | 'illustration';
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  tone?: string;
  [key: string]: any;
}

export interface FrameworkPanel {
  id: string;
  code: string;
  title: string;
  header_tone: string;
  row?: number;
  width_weight?: number;
  side_by_side?: boolean;
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  blocks: FrameworkBlock[];
}

export interface FrameworkRegion {
  id: string;
  badge: string;
  title: string;
  weight?: number;
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  panels: FrameworkPanel[];
}

export interface FrameworkConnector {
  from: string;
  to: string;
  label?: string;
  style?: 'main' | 'dashed' | 'feedback';
  color?: string;
}

export interface ImageModelOption {
  provider_id: string;
  provider_name: string;
  model: string;
  active: string;
}

export interface DiagramBlueprint {
  schema_version?: 'framework_v3' | 'classic';
  title: string;
  subtitle?: string;
  show_title_banner?: boolean;
  show_footer_legend?: boolean;
  legend_items?: string[];
  venue_theme: string;
  layout_mode?: string;
  layout_preset?: string;
  aspect?: string;
  custom_colors?: Record<string, string>;
  width: number;
  height: number;
  font_size: number;
  corner_radius: number;
  groups: Array<{ id: string; label: string; x: number; y: number; w: number; h: number; tone: string }>;
  nodes: Array<{
    id: string;
    label: string;
    sublabel: string;
    x: number;
    y: number;
    w: number;
    h: number;
    tone: string;
    icon: string;
    ai_image_b64?: string;
  }>;
  edges: Array<{ from: string; to: string; label: string; dashed: boolean }>;
  regions?: FrameworkRegion[];
  connectors?: FrameworkConnector[];
}

export interface CorpusPack {
  id: string;
  name: string;
  domain: string;
  venue: string;
  language: string;
  readonly: boolean;
  enabled: boolean;
  weight: number;
  paper_count: number;
  sentence_count: number;
  has_vectors: boolean;
  size_mb: number;
  updated_at: string;
  papers: Array<{
    id: string;
    title: string;
    venue: string;
    year: number;
    group: string;
    sentences: number;
    added_at: string;
  }>;
  style_profile?: {
    sentence_count: number;
    avg_sentence_len: number;
    section_distribution: Record<string, number>;
    top_we_verbs: Array<{ verb: string; count: number }>;
    top_openers: Array<{ opener: string; count: number }>;
    top_transitions: Array<{ transition: string; count: number }>;
    cn_overused_logodds: Array<{ phrase: string; z: number; cn: number; native: number }>;
    distilled_at: string;
  } | null;
}
