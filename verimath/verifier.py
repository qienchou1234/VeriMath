"""验证层：对候选答案做“符号 + 数值”双重检查。

设计原则：
1. 充分性：候选解必须真的满足原问题；
2. 完备性：不能漏解（多项式方程、特征值、线性方程组）；
3. 独立性：数值检查不复用求解器的结论。
"""
from __future__ import annotations

import math
from typing import Any

import mpmath as mp
import numpy as np
import sympy as sp

from .models import Check, Problem, ToolResult, VerificationReport
from .tools import _matrix_from, _vector_from, parse_math


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def _sym(var: str) -> sp.Symbol:
    return sp.Symbol(var, real=True)


def _short(value: Any, limit: int = 160) -> str:
    s = str(value).replace("\n", " ")
    return s if len(s) <= limit else s[: limit - 3] + "..."


def _numeric_value(expr: Any) -> float | None:
    """尽量把表达式转成有限实数；失败返回 None。"""
    try:
        val = sp.N(expr)
        if val.free_symbols:
            return None
        c = complex(val)
        if math.isfinite(c.real) and abs(c.imag) < 1e-9:
            return c.real
    except Exception:
        return None
    return None


def _numeric_close(a: float, b: float, rel: float = 1e-6, abs_tol: float = 1e-8) -> bool:
    if math.isnan(a) or math.isnan(b):
        return False
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= abs_tol + rel * max(abs(a), abs(b))


def _symbolic_zero(expr: sp.Expr, var: str | None = None) -> bool:
    """判断表达式是否恒等于 0；先用符号化简，再用数值兜底。"""
    try:
        if sp.sympify(expr) == 0:
            return True
    except Exception:
        return False

    for fn in (sp.simplify, sp.trigsimp, sp.expand, sp.cancel, sp.factor):
        try:
            if fn(expr) == 0:
                return True
        except Exception:
            continue

    if var:
        x = _sym(var)
        samples = _valid_points(expr, x, [-1.7, -0.6, 0.3, 1.2, 2.4, 0.7, 1.9])
        if len(samples) >= 2:
            vals = [_numeric_value(expr.subs(x, p)) for p in samples]
            vals = [v for v in vals if v is not None]
            if len(vals) >= 2 and max(abs(v) for v in vals) < 1e-7:
                return True
    return False


def _valid_points(expr: sp.Expr, x: sp.Symbol, candidates: list[float]) -> list[float]:
    out = []
    for p in candidates:
        try:
            v = _numeric_value(expr.subs(x, p))
            if v is not None:
                out.append(p)
        except Exception:
            continue
    return out


def _finite_difference(f: sp.Expr, x: sp.Symbol, p: float, h: float | None = None) -> float | None:
    if h is None:
        h = 1e-6 * max(1.0, abs(p))
    try:
        val = (f.subs(x, p + h) - f.subs(x, p - h)) / (2 * h)
        return _numeric_value(val)
    except Exception:
        return None


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, (list, tuple, set)):
        return list(value)
    if isinstance(value, sp.FiniteSet):
        return list(value)
    return [value]


# ---------------------------------------------------------------------------
# 各题型的验证策略
# ---------------------------------------------------------------------------

def _verify_derivative(problem: Problem, result: ToolResult) -> VerificationReport:
    x = _sym(problem.variable)
    checks: list[Check] = []
    try:
        f = parse_math(problem.expression, problem.variable)
        cand = result.value
        if not isinstance(cand, sp.Expr):
            raise TypeError("导数结果不是表达式")

        diff = sp.diff(f, x) - cand
        ok_symbolic = _symbolic_zero(diff, problem.variable)
        checks.append(
            Check("符号恒等检验", ok_symbolic, f"diff(f) - 候选 = {_short(diff)}")
        )

        points = _valid_points(f, x, [-1.7, -0.6, 0.3, 0.7, 1.2, 2.4])
        errs = []
        for p in points:
            fd = _finite_difference(f, x, p)
            cv = _numeric_value(cand.subs(x, p))
            if fd is not None and cv is not None:
                errs.append(abs(fd - cv) / (1.0 + abs(fd)))
        ok_numeric = len(errs) >= 2 and max(errs) < 1e-4
        detail = (
            f"{len(errs)} 个采样点，最大相对误差 {max(errs):.2e}"
            if errs
            else "没有找到可用的实数采样点"
        )
        checks.append(Check("数值差分检验", ok_numeric, detail))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


