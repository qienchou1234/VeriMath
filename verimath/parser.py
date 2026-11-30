"""把中文/英文数学题解析成结构化 Problem。

规则解析器是离线兜底；配置 LLM 后可以让模型先做一轮结构化解析。
"""
from __future__ import annotations

import ast
import re

import sympy as sp

from .models import Problem

# ---------------------------------------------------------------------------
# 基础清洗
# ---------------------------------------------------------------------------

_TRANS = str.maketrans(
    {
        "（": "(",
        "）": ")",
        "，": ",",
        "。": ".",
        "：": ":",
        "；": ";",
        "×": "*",
        "·": "*",
        "÷": "/",
        "−": "-",
        "–": "-",
        "—": "-",
        "π": "pi",
        "∞": "oo",
        "　": " ",
    }
)


class ParseError(ValueError):
    """题目无法被规则解析器理解。"""


SAFE_LOCALS = {
    "sin": sp.sin,
    "cos": sp.cos,
    "tan": sp.tan,
    "cot": sp.cot,
    "sec": sp.sec,
    "csc": sp.csc,
    "asin": sp.asin,
    "acos": sp.acos,
    "atan": sp.atan,
    "sinh": sp.sinh,
    "cosh": sp.cosh,
    "tanh": sp.tanh,
    "exp": sp.exp,
    "log": sp.log,
    "ln": sp.log,
    "sqrt": sp.sqrt,
    "abs": sp.Abs,
    "pi": sp.pi,
    "E": sp.E,
    "oo": sp.oo,
    "I": sp.I,
}


