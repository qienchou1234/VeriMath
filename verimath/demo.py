"""内置演示：正常求解 + 错误注入。"""
from __future__ import annotations

import sympy as sp

from .agent import VeriMathAgent
from .models import Problem, ToolResult
from .parser import parse_problem
from .report import format_solution
from .verifier import verify


def _examples() -> list[Problem]:
    x = sp.Symbol("x", real=True)
    return [
        Problem(text="求 d/dx (x^3 + sin(x))", kind="derivative", expression="x**3 + sin(x)"),
        Problem(text="求 ∫ x^2 sin(x) dx", kind="integral", expression="x**2*sin(x)"),
        Problem(text="求 lim_{x->0} sin(x)/x", kind="limit", expression="sin(x)/x", params={"point": "0"}),
        Problem(
            text="求矩阵 [[2,1],[1,2]] 的特征值",
            kind="eigenvalues",
            expression="[[2, 1], [1, 2]]",
            params={"matrix": [[2, 1], [1, 2]]},
        ),
    ]


def run_demo() -> int:
    agent = VeriMathAgent()
    problems = _examples()
    passed = 0

    print("\n" + "#" * 64)
    print("# VeriMath 演示：先验算，再交卷")
    print("#" * 64 + "\n")

    for i, problem in enumerate(problems, start=1):
        print(f"\n----- 示例 {i}/{len(problems)} -----")
        solution = agent.solve(problem)
        print(format_solution(solution))
        if solution.report.passed:
            passed += 1

    # ------------------------------------------------------------------
    # 错误注入：故意把正确结果改错，看验证器能否发现
    # ------------------------------------------------------------------
    x = sp.Symbol("x", real=True)
    problem = problems[1]
    correct = agent.solve(problem)
    correct_value = correct.result.value

    wrong_value = -x**2 * sp.cos(x) + x * sp.sin(x) + 2 * sp.cos(x)  # 2x sin x 被改成 x sin x
    wrong = ToolResult(
        value=wrong_value,
        latex=sp.latex(wrong_value),
        method="injected-error",
    )
    report = verify(problem, wrong)

    print("\n" + "-" * 64)
    print("错误注入实验：把正确积分中的 2x·sin(x) 改成 x·sin(x)")
    print("-" * 64)
    print(f"正确结果：{sp.latex(correct_value)}")
    print(f"注入结果：{sp.latex(wrong_value)}")
    print("验证记录：")
    for check in report.checks:
        print(f"  [{'PASS' if check.passed else 'FAIL'}] {check.name}：{check.detail}")
    detected = not report.passed
    print(f"\n结论：{'注入错误已被检出' if detected else '未检出（验证器存在漏洞）'}")

    print("\n" + "=" * 64)
    print(f"演示汇总：{passed}/{len(problems)} 个示例通过验证；"
          f"{1 if detected else 0}/1 个注入错误被检出。")
    print("=" * 64)
    return 0 if passed == len(problems) and detected else 1