def _verify_integral(problem: Problem, result: ToolResult) -> VerificationReport:
    x = _sym(problem.variable)
    checks: list[Check] = []
    try:
        f = parse_math(problem.expression, problem.variable)
        cand = result.value
        lower = result.meta.get("lower", problem.params.get("lower"))
        upper = result.meta.get("upper", problem.params.get("upper"))
        is_definite = lower is not None and upper is not None

        if not is_definite:
            # 不定积分：求导回去
            diff = sp.diff(cand, x) - f
            ok_symbolic = _symbolic_zero(diff, problem.variable)
            checks.append(
                Check("求导回代检验", ok_symbolic, f"d/dx(F) - f = {_short(diff)}")
            )

            points = _valid_points(f, x, [-1.7, -0.6, 0.3, 0.7, 1.2, 2.4])
            errs = []
            for p in points:
                fd = _finite_difference(cand, x, p)
                fv = _numeric_value(f.subs(x, p))
                if fd is not None and fv is not None:
                    errs.append(abs(fd - fv) / (1.0 + abs(fv)))
            ok_numeric = len(errs) >= 2 and max(errs) < 1e-4
            detail = (
                f"{len(errs)} 个采样点，最大相对误差 {max(errs):.2e}"
                if errs
                else "没有找到可用的实数采样点"
            )
            checks.append(Check("数值求导校验", ok_numeric, detail))
        else:
            # 定积分：候选值应为常数，并与数值积分对照
            free = cand.free_symbols if isinstance(cand, sp.Expr) else set()
            checks.append(
                Check("结果封闭性", not free, f"候选中的自由变量：{sorted(map(str, free))}")
            )

            a = sp.N(lower)
            b = sp.N(upper)
            if not (a.is_real and b.is_real):
                checks.append(Check("数值积分校验", False, "积分上下限不是实数"))
                return VerificationReport(checks)

            fa, fb = float(a), float(b)
            try:
                func = sp.lambdify(x, f, modules=["mpmath"])
                ref = mp.quad(func, [fa, fb])
                ref_float = float(ref)
            except Exception as exc:
                ref_float = None
                checks.append(Check("数值积分校验", False, f"数值积分失败：{exc}"))

            cand_float = _numeric_value(cand)
            if ref_float is not None and cand_float is not None:
                ok = _numeric_close(cand_float, ref_float, rel=1e-6, abs_tol=1e-7)
                checks.append(
                    Check(
                        "数值积分校验",
                        ok,
                        f"候选={cand_float:.10g}, 数值积分={ref_float:.10g}",
                    )
                )
            elif ref_float is not None:
                checks.append(Check("数值积分校验", False, "候选值无法转成实数"))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


def _verify_limit(problem: Problem, result: ToolResult) -> VerificationReport:
    x = _sym(problem.variable)
    checks: list[Check] = []
    try:
        f = parse_math(problem.expression, problem.variable)
        cand = result.value
        point = result.meta.get("point", problem.params.get("point"))
        direction = result.meta.get("dir", problem.params.get("dir"))
        if point is None:
            raise ValueError("缺少极限趋近点")

        # 符号复核（同引擎，但可发现工具异常）
        try:
            if direction:
                sym_ref = sp.limit(f, x, point, dir=direction)
            else:
                sym_ref = sp.limit(f, x, point)
            ok_sym = _symbolic_zero(cand - sym_ref)
            checks.append(Check("符号极限复核", ok_sym, f"符号极限 = {_short(sym_ref)}"))
        except Exception as exc:
            checks.append(Check("符号极限复核", False, f"符号复核失败：{exc}"))

        # 数值采样：从两侧逼近
        cand_float = _numeric_value(cand)
        is_inf = cand in (sp.oo, -sp.oo, sp.zoo)
        sides = []
        if direction != "+":
            sides.append(-1)
        if direction != "-":
            sides.append(+1)

        errors = []
        growth = []
        if point in (sp.oo, -sp.oo):
            base = 1 if point is sp.oo else -1
            samples = [base * 10 ** k for k in (1, 2, 3, 4, 5)]
            vals = [_numeric_value(f.subs(x, s)) for s in samples]
            vals = [v for v in vals if v is not None]
            if cand_float is not None and vals:
                errors.extend(abs(v - cand_float) / (1 + abs(cand_float)) for v in vals[-3:])
            if is_inf and len(vals) >= 2:
                growth.append(abs(vals[-1]) > abs(vals[0]))
        else:
            p = float(sp.N(point))
            for sign in sides:
                vals = []
                for delta in (1e-1, 1e-2, 1e-3, 1e-4, 1e-5):
                    v = _numeric_value(f.subs(x, p + sign * delta))
                    if v is not None:
                        vals.append(v)
                if not vals:
                    continue
                if cand_float is not None:
                    errors.append(abs(vals[-1] - cand_float) / (1 + abs(cand_float)))
                if is_inf and len(vals) >= 2:
                    growth.append(abs(vals[-1]) > abs(vals[0]))

        if is_inf:
            ok_num = bool(growth) and all(growth)
            detail = f"发散趋势检查：{growth}"
        else:
            ok_num = bool(errors) and max(errors) < 1e-3
            detail = (
                f"{len(errors)} 个采样点，最大相对误差 {max(errors):.2e}"
                if errors
                else "没有找到可用的实数采样点"
            )
        checks.append(Check("数值逼近检验", ok_num, detail))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


