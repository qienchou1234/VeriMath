"""Agent 主体：规划 → 调用工具 → 验证 → 失败修复。"""
from __future__ import annotations

from . import tools
from .models import Problem, Solution, ToolResult, VerificationReport
from .verifier import verify

# 每种题型的候选策略；失败后按顺序切换
STRATEGIES: dict[str, list[str]] = {
    "derivative": ["default", "simplify"],
    "integral": ["default", "manual", "risch"],
    "limit": ["default", "left", "right"],
    "solve": ["solve", "solveset"],
    "determinant": ["default", "berkowitz"],
    "eigenvalues": ["default"],
    "linear_system": ["linsolve"],
}

KIND_NAMES = {
    "derivative": "求导",
    "integral": "积分",
    "limit": "极限",
    "solve": "解方程",
    "determinant": "行列式",
    "eigenvalues": "特征值",
    "linear_system": "线性方程组",
}


class VeriMathAgent:
    """一个“先验算、再交卷”的数学解题 agent。"""

    def __init__(self, llm=None, max_attempts: int = 3, verbose: bool = False):
        self.llm = llm
        self.max_attempts = max_attempts
        self.verbose = verbose

    # ------------------------------------------------------------------
    # 执行
    # ------------------------------------------------------------------
    def _execute(self, problem: Problem, strategy: str) -> ToolResult:
        kind = problem.kind
        if kind == "derivative":
            return tools.derivative(problem.expression, problem.variable, strategy=strategy)
        if kind == "integral":
            return tools.integral(
                problem.expression,
                problem.variable,
                lower=problem.params.get("lower"),
                upper=problem.params.get("upper"),
                strategy=strategy,
            )
        if kind == "limit":
            direction = problem.params.get("dir")
            if strategy == "left":
                direction = "-"
            elif strategy == "right":
                direction = "+"
            return tools.limit(
                problem.expression,
                problem.variable,
                point=problem.params.get("point"),
                direction=direction,
                strategy=strategy,
            )
        if kind == "solve":
            return tools.solve_equation(
                problem.expression,
                rhs=problem.params.get("rhs", "0"),
                variable=problem.variable,
                strategy=strategy,
            )
        if kind == "determinant":
            return tools.determinant(problem.params.get("matrix"), strategy=strategy)
        if kind == "eigenvalues":
            return tools.eigenvalues(problem.params.get("matrix"))
        if kind == "linear_system":
            return tools.linear_system(
                problem.params.get("matrix"),
                problem.params.get("rhs"),
                symbols=problem.params.get("symbols"),
            )
        raise tools.ToolError(f"不支持的题型：{kind}")

    # ------------------------------------------------------------------
    # 主循环
    # ------------------------------------------------------------------
    def solve(self, problem: Problem) -> Solution:
        strategies = STRATEGIES.get(problem.kind, ["default"])
        strategies = strategies[: max(1, self.max_attempts)]
        steps: list[str] = [f"识别题型：{KIND_NAMES.get(problem.kind, problem.kind)}"]
        attempts = 0
        best: tuple[ToolResult | None, VerificationReport, str] | None = None

        for idx, strategy in enumerate(strategies, start=1):
            attempts = idx
            method = f"{problem.kind}/{strategy}"
            steps.append(f"尝试 {idx}/{len(strategies)}：{method}")
            try:
                result = self._execute(problem, strategy)
            except Exception as exc:
                steps.append(f"  工具调用失败：{exc}")
                continue

            report = verify(problem, result)
            if best is None or report.passed_count > best[1].passed_count:
                best = (result, report, strategy)

            if report.passed:
                steps.append(f"  验证通过：{report.passed_count}/{len(report.checks)} 项检查全部通过")
                return Solution(
                    problem=problem,
                    result=result,
                    report=report,
                    attempts=attempts,
                    strategy=strategy,
                    steps=steps,
                    explanation=self._explain(problem, result, report),
                )

            failed = [c for c in report.checks if not c.passed]
            detail = "; ".join(f"{c.name}: {c.detail}" for c in failed[:2])
            steps.append(f"  验证未通过（{report.passed_count}/{len(report.checks)}）：{detail}")

        # 所有策略都没通过：返回检查通过最多的一次
        if best is None:
            empty = VerificationReport([])
            return Solution(
                problem=problem,
                result=None,
                report=empty,
                attempts=attempts,
                strategy="none",
                steps=steps + ["所有策略均无法执行"],
                explanation="未能求解：工具调用全部失败。",
            )

        result, report, strategy = best
        steps.append("已达到最大尝试次数，返回验证得分最高的候选结果。")
        return Solution(
            problem=problem,
            result=result,
            report=report,
            attempts=attempts,
            strategy=strategy,
            steps=steps,
            explanation=self._explain(problem, result, report),
        )

    # ------------------------------------------------------------------
    # 解释
    # ------------------------------------------------------------------
    def _explain(
        self,
        problem: Problem,
        result: ToolResult,
        report: VerificationReport,
    ) -> str:
        if self.llm is not None and getattr(self.llm, "available", False):
            try:
                text = self.llm.explain(problem, result, report)
                if text:
                    return text
            except Exception:
                pass

        status = "已通过验证" if report.passed else "未通过全部验证"
        return (
            f"这是一道{KIND_NAMES.get(problem.kind, problem.kind)}题。"
            f"Agent 先调用 {result.method} 得到候选结果，随后执行了 "
            f"{len(report.checks)} 项检查（{report.passed_count} 项通过），{status}。"
        )
