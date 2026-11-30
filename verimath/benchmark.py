"""基准测试 + 错误注入实验。"""
from __future__ import annotations

import json
import time
from pathlib import Path

import sympy as sp

from .agent import KIND_NAMES, VeriMathAgent
from .models import Problem, ToolResult
from .tools import parse_math
from .verifier import verify

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "benchmark" / "problems.json"


def _as_list(value) -> list:
    if isinstance(value, (list, tuple, set)):
        return list(value)
    if isinstance(value, sp.FiniteSet):
        return list(value)
    return [value]


def _equiv(a, b) -> bool:
    try:
        if isinstance(a, str):
            a = parse_math(a)
        if isinstance(b, str):
            b = parse_math(b)
        diff = sp.sympify(a) - sp.sympify(b)
        for fn in (sp.simplify, sp.trigsimp, sp.expand):
            if fn(diff) == 0:
                return True
    except Exception:
        pass
    try:
        av, bv = complex(sp.N(a)), complex(sp.N(b))
        return abs(av - bv) < 1e-8
    except Exception:
        return False


def _match_multiset(actual: list, expected: list) -> bool:
    if len(actual) != len(expected):
        return False
    used = set()
    for e in expected:
        found = None
        for i, a in enumerate(actual):
            if i not in used and _equiv(a, e):
                found = i
                break
        if found is None:
            return False
        used.add(found)
    return True


def is_correct(value, expected, kind: str) -> bool:
    if value is None:
        return False
    if kind in {"derivative", "integral", "limit", "determinant"}:
        return _equiv(value, expected)
    if kind == "solve":
        actual = _as_list(value)
        return _match_multiset(actual, [parse_math(e) for e in expected])
    if kind == "eigenvalues":
        actual = value if isinstance(value, dict) else {}
        actual_list = []
        for lam, mult in actual.items():
            actual_list.extend([lam] * int(mult))
        expected_list = []
        for lam, mult in expected.items():
            expected_list.extend([parse_math(lam)] * int(mult))
        return _match_multiset(actual_list, expected_list)
    if kind == "linear_system":
        tuples = _as_list(value)
        expected_tuple = list(expected)
        return any(
            len(list(t)) == len(expected_tuple)
            and all(_equiv(a, b) for a, b in zip(list(t), expected_tuple))
            for t in tuples
        )
    return False


def _problem_from_item(item: dict) -> Problem:
    return Problem(
        text=item["text"],
        kind=item["kind"],
        expression=item.get("expression"),
        variable=item.get("variable", "x"),
        params=item.get("params", {}),
    )


def _expand_eigs(value: dict) -> list:
    out = []
    for lam, mult in value.items():
        out.extend([lam] * int(mult))
    return out


def _same_value(a, b, kind: str) -> bool:
    if kind in {"derivative", "integral", "limit", "determinant"}:
        return _equiv(a, b)
    if kind == "solve":
        return _match_multiset(_as_list(a), _as_list(b))
    if kind == "eigenvalues":
        if not isinstance(a, dict) or not isinstance(b, dict):
            return False
        return _match_multiset(_expand_eigs(a), _expand_eigs(b))
    if kind == "linear_system":
        at, bt = _as_list(a), _as_list(b)
        if not at or not bt:
            return not at and not bt
        return len(list(at[0])) == len(list(bt[0])) and all(
            _equiv(x, y) for x, y in zip(list(at[0]), list(bt[0]))
        )
    return False


def _perturbations(problem: Problem, result: ToolResult) -> list[tuple[object, str]]:
    kind = problem.kind
    value = result.value
    out: list[tuple[object, str]] = []

    if kind in {"derivative", "limit", "determinant"}:
        out.append((-value, "结果取负"))
        out.append((value + 1, "结果加 1"))
        out.append((value * 2, "结果乘 2"))
    elif kind == "integral":
        is_definite = problem.params.get("lower") is not None and problem.params.get("upper") is not None
        out.append((-value, "结果取负"))
        if is_definite:
            out.append((value + 1, "结果加 1"))
        else:
            x = sp.Symbol(problem.variable, real=True)
            out.append((value + x, "结果多加一个 x"))
        out.append((value * 2, "结果乘 2"))
    elif kind == "solve":
        sols = _as_list(value)
        if len(sols) > 1:
            out.append((sols[:-1], "漏掉一个解"))
        out.append((sols + [sp.Integer(0)], "加入错误解 0"))
        out.append(([-s for s in sols], "所有解取负"))
    elif kind == "eigenvalues":
        items = list(value.items())
        if len(items) > 1:
            out.append((dict(items[1:]), "漏掉一个特征值"))
        out.append(({lam + 1: mult for lam, mult in value.items()}, "特征值整体加 1"))
    elif kind == "linear_system":
        tuples = _as_list(value)
        if tuples:
            first = list(tuples[0])
            first[0] = first[0] + 1
            out.append((sp.FiniteSet(tuple(first)), "解的第一个分量加 1"))
    return [(cand, label) for cand, label in out if not _same_value(cand, value, kind)]