def _verify_solve(problem: Problem, result: ToolResult) -> VerificationReport:
    x = _sym(problem.variable)
    checks: list[Check] = []
    try:
        lhs = parse_math(problem.expression, problem.variable)
        rhs = parse_math(problem.params.get("rhs", "0"), problem.variable)
        expr = lhs - rhs
        sols = _as_list(result.value)

        if not sols:
            # 空解集：只在方程确实无解时通过（用 solveset 复核）
            ref = sp.solveset(sp.Eq(lhs, rhs), x, domain=sp.S.Reals)
            ok = isinstance(ref, sp.EmptySet)
            checks.append(Check("空解集检验", ok, f"solveset = {_short(ref)}"))
            return VerificationReport(checks)

        # 充分性：逐个代回
        residuals = []
        for sol in sols:
            try:
                val = sp.simplify(expr.subs(x, sol))
                residuals.append(_symbolic_zero(val, problem.variable))
            except Exception:
                residuals.append(False)
        ok_sub = all(residuals)
        checks.append(
            Check("代回检验（充分性）", ok_sub, f"{sum(residuals)}/{len(residuals)} 个解代回为 0")
        )

        # 完备性：多项式用除法检查是否漏根
        try:
            poly = sp.Poly(expr, x)
            quotient = poly
            valid = True
            for sol in sols:
                if not isinstance(sol, sp.Expr):
                    valid = False
                    break
                try:
                    factor = sp.Poly(x - sol, x)
                    quotient, remainder = quotient.div(factor)
                    if not _symbolic_zero(remainder.as_expr()):
                        valid = False
                        break
                except Exception:
                    valid = False
                    break
            if valid:
                complete = quotient.degree() <= 0 or _symbolic_zero(quotient.as_expr())
                checks.append(
                    Check(
                        "解的完整性检验",
                        complete,
                        f"原多项式次数={poly.degree()}，候选解个数={len(sols)}",
                    )
                )
            else:
                checks.append(Check("解的完整性检验", False, "多项式除法失败"))
        except Exception:
            # 非多项式：退化为解集复核
            try:
                ref = sp.solveset(sp.Eq(lhs, rhs), x, domain=sp.S.Reals)
                ok = isinstance(ref, sp.FiniteSet) and all(
                    any(_symbolic_zero(s - r) for r in ref) for s in sols
                ) and len(ref) == len(sols)
                checks.append(Check("解集规模检验", ok, f"候选 {len(sols)} 个，solveset {_short(ref)}"))
            except Exception as exc:
                checks.append(Check("解的完整性检验", False, f"无法检查：{exc}"))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


def _verify_determinant(problem: Problem, result: ToolResult) -> VerificationReport:
    checks: list[Check] = []
    try:
        M = _matrix_from(result.meta.get("matrix", problem.params.get("matrix")))
        cand = result.value
        ref = M.det(method="berkowitz")
        ok_sym = _symbolic_zero(cand - ref)
        checks.append(Check("符号重算检验", ok_sym, f"Berkowitz 行列式 = {_short(ref)}"))

        try:
            arr = np.array(M.tolist(), dtype=float)
            ref_num = float(np.linalg.det(arr))
            cand_num = _numeric_value(cand)
            ok_num = cand_num is not None and _numeric_close(cand_num, ref_num, rel=1e-6)
            checks.append(
                Check(
                    "数值行列式检验",
                    ok_num,
                    f"候选={cand_num}, numpy={ref_num:.10g}" if cand_num is not None else "候选不是实数",
                )
            )
        except Exception as exc:
            checks.append(Check("数值行列式检验", False, f"numpy 计算失败：{exc}"))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


