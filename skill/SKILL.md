---
name: verimath
description: Solve and verify math problems (derivatives, integrals, limits, equations, determinants, eigenvalues, linear systems) with symbolic and numeric checks. Use when the user asks to solve, check, or verify a math problem with VeriMath.
---

# VeriMath Skill

VeriMath 是一个“先验算、再交卷”的数学解题 agent。它用 SymPy 求解，再用符号与数值两套方法验证；验证失败会换策略重试。

## 何时使用

- 用户要求求解微积分/线性代数/方程题；
- 用户要求检查一个数学答案是否正确；
- 用户想看到“每一步为什么可信”，而不只是一个结果。

## 如何使用

在仓库根目录运行：

```bash
python -m verimath solve "求 ∫ x^2 sin(x) dx"
```

结构化输入：

```bash
python -m verimath solve --kind integral --expr "x**2*sin(x)" --lower 0 --upper 1
```

需要机器可读结果时加 `--json`；需要保存报告时加 `--save report.md`。

## 输出约定

- 先给候选结果（LaTeX）；
- 再逐项列出 `[PASS]` / `[FAIL]` 检查；
- 最后给“已验证通过 / 未通过全部验证”和置信度；
- 未通过验证时，不要把它当成正确答案；明确告诉用户需要人工复核。

## 支持范围

求导、不定积分、定积分、极限、解方程、行列式、特征值、线性方程组。

不支持：微分方程、级数敛散性、形式化证明、竞赛压轴题。

## 可选 LLM

默认离线。配置 `VERIMATH_API_KEY` 后可加 `--use-llm`，LLM 只负责题目结构化和自然语言讲解；最终答案仍由工具层计算、验证层检查。
