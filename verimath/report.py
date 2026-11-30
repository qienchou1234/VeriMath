"""把 Solution 渲染成终端文本 / Markdown 报告。"""
from __future__ import annotations

from .agent import KIND_NAMES
from .models import Solution


def format_solution(solution: Solution, show_steps: bool = True) -> str:
    lines: list[str] = []
    lines.append("=" * 64)
    lines.append("VeriMath · 可验证数学解题 Agent")
    lines.append("=" * 64)
    lines.append(f"题目：{solution.problem.text}")
    lines.append(f"题型：{KIND_NAMES.get(solution.problem.kind, solution.problem.kind)}")
    lines.append("")

    if show_steps and solution.steps:
        lines.append("过程：")
        for step in solution.steps:
            lines.append(f"  {step}")
        lines.append("")

    if solution.result is not None:
        lines.append(f"结果：{solution.result.latex}")
        lines.append(f"方法：{solution.result.method}")
    else:
        lines.append("结果：无（工具调用失败）")
    lines.append("")

    lines.append("验证：")
    if not solution.report.checks:
        lines.append("  [FAIL] 没有任何验证记录")
    for check in solution.report.checks:
        status = "PASS" if check.passed else "FAIL"
        lines.append(f"  [{status}] {check.name}：{check.detail}")
    lines.append("")

    verdict = "已验证通过" if solution.report.passed else "未通过全部验证，需人工复核"
    lines.append(f"结论：{verdict}（置信度 {solution.report.confidence:.0%}）")
    if solution.explanation:
        lines.append("")
        lines.append(f"说明：{solution.explanation}")
    return "\n".join(lines)


def _md_escape(text: str) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def solution_to_markdown(solution: Solution) -> str:
    p = solution.problem
    lines: list[str] = []
    lines.append("# VeriMath 解题报告")
    lines.append("")
    lines.append(f"**题目：** {p.text}")
    lines.append("")
    lines.append(f"**题型：** {KIND_NAMES.get(p.kind, p.kind)}  ")
    lines.append(f"**变量：** {p.variable}  ")
    lines.append(f"**尝试次数：** {solution.attempts}  ")
    lines.append(f"**采用策略：** {solution.strategy}")
    lines.append("")

    lines.append("## 求解过程")
    lines.append("")
    for step in solution.steps:
        lines.append(f"- {step}")
    lines.append("")

    lines.append("## 候选结果")
    lines.append("")
    if solution.result is not None:
        lines.append("$$")
        lines.append(solution.result.latex)
        lines.append("$$")
        lines.append("")
        lines.append(f"方法：`{solution.result.method}`")
    else:
        lines.append("工具调用失败，没有候选结果。")
    lines.append("")

    lines.append("## 验证记录")
    lines.append("")
    lines.append("| 检验项 | 结果 | 说明 |")
    lines.append("|---|---|---|")
    for check in solution.report.checks:
        lines.append(
            f"| {_md_escape(check.name)} | {'通过' if check.passed else '未通过'} | {_md_escape(check.detail)} |"
        )
    lines.append("")

    verdict = "✅ 已验证通过" if solution.report.passed else "❌ 未通过全部验证"
    lines.append(f"**结论：{verdict}（置信度 {solution.report.confidence:.0%}）**")
    lines.append("")
    if solution.explanation:
        lines.append("## 说明")
        lines.append("")
        lines.append(solution.explanation)
        lines.append("")
    return "\n".join(lines)


def save_markdown(solution: Solution, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        f.write(solution_to_markdown(solution))
