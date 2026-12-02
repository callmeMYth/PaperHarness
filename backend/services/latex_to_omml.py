"""Pure-Python LaTeX -> Office Math (OMML) Converter for PowerPoint (.pptx) and Word (.docx).

Zero external binary/C-extension dependencies beyond `lxml` (already bundled with python-pptx/python-docx).
Produces 100% natively editable Office Equation objects:
- PowerPoint (.pptx): <mc:AlternateContent><mc:Choice Requires="a14"><a14:m><m:oMathPara>...</m:oMathPara></a14:m>...
- Word (.docx): <m:oMathPara><m:oMath>...</m:oMath></m:oMathPara> (display) and <m:oMath>...</m:oMath> (inline)
Also provides clean Unicode math fallback and SVG rich-text tspan helpers.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any

from lxml import etree

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
A14_NS = "http://schemas.microsoft.com/office/drawing/2010/main"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"
XML_NS = "http://www.w3.org/XML/1998/namespace"

NSMAP_PPTX = {"m": M_NS, "a": A_NS, "a14": A14_NS, "mc": MC_NS}
NSMAP_DOCX = {"m": M_NS, "w": W_NS}

# ---------- Symbol Tables ----------
_GREEK_AND_SYMBOLS: dict[str, str] = {
    # Lowercase Greek
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ϵ",
    "varepsilon": "ε", "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ",
    "iota": "ι", "kappa": "κ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ",
    "pi": "π", "varpi": "ϖ", "rho": "ρ", "varrho": "ϱ", "sigma": "σ",
    "varsigma": "ς", "tau": "τ", "upsilon": "υ", "phi": "ϕ", "varphi": "φ",
    "chi": "χ", "psi": "ψ", "omega": "ω",
    # Uppercase Greek
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
    # Relations & Arrows
    "in": "∈", "notin": "∉", "ni": "∋", "subset": "⊂", "subseteq": "⊆",
    "supset": "⊃", "supseteq": "⊇", "cup": "∪", "cap": "∩", "setminus": "∖",
    "sim": "∼", "simeq": "≃", "approx": "≈", "equiv": "≡", "cong": "≅",
    "propto": "∝", "le": "≤", "leq": "≤", "leqslant": "≤", "ge": "≥", "geq": "≥",
    "geqslant": "≥", "neq": "≠", "ne": "≠", "ll": "≪", "gg": "≫",
    "prec": "≺", "preceq": "⪯", "succ": "≻", "succeq": "⪰", "triangleq": "≜",
    "coloneqq": "≔", "to": "→", "rightarrow": "→", "longrightarrow": "⟶",
    "leftarrow": "←", "longleftarrow": "⟵", "leftrightarrow": "↔",
    "Rightarrow": "⇒", "Longrightarrow": "⟹", "Leftarrow": "⇐", "Leftrightarrow": "⇔",
    "mapsto": "↦", "uparrow": "↑", "downarrow": "↓", "updownarrow": "↕",
    # Binary operators
    "pm": "±", "mp": "∓", "times": "×", "div": "÷", "cdot": "·", "ast": "∗",
    "star": "⋆", "circ": "∘", "bullet": "•", "odot": "⊙", "oplus": "⊕",
    "otimes": "⊗", "ominus": "⊖", "oslash": "⊘", "dagger": "†", "ddagger": "‡",
    "wedge": "∧", "land": "∧", "vee": "∨", "lor": "∨", "neg": "¬", "lnot": "¬",
    # Misc math symbols
    "infty": "∞", "nabla": "∇", "partial": "∂", "forall": "∀", "exists": "∃",
    "nexists": "∄", "emptyset": "∅", "varnothing": "∅", "top": "⊤", "bot": "⊥",
    "perp": "⊥", "ell": "ℓ", "hbar": "ℏ", "Re": "ℜ", "Im": "ℑ", "aleph": "ℵ",
    "dots": "…", "ldots": "…", "cdots": "⋯", "vdots": "⋮", "ddots": "⋱",
    "prime": "′", "angle": "∠", "triangle": "△", "square": "□", "checkmark": "✓",
    # Delimiters / norms
    "langle": "⟨", "rangle": "⟩", "lfloor": "⌊", "rfloor": "⌋",
    "lceil": "⌈", "rceil": "⌉", "lvert": "|", "rvert": "|",
    "lVert": "‖", "rVert": "‖", "Vert": "‖", "|": "‖",
    "{": "{", "}": "}", "%": "%", "&": "&", "#": "#", "_": "_", "$": "$",
    # Spacing
    ",": " ", ";": " ", ":": " ", "!": "", " ": " ", "quad": "  ", "qquad": "    ",
}

_NARY_OPS: dict[str, str] = {
    "sum": "∑", "prod": "∏", "coprod": "∐", "int": "∫", "iint": "∬", "iiint": "∭",
    "oint": "∮", "bigcup": "⋃", "bigcap": "⋂", "bigoplus": "⨁", "bigotimes": "⨂",
    "bigvee": "⋁", "bigwedge": "⋀",
}

_LIM_OPS: dict[str, str] = {
    "min": "min", "max": "max", "inf": "inf", "sup": "sup", "lim": "lim",
    "limsup": "lim sup", "liminf": "lim inf", "argmin": "arg min", "argmax": "arg max",
    "arg": "arg",
}

_UPRIGHT_FUNCS: set[str] = {
    "sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan",
    "sinh", "cosh", "tanh", "exp", "log", "ln", "lg", "det", "dim", "hom",
    "ker", "deg", "gcd", "Pr", "softmax", "sigmoid", "ReLU", "GELU", "MLP",
    "LN", "LayerNorm", "BatchNorm", "Concat", "Attn", "Attention", "Pool",
    "Conv", "Linear", "Norm", "Dropout", "TopK", "Var", "Cov", "Tr", "diag",
    "rank", "sign", "clip", "stopgrad", "sg",
}

_ACCENT_CHARS: dict[str, str] = {
    "hat": "\u0302", "widehat": "\u0302",
    "tilde": "\u0303", "widetilde": "\u0303",
    "bar": "\u0304", "overline": "\u0305",
    "vec": "\u20D7",
    "dot": "\u0307", "ddot": "\u0308",
    "check": "\u030C", "breve": "\u0306", "acute": "\u0301", "grave": "\u0300",
}

_BLACKBOARD_MAP: dict[str, str] = {
    "A": "𝔸", "B": "𝔹", "C": "ℂ", "D": "𝔻", "E": "𝔼", "F": "𝔽", "G": "𝔾",
    "H": "ℍ", "I": "𝕀", "J": "𝕁", "K": "𝕂", "L": "𝕃", "M": "𝕄", "N": "ℕ",
    "O": "𝕆", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "S": "𝕊", "T": "𝕋", "U": "𝕌",
    "V": "𝕍", "W": "𝕎", "X": "𝕏", "Y": "𝕐", "Z": "ℤ", "1": "𝟙", "0": "𝟘",
}

_CALLIGRAPHIC_MAP: dict[str, str] = {
    "A": "𝒜", "B": "ℬ", "C": "𝒞", "D": "𝒟", "E": "ℰ", "F": "ℱ", "G": "𝒢",
    "H": "ℋ", "I": "ℐ", "J": "𝒥", "K": "𝒦", "L": "ℒ", "M": "ℳ", "N": "𝒩",
    "O": "𝒪", "P": "𝒫", "Q": "𝒬", "R": "ℛ", "S": "𝒮", "T": "𝒯", "U": "𝒰",
    "V": "𝒱", "W": "𝒲", "X": "𝒳", "Y": "𝒴", "Z": "𝒵",
}

_SUP_UNICODE = str.maketrans("0123456789+-=()inT", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁱⁿᵀ")
_SUB_UNICODE = str.maketrans("0123456789+-=()aeoxhklmnpstij", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜᵢⱼ")


# ---------- AST Nodes ----------
@dataclass
class Node:
    pass


@dataclass
class Seq(Node):
    items: list[Node] = field(default_factory=list)


@dataclass
class Run(Node):
    text: str
    style: str = "i"  # "i" (italic var), "p" (plain upright), "b" (bold upright), "bi" (bold italic)


@dataclass
class Frac(Node):
    num: Node
    den: Node


@dataclass
class Sqrt(Node):
    body: Node
    deg: Node | None = None


@dataclass
class Script(Node):
    base: Node
    sub: Node | None = None
    sup: Node | None = None


@dataclass
class Nary(Node):
    op: str
    sub: Node | None = None
    sup: Node | None = None
    body: Node | None = None


@dataclass
class LimOp(Node):
    base: Node
    sub: Node | None = None
    sup: Node | None = None


@dataclass
class Delim(Node):
    beg: str
    end: str
    body: Node


@dataclass
class Accent(Node):
    chr_val: str
    body: Node


@dataclass
class Matrix(Node):
    rows: list[list[Node]]
    beg: str = ""
    end: str = ""


# ---------- Tokenizer ----------
_TOKEN_RE = re.compile(
    r"""
    (?P<cmd>\\(?:[A-Za-z]+|[^A-Za-z\s]))
    | (?P<space>\s+)
    | (?P<lbrace>\{)
    | (?P<rbrace>\})
    | (?P<lbrack>\[)
    | (?P<rbrack>\])
    | (?P<sup_>\^)
    | (?P<sub_>_)
    | (?P<amp>&)
    | (?P<prime>')
    | (?P<num>\d+(?:\.\d+)?)
    | (?P<alpha>[A-Za-z])
    | (?P<other>.)
    """,
    re.VERBOSE,
)


def _tokenize_latex(tex: str) -> list[tuple[str, str]]:
    # Strip outer $ / $$ / \[ \] / \( \) and equation env wrappers
    s = (tex or "").strip()
    if s.startswith("$$") and s.endswith("$$") and len(s) >= 4:
        s = s[2:-2].strip()
    elif s.startswith("$") and s.endswith("$") and len(s) >= 2:
        s = s[1:-1].strip()
    elif s.startswith(r"\[") and s.endswith(r"\]"):
        s = s[2:-2].strip()
    elif s.startswith(r"\(") and s.endswith(r"\)"):
        s = s[2:-2].strip()
    s = re.sub(r"\\begin\{(equation|gather|multline)\*?\}", "", s)
    s = re.sub(r"\\end\{(equation|gather|multline)\*?\}", "", s)
    s = re.sub(r"\\label\{[^}]*\}", "", s)
    s = re.sub(r"\\tag\{[^}]*\}", "", s)
    s = re.sub(r"(?<!\\)%[^\n]*", "", s)
    # Normalize \arg\min / \arg\max into single command
    s = re.sub(r"\\arg\s*\\min\b", r"\\argmin", s)
    s = re.sub(r"\\arg\s*\\max\b", r"\\argmax", s)
    s = re.sub(r"\\s\.t\.", r"\\text{s.t.}", s)

    tokens: list[tuple[str, str]] = []
    for m in _TOKEN_RE.finditer(s):
        kind = m.lastgroup or "other"
        val = m.group(0)
        tokens.append((kind, val))
    return tokens


# ---------- Recursive-Descent Parser ----------
class _LatexParser:
    def __init__(self, tokens: list[tuple[str, str]]):
        self.toks = tokens
        self.pos = 0

    def _skip_spaces(self) -> None:
        while self.pos < len(self.toks) and self.toks[self.pos][0] == "space":
            self.pos += 1

    def peek(self, offset: int = 0) -> tuple[str, str] | None:
        i = self.pos
        seen = 0
        while i < len(self.toks):
            if self.toks[i][0] != "space":
                if seen == offset:
                    return self.toks[i]
                seen += 1
            i += 1
        return None

    def next(self) -> tuple[str, str] | None:
        self._skip_spaces()
        if self.pos < len(self.toks):
            t = self.toks[self.pos]
            self.pos += 1
            return t
        return None

    def _read_literal_text_group(self) -> str:
        """Read `{...}` preserving internal whitespace (for \\text{}, \\mathrm{}, etc.)."""
        self._skip_spaces()
        if self.pos >= len(self.toks):
            return ""
        if self.toks[self.pos][0] != "lbrace":
            _, val = self.toks[self.pos]
            self.pos += 1
            return val
        self.pos += 1  # consume '{'
        depth = 1
        out: list[str] = []
        while self.pos < len(self.toks) and depth > 0:
            k, v = self.toks[self.pos]
            self.pos += 1
            if k == "lbrace":
                depth += 1
                out.append(v)
            elif k == "rbrace":
                depth -= 1
                if depth > 0:
                    out.append(v)
            elif k == "space":
                out.append(" ")
            elif k == "cmd":
                out.append(_GREEK_AND_SYMBOLS.get(v[1:], v[1:]))
            else:
                out.append(v)
        return "".join(out)

    def parse_seq(self, stop_kinds: set[str] | None = None, stop_cmds: set[str] | None = None) -> Seq:
        items: list[Node] = []
        stop_kinds = stop_kinds or set()
        stop_cmds = stop_cmds or set()
        while self.pos < len(self.toks):
            tok = self.peek()
            if not tok:
                break
            k, v = tok
            if k in stop_kinds:
                break
            if k == "cmd" and v in stop_cmds:
                break
            prev_pos = self.pos
            node = self.parse_scripted()
            if node is not None:
                items.append(node)
            if self.pos == prev_pos:
                # Never stall on stray closing delimiters or malformed LaTeX
                stuck = self.next()
                if stuck is not None and stuck[0] not in ("rbrace", "amp"):
                    items.append(Run(stuck[1], "p"))
        return Seq(items)

    def _read_group_raw(self) -> str:
        tok = self.peek()
        if not tok:
            return ""
        if tok[0] != "lbrace":
            self.next()
            return tok[1].lstrip("\\")
        self.next()  # '{'
        depth = 1
        out: list[str] = []
        while self.pos < len(self.toks) and depth > 0:
            k, v = self.next()  # type: ignore[misc]
            if k == "lbrace":
                depth += 1
                out.append(v)
            elif k == "rbrace":
                depth -= 1
                if depth > 0:
                    out.append(v)
            else:
                out.append(v)
        return "".join(out).strip()

    def _read_arg(self) -> Node:
        tok = self.peek()
        if not tok:
            return Run("", "p")
        if tok[0] == "lbrace":
            self.next()
            inner = self.parse_seq(stop_kinds={"rbrace"})
            if self.peek() and self.peek()[0] == "rbrace":  # type: ignore[index]
                self.next()
            return inner
        return self.parse_atom() or Run("", "p")

    def _read_opt_brack(self) -> Node | None:
        if self.peek() and self.peek()[0] == "lbrack":  # type: ignore[index]
            self.next()
            inner = self.parse_seq(stop_kinds={"rbrack"})
            if self.peek() and self.peek()[0] == "rbrack":  # type: ignore[index]
                self.next()
            return inner
        return None

    def _read_delim_char(self) -> str:
        tok = self.next()
        if not tok:
            return ""
        k, v = tok
        if v == ".":
            return ""
        if k == "cmd":
            name = v[1:]
            return _GREEK_AND_SYMBOLS.get(name, name)
        return v

    def _parse_scripts(self) -> tuple[Node | None, Node | None]:
        sub: Node | None = None
        sup: Node | None = None
        primes = ""
        while True:
            tok = self.peek()
            if not tok:
                break
            k, _ = tok
            if k == "sub_":
                self.next()
                sub = self._read_arg()
            elif k == "sup_":
                self.next()
                sup = self._read_arg()
            elif k == "prime":
                self.next()
                primes += "′"
            else:
                break
        if primes:
            if sup is None:
                sup = Run(primes, "p")
            else:
                sup = Seq([Run(primes, "p"), sup])
        return sub, sup

    def parse_scripted(self) -> Node | None:
        atom = self.parse_atom()
        if atom is None:
            return None

        # Handle N-ary operators (\sum, \prod, \int, ...)
        if isinstance(atom, Nary):
            sub, sup = self._parse_scripts()
            atom.sub = sub
            atom.sup = sup
            # Grab immediate operand if next token is a fraction/group/atom (stops at + - = ,)
            body_items: list[Node] = []
            while self.pos < len(self.toks):
                nxt = self.peek()
                if not nxt:
                    break
                nk, nv = nxt
                if nk in ("rbrace", "rbrack", "amp") or (nk == "cmd" and nv in (r"\right", r"\end", r"\\")):
                    break
                if nk == "other" and nv in ("+", "-", "=", "<", ">", ",", ";"):
                    break
                if nk == "cmd" and nv[1:] in ("le", "leq", "ge", "geq", "neq", "approx", "sim", "in", "quad", "qquad"):
                    break
                piece = self.parse_scripted()
                if piece is None:
                    break
                body_items.append(piece)
                # Stop greedy capture after one term chunk if followed by operator
                if len(body_items) >= 4:
                    break
            atom.body = Seq(body_items) if body_items else Run("", "p")
            return atom

        # Handle limit operators (\min, \max, \lim, \argmin, \mathbb{E})
        if isinstance(atom, LimOp):
            sub, sup = self._parse_scripts()
            atom.sub = sub
            atom.sup = sup
            if sub is None and sup is None:
                return atom.base
            return atom

        sub, sup = self._parse_scripts()
        if sub is not None or sup is not None:
            return Script(atom, sub=sub, sup=sup)
        return atom

    def _apply_style(self, node: Node, style: str, char_map: dict[str, str] | None = None) -> Node:
        if isinstance(node, Run):
            txt = "".join(char_map.get(c, c) for c in node.text) if char_map else node.text
            return Run(txt, style)
        if isinstance(node, Seq):
            return Seq([self._apply_style(it, style, char_map) for it in node.items])
        if isinstance(node, Script):
            return Script(self._apply_style(node.base, style, char_map), node.sub, node.sup)
        return node

    def _parse_environment(self, env_name: str) -> Node:
        rows: list[list[Node]] = []
        cur_row: list[Node] = []
        while self.pos < len(self.toks):
            cell = self.parse_seq(stop_kinds={"amp"}, stop_cmds={r"\\", r"\end"})
            cur_row.append(cell)
            tok = self.peek()
            if not tok:
                break
            if tok[0] == "amp":
                self.next()
                continue
            if tok[0] == "cmd" and tok[1] == r"\\":
                self.next()
                # Optional spacing arg like \\[4pt]
                if self.peek() and self.peek()[0] == "lbrack":  # type: ignore[index]
                    self._read_opt_brack()
                rows.append(cur_row)
                cur_row = []
                continue
            if tok[0] == "cmd" and tok[1] == r"\end":
                self.next()
                _ = self._read_group_raw()
                break
        if cur_row and any(isinstance(c, Seq) and c.items or not isinstance(c, Seq) for c in cur_row):
            rows.append(cur_row)

        env_clean = env_name.rstrip("*")
        delims = {
            "pmatrix": ("(", ")"),
            "bmatrix": ("[", "]"),
            "Bmatrix": ("{", "}"),
            "vmatrix": ("|", "|"),
            "Vmatrix": ("‖", "‖"),
            "cases": ("{", ""),
            "dcases": ("{", ""),
        }
        beg, end = delims.get(env_clean, ("", ""))
        return Matrix(rows=rows or [[Run("", "p")]], beg=beg, end=end)

    def parse_atom(self) -> Node | None:
        tok = self.peek()
        if not tok:
            return None
        k, v = tok

        if k == "lbrace":
            self.next()
            inner = self.parse_seq(stop_kinds={"rbrace"})
            if self.peek() and self.peek()[0] == "rbrace":  # type: ignore[index]
                self.next()
            return inner

        if k in ("rbrace", "amp"):
            return None

        if k == "rbrack":
            self.next()
            return Run("]", "p")

        if k == "num":
            self.next()
            return Run(v, "p")

        if k == "alpha":
            self.next()
            return Run(v, "i")

        if k in ("lbrack", "other"):
            self.next()
            if v in ("+", "-", "=", "<", ">"):
                return Run(f" {v} ", "p")
            if v in (",", ";", ":"):
                return Run(f"{v} ", "p")
            return Run(v, "p")

        if k == "cmd":
            self.next()
            name = v[1:]

            # Layout/sizing no-ops
            if name in ("displaystyle", "textstyle", "scriptstyle", "limits", "nolimits", "big", "Big", "bigg", "Bigg", "bigl", "bigr", "Bigl", "Bigr"):
                return self.parse_atom()

            if name in ("frac", "dfrac", "tfrac", "cfrac"):
                num = self._read_arg()
                den = self._read_arg()
                return Frac(num, den)

            if name == "sqrt":
                deg = self._read_opt_brack()
                body = self._read_arg()
                return Sqrt(body, deg=deg)

            if name == "left":
                beg = self._read_delim_char()
                body = self.parse_seq(stop_cmds={r"\right"})
                end = ""
                if self.peek() and self.peek()[0] == "cmd" and self.peek()[1] == r"\right":  # type: ignore[index]
                    self.next()
                    end = self._read_delim_char()
                return Delim(beg=beg, end=end, body=body)

            if name == "begin":
                env_name = self._read_group_raw()
                # Skip array column spec like {cc}
                if env_name in ("array", "tabular") and self.peek() and self.peek()[0] == "lbrace":  # type: ignore[index]
                    _ = self._read_group_raw()
                return self._parse_environment(env_name)

            if name in _NARY_OPS:
                return Nary(op=_NARY_OPS[name])

            if name in _LIM_OPS:
                return LimOp(base=Run(_LIM_OPS[name], "p"))

            if name in _UPRIGHT_FUNCS:
                return Run(name, "p")

            if name in ("text", "textrm", "mbox", "mathsf", "mathtt"):
                lit = self._read_literal_text_group()
                return Run(lit, "p")

            if name in ("mathrm", "operatorname"):
                inner = self._read_arg()
                return self._apply_style(inner, "p")

            if name in ("mathbf", "bf", "textbf"):
                inner = self._read_arg()
                return self._apply_style(inner, "b")

            if name in ("boldsymbol", "bm", "mathbfit"):
                inner = self._read_arg()
                return self._apply_style(inner, "bi")

            if name == "mathbb":
                inner = self._read_arg()
                styled = self._apply_style(inner, "p", _BLACKBOARD_MAP)
                # \mathbb{E}_{...} commonly takes limit underneath
                if isinstance(styled, Seq) and len(styled.items) == 1 and isinstance(styled.items[0], Run) and styled.items[0].text == "𝔼":
                    return LimOp(base=styled.items[0])
                if isinstance(styled, Run) and styled.text == "𝔼":
                    return LimOp(base=styled)
                return styled

            if name in ("mathcal", "mathscr"):
                inner = self._read_arg()
                return self._apply_style(inner, "p", _CALLIGRAPHIC_MAP)

            if name in _ACCENT_CHARS:
                body = self._read_arg()
                return Accent(_ACCENT_CHARS[name], body)

            if name in ("overset", "underset"):
                top_or_bot = self._read_arg()
                base = self._read_arg()
                return LimOp(base=base, sup=top_or_bot) if name == "overset" else LimOp(base=base, sub=top_or_bot)

            if name in ("color", "textcolor"):
                _ = self._read_group_raw()
                if name == "textcolor":
                    return self._read_arg()
                return self.parse_atom()

            if name in _GREEK_AND_SYMBOLS:
                sym = _GREEK_AND_SYMBOLS[name]
                if not sym:
                    return None
                if name in ("in", "notin", "sim", "simeq", "approx", "equiv", "propto", "le", "leq", "ge", "geq", "neq", "ne", "ll", "gg", "to", "rightarrow", "leftarrow", "Rightarrow", "mapsto", "times", "cdot", "oplus", "otimes", "odot", "pm", "mp"):
                    return Run(f" {sym} ", "p")
                return Run(sym, "p")

            if name == "\\":
                return Run(" ; ", "p")

            # Unknown command -> upright identifier fallback (never crash!)
            return Run(name, "p")

        self.next()
        return Run(v, "p")


def parse_latex_ast(tex: str) -> Node:
    toks = _tokenize_latex(tex)
    if not toks:
        return Run("", "p")
    return _LatexParser(toks).parse_seq()


# ---------- Unicode Fallback (for PPTX <mc:Fallback> & plain strings) ----------
def ast_to_unicode(node: Node) -> str:
    if isinstance(node, Seq):
        return "".join(ast_to_unicode(c) for c in node.items)
    if isinstance(node, Run):
        return node.text
    if isinstance(node, Frac):
        return f"({ast_to_unicode(node.num)})/({ast_to_unicode(node.den)})"
    if isinstance(node, Sqrt):
        body = ast_to_unicode(node.body)
        return f"√({body})" if len(body) > 1 else f"√{body}"
    if isinstance(node, Script):
        b = ast_to_unicode(node.base)
        s_sub = ast_to_unicode(node.sub).strip() if node.sub else ""
        s_sup = ast_to_unicode(node.sup).strip() if node.sup else ""
        if s_sub:
            if all(c in "0123456789+-=()aeoxhklmnpstij" for c in s_sub):
                b += s_sub.translate(_SUB_UNICODE)
            elif len(s_sub) <= 1:
                b += f"_{s_sub}"
            else:
                b += f"_{s_sub}"
        if s_sup:
            if all(c in "0123456789+-=()inT" for c in s_sup):
                b += s_sup.translate(_SUP_UNICODE)
            elif len(s_sup) > 1:
                b += f"^({s_sup})"
            else:
                b += f"^{s_sup}"
        return b
    if isinstance(node, Nary):
        out = node.op
        if node.sub:
            out += f"_{{{ast_to_unicode(node.sub).strip()}}}"
        if node.sup:
            out += f"^{{{ast_to_unicode(node.sup).strip()}}}"
        if node.body:
            out += " " + ast_to_unicode(node.body)
        return out
    if isinstance(node, LimOp):
        out = ast_to_unicode(node.base)
        if node.sub:
            out += f"_{{{ast_to_unicode(node.sub).strip()}}}"
        if node.sup:
            out += f"^{{{ast_to_unicode(node.sup).strip()}}}"
        return out
    if isinstance(node, Delim):
        return f"{node.beg}{ast_to_unicode(node.body)}{node.end}"
    if isinstance(node, Accent):
        b = ast_to_unicode(node.body)
        return f"{b}{node.chr_val}"
    if isinstance(node, Matrix):
        rows_txt = [" , ".join(ast_to_unicode(c).strip() for c in r) for r in node.rows]
        return f"{node.beg}" + " ; ".join(rows_txt) + f"{node.end}"
    return ""


def latex_to_unicode(tex: str) -> str:
    return re.sub(r"\s{2,}", " ", ast_to_unicode(parse_latex_ast(tex))).strip()


# ---------- OMML XML Builder (Word + PowerPoint) ----------
def _m(tag: str, **attrs: str) -> etree._Element:
    el = etree.Element(f"{{{M_NS}}}{tag}")
    for k, v in attrs.items():
        el.set(f"{{{M_NS}}}{k}", v)
    return el


def _make_run_rpr(target: str, font_pt: float, color_hex: str) -> etree._Element:
    hx = color_hex.lstrip("#").upper()
    if len(hx) != 6:
        hx = "16191F"
    if target == "pptx":
        rpr = etree.Element(f"{{{A_NS}}}rPr", lang="en-US", sz=str(max(500, int(round(font_pt * 100)))), dirty="0")
        sf = etree.SubElement(rpr, f"{{{A_NS}}}solidFill")
        etree.SubElement(sf, f"{{{A_NS}}}srgbClr", val=hx)
        etree.SubElement(rpr, f"{{{A_NS}}}latin", typeface="Cambria Math")
        etree.SubElement(rpr, f"{{{A_NS}}}ea", typeface="Cambria Math")
        return rpr
    # Word (.docx)
    rpr = etree.Element(f"{{{W_NS}}}rPr")
    rf = etree.SubElement(rpr, f"{{{W_NS}}}rFonts")
    rf.set(f"{{{W_NS}}}ascii", "Cambria Math")
    rf.set(f"{{{W_NS}}}hAnsi", "Cambria Math")
    sz = str(max(12, int(round(font_pt * 2))))
    s1 = etree.SubElement(rpr, f"{{{W_NS}}}sz")
    s1.set(f"{{{W_NS}}}val", sz)
    s2 = etree.SubElement(rpr, f"{{{W_NS}}}szCs")
    s2.set(f"{{{W_NS}}}val", sz)
    if hx != "16191F":
        col = etree.SubElement(rpr, f"{{{W_NS}}}color")
        col.set(f"{{{W_NS}}}val", hx)
    return rpr


def _emit_omml(node: Node, target: str, font_pt: float, color_hex: str) -> list[etree._Element]:
    if isinstance(node, Seq):
        out: list[etree._Element] = []
        for it in node.items:
            out.extend(_emit_omml(it, target, font_pt, color_hex))
        return out

    if isinstance(node, Run):
        if not node.text:
            return []
        mr = _m("r")
        if node.style != "i":
            mrpr = _m("rPr")
            mrpr.append(_m("sty", val=node.style))
            mr.append(mrpr)
        mr.append(_make_run_rpr(target, font_pt, color_hex))
        mt = _m("t")
        if node.text.startswith(" ") or node.text.endswith(" "):
            mt.set(f"{{{XML_NS}}}space", "preserve")
        mt.text = node.text
        mr.append(mt)
        return [mr]

    if isinstance(node, Frac):
        mf = _m("f")
        mfpr = _m("fPr")
        mfpr.append(_m("type", val="bar"))
        mf.append(mfpr)
        num = _m("num")
        for c in _emit_omml(node.num, target, font_pt, color_hex):
            num.append(c)
        den = _m("den")
        for c in _emit_omml(node.den, target, font_pt, color_hex):
            den.append(c)
        mf.append(num)
        mf.append(den)
        return [mf]

    if isinstance(node, Sqrt):
        mrad = _m("rad")
        radpr = _m("radPr")
        if node.deg is None:
            radpr.append(_m("degHide", val="1"))
        mrad.append(radpr)
        deg = _m("deg")
        if node.deg is not None:
            for c in _emit_omml(node.deg, target, font_pt, color_hex):
                deg.append(c)
        me = _m("e")
        for c in _emit_omml(node.body, target, font_pt, color_hex):
            me.append(c)
        mrad.append(deg)
        mrad.append(me)
        return [mrad]

    if isinstance(node, Script):
        if node.sub is not None and node.sup is not None:
            el = _m("sSubSup")
            me = _m("e")
            for c in _emit_omml(node.base, target, font_pt, color_hex):
                me.append(c)
            msub = _m("sub")
            for c in _emit_omml(node.sub, target, font_pt, color_hex):
                msub.append(c)
            msup = _m("sup")
            for c in _emit_omml(node.sup, target, font_pt, color_hex):
                msup.append(c)
            el.extend([me, msub, msup])
            return [el]
        if node.sub is not None:
            el = _m("sSub")
            me = _m("e")
            for c in _emit_omml(node.base, target, font_pt, color_hex):
                me.append(c)
            msub = _m("sub")
            for c in _emit_omml(node.sub, target, font_pt, color_hex):
                msub.append(c)
            el.extend([me, msub])
            return [el]
        if node.sup is not None:
            el = _m("sSup")
            me = _m("e")
            for c in _emit_omml(node.base, target, font_pt, color_hex):
                me.append(c)
            msup = _m("sup")
            for c in _emit_omml(node.sup, target, font_pt, color_hex):
                msup.append(c)
            el.extend([me, msup])
            return [el]
        return _emit_omml(node.base, target, font_pt, color_hex)

    if isinstance(node, Nary):
        mn = _m("nary")
        npr = _m("naryPr")
        npr.append(_m("chr", val=node.op))
        npr.append(_m("limLoc", val="undOvr" if node.op != "∫" else "subSup"))
        if node.sub is None:
            npr.append(_m("subHide", val="1"))
        if node.sup is None:
            npr.append(_m("supHide", val="1"))
        mn.append(npr)
        msub = _m("sub")
        if node.sub is not None:
            for c in _emit_omml(node.sub, target, font_pt, color_hex):
                msub.append(c)
        msup = _m("sup")
        if node.sup is not None:
            for c in _emit_omml(node.sup, target, font_pt, color_hex):
                msup.append(c)
        me = _m("e")
        if node.body is not None:
            for c in _emit_omml(node.body, target, font_pt, color_hex):
                me.append(c)
        mn.extend([msub, msup, me])
        return [mn]

    if isinstance(node, LimOp):
        cur_els = _emit_omml(node.base, target, font_pt, color_hex)
        if node.sub is not None:
            ll = _m("limLow")
            me = _m("e")
            me.extend(cur_els)
            ml = _m("lim")
            for c in _emit_omml(node.sub, target, font_pt, color_hex):
                ml.append(c)
            ll.extend([me, ml])
            cur_els = [ll]
        if node.sup is not None:
            lu = _m("limUpp")
            me = _m("e")
            me.extend(cur_els)
            ml = _m("lim")
            for c in _emit_omml(node.sup, target, font_pt, color_hex):
                ml.append(c)
            lu.extend([me, ml])
            cur_els = [lu]
        return cur_els

    if isinstance(node, Delim):
        md = _m("d")
        dpr = _m("dPr")
        dpr.append(_m("begChr", val=node.beg))
        dpr.append(_m("endChr", val=node.end))
        md.append(dpr)
        me = _m("e")
        for c in _emit_omml(node.body, target, font_pt, color_hex):
            me.append(c)
        md.append(me)
        return [md]

    if isinstance(node, Accent):
        ma = _m("acc")
        apr = _m("accPr")
        apr.append(_m("chr", val=node.chr_val))
        ma.append(apr)
        me = _m("e")
        for c in _emit_omml(node.body, target, font_pt, color_hex):
            me.append(c)
        ma.append(me)
        return [ma]

    if isinstance(node, Matrix):
        mm = _m("m")
        mpr = _m("mPr")
        # Align multi-column matrices cleanly
        ncols = max((len(r) for r in node.rows), default=1)
        mcs = _m("mcs")
        mc = _m("mc")
        mcpr = _m("mcPr")
        mcpr.append(_m("count", val=str(ncols)))
        mcpr.append(_m("mcJc", val="left" if node.beg == "{" else "center"))
        mc.append(mcpr)
        mcs.append(mc)
        mpr.append(mcs)
        mm.append(mpr)
        for row in node.rows:
            mr = _m("mr")
            for ci in range(ncols):
                me = _m("e")
                if ci < len(row):
                    for c in _emit_omml(row[ci], target, font_pt, color_hex):
                        me.append(c)
                mr.append(me)
            mm.append(mr)
        if node.beg or node.end:
            md = _m("d")
            dpr = _m("dPr")
            dpr.append(_m("begChr", val=node.beg))
            dpr.append(_m("endChr", val=node.end))
            md.append(dpr)
            me = _m("e")
            me.append(mm)
            md.append(me)
            return [md]
        return [mm]

    return []


def latex_to_docx_omml(
    tex: str,
    display: bool = False,
    font_pt: float = 11.0,
    color_hex: str = "#16191F",
) -> etree._Element:
    """Build native Word OMML (<m:oMathPara> or <m:oMath>) directly appendable to a python-docx paragraph `_p`."""
    ast = parse_latex_ast(tex)
    omath = etree.Element(f"{{{M_NS}}}oMath", nsmap=NSMAP_DOCX)
    for c in _emit_omml(ast, "docx", font_pt, color_hex):
        omath.append(c)
    if display:
        para = etree.Element(f"{{{M_NS}}}oMathPara", nsmap=NSMAP_DOCX)
        para.append(omath)
        return para
    return omath


def latex_to_pptx_omml(
    tex: str,
    font_pt: float = 10.5,
    color_hex: str = "#16191F",
    align: str = "center",
) -> etree._Element:
    """Build native PowerPoint OMML wrapped in <mc:AlternateContent> appendable directly to a python-pptx paragraph `_p`."""
    ast = parse_latex_ast(tex)
    fallback_txt = ast_to_unicode(ast) or tex

    alt = etree.Element(f"{{{MC_NS}}}AlternateContent", nsmap=NSMAP_PPTX)
    choice = etree.SubElement(alt, f"{{{MC_NS}}}Choice", Requires="a14")
    a14_m = etree.SubElement(choice, f"{{{A14_NS}}}m")
    opara = etree.SubElement(a14_m, f"{{{M_NS}}}oMathPara")
    if align in ("left", "right", "center"):
        opr = etree.SubElement(opara, f"{{{M_NS}}}oMathParaPr")
        jc = etree.SubElement(opr, f"{{{M_NS}}}jc")
        jc.set(f"{{{M_NS}}}val", align)
    omath = etree.SubElement(opara, f"{{{M_NS}}}oMath")
    for c in _emit_omml(ast, "pptx", font_pt, color_hex):
        omath.append(c)

    # Graceful fallback for older viewers that do not support a14:m
    fb = etree.SubElement(alt, f"{{{MC_NS}}}Fallback")
    ar = etree.SubElement(fb, f"{{{A_NS}}}r")
    ar.append(_make_run_rpr("pptx", font_pt, color_hex))
    at = etree.SubElement(ar, f"{{{A_NS}}}t")
    at.text = fallback_txt
    return alt


def append_pptx_rich_text_with_math(
    paragraph: Any,
    text: str,
    font_name: str = "Microsoft YaHei",
    font_pt: float = 10.0,
    color_hex: str = "#16191F",
    bold: bool = False,
    align_math: str = "left",
) -> None:
    """Populate a python-pptx paragraph mixing normal text runs and native editable OMML for `$...$` segments."""
    from pptx.dml.color import RGBColor
    from pptx.util import Pt

    hx = color_hex.lstrip("#")
    rgb = RGBColor(int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)) if len(hx) == 6 else RGBColor(0x16, 0x19, 0x1F)
    # Split on $...$ (non-greedy, ignoring escaped \$)
    parts = re.split(r"(?<!\\)(\$\$[\s\S]+?\$\$|\$[^$\n]+?\$)", text or "")
    for seg in parts:
        if not seg:
            continue
        if (seg.startswith("$$") and seg.endswith("$$") and len(seg) > 4) or (
            seg.startswith("$") and seg.endswith("$") and len(seg) > 2
        ):
            inner = seg[2:-2] if seg.startswith("$$") else seg[1:-1]
            paragraph._p.append(latex_to_pptx_omml(inner, font_pt=font_pt, color_hex=color_hex, align=align_math))
        else:
            r = paragraph.add_run()
            r.text = seg.replace(r"\$", "$")
            r.font.name = font_name
            r.font.size = Pt(font_pt)
            r.font.bold = bold
            r.font.color.rgb = rgb


def append_docx_rich_text_with_math(
    paragraph: Any,
    text: str,
    make_run_fn: Any,
    font_pt: float = 11.0,
) -> None:
    """Populate a python-docx paragraph converting `$...$` / `$$...$$` / `\\[...\\]` into native Word OMML."""
    # Check if the whole paragraph is a display equation
    stripped = (text or "").strip()
    m_disp = (
        re.fullmatch(r"\$\$([\s\S]+?)\$\$", stripped)
        or re.fullmatch(r"\\\[([\s\S]+?)\\\]", stripped)
        or re.fullmatch(r"\\begin\{(equation|align|aligned|gather|multline)\*?\}([\s\S]+?)\\end\{\1\*?\}", stripped)
    )
    if m_disp:
        tex_inner = m_disp.group(2) if m_disp.lastindex and m_disp.lastindex >= 2 else m_disp.group(1)
        if m_disp.lastindex and m_disp.lastindex >= 2 and m_disp.group(1) in ("align", "aligned"):
            tex_inner = f"\\begin{{aligned}}{tex_inner}\\end{{aligned}}"
        paragraph._p.append(latex_to_docx_omml(tex_inner, display=True, font_pt=font_pt))
        return

    pattern = re.compile(r"(?<!\\)(\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\$[^$\n]+?\$|\\\([\s\S]+?\\\))")
    last = 0
    for m in pattern.finditer(text or ""):
        if m.start() > last:
            paragraph._p.append(make_run_fn(text[last : m.start()]))
        tok = m.group(1)
        if tok.startswith("$$") and tok.endswith("$$"):
            paragraph._p.append(latex_to_docx_omml(tok[2:-2], display=True, font_pt=font_pt))
        elif tok.startswith(r"\[") and tok.endswith(r"\]"):
            paragraph._p.append(latex_to_docx_omml(tok[2:-2], display=True, font_pt=font_pt))
        elif tok.startswith(r"\(") and tok.endswith(r"\)"):
            paragraph._p.append(latex_to_docx_omml(tok[2:-2], display=False, font_pt=font_pt))
        else:
            paragraph._p.append(latex_to_docx_omml(tok[1:-1], display=False, font_pt=font_pt))
        last = m.end()
    if last < len(text or ""):
        paragraph._p.append(make_run_fn(text[last:]))


def render_inline_math_svg_tspans(text: str, base_fs: float) -> str:
    """Convert plain text + inline `$...$` LaTeX into clean, zero-overlap Unicode SVG text (PyMuPDF & browser safe)."""
    parts = re.split(r"(?<!\\)(\$[^$\n]+?\$)", text or "")
    out: list[str] = []
    for seg in parts:
        if not seg:
            continue
        if seg.startswith("$") and seg.endswith("$") and len(seg) > 2:
            out.append(html.escape(latex_to_unicode(seg[1:-1])))
        else:
            out.append(html.escape(seg.replace(r"\$", "$")))
    return "".join(out)