def run_benchmark(save_json: str | None = None, problems_path: str | None = None) -> int:
    path = Path(problems_path) if problems_path else DEFAULT_PATH
    items = json.loads(path.read_text(encoding="utf-8"))
    agent = VeriMathAgent()

    rows = []
    solved = verified = 0
    t0 = time.perf_counter()

    print("VeriMath Benchmark")
    print("=" * 86)
    print(f"{'ID':<6}{'题型':<18}{'答案正确':<10}{'验证通过':<10}{'检查':<10}{'耗时':<8}")
    print("-" * 86)

    for item in items:
        problem = _problem_from_item(item)
        start = time.perf_counter()
        try:
            solution = agent.solve(problem)
        except Exception as exc:
            rows.append({"id": item["id"], "kind": item["kind"], "error": str(exc)})
            print(f"{item['id']:<6}{item['kind']:<18}{'ERROR':<10}{'':<10}{'':<10}{'':<8}")
            continue
        elapsed = time.perf_counter() - start

        correct = is_correct(
            solution.result.value if solution.result else None,
            item["expected"],
            problem.kind,
        )
        ok_verified = solution.report.passed
        solved += int(correct)
        verified += int(ok_verified)

        checks = f"{solution.report.passed_count}/{len(solution.report.checks)}"
        print(
            f"{item['id']:<6}{KIND_NAMES.get(item['kind'], item['kind']):<18}"
            f"{'YES' if correct else 'NO':<10}{'YES' if ok_verified else 'NO':<10}"
            f"{checks:<10}{elapsed:>5.2f}s"
        )

        rows.append(
            {
                "id": item["id"],
                "kind": item["kind"],
                "correct": correct,
                "verified": ok_verified,
                "checks_passed": solution.report.passed_count,
                "checks_total": len(solution.report.checks),
                "seconds": round(elapsed, 3),
                "attempts": solution.attempts,
                "strategy": solution.strategy,
                "result_latex": solution.result.latex if solution.result else None,
                "failed_checks": [c.name for c in solution.report.checks if not c.passed],
            }
        )

    total = len(items)
    elapsed_total = time.perf_counter() - t0
    print("-" * 86)
    print(f"求解准确率：{solved}/{total} = {solved / total:.1%}")
    print(f"验证通过率：{verified}/{total} = {verified / total:.1%}")
    print(f"总耗时：{elapsed_total:.1f}s")

    # ------------------------------------------------------------------
    # 错误注入
    # ------------------------------------------------------------------
    print("\n错误注入实验（对每个正确结果故意改错，看验证器能否发现）")
    print("-" * 86)
    detected = injected = 0
    injection_rows = []
    for item in items:
        problem = _problem_from_item(item)
        try:
            solution = agent.solve(problem)
        except Exception:
            continue
        if solution.result is None or not is_correct(solution.result.value, item["expected"], problem.kind):
            continue
        for perturbed, label in _perturbations(problem, solution.result):
            injected += 1
            report = verify(
                problem,
                ToolResult(
                    value=perturbed,
                    latex=sp.latex(perturbed),
                    method="error-injection",
                    meta=dict(solution.result.meta),
                ),
            )
            hit = not report.passed
            detected += int(hit)
            injection_rows.append(
                {
                    "id": item["id"],
                    "perturbation": label,
                    "detected": hit,
                    "checks_passed": report.passed_count,
                    "checks_total": len(report.checks),
                }
            )

    rate = detected / injected if injected else 0.0
    print(f"注入错误：{injected} 个；检出：{detected} 个；检出率：{rate:.1%}")

    summary = {
        "total": total,
        "solved": solved,
        "verified": verified,
        "solver_accuracy": solved / total if total else 0,
        "verification_rate": verified / total if total else 0,
        "error_injection_total": injected,
        "error_injection_detected": detected,
        "error_injection_rate": rate,
        "seconds": round(elapsed_total, 2),
        "rows": rows,
        "injection_rows": injection_rows,
    }

    if save_json:
        Path(save_json).write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"结果已保存：{save_json}")

    return 0 if solved == total else 1