def normalize_text(text: str) -> str:
    text = text.translate(_TRANS)
    text = text.replace("\\left", "").replace("\\right", "")
    text = text.replace("\\,", "").replace("\\;", "").replace("\\!", "")
    text = text.replace("$", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _strip_tail(s: str) -> str:
    s = s.strip()
    while s and s[-1] in "。．.,，;；:： ":
        s = s[:-1]
    return s.strip()


# ---------------------------------------------------------------------------
# 类型识别
# ---------------------------------------------------------------------------

def detect_kind(text: str) -> str:
    t = normalize_text(text).lower()
    if "微分方程" in t or "differential equation" in t:
        raise ParseError("目前不支持微分方程，请换一道微积分/线代/方程题。")

    # 顺序很重要：方程组要先于“方程”
    if "方程组" in t or "system of equations" in t or "linear system" in t:
        return "linear_system"
    if "特征值" in t or "eigenvalue" in t or "eigen" in t:
        return "eigenvalues"
    if "行列式" in t or "determinant" in t or re.search(r"\bdet\s*\(", t):
        return "determinant"
    if "极限" in t or "lim" in t or "limit" in t:
        return "limit"
    if "积分" in t or "∫" in t or "integral" in t or "integrate" in t:
        return "integral"
    if (
        "导数" in t
        or "求导" in t
        or "微分" in t
        or "differentiate" in t
        or "derivative" in t
        or re.search(r"d\s*/\s*d[a-zA-Z]", t)
    ):
        return "derivative"
    if "解方程" in t or "方程的解" in t or "求根" in t or "solve" in t:
        return "solve"
    raise ParseError(
        "无法判断题目类型。支持：求导、积分、极限、解方程、行列式、特征值、线性方程组。"
    )


# ---------------------------------------------------------------------------
# 矩阵与点
# ---------------------------------------------------------------------------

def parse_matrix_text(text: str, *, require_square: bool = True) -> sp.Matrix:
    """解析 [[1,2],[3,4]] / [1,2;3,4] / {1,2;3,4} / 1 2; 3 4 等写法。"""
    t = normalize_text(text)
    t = t.replace(";", ";").replace(",", ",")

    # 去掉“行列式/特征值”等前缀，从第一个括号开始
    starts = [i for i in (t.find("["), t.find("{")) if i >= 0]
    if starts:
        t = t[min(starts):]

    if t.startswith("{") and t.endswith("}"):
        t = "[" + t[1:-1] + "]"

    matrix = None

    # 1) 分号分行
    if ";" in t:
        inner = t.strip().strip("[]{}")
        rows = [r.strip() for r in inner.split(";") if r.strip()]
        data = []
        for row in rows:
            vals = [v for v in re.split(r"[,\s]+", row.strip("[]{} ")) if v]
            data.append([sp.sympify(v, locals=SAFE_LOCALS) for v in vals])
        matrix = sp.Matrix(data)

    # 2) Python 字面量
    if matrix is None:
        try:
            data = ast.literal_eval(t)
            if isinstance(data, (list, tuple)):
                if data and isinstance(data[0], (list, tuple)):
                    matrix = sp.Matrix(data)
                else:
                    matrix = sp.Matrix([list(data)])
        except Exception:
            matrix = None

    # 3) 从嵌套方括号里抽行
    if matrix is None:
        rows = re.findall(r"\[([^\[\]]+)\]", t)
        if rows:
            data = []
            for row in rows:
                vals = [v for v in re.split(r"[,\s]+", row.strip()) if v]
                data.append([sp.sympify(v, locals=SAFE_LOCALS) for v in vals])
            matrix = sp.Matrix(data)

    # 4) 只有数字：按平方数推断
    if matrix is None:
        nums = re.findall(r"-?\d+(?:\.\d+)?", t)
        n = len(nums)
        dim = int(round(n ** 0.5)) if n else 0
        if dim * dim == n and n > 0:
            matrix = sp.Matrix(dim, dim, [sp.sympify(v) for v in nums])

    if matrix is None:
        raise ParseError(f"无法解析矩阵：{text}")

    if require_square and matrix.rows != matrix.cols:
        raise ParseError("行列式/特征值需要方阵。")
    return matrix


def parse_point(text: str, variable: str = "x") -> sp.Expr:
    s = normalize_text(text).strip()
    if s in {"oo", "+oo", "inf", "+inf", "∞"}:
        return sp.oo
    if s in {"-oo", "-inf", "-∞"}:
        return -sp.oo
    from .tools import parse_math

    return parse_math(s, variable)


# ---------------------------------------------------------------------------
# 各类题目的规则解析
# ---------------------------------------------------------------------------

def _parse_derivative(t: str) -> Problem:
    var = "x"
    expr = None

    m = re.search(r"d\s*/\s*d\s*([a-zA-Z])\s*(?:\((.+)\)|(.+))", t)
    if m:
        var = m.group(1)
        expr = m.group(2) or m.group(3)
    if expr is None:
        m = re.search(r"求\s*(.+?)\s*的\s*(?:一阶|二阶|三阶)?导数", t)
        if m:
            expr = m.group(1)
    if expr is None:
        m = re.search(r"(?:求导|求导数|求微分)\s*[:：]?\s*(.+)", t)
        if m:
            expr = m.group(1)
    if expr is None:
        m = re.search(r"(.+?)\s*对\s*([a-zA-Z])\s*求导", t)
        if m:
            expr, var = m.group(1), m.group(2)
    if expr is None:
        raise ParseError("没找到要求导的表达式，例：求 d/dx (x^3 + sin(x))")

    expr = _strip_tail(re.sub(r"^\s*(?:求|计算)\s*", "", expr))
    return Problem(text=t, kind="derivative", expression=expr, variable=var)


def _parse_integral(t: str) -> Problem:
    var = "x"
    m_var = re.search(r"d\s*([a-zA-Z])\b", t)
    if m_var:
        var = m_var.group(1)

    lower = upper = None
    bounds_spans: list[tuple[int, int]] = []

    # ∫_{a}^{b} / ∫_a^b
    m = re.search(
        r"∫\s*_\s*\{?\s*([^{}\s]+?)\s*\}?\s*\^\s*\{?\s*([^{}\s]+?)\s*\}?",
        t,
    )
    if m:
        lower, upper = m.group(1), m.group(2)
        bounds_spans.append(m.span())

    # 从 a 到 b
    if lower is None:
        m = re.search(r"从\s*([^\s,，。]+)\s*到\s*([^\s,，。]+)", t)
        if m:
            lower, upper = m.group(1), m.group(2)
            bounds_spans.append(m.span())

    # 在 [a,b] 上
    if lower is None:
        m = re.search(r"在\s*\[\s*([^,\]]+)\s*,\s*([^\]]+)\s*\]\s*上", t)
        if m:
            lower, upper = m.group(1), m.group(2)
            bounds_spans.append(m.span())

    # 去掉包含上下限的片段，避免进入被积函数
    body_text = t
    for a, b in sorted(bounds_spans, reverse=True):
        body_text = body_text[:a] + " " + body_text[b:]

    expr = None
    m = re.search(r"∫\s*(.+?)\s*d\s*([a-zA-Z])", body_text)
    if m:
        expr = m.group(1)
        var = m.group(2)
    if expr is None:
        m = re.search(r"(?:不定积分|定积分|积分)\s*[:：]?\s*(.+?)\s*d\s*([a-zA-Z])", body_text)
        if m:
            expr = m.group(1)
            var = m.group(2)
    if expr is None:
        m = re.search(r"求\s*(.+?)\s*的\s*(?:不定|定)?积分", body_text)
        if m:
            expr = m.group(1)
    if expr is None:
        raise ParseError("没找到被积函数，例：求 ∫ x^2 sin(x) dx")

    expr = _strip_tail(expr)
    params = {}
    if lower is not None and upper is not None:
        params["lower"] = lower
        params["upper"] = upper
    return Problem(text=t, kind="integral", expression=expr, variable=var, params=params)


def _parse_limit(t: str) -> Problem:
    var = "x"
    point = None
    expr = None
    direction = None

    m = re.search(
        r"lim\s*_?\s*\{?\s*([a-zA-Z])\s*(?:->|→|to)\s*([^}\s]+)\s*\}?\s*(.+)",
        t,
    )
    if m:
        var, point, expr = m.group(1), m.group(2), m.group(3)
    if expr is None:
        m = re.search(
            r"当\s*([a-zA-Z])\s*(?:趋于|趋向于|->|→)\s*([^时,，]+)\s*时\s*[,，]?\s*(.+?)\s*的极限",
            t,
        )
        if m:
            var, point, expr = m.group(1), m.group(2), m.group(3)
    if expr is None:
        raise ParseError("没找到极限表达式，例：求 lim_{x->0} sin(x)/x")

    point = point.strip()
    if point.endswith("+"):
        direction, point = "+", point[:-1]
    elif point.endswith("-"):
        direction, point = "-", point[:-1]

    expr = _strip_tail(expr)
    params = {"point": point}
    if direction:
        params["dir"] = direction
    return Problem(text=t, kind="limit", expression=expr, variable=var, params=params)


def _parse_solve(t: str) -> Problem:
    m = re.search(r"(?:解方程|求解方程|求方程的解|解|求根|solve)\s*[:：]?\s*(.+)", t)
    if not m:
        raise ParseError("没找到方程，例：解方程 x^2 - 5x + 6 = 0")
    body = _strip_tail(m.group(1))

    # 去掉“在实数范围内”等修饰
    body = re.sub(r"(?:在)?(?:实数|复数|有理数)范围内", "", body).strip()

    if "=" in body:
        lhs, rhs = body.split("=", 1)
    else:
        lhs, rhs = body, "0"
    lhs, rhs = _strip_tail(lhs), _strip_tail(rhs)
    if not lhs:
        raise ParseError("方程左边是空的。")
    return Problem(
        text=t,
        kind="solve",
        expression=lhs,
        variable="x",
        params={"rhs": rhs or "0"},
    )


def _parse_matrix_kind(t: str, kind: str) -> Problem:
    keyword = r"(?:行列式|determinant|det)" if kind == "determinant" else r"(?:特征值|eigenvalues?|eigen)"
    m = re.search(keyword + r"\s*[:：]?\s*(.+)", t, flags=re.IGNORECASE)
    body = m.group(1) if m else t
    matrix = parse_matrix_text(body, require_square=True)
    return Problem(
        text=t,
        kind=kind,
        expression=str(matrix.tolist()),
        params={"matrix": matrix.tolist()},
    )


def _parse_linear_system(t: str) -> Problem:
    m = re.search(r"(?:解|求解)?\s*(?:线性)?方程组\s*[:：]?\s*(.+)", t)
    body = m.group(1) if m else re.sub(r"(?:solve|linear system)", "", t, flags=re.IGNORECASE)
    body = body.strip()

    parts = [p.strip() for p in re.split(r"[;；,，]|(?:\s+且\s+)", body) if p.strip()]
    equations = []
    for part in parts:
        if "=" not in part:
            continue
        lhs, rhs = part.split("=", 1)
        equations.append((_strip_tail(lhs), _strip_tail(rhs)))
    if not equations:
        raise ParseError("没找到方程组，例：解方程组 2x+y=5, x-y=1")

    # 目前只处理 x/y/z；使用 real=True 与 parse_math_multi 保持一致
    symbols = [sp.Symbol(v, real=True) for v in ("x", "y", "z") if re.search(v, body)]
    if not symbols:
        symbols = [sp.Symbol("x", real=True), sp.Symbol("y", real=True)]

    from .tools import parse_math_multi

    var_names = [str(s) for s in symbols]
    eqs = []
    for lhs, rhs in equations:
        eqs.append(sp.Eq(parse_math_multi(lhs, var_names), parse_math_multi(rhs, var_names)))

    try:
        A, b = sp.linear_eq_to_matrix(eqs, symbols)
    except Exception as exc:
        raise ParseError(f"目前只支持线性方程组：{exc}") from exc

    return Problem(
        text=t,
        kind="linear_system",
        expression=str(A.tolist()),
        params={
            "matrix": A.tolist(),
            "rhs": b.tolist(),
            "symbols": [str(s) for s in symbols],
        },
    )


def parse_problem(text: str) -> Problem:
    """规则解析入口。失败时抛 ParseError。"""
    t = normalize_text(text)
    kind = detect_kind(t)
    if kind == "derivative":
        return _parse_derivative(t)
    if kind == "integral":
        return _parse_integral(t)
    if kind == "limit":
        return _parse_limit(t)
    if kind == "solve":
        return _parse_solve(t)
    if kind in {"determinant", "eigenvalues"}:
        return _parse_matrix_kind(t, kind)
    if kind == "linear_system":
        return _parse_linear_system(t)
    raise ParseError(f"未实现的题型：{kind}")