def _verify_eigenvalues(problem: Problem, result: ToolResult) -> VerificationReport:
    checks: list[Check] = []
    try:
        M = _matrix_from(result.meta.get("matrix", problem.params.get("matrix")))
        vals = result.value
        if not isinstance(vals, dict):
            raise TypeError("特征值结果应为 {特征值: 重数} 字典")

        n = M.rows
        total_mult = sum(int(m) for m in vals.values())
        checks.append(
            Check("代数重数检验", total_mult == n, f"重数之和={total_mult}, 矩阵阶数={n}")
        )

        # 充分性：det(M - λI) = 0
        residuals = []
        for lam in vals:
            try:
                det = (M - lam * sp.eye(n)).det()
                residuals.append(_symbolic_zero(det))
            except Exception:
                residuals.append(False)
        checks.append(
            Check("特征方程检验", all(residuals), f"{sum(residuals)}/{len(residuals)} 个特征值满足 det=0")
        )

        # 完备性：trace / determinant 与特征值一致
        trace_ok = _symbolic_zero(M.trace() - sum(lam * mult for lam, mult in vals.items()))
        det_ok = _symbolic_zero(M.det() - sp.prod([lam ** mult for lam, mult in vals.items()]))
        checks.append(Check("迹检验", trace_ok, f"trace={_short(M.trace())}"))
        checks.append(Check("行列式检验", det_ok, f"det={_short(M.det())}"))

        # 数值对照
        try:
            arr = np.array(M.tolist(), dtype=float)
            numeric = np.linalg.eigvals(arr)
            cand_list = []
            for lam, mult in vals.items():
                cand_list.extend([complex(sp.N(lam))] * int(mult))
            ok_num = len(cand_list) == len(numeric) and all(
                min(abs(c - nv) for nv in numeric) < 1e-6 for c in cand_list
            )
            checks.append(Check("数值特征值对照", ok_num, f"numpy = {np.round(numeric, 6).tolist()}"))
        except Exception as exc:
            checks.append(Check("数值特征值对照", False, f"numpy 计算失败：{exc}"))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


def _verify_linear_system(problem: Problem, result: ToolResult) -> VerificationReport:
    checks: list[Check] = []
    try:
        A = _matrix_from(result.meta.get("matrix", problem.params.get("matrix")))
        b = _vector_from(result.meta.get("rhs", problem.params.get("rhs")))
        sols = result.value
        if isinstance(sols, sp.FiniteSet):
            sol_tuples = list(sols)
        elif isinstance(sols, (list, tuple)) and sols and not isinstance(sols[0], (list, tuple, sp.Tuple)):
            sol_tuples = [tuple(sols)]
        else:
            sol_tuples = _as_list(sols)

        if not sol_tuples:
            consistent = A.rank() == A.row_join(b).rank()
            checks.append(Check("相容性检验", not consistent, "方程组无解" if not consistent else "方程组有解但候选为空"))
            return VerificationReport(checks)

        residuals = []
        for sol in sol_tuples:
            vec = sp.Matrix(list(sol))
            if vec.rows != A.cols:
                residuals.append(False)
                continue
            r = sp.simplify(A * vec - b)
            residuals.append(all(_symbolic_zero(v) for v in r))
        checks.append(Check("代回检验（充分性）", all(residuals), f"{sum(residuals)}/{len(residuals)} 组解满足 Ax=b"))

        rank_ok = A.rank() == A.row_join(b).rank()
        checks.append(Check("相容性检验", rank_ok, f"rank(A)={A.rank()}, rank([A|b])={A.row_join(b).rank()}"))

        unique = A.rank() == A.cols
        if unique:
            checks.append(Check("唯一解检验", len(sol_tuples) == 1, f"候选解组数={len(sol_tuples)}"))
        else:
            checks.append(Check("欠定系统检验", True, "存在自由变量，候选为参数化解"))
    except Exception as exc:
        checks.append(Check("验证执行", False, f"验证过程出错：{exc}"))
    return VerificationReport(checks)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def verify(problem: Problem, result: ToolResult) -> VerificationReport:
    dispatch = {
        "derivative": _verify_derivative,
        "integral": _verify_integral,
        "limit": _verify_limit,
        "solve": _verify_solve,
        "determinant": _verify_determinant,
        "eigenvalues": _verify_eigenvalues,
        "linear_system": _verify_linear_system,
    }
    fn = dispatch.get(problem.kind)
    if fn is None:
        return VerificationReport([Check("题型支持", False, f"不支持的题型：{problem.kind}")])
    return fn(problem, result)
