"""VeriMath 的核心数据结构。"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Problem:
    """一道待求解的数学题。

    kind 取值:
      derivative / integral / limit / solve / determinant / eigenvalues / linear_system
    """

    text: str
    kind: str
    expression: str | None = None
    variable: str = "x"
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolResult:
    """工具层返回的结果。"""

    value: Any
    latex: str
    method: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Check:
    """一条验证结论。"""

    name: str
    passed: bool
    detail: str


@dataclass
class VerificationReport:
    """验证报告：所有检查都通过才算 verified。"""

    checks: list[Check] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def confidence(self) -> float:
        if not self.checks:
            return 0.0
        return sum(1 for c in self.checks if c.passed) / len(self.checks)

    @property
    def passed_count(self) -> int:
        return sum(1 for c in self.checks if c.passed)


@dataclass
class Solution:
    """Agent 的完整输出。"""

    problem: Problem
    result: ToolResult | None
    report: VerificationReport
    attempts: int
    strategy: str
    steps: list[str] = field(default_factory=list)
    explanation: str = ""
