import React, { useMemo, useState } from 'react';
import katex from 'katex';
import 'katex/dist/katex.min.css';
import { Check, Copy, Maximize2, X } from 'lucide-react';

export interface CiteEntry {
  key: string;
  num: number;
  authors: string;
  title: string;
  venue: string;
  year: string;
  formatted: string;
}

export interface PaperRenderCtx {
  workspaceRoot?: string;
  hasWorkspace?: boolean;
  refNumbers: Record<string, string>; // label -> "1", "2.3", "(1)"
  figNumbers: Record<string, number>; // blockId -> figure index
  tabNumbers: Record<string, number>; // blockId -> table index
  citeMap: Record<string, CiteEntry>;
  onOpenLightbox?: (src: string, caption: string) => void;
  onPatchWorkspaceFigure?: (ref: string) => void;
}

/** Normalize real-world LaTeX math quirks so KaTeX NEVER shows garbled red errors. */
export function normalizeTexForKatex(raw: string): string {
  let s = (raw || '').trim();
  if (!s) return '';
  // Remove layout-only / non-KaTeX macros
  s = s
    .replace(/\\(?:nonumber|notag|allowbreak|xspace|displaystyle|textstyle)\b/g, '')
    .replace(/\\bm\{/g, '\\boldsymbol{')
    .replace(/\\mathbbm\{1\}/g, '\\mathbf{1}')
    .replace(/\\textdegree\b/g, '{}^\\circ')
    .replace(/°/g, '{}^\\circ');

  // Fix bare leading superscripts/subscripts (e.g. `$^\circ$` or `~^\circ` -> `{}^\circ`)
  s = s
    .replace(/^\s*\^/, '{}^')
    .replace(/^\s*_/, '{}_')
    .replace(/(~|\s|\\,|\\;|\\:|\\quad)\s*\^/g, '$1{}^')
    .replace(/(~|\s|\\,|\\;|\\:|\\quad)\s*_/g, '$1{}_');

  // Wrap align/gather/multline inside aligned for KaTeX display compatibility
  if (/^\\begin\{(align|gather|multline)\*?\}/.test(s)) {
    s = s
      .replace(/^\\begin\{(align|gather|multline)\*?\}/, '\\begin{aligned}')
      .replace(/\\end\{(align|gather|multline)\*?\}$/, '\\end{aligned}');
  }
  return s;
}

interface Props {
  tex: string;
  display?: boolean;
  className?: string;
}

export const MathTex: React.FC<Props> = ({ tex, display = false, className }) => {
  const html = useMemo(() => {
    const norm = normalizeTexForKatex(tex);
    try {
      return katex.renderToString(norm, {
        displayMode: display,
        throwOnError: false,
        strict: false,
        trust: true,
        errorColor: '#6b7280',
      });
    } catch {
      return norm;
    }
  }, [tex, display]);

  return <span className={className} dangerouslySetInnerHTML={{ __html: html }} />;
};

/** Extract a balanced `{...}` argument starting at `openBraceIdx`. */
export function extractBalancedBraces(src: string, openBraceIdx: number): { content: string; endIdx: number } | null {
  if (src[openBraceIdx] !== '{') return null;
  let depth = 0;
  for (let i = openBraceIdx; i < src.length; i++) {
    const ch = src[i];
    if (ch === '\\') {
      i++;
      continue;
    }
    if (ch === '{') depth++;
    else if (ch === '}') {
      depth--;
      if (depth === 0) {
        return { content: src.slice(openBraceIdx + 1, i), endIdx: i + 1 };
      }
    }
  }
  return null;
}

/** Extract `\cmd[opt]{balanced content}` cleanly even when content contains nested `{...}` or math. */
function extractLatexCommandArg(src: string, cmd: string): string {
  const re = new RegExp(`\\\\${cmd}(?:\\[[^\\]]*\\])?\\s*\\{`, 'g');
  const m = re.exec(src);
  if (!m) return '';
  const openIdx = m.index + m[0].length - 1;
  const res = extractBalancedBraces(src, openIdx);
  return res ? res.content.replace(/\s+/g, ' ').trim() : '';
}

/** Parse BibTeX string into ordered CiteEntry list for resolving `\cite{...}` and rendering References. */
export function parseBibtexEntries(bibtex: string): CiteEntry[] {
  if (!bibtex || !bibtex.trim()) return [];
  const entries: CiteEntry[] = [];
  const entryRe = /@\w+\s*\{\s*([^,\s]+)\s*,/g;
  let m: RegExpExecArray | null;
  const starts: Array<{ key: string; pos: number; bodyStart: number }> = [];
  while ((m = entryRe.exec(bibtex)) !== null) {
    starts.push({ key: m[1].trim(), pos: m.index, bodyStart: m.index + m[0].length });
  }
  for (let i = 0; i < starts.length; i++) {
    const cur = starts[i];
    const chunk = bibtex.slice(cur.bodyStart, i + 1 < starts.length ? starts[i + 1].pos : bibtex.length);
    const getField = (name: string) => {
      const fm = chunk.match(new RegExp(`\\b${name}\\s*=\\s*(?:\\{([\\s\\S]*?)\\}|"([\\s\\S]*?)"|(\\d+))`, 'i'));
      const val = (fm?.[1] || fm?.[2] || fm?.[3] || '').replace(/[{}]/g, '').replace(/\s+/g, ' ').trim();
      return val;
    };
    const authors = getField('author');
    const title = getField('title');
    const venue = getField('booktitle') || getField('journal') || getField('publisher') || '';
    const year = getField('year');
    const shortAuth = authors
      ? authors.split(/\s+and\s+/i).length > 2
        ? `${authors.split(/\s+and\s+/i)[0].split(',')[0].trim()} et al.`
        : authors.split(/\s+and\s+/i).map((a) => a.split(',')[0].trim()).join(' & ')
      : cur.key;
    const formatted = [authors, title ? `"${title}"` : '', venue, year].filter(Boolean).join('. ') + '.';
    entries.push({ key: cur.key, num: i + 1, authors: shortAuth, title, venue, year, formatted });
  }
  return entries;
}

function stripLatexComments(raw: string): string {
  return raw
    .split('\n')
    .filter((ln) => !ln.trim().startsWith('%'))
    .map((ln) => ln.replace(/(?<!\\)%.*$/, ''))
    .join('\n')
    .trim();
}

function unescapeLatexText(seg: string): string {
  return seg
    .replace(/---/g, '—')
    .replace(/--/g, '–')
    .replace(/``/g, '“')
    .replace(/''/g, '”')
    .replace(/\\%/g, '%')
    .replace(/\\&/g, '&')
    .replace(/\\_/g, '_')
    .replace(/\\#/g, '#')
    .replace(/\\\$/g, '$')
    .replace(/\\checkmark\b/g, '✓')
    .replace(/\\times\b/g, '×')
    .replace(/\\pm\b/g, '±')
    .replace(/\\textdegree\b/g, '°')
    .replace(/~+/g, '\u00A0');
}

export function renderInlineLatexAndMath(src: string, ctx?: PaperRenderCtx): React.ReactNode {
  const cleaned = src
    .replace(/\\(?:noindent|centering|maketitle|tableofcontents|clearpage|newpage|bigskip|medskip|smallskip|hfill|vfill|footnotesize|scriptsize|small|normalsize|large|Large|bfseries|itshape|rmfamily)\b/g, '')
    .replace(/\\(?:vspace|hspace)\*?\{[^}]*\}/g, '')
    .replace(/\\setlength\{[^}]*\}\{[^}]*\}/g, '')
    .replace(/\\label\{[^}]*\}/g, '')
    .replace(/\\footnote\{([^}]*)\}/g, ' ($1)')
    .replace(/\\(?:bibliographystyle|bibliography)\{[^}]*\}/g, '');

  const out: React.ReactNode[] = [];
  const re =
    /(\$[^$\n]+\$|\\\([^)\n]+\\\)|\\(?:textbf|mathbf)\{((?:[^{}]|\{[^{}]*\})*)\}|\\(?:textit|emph)\{((?:[^{}]|\{[^{}]*\})*)\}|\\(?:texttt|textsc)\{((?:[^{}]|\{[^{}]*\})*)\}|\\underline\{((?:[^{}]|\{[^{}]*\})*)\}|\\textsuperscript\{([^}]+)\}|\\textsubscript\{([^}]+)\}|\\(?:url|href)\{([^}]*)\}(?:\{([^}]*)\})?|\\cite[a-zA-Z]*\*?(?:\[[^\]]*\])*\{([^}]+)\}|\\(ref|eqref|Cref|autoref)\{([^}]+)\}|\*\*([^*]+)\*\*|\*([^*\n]+)\*|`([^`]+)`)/g;

  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;
  while ((m = re.exec(cleaned)) !== null) {
    if (m.index > last) {
      out.push(<React.Fragment key={k++}>{unescapeLatexText(cleaned.slice(last, m.index))}</React.Fragment>);
    }
    const tok = m[0];
    if (tok.startsWith('$')) {
      out.push(<MathTex key={k++} tex={tok.slice(1, -1)} display={false} />);
    } else if (tok.startsWith('\\(')) {
      out.push(<MathTex key={k++} tex={tok.slice(2, -2)} display={false} />);
    } else if (m[2] !== undefined || m[13] !== undefined) {
      out.push(<strong key={k++}>{renderInlineLatexAndMath(m[2] ?? m[13], ctx)}</strong>);
    } else if (m[3] !== undefined || m[14] !== undefined) {
      out.push(<em key={k++}>{renderInlineLatexAndMath(m[3] ?? m[14], ctx)}</em>);
    } else if (m[4] !== undefined || m[15] !== undefined) {
      out.push(
        <code key={k++} className="inline-code">
          {m[4] ?? m[15]}
        </code>,
      );
    } else if (m[5] !== undefined) {
      out.push(
        <span key={k++} style={{ textDecoration: 'underline' }}>
          {renderInlineLatexAndMath(m[5], ctx)}
        </span>,
      );
    } else if (m[6] !== undefined) {
      out.push(<sup key={k++}>{m[6]}</sup>);
    } else if (m[7] !== undefined) {
      out.push(<sub key={k++}>{m[7]}</sub>);
    } else if (m[8] !== undefined) {
      const url = m[8];
      const lbl = m[9] || url;
      out.push(
        <a key={k++} href={url} target="_blank" rel="noreferrer" className="tex-link">
          {lbl}
        </a>,
      );
    } else if (m[10] !== undefined) {
      const keys = m[10].split(',').map((x) => x.trim()).filter(Boolean);
      const resolved = keys.map((ck) => {
        const entry = ctx?.citeMap?.[ck];
        return entry ? String(entry.num) : ck;
      });
      const tip = keys
        .map((ck) => ctx?.citeMap?.[ck]?.formatted || ck)
        .join('\n');
      out.push(
        <span key={k++} className="tex-cite-pill" title={tip}>
          [{resolved.join(', ')}]
        </span>,
      );
    } else if (m[11] !== undefined && m[12] !== undefined) {
      const refKind = m[11];
      const refKey = m[12].trim();
      const num = ctx?.refNumbers?.[refKey];
      const displayVal = num ? (refKind === 'eqref' ? `(${num})` : num) : refKind === 'eqref' ? `(${refKey})` : refKey;
      out.push(
        <span key={k++} className="tex-ref-pill" title={`\\${refKind}{${refKey}}`}>
          {displayVal}
        </span>,
      );
    }
    last = m.index + tok.length;
  }
  if (last < cleaned.length) {
    out.push(<React.Fragment key={k++}>{unescapeLatexText(cleaned.slice(last))}</React.Fragment>);
  }
  return out;
}

interface ParsedTable {
  caption: string;
  label: string;
  isWide: boolean;
  footnote: string;
  rows: string[][];
}

function parseLatexTabular(block: string): ParsedTable | null {
  const startRe = /\\begin\{tabular\*?\}/;
  const sm = startRe.exec(block);
  if (!sm) return null;
  let cursor = sm.index + sm[0].length;
  // Skip optional width `{...}` for tabular* and optional `[pos]`
  while (cursor < block.length && /\s/.test(block[cursor])) cursor++;
  if (block[cursor] === '[') {
    const close = block.indexOf(']', cursor);
    if (close !== -1) cursor = close + 1;
  }
  while (cursor < block.length && /\s/.test(block[cursor])) cursor++;
  // Skip column spec (handles nested braces like {@{}lcccccccc@{}})
  if (block[cursor] === '{') {
    const spec1 = extractBalancedBraces(block, cursor);
    if (!spec1) return null;
    cursor = spec1.endIdx;
    while (cursor < block.length && /\s/.test(block[cursor])) cursor++;
    // For tabular*{width}{colspec}, skip second brace group
    if (sm[0].includes('*') && block[cursor] === '{') {
      const spec2 = extractBalancedBraces(block, cursor);
      if (spec2) cursor = spec2.endIdx;
    }
  }
  const endIdx = block.indexOf('\\end{tabular', cursor);
  if (endIdx === -1) return null;

  const body = block
    .slice(cursor, endIdx)
    .replace(/\\(?:toprule|midrule|bottomrule|hline|cline\{[^}]*\}|cmidrule(?:\([^)]*\))?\{[^}]*\})/g, '')
    .trim();

  const rawRows = body
    .split(/\\\\(?:\[[^\]]*\])?/)
    .map((r) => r.trim())
    .filter(Boolean);

  const rows = rawRows.map((r) =>
    r.split(/(?<!\\)&/).map((cell) =>
      cell
        .replace(/\\multicolumn\{\d+\}\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}/g, '$1')
        .replace(/\\multirow\{\d+\}\{[^}]*\}\{((?:[^{}]|\{[^{}]*\})*)\}/g, '$1')
        .trim(),
    ),
  );
  if (!rows.length) return null;

  const caption = extractLatexCommandArg(block, 'caption');
  const lblM = block.match(/\\label\{([^}]+)\}/);
  const afterTab = block.slice(block.indexOf('}', endIdx) + 1);
  const footClean = afterTab
    .replace(/\\end\{table\*?\}|\\vspace\*?\{[^}]*\}|\\label\{[^}]*\}|\\(?:scriptsize|footnotesize|small)\b/g, '')
    .replace(/^\s*\{|\}\s*$/g, '')
    .trim();

  return {
    caption,
    label: lblM ? lblM[1].trim() : '',
    isWide: /\\begin\{table\*\}/.test(block),
    footnote: footClean,
    rows,
  };
}

function parseMarkdownPipeTable(block: string): string[][] | null {
  const lines = block
    .split('\n')
    .map((l) => l.trim())
    .filter((l) => l && !l.startsWith('<!--'));
  if (lines.length < 2) return null;
  if (!lines[0].includes('|') || !/^\|?[\s:-]+\|[\s|:-]*$/.test(lines[1])) return null;
  const splitRow = (ln: string) =>
    ln
      .split('|')
      .map((c) => c.trim())
      .filter((_, i, arr) => !(i === 0 && !arr[0]) && !(i === arr.length - 1 && !arr[arr.length - 1]));
  const rows = [splitRow(lines[0]), ...lines.slice(2).filter((l) => l.includes('|')).map(splitRow)];
  return rows.length >= 2 ? rows : null;
}

/** Publication-Grade Full-Paper Typeset Renderer: handles figures, tables, abstract, lists, math, citations, cross-refs & Word media. */
export const TypesetParagraph: React.FC<{
  blockId?: string;
  text: string;
  hasWorkspace?: boolean;
  ctx?: PaperRenderCtx;
  onPatchWorkspaceFigure?: (ref: string) => void;
  firstAfterHeading?: boolean;
}> = ({ blockId, text, hasWorkspace, ctx, onPatchWorkspaceFigure, firstAfterHeading }) => {
  const stripped = useMemo(() => stripLatexComments(text), [text]);
  if (!stripped) return null;

  // Skip raw bibliography boilerplate block (References are rendered cleanly at the bottom)
  if (/^\{?\s*(?:\\small|\\footnotesize)?\s*\\bibliographystyle\{[^}]*\}\s*\\bibliography\{[^}]*\}\s*\}?$/.test(stripped)) {
    return null;
  }
  if (/^\\(?:maketitle|tableofcontents|clearpage|newpage|appendix)\b$/.test(stripped)) {
    return null;
  }

  const effectiveHasWs = Boolean(ctx?.hasWorkspace ?? hasWorkspace);
  const wsRoot = ctx?.workspaceRoot || '';
  const patchCb = ctx?.onPatchWorkspaceFigure || onPatchWorkspaceFigure;

  // 1. Abstract environment
  const absMatch = stripped.match(/\\begin\{abstract\}([\s\S]*?)\\end\{abstract\}/);
  if (absMatch) {
    const inner = absMatch[1].trim();
    return (
      <div className="typeset-abstract">
        <div className="typeset-abstract-title">Abstract</div>
        <p className="typeset-p-no-indent" style={{ margin: 0 }}>
          {renderInlineLatexAndMath(inner, ctx)}
        </p>
      </div>
    );
  }

  // 2. LaTeX Table environment
  const parsedTable = useMemo(() => parseLatexTabular(stripped), [stripped]);
  if (parsedTable) {
    const [head, ...bodyRows] = parsedTable.rows;
    const tNum = blockId && ctx?.tabNumbers?.[blockId];
    return (
      <div className={`typeset-table-wrap ${parsedTable.isWide ? 'typeset-span-all' : ''}`}>
        {parsedTable.caption && (
          <div className="typeset-table-cap">
            <strong>{tNum ? `Table ${tNum}. ` : 'Table. '}</strong>
            {renderInlineLatexAndMath(parsedTable.caption, ctx)}
          </div>
        )}
        <div className="typeset-table-scroll">
          <table className="typeset-table">
            <thead>
              <tr>
                {head.map((c, ci) => (
                  <th key={ci}>{renderInlineLatexAndMath(c, ctx)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((row, ri) => (
                <tr key={ri}>
                  {row.map((c, ci) => (
                    <td key={ci}>{renderInlineLatexAndMath(c, ctx)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {parsedTable.footnote && (
          <div className="typeset-table-note">{renderInlineLatexAndMath(parsedTable.footnote, ctx)}</div>
        )}
      </div>
    );
  }

  // 2b. Markdown pipe table (e.g. from Word .docx / Markdown)
  const mdTable = useMemo(() => parseMarkdownPipeTable(stripped), [stripped]);
  if (mdTable) {
    const [head, ...bodyRows] = mdTable;
    return (
      <div className="typeset-table-wrap typeset-span-all">
        <div className="typeset-table-scroll">
          <table className="typeset-table">
            <thead>
              <tr>
                {head.map((c, ci) => (
                  <th key={ci}>{renderInlineLatexAndMath(c, ctx)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {bodyRows.map((row, ri) => (
                <tr key={ri}>
                  {row.map((c, ci) => (
                    <td key={ci}>{renderInlineLatexAndMath(c, ctx)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  // 3. Itemize / Enumerate lists
  const listMatch = stripped.match(/\\begin\{(itemize|enumerate)\}([\s\S]*?)\\end\{\1\}/);
  if (listMatch) {
    const ordered = listMatch[1] === 'enumerate';
    const items = listMatch[2]
      .split(/\\item(?:\[[^\]]*\])?/)
      .map((s) => s.trim())
      .filter(Boolean);
    const ListTag = ordered ? 'ol' : 'ul';
    return (
      <ListTag className="typeset-list">
        {items.map((it, idx) => (
          <li key={idx}>{renderInlineLatexAndMath(it, ctx)}</li>
        ))}
      </ListTag>
    );
  }

  // 4. Markdown embedded image (e.g. extracted from Word .docx)
  const mdImgMatch = stripped.match(/^!\[([^\]]*)\]\(([^)]+)\)$/);
  if (mdImgMatch) {
    const [, alt, url] = mdImgMatch;
    return (
      <figure className="typeset-figure typeset-span-all">
        <div className="typeset-figure-img-wrap" onClick={() => ctx?.onOpenLightbox?.(url, alt)}>
          <img src={url} alt={alt || 'Figure'} className="typeset-figure-img" />
          <span className="typeset-figure-zoom-hint">
            <Maximize2 size={12} /> 放大
          </span>
        </div>
        {alt && alt !== 'Figure' && <figcaption className="typeset-figcaption">{alt}</figcaption>}
      </figure>
    );
  }

  // 5. LaTeX Figure / \includegraphics
  const figData = useMemo(() => {
    const refs: string[] = [];
    const re = /\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}/g;
    let m: RegExpExecArray | null;
    while ((m = re.exec(stripped)) !== null) refs.push(m[1].trim());
    if (!refs.length) return null;
    return {
      refs,
      caption: extractLatexCommandArg(stripped, 'caption'),
      isWide: /\\begin\{figure\*\}/.test(stripped),
    };
  }, [stripped]);

  if (figData) {
    const fNum = blockId && ctx?.figNumbers?.[blockId];
    return (
      <figure className={`typeset-figure ${figData.isWide ? 'typeset-span-all' : ''}`}>
        <div className="typeset-figure-grid">
          {figData.refs.map((ref, fi) => {
            const qs = new URLSearchParams({ ref });
            if (wsRoot) qs.set('root', wsRoot);
            const imgUrl = `/api/workspace/asset?${qs.toString()}`;
            return effectiveHasWs ? (
              <div key={fi} className="typeset-figure-img-wrap" onClick={() => ctx?.onOpenLightbox?.(imgUrl, figData.caption || ref)}>
                <img src={imgUrl} alt={ref} className="typeset-figure-img" loading="lazy" />
                <span className="typeset-figure-zoom-hint">
                  <Maximize2 size={12} /> 放大查看
                </span>
              </div>
            ) : (
              <div key={fi} className="typeset-figure-missing">
                图片引用：<code>{ref}</code>（导入整个 LaTeX 文件夹后自动显示高清原图）
              </div>
            );
          })}
        </div>
        <figcaption className="typeset-figcaption">
          <div style={{ flex: 1 }}>
            <strong>{fNum ? `Figure ${fNum}. ` : 'Figure. '}</strong>
            {figData.caption ? renderInlineLatexAndMath(figData.caption, ctx) : <code>{figData.refs.join(', ')}</code>}
          </div>
          {effectiveHasWs && patchCb && figData.refs[0] && (
            <button className="btn btn-sm" style={{ height: 25, fontSize: 11, flexShrink: 0 }} onClick={() => patchCb(figData.refs[0])}>
              安全改图文字
            </button>
          )}
        </figcaption>
      </figure>
    );
  }

  // 6. Standard prose paragraph
  const cleanedText = stripped
    .replace(/\\(?:begin|end)\{(?:document|center|minipage|subfigure|table\*?|figure\*?|algorithm\*?)\}(?:\[[^\]]*\])?(?:\{[^}]*\})*/g, '')
    .trim();
  if (!cleanedText) return null;

  return (
    <p className={firstAfterHeading ? 'typeset-p-no-indent' : 'typeset-p-indent'}>
      {renderInlineLatexAndMath(cleanedText, ctx)}
    </p>
  );
};

/** Image Lightbox Modal for crisp zoom inspection of paper figures */
export const FigureLightbox: React.FC<{ src: string; caption: string; onClose: () => void }> = ({ src, caption, onClose }) => (
  <div className="lightbox-backdrop" onClick={onClose}>
    <div className="lightbox-card" onClick={(e) => e.stopPropagation()}>
      <button className="lightbox-close" onClick={onClose} title="关闭">
        <X size={18} />
      </button>
      <img src={src} alt={caption} className="lightbox-img" />
      {caption && <div className="lightbox-cap">{caption}</div>}
    </div>
  </div>
);

/** Full-Featured Academic Chat Markdown + KaTeX + Copyable Code Block + Table Renderer */
const CodeBlockCard: React.FC<{ lang: string; code: string }> = ({ lang, code }) => {
  const [copied, setCopied] = useState(false);
  return (
    <div className="chat-code-card">
      <div className="chat-code-head">
        <span>{lang || 'text'}</span>
        <button
          type="button"
          className="chat-code-copy"
          onClick={() => {
            navigator.clipboard.writeText(code);
            setCopied(true);
            setTimeout(() => setCopied(false), 1600);
          }}
        >
          {copied ? <Check size={12} /> : <Copy size={12} />}
          <span>{copied ? '已复制' : '复制'}</span>
        </button>
      </div>
      <pre className="chat-code-pre">
        <code>{code}</code>
      </pre>
    </div>
  );
};

export const ChatMarkdown: React.FC<{ content: string }> = ({ content }) => {
  const blocks = useMemo(() => {
    const cleaned = (content || '').replace(/\r\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim();
    const parts: Array<{ kind: 'code' | 'math' | 'md'; lang?: string; text: string }> = [];
    const fenceRe = /```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```|\$\$([\s\S]*?)\$\$|\\\[([\s\S]*?)\\\]/g;
    let last = 0;
    let m: RegExpExecArray | null;
    while ((m = fenceRe.exec(cleaned)) !== null) {
      if (m.index > last) parts.push({ kind: 'md', text: cleaned.slice(last, m.index) });
      if (m[2] !== undefined) {
        parts.push({ kind: 'code', lang: m[1] || '', text: m[2].replace(/\n$/, '') });
      } else if (m[3] !== undefined || m[4] !== undefined) {
        parts.push({ kind: 'math', text: (m[3] ?? m[4]).trim() });
      }
      last = m.index + m[0].length;
    }
    if (last < cleaned.length) parts.push({ kind: 'md', text: cleaned.slice(last) });
    return parts;
  }, [content]);

  const renderMdChunk = (chunk: string, keyPrefix: string) => {
    const lines = chunk.split('\n');
    const els: React.ReactNode[] = [];
    let i = 0;
    while (i < lines.length) {
      const ln = lines[i];
      if (!ln.trim()) {
        i++;
        continue;
      }
      const hm = ln.match(/^(#{1,4})\s+(.+)$/);
      if (hm) {
        const lvl = hm[1].length;
        els.push(
          <div key={`${keyPrefix}-h-${i}`} className={`chat-md-h chat-md-h${lvl}`}>
            {renderInlineLatexAndMath(hm[2])}
          </div>,
        );
        i++;
        continue;
      }
      if (ln.includes('|') && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
        const headCells = ln
          .split('|')
          .map((c) => c.trim())
          .filter((_, ci, arr) => !(ci === 0 && !arr[0]) && !(ci === arr.length - 1 && !arr[arr.length - 1]));
        const bodyRows: string[][] = [];
        i += 2;
        while (i < lines.length && lines[i].includes('|') && lines[i].trim()) {
          const row = lines[i]
            .split('|')
            .map((c) => c.trim())
            .filter((_, ci, arr) => !(ci === 0 && !arr[0]) && !(ci === arr.length - 1 && !arr[arr.length - 1]));
          bodyRows.push(row);
          i++;
        }
        els.push(
          <div key={`${keyPrefix}-tbl-${i}`} className="chat-table-wrap">
            <table className="chat-md-table">
              <thead>
                <tr>
                  {headCells.map((c, ci) => (
                    <th key={ci}>{renderInlineLatexAndMath(c)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {bodyRows.map((r, ri) => (
                  <tr key={ri}>
                    {r.map((c, ci) => (
                      <td key={ci}>{renderInlineLatexAndMath(c)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>,
        );
        continue;
      }
      if (/^\s*[-*•]\s+/.test(ln)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*[-*•]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*•]\s+/, ''));
          i++;
        }
        els.push(
          <ul key={`${keyPrefix}-ul-${i}`} className="chat-md-list">
            {items.map((it, idx) => (
              <li key={idx}>{renderInlineLatexAndMath(it)}</li>
            ))}
          </ul>,
        );
        continue;
      }
      if (/^\s*\d+[.)]\s+/.test(ln)) {
        const items: string[] = [];
        while (i < lines.length && /^\s*\d+[.)]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+[.)]\s+/, ''));
          i++;
        }
        els.push(
          <ol key={`${keyPrefix}-ol-${i}`} className="chat-md-list">
            {items.map((it, idx) => (
              <li key={idx}>{renderInlineLatexAndMath(it)}</li>
            ))}
          </ol>,
        );
        continue;
      }
      if (ln.trim().startsWith('>')) {
        const qLines: string[] = [];
        while (i < lines.length && lines[i].trim().startsWith('>')) {
          qLines.push(lines[i].replace(/^\s*>\s?/, ''));
          i++;
        }
        els.push(
          <blockquote key={`${keyPrefix}-bq-${i}`} className="chat-md-quote">
            {renderInlineLatexAndMath(qLines.join(' '))}
          </blockquote>,
        );
        continue;
      }
      const pLines: string[] = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s+|[-*•]\s+|\d+[.)]\s+|>)/.test(lines[i].trim())) {
        pLines.push(lines[i]);
        i++;
      }
      els.push(
        <p key={`${keyPrefix}-p-${i}`} className="chat-md-p">
          {renderInlineLatexAndMath(pLines.join('\n'))}
        </p>,
      );
    }
    return els;
  };

  return (
    <div className="chat-md">
      {blocks.map((blk, idx) => {
        if (blk.kind === 'code') return <CodeBlockCard key={idx} lang={blk.lang || ''} code={blk.text} />;
        if (blk.kind === 'math') {
          return (
            <div key={idx} className="chat-md-math">
              <MathTex tex={blk.text} display={true} />
            </div>
          );
        }
        return <React.Fragment key={idx}>{renderMdChunk(blk.text, `b${idx}`)}</React.Fragment>;
      })}
    </div>
  );
};
