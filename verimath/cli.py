"""命令行入口。"""
from __future__ import annotations

import argparse
import json
import sys

from .agent import VeriMathAgent
from .llm import get_default_llm
from .models import Problem
from .parser import ParseError, parse_matrix_text, parse_problem
from .report import format_solution, save_markdown


def _build_problem_from_args(args: argparse.Namespace) -> Problem:
    if args.kind:
        kind = args.kind
        expr = args.expr
        params: dict = {}
        if kind == "integral":
            if args.lower is not None:
                params["lower"] = args.lower
            if args.upper is not None:
                params["upper"] = args.upper
        elif kind == "limit":
            params["point"] = args.point or "0"
            if args.direction:
                params["dir"] = args.direction
        elif kind == "solve":
            params["rhs"] = args.rhs or "0"
        elif kind in {"determinant", "eigenvalues"}:
            matrix = parse_matrix_text(args.matrix or expr or "", require_square=True)
            expr = str(matrix.tolist())
            params["matrix"] = matrix.tolist()
        elif kind == "linear_system":
            matrix = parse_matrix_text(args.matrix or "", require_square=False)
            rhs = parse_matrix_text(args.rhs or "", require_square=False)
            if rhs.rows == 1 and rhs.cols > 1:
                rhs_values = list(rhs.row(0))
            else:
                rhs_values = [row[0] for row in rhs.tolist()]
            expr = str(matrix.tolist())
            params["matrix"] = matrix.tolist()
            params["rhs"] = rhs_values
            params["symbols"] = (args.symbols or "x,y,z").split(",")
        return Problem(
            text=args.text or f"{kind}: {expr}",
            kind=kind,
            expression=expr,
            variable=args.var or "x",
            params=params,
        )

    if not args.text:
        raise ParseError("请提供题目文本，或用 --kind/--expr 指定结构化输入。")

    llm = get_default_llm() if args.use_llm else None
    if llm is not None:
        data = llm.parse_problem(args.text)
        if data:
            kind = data.get("kind")
            params = data.get("params") or {}
            expr = data.get("expression")
            if kind in {"determinant", "eigenvalues"} and "matrix" not in params:
                matrix = parse_matrix_text(expr or args.text, require_square=True)
                params["matrix"] = matrix.tolist()
                expr = str(matrix.tolist())
            if kind == "linear_system" and "matrix" not in params:
                pass
            return Problem(
                text=args.text,
                kind=kind,
                expression=expr,
                variable=data.get("variable", "x"),
                params=params,
            )
        print("[提示] LLM 解析失败，回退到规则解析。", file=sys.stderr)

    return parse_problem(args.text)


def _to_json(solution) -> dict:
    return {
        "problem": {
            "text": solution.problem.text,
            "kind": solution.problem.kind,
            "expression": solution.problem.expression,
            "variable": solution.problem.variable,
            "params": {
                k: (v if isinstance(v, (int, float, str, list, dict, bool, type(None))) else str(v))
                for k, v in solution.problem.params.items()
            },
        },
        "result": (
            {"latex": solution.result.latex, "method": solution.result.method}
            if solution.result is not None
            else None
        ),
        "checks": [
            {"name": c.name, "passed": c.passed, "detail": c.detail}
            for c in solution.report.checks
        ],
        "verified": solution.report.passed,
        "confidence": solution.report.confidence,
        "attempts": solution.attempts,
        "strategy": solution.strategy,
        "steps": solution.steps,
        "explanation": solution.explanation,
    }


def cmd_solve(args: argparse.Namespace) -> int:
    try:
        problem = _build_problem_from_args(args)
    except Exception as exc:
        print(f"解析失败：{exc}")
        return 2

    llm = get_default_llm() if args.use_llm else None
    agent = VeriMathAgent(llm=llm, max_attempts=args.max_attempts)
    solution = agent.solve(problem)

    if args.json:
        print(json.dumps(_to_json(solution), ensure_ascii=False, indent=2))
    else:
        print(format_solution(solution))

    if args.save:
        save_markdown(solution, args.save)
        if not args.json:
            print(f"\n报告已保存：{args.save}")

    return 0 if solution.report.passed else 1


def cmd_demo(args: argparse.Namespace) -> int:
    from .demo import run_demo

    return run_demo()


def cmd_benchmark(args: argparse.Namespace) -> int:
    from .benchmark import run_benchmark

    return run_benchmark(save_json=args.json_out)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="verimath",
        description="VeriMath：一个会自我验算的数学解题 Agent",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_solve = sub.add_parser("solve", help="求解一道题")
    p_solve.add_argument("text", nargs="?", help="自然语言题目")
    p_solve.add_argument("--kind", choices=[
        "derivative", "integral", "limit", "solve", "determinant", "eigenvalues", "linear_system"
    ])
    p_solve.add_argument("--expr", help="表达式/方程左边/矩阵")
    p_solve.add_argument("--var", default="x")
    p_solve.add_argument("--lower", help="积分下限")
    p_solve.add_argument("--upper", help="积分上限")
    p_solve.add_argument("--point", help="极限趋近点")
    p_solve.add_argument("--direction", choices=["+", "-"], help="单侧极限方向")
    p_solve.add_argument("--rhs", help="方程右边 / 线性方程组 b 向量")
    p_solve.add_argument("--matrix", help="矩阵，如 '[[2,1],[1,2]]'")
    p_solve.add_argument("--symbols", help="线性方程组变量，如 x,y")
    p_solve.add_argument("--use-llm", action="store_true", help="使用配置好的 LLM 做自然语言解析")
    p_solve.add_argument("--max-attempts", type=int, default=3)
    p_solve.add_argument("--json", action="store_true", help="输出 JSON")
    p_solve.add_argument("--save", help="保存 Markdown 报告路径")
    p_solve.set_defaults(func=cmd_solve)

    p_demo = sub.add_parser("demo", help="运行内置演示（含错误注入）")
    p_demo.set_defaults(func=cmd_demo)

    p_bench = sub.add_parser("benchmark", help="运行基准测试与错误注入实验")
    p_bench.add_argument("--json-out", help="把结果保存为 JSON")
    p_bench.set_defaults(func=cmd_benchmark)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)
