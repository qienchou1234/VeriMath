"""工具层：把数学操作封装成 agent 可调用的工具。"""
from __future__ import annotations

import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .models import ToolResult
from .parser import SAFE_LOCALS, normalize_text, parse_matrix_text

TRANSFORMS = standard_transformations + (
    implicit_multiplication_application,
    convert_xor,
)


class ToolError(RuntimeError):
    """工具无法给出闭式结果。"""


def parse_math_multi(expr: str, variables: list[str]) -> sp.Expr:
    """用一组实数符号解析表达式（线性方程组等多变量场景）。"""
    local = dict(SAFE_LOCALS)
    for v in variables:
        local[v] = sp.Symbol(v, real=True)
    try:
        return parse_expr(
            normalize_text(expr),
            local_dict=local,
            transformations=TRANSFORMS,
            evaluate=True,
        )
    except Exception as exc:
        raise ToolError(f"无法解析表达式 {expr!r}：{exc}") from exc


def parse_math(expr: str, variable: str = "x") -> sp.Expr:
    """把用户写的表达式解析成 SymPy 表达式。"""
    return parse_math_multi(expr, [variable])


def _sym(var: str) -> sp.Symbol:
    return sp.Symbol(var, real=True)


def _ensure_evaluated(expr: sp.Expr) -> sp.Expr:
    if expr.has(sp.Integral) or expr.has(sp.Derivative) or expr.has(sp.Limit):
        raise ToolError("SymPy 未能求出闭式解")
    return expr


def _matrix_from(value) -> sp.Matrix:
    if isinstance(value, sp.MatrixBase):
        return value
    if isinstance(value, (list, tuple)):
        return sp.Matrix(value)
    return parse_matrix_text(str(value), require_square=False)


def _vector_from(value) -> sp.Matrix:
    if isinstance(value, sp.MatrixBase):
        return value
    if isinstance(value, (list, tuple)):
        return sp.Matrix(value)
    return parse_matrix_text(str(value), require_square=False)


def _latex(value) -> str:
    try:
        return sp.latex(value)
    except Exception:
        return str(value)


# ---------------------------------------------------------------------------
# 工具实现
# ---------------------------------------------------------------------------

def derivative(expr: str, variable: str = "x", strategy: str = "default") -> ToolResult:
    x = _sym(variable)
    f = parse_math(expr, variable)
    d = sp.diff(f, x)
    if strategy == "simplify":
        d = sp.simplify(d)
    _ensure_evaluated(d)
    return ToolResult(
        value=d,
        latex=_latex(d),
        method=f"sympy.diff[{strategy}]",
        meta={"input": f, "variable": x},
    )


def integral(
    expr: str,
    variable: str = "x",
    lower: str | None = None,
    upper: str | None = None,
    strategy: str = "default",
) -> ToolResult:
    x = _sym(variable)
    f = parse_math(expr, variable)

    if lower is not None and upper is not None:
        from .parser import parse_point

        a = parse_point(str(lower), variable)
        b = parse_point(str(upper), variable)
        val = sp.integrate(f, (x, a, b))
        _ensure_evaluated(val)
        return ToolResult(
            value=val,
            latex=_latex(val),
            method="sympy.integrate[definite]",
            meta={"input": f, "variable": x, "lower": a, "upper": b},
        )

    kwargs = {}
    if strategy == "manual":
        kwargs["manual"] = True
    elif strategy == "risch":
        kwargs["risch"] = True
    val = sp.integrate(f, x, **kwargs)
    _ensure_evaluated(val)
    return ToolResult(
        value=val,
        latex=_latex(val),
        method=f"sympy.integrate[{strategy}]",
        meta={"input": f, "variable": x},
    )


def limit(
    expr: str,
    variable: str = "x",
    point: str | None = None,
    direction: str | None = None,
    strategy: str = "default",
) -> ToolResult:
    x = _sym(variable)
    f = parse_math(expr, variable)
    if point is None:
        raise ToolError("极限题缺少趋近点 point")
    from .parser import parse_point

    p = parse_point(str(point), variable)
    if direction:
        val = sp.limit(f, x, p, dir=direction)
    else:
        val = sp.limit(f, x, p)
    _ensure_evaluated(val)
    return ToolResult(
        value=val,
        latex=_latex(val),
        method=f"sympy.limit[{direction or 'both'}]",
        meta={"input": f, "variable": x, "point": p, "dir": direction},
    )


def solve_equation(
    lhs: str,
    rhs: str = "0",
    variable: str = "x",
    strategy: str = "solve",
) -> ToolResult:
    x = _sym(variable)
    left = parse_math(lhs, variable)
    right = parse_math(rhs, variable)
    eq = sp.Eq(left, right)

    if strategy == "solveset":
        solset = sp.solveset(eq, x, domain=sp.S.Reals)
        if isinstance(solset, sp.FiniteSet):
            sols = list(solset)
        elif isinstance(solset, sp.EmptySet):
            sols = []
        else:
            # 无限解集（如三角方程）保留表达式，交给验证器逐点检查
            sols = [solset]
    else:
        sols = sp.solve(eq, x)

    return ToolResult(
        value=sols,
        latex=_latex(sols),
        method=f"sympy.{strategy}",
        meta={"equation": eq, "input": left - right, "variable": x},
    )


def determinant(matrix, strategy: str = "default") -> ToolResult:
    M = _matrix_from(matrix)
    if M.rows != M.cols:
        raise ToolError("行列式需要方阵")
    if strategy == "berkowitz":
        val = M.det(method="berkowitz")
    else:
        val = M.det()
    _ensure_evaluated(val)
    return ToolResult(
        value=val,
        latex=_latex(val),
        method=f"sympy.Matrix.det[{strategy}]",
        meta={"matrix": M},
    )


def eigenvalues(matrix) -> ToolResult:
    M = _matrix_from(matrix)
    if M.rows != M.cols:
        raise ToolError("特征值需要方阵")
    vals = M.eigenvals()
    return ToolResult(
        value=vals,
        latex=_latex(list(vals.keys())),
        method="sympy.Matrix.eigenvals",
        meta={"matrix": M},
    )


def linear_system(matrix, rhs, symbols: list[str] | None = None) -> ToolResult:
    A = _matrix_from(matrix)
    b = _vector_from(rhs)
    syms = [sp.Symbol(s, real=True) for s in (symbols or ["x", "y", "z"][: A.cols])]
    if len(syms) != A.cols:
        syms = [sp.Symbol(f"x{i}") for i in range(A.cols)]
    sol = sp.linsolve((A, b), syms)
    return ToolResult(
        value=sol,
        latex=_latex(sol),
        method="sympy.linsolve",
        meta={"matrix": A, "rhs": b, "symbols": syms},
    )
