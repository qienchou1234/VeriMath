"""VeriMath 核心测试（不依赖网络）。"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

import sympy as sp

from verimath.agent import VeriMathAgent
from verimath.models import Problem, ToolResult
from verimath.parser import parse_problem
from verimath.tools import parse_math
from verimath.verifier import verify


class ParserTests(unittest.TestCase):
    def test_derivative(self):
        p = parse_problem("求 d/dx (x^3 + sin(x))")
        self.assertEqual(p.kind, "derivative")
        self.assertEqual(p.variable, "x")

    def test_integral(self):
        p = parse_problem("求 ∫ x^2 sin(x) dx")
        self.assertEqual(p.kind, "integral")
        self.assertEqual(p.expression, "x^2 sin(x)")

    def test_limit(self):
        p = parse_problem("求 lim_{x->0} sin(x)/x")
        self.assertEqual(p.kind, "limit")
        self.assertEqual(p.params["point"], "0")

    def test_solve(self):
        p = parse_problem("解方程 x^2 - 5x + 6 = 0")
        self.assertEqual(p.kind, "solve")
        self.assertEqual(p.params["rhs"], "0")

    def test_eigenvalues(self):
        p = parse_problem("求矩阵 [[2,1],[1,2]] 的特征值")
        self.assertEqual(p.kind, "eigenvalues")
        self.assertEqual(p.params["matrix"], [[2, 1], [1, 2]])

    def test_linear_system(self):
        p = parse_problem("解方程组 2x+y=5, x-y=1")
        self.assertEqual(p.kind, "linear_system")
        self.assertEqual(p.params["rhs"], [[5], [1]])


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.agent = VeriMathAgent()

    def test_derivative(self):
        x = sp.Symbol("x", real=True)
        p = Problem("d/dx (x^3+sin(x))", "derivative", "x**3+sin(x)")
        s = self.agent.solve(p)
        self.assertTrue(s.report.passed)
        self.assertEqual(sp.simplify(s.result.value - (3 * x**2 + sp.cos(x))), 0)

    def test_indefinite_integral(self):
        x = sp.Symbol("x", real=True)
        p = Problem("∫ x^2 sin x dx", "integral", "x**2*sin(x)")
        s = self.agent.solve(p)
        self.assertTrue(s.report.passed)
        self.assertEqual(sp.simplify(sp.diff(s.result.value, x) - x**2 * sp.sin(x)), 0)

    def test_definite_integral(self):
        p = Problem("∫_0^1 x^2 dx", "integral", "x**2", params={"lower": "0", "upper": "1"})
        s = self.agent.solve(p)
        self.assertTrue(s.report.passed)
        self.assertTrue(float(sp.N(s.result.value)) == 1 / 3)

    def test_limit(self):
        p = Problem("lim sin(x)/x", "limit", "sin(x)/x", params={"point": "0"})
        s = self.agent.solve(p)
        self.assertTrue(s.report.passed)
        self.assertEqual(sp.simplify(s.result.value - 1), 0)

    def test_linear_system(self):
        p = Problem(
            "2x+y=5, x-y=1",
            "linear_system",
            expression="[[2,1],[1,-1]]",
            params={"matrix": [[2, 1], [1, -1]], "rhs": [5, 1], "symbols": ["x", "y"]},
        )
        s = self.agent.solve(p)
        self.assertTrue(s.report.passed)


class VerifierTests(unittest.TestCase):
    def test_solve_missing_root_is_caught(self):
        p = Problem("x^2-5x+6=0", "solve", "x**2 - 5*x + 6", params={"rhs": "0"})
        ok = ToolResult(value=[sp.Integer(2), sp.Integer(3)], latex="2,3", method="manual")
        bad = ToolResult(value=[sp.Integer(2)], latex="2", method="manual")
        self.assertTrue(verify(p, ok).passed)
        self.assertFalse(verify(p, bad).passed)

    def test_eigenvalue_missing_is_caught(self):
        p = Problem(
            "eig",
            "eigenvalues",
            expression="[[2,1],[1,2]]",
            params={"matrix": [[2, 1], [1, 2]]},
        )
        ok = ToolResult(value={sp.Integer(1): 1, sp.Integer(3): 1}, latex="1,3", method="manual")
        bad = ToolResult(value={sp.Integer(1): 1}, latex="1", method="manual")
        self.assertTrue(verify(p, ok).passed)
        self.assertFalse(verify(p, bad).passed)

    def test_wrong_integral_is_caught(self):
        x = sp.Symbol("x", real=True)
        p = Problem("∫ x^2 sin x dx", "integral", "x**2*sin(x)")
        good = ToolResult(
            value=-x**2 * sp.cos(x) + 2 * x * sp.sin(x) + 2 * sp.cos(x),
            latex="",
            method="manual",
        )
        bad = ToolResult(
            value=-x**2 * sp.cos(x) + x * sp.sin(x) + 2 * sp.cos(x),
            latex="",
            method="manual",
        )
        self.assertTrue(verify(p, good).passed)
        self.assertFalse(verify(p, bad).passed)


class BenchmarkTests(unittest.TestCase):
    def test_problem_file(self):
        path = Path(__file__).resolve().parent.parent / "benchmark" / "problems.json"
        items = json.loads(path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(items), 30)
        kinds = {item["kind"] for item in items}
        self.assertEqual(
            kinds,
            {"derivative", "integral", "limit", "solve", "determinant", "eigenvalues", "linear_system"},
        )


if __name__ == "__main__":
    unittest.main()
