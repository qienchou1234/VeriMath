"""可选的 LLM 层。

默认不调用网络；只有设置了 VERIMATH_API_KEY 并显式传入 LLM 时才会使用。
兼容 OpenAI Chat Completions 协议（DeepSeek / 通义 / OpenAI 等）。
"""
from __future__ import annotations

import json
import os
import re

import requests

from .models import Problem, ToolResult, VerificationReport


class OpenAICompatibleLLM:
    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: int = 60,
    ):
        self.api_key = api_key or os.getenv("VERIMATH_API_KEY", "")
        self.base_url = (base_url or os.getenv("VERIMATH_BASE_URL", "https://api.deepseek.com/v1")).rstrip("/")
        self.model = model or os.getenv("VERIMATH_MODEL", "deepseek-chat")
        self.timeout = timeout
        self.available = bool(self.api_key)

    def chat(self, messages: list[dict], temperature: float = 0.0, max_tokens: int = 900) -> str:
        if not self.available:
            raise RuntimeError("未配置 VERIMATH_API_KEY")
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            timeout=self.timeout,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]

    # ------------------------------------------------------------------
    def parse_problem(self, text: str) -> dict | None:
        """让模型把自然语言题解析成 JSON；失败返回 None。"""
        prompt = f"""你是数学题结构化解析器。把下面的题目解析成 JSON，不要输出其他内容。
支持 kind: derivative, integral, limit, solve, determinant, eigenvalues, linear_system。
字段：
- kind: 题型
- expression: 表达式（求导/积分/极限的被求表达式；解方程的左边；矩阵题用 [[1,2],[3,4]]）
- variable: 变量名，默认 x
- params: 其他参数，例如积分上下限 lower/upper、极限趋近点 point、方程右边 rhs、方程组 rhs/symbols

题目：{text}

只输出 JSON，例如：
{{"kind": "integral", "expression": "x^2*sin(x)", "variable": "x", "params": {{}}}}
"""
        try:
            content = self.chat(
                [
                    {"role": "system", "content": "你只输出合法 JSON。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.0,
                max_tokens=400,
            )
        except Exception:
            return None

        m = re.search(r"\{.*\}", content, flags=re.S)
        if not m:
            return None
        try:
            data = json.loads(m.group(0))
        except Exception:
            return None
        if not isinstance(data, dict) or "kind" not in data:
            return None
        return data

    # ------------------------------------------------------------------
    def explain(
        self,
        problem: Problem,
        result: ToolResult,
        report: VerificationReport,
    ) -> str:
        checks = "\n".join(
            f"- {c.name}: {'通过' if c.passed else '未通过'}（{c.detail}）" for c in report.checks
        )
        prompt = f"""你是一个数学助教。请用 2-3 句中文向学生解释这道题的求解与验证情况。
不要编造结果；如果验证未通过，要明确说明“结果仍需人工复核”。

题目：{problem.text}
题型：{problem.kind}
候选结果：{result.latex}
验证记录：
{checks}
"""
        try:
            return self.chat(
                [
                    {"role": "system", "content": "你是严谨的数学助教，只根据给定信息回答。"},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.2,
                max_tokens=300,
            ).strip()
        except Exception:
            return ""


def get_default_llm() -> OpenAICompatibleLLM | None:
    llm = OpenAICompatibleLLM()
    return llm if llm.available else None
