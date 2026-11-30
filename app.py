"""VeriMath 的 Streamlit 演示界面。

运行：
    streamlit run app.py
"""
from __future__ import annotations

import streamlit as st

from verimath.agent import KIND_NAMES, VeriMathAgent
from verimath.parser import ParseError, parse_problem
from verimath.tools import parse_math
from verimath.verifier import verify

st.set_page_config(page_title="VeriMath", page_icon="∑", layout="wide")

EXAMPLES = {
    "求导": "求 d/dx (x^3 + sin(x))",
    "不定积分": "求 ∫ x^2 sin(x) dx",
    "定积分": "求 ∫_0^1 x^2 dx",
    "极限": "求 lim_{x->0} sin(x)/x",
    "解方程": "解方程 x^2 - 5x + 6 = 0",
    "特征值": "求矩阵 [[2,1],[1,2]] 的特征值",
    "线性方程组": "解方程组 2x+y=5, x-y=1",
}

st.title("VeriMath")
st.caption("一个会自我验算的数学解题 Agent：符号检验 + 数值检验，错了就重试。")

with st.sidebar:
    st.header("使用说明")
    st.markdown(
        "- 输入一道题，Agent 会先求解，再逐项验证\n"
        "- 绿色 = 通过，红色 = 未通过\n"
        "- 支持：求导、积分、极限、解方程、行列式、特征值、线性方程组\n"
        "- 当前为离线模式，不调用 LLM"
    )
    example = st.selectbox("快速示例", list(EXAMPLES))

col1, col2 = st.columns([3, 2])
with col1:
    text = st.text_area("题目", EXAMPLES[example], height=100)
    solve_clicked = st.button("求解并验证", type="primary", use_container_width=True)
with col2:
    st.info("演示建议：先跑一个正确示例，再用下方的“错误注入”展示验证器如何抓错。")

agent = VeriMathAgent()

if solve_clicked:
    try:
        problem = parse_problem(text)
    except ParseError as exc:
        st.error(f"解析失败：{exc}")
    else:
        with st.spinner("求解并验证中..."):
            solution = agent.solve(problem)

        st.subheader("识别结果")
        st.write(f"题型：**{KIND_NAMES.get(problem.kind, problem.kind)}**")
        st.write(f"表达式：`{problem.expression}`")

        st.subheader("候选结果")
        if solution.result is not None:
            st.latex(solution.result.latex)
        else:
            st.error("工具调用失败，没有候选结果。")

        st.subheader("验证记录")
        for check in solution.report.checks:
            icon = "✅" if check.passed else "❌"
            st.markdown(f"**{icon} {check.name}** — {check.detail}")

        if solution.report.passed:
            st.success(f"已验证通过（置信度 {solution.report.confidence:.0%}）")
        else:
            st.warning(f"未通过全部验证（置信度 {solution.report.confidence:.0%}），需要人工复核。")

        with st.expander("查看求解过程"):
            for step in solution.steps:
                st.write(f"- {step}")

st.divider()
st.subheader("错误注入实验")
st.caption("输入一个候选答案，看看验证器能否发现它是错的。")
candidate_text = st.text_input("候选表达式（以 x 为变量）", "-x^2*cos(x) + x*sin(x) + 2*cos(x)")
inject_clicked = st.button("验证候选答案")

if inject_clicked:
    try:
        problem = parse_problem(text)
        candidate = parse_math(candidate_text, "x")
    except Exception as exc:
        st.error(f"输入有误：{exc}")
    else:
        from verimath.models import ToolResult

        report = verify(
            problem,
            ToolResult(value=candidate, latex=str(candidate), method="user-input"),
        )
        for check in report.checks:
            icon = "✅" if check.passed else "❌"
            st.markdown(f"**{icon} {check.name}** — {check.detail}")
        if report.passed:
            st.success("验证器认为这个候选答案是正确的。")
        else:
            st.error("验证器检出了错误。")
