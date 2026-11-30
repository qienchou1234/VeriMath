# VeriMath：一个会自我验算的数学解题 Agent

> 先验算，再交卷。每一步都有符号检验和数值检验；验证失败会自动换策略重试。

**团队名称：** VeriMath
**成员：** 周心泉（10241510403，单独完成）
**课程：** 数学智能体 · 期末大作业

---

## 1. 这个 Agent 是什么

VeriMath 是一个**工具增强 + 自我验证**的数学解题 agent。它不是让大模型直接“背答案”，而是：

1. **解析/规划**：把题目识别成求导、积分、极限、解方程、行列式、特征值或线性方程组；
2. **调用工具**：用 SymPy 做符号计算，得到候选答案；
3. **双重验证**：符号恒等检验 + 数值抽样/数值积分/代回检验；
4. **失败修复**：如果验证失败，换一种求解策略重试（例如 `integrate(manual=True)`、单侧极限、`solveset`）；
5. **输出报告**：给出候选结果、每项检查的通过情况和置信度。

它**不是**：形式化证明器（不碰 Lean）、全学科解题机、竞赛难题求解器。范围限定在微积分、线性代数、方程求解，保证单人四周内可交付、可评测。

### 为什么做这个题

大模型做数学题最常见的问题不是“不会”，而是**看起来会、实际上错**。数学的好处是答案可以被独立检查：导数可以数值差分，积分可以求导回去，方程解可以代回，特征值可以查迹和行列式。VeriMath 把“验证”做成 agent 的核心循环，而不是最后附一句“答案仅供参考”。

---

## 2. 系统结构

```text
               ┌──────────────┐
   题目文本 →  │  解析 / 规划  │  ← 规则解析；可选 LLM 结构化
               └──────┬───────┘
                      ↓
               ┌──────────────┐
               │   工具层      │  SymPy: diff / integrate / limit /
               │  (tools.py)  │  solve / det / eigenvals / linsolve
               └──────┬───────┘
                      ↓ 候选结果
               ┌──────────────┐
               │   验证层      │  符号恒等 + 数值抽样 + 代回 + 重数/秩
               │ (verifier.py)│
               └──────┬───────┘
                 通过  │  失败
          ┌───────────┴───────────┐
          ↓                       ↓
   输出验证报告            修复：换策略 / 重试
   (report.py)            (agent.py, 最多 3 次)
```

| 模块 | 职责 |
|---|---|
| `verimath/parser.py` | 中文/英文题目 → 结构化 `Problem`；矩阵、上下限、趋近点解析 |
| `verimath/tools.py` | SymPy 工具封装：求导、积分、极限、解方程、行列式、特征值、线性方程组 |
| `verimath/verifier.py` | 每个题型的独立验证策略（见下表） |
| `verimath/agent.py` | 规划、工具调用、失败换策略、最多 3 次尝试 |
| `verimath/report.py` | 终端文本 / Markdown 报告 |
| `verimath/llm.py` | 可选的 OpenAI 兼容 LLM（DeepSeek/通义/OpenAI），默认离线 |
| `verimath/benchmark.py` | 37 题基准 + 错误注入实验 |
| `app.py` | Streamlit 可视化界面 |

### 验证策略

| 题型 | 充分性检查 | 完备性检查 |
|---|---|---|
| 求导 | 符号恒等 `d/dx(f) - 候选 = 0`；多点数值差分 | 导数唯一，无需完备性 |
| 不定积分 | 求导回代 `d/dx(F) - f = 0`；数值求导 | 常数项不影响，验证天然兼容 `+C` |
| 定积分 | 结果不含自由变量；与 `mpmath.quad` 数值积分对照 | — |
| 极限 | 符号复核 + 左右两侧数值逼近（或发散趋势） | — |
| 解方程 | 每个解代回为 0 | 多项式用除法检查是否漏根；非多项式用 `solveset` 复核 |
| 行列式 | Berkowitz 符号重算 + NumPy 数值对照 | — |
| 特征值 | 每个 λ 满足 `det(A-λI)=0` | 重数之和 = 阶数；迹 = Σλ；行列式 = Πλ；NumPy 对照 |
| 线性方程组 | 每组解代回 `Ax=b` | 秩相容性；唯一解/欠定判断 |

---

## 3. 快速开始

要求：Python 3.10+。

```bash
cd VeriMath
pip install -r requirements.txt

# 一键演示（4 个正确示例 + 1 个错误注入）
python -m verimath demo
# Windows 也可以直接双击 demo.bat

# 解一道题
python -m verimath solve "求 ∫ x^2 sin(x) dx"
python -m verimath solve "解方程组 2x+y=5, x-y=1"
python -m verimath solve "求矩阵 [[2,1],[1,2]] 的特征值"

# 结构化输入（不依赖自然语言解析）
python -m verimath solve --kind integral --expr "x**2*sin(x)" --lower 0 --upper 1

# 基准测试 + 错误注入
python -m verimath benchmark --json-out reports/benchmark.json

# 可视化界面
streamlit run app.py
```

单题报告可以保存为 Markdown：

```bash
python -m verimath solve "求 d/dx (x^3+sin(x))" --save reports/demo.md
```

### 可选：接入 LLM

默认完全离线，不调用任何 API。需要更宽松的自然语言解析或自然语言讲解时：

```bash
export VERIMATH_API_KEY="你的 key"
export VERIMATH_BASE_URL="https://api.deepseek.com/v1"   # 或 OpenAI/通义兼容地址
export VERIMATH_MODEL="deepseek-chat"
python -m verimath solve "求曲线 y=x^3 在 x=1 处的切线斜率" --use-llm
```

LLM 只做“题目结构化”和“讲解”，**最终答案仍由工具层计算、验证层检查**；LLM 挂了会自动回退到规则解析。

### Skill 形式（可选）

`skill/SKILL.md` 把 VeriMath 包装成一个 Claude Code skill：把 `skill/` 目录复制到 `~/.claude/skills/verimath/`，之后在 Claude Code 里说“用 VeriMath 解这道题 / 检查这个答案”即可触发。Skill 只负责调用本仓库的 CLI，求解与验证逻辑仍由 `verimath/` 完成，二者行为一致。

---



## 4. 评测结果

`benchmark/problems.json` 包含 37 道题：求导 8、积分 8、极限 6、解方程 5、行列式 3、特征值 4、线性方程组 3。每题都有独立的标准答案。

运行 `python -m verimath benchmark` 的结果（本机，离线模式）：

| 指标 | 结果 |
|---|---|
| 求解准确率 | **37 / 37 = 100%** |
| 验证通过率 | **37 / 37 = 100%** |
| 错误注入检出率 | **95 / 95 = 100%** |
| 总耗时 | 约 2.4 秒 |

**错误注入**的做法：对每个正确结果故意做 2–3 种破坏（取负、加 1、乘 2、漏掉一个解、漏掉一个特征值、把解的一个分量加 1 等），再跑验证器。这个实验检验的是“验证器能不能抓错”，而不是“求解器能不能做难题”。

> 说明：37 题是课程项目的可解释基准，不代表对任意数学题都能 100% 正确。题目范围、验证策略和局限见下文。

---

## 5. 目录结构

```text
VeriMath/
├── app.py                  # Streamlit 演示
├── verimath/
│   ├── agent.py            # 规划 + 工具调用 + 验证 + 修复
│   ├── parser.py           # 题目解析
│   ├── tools.py            # SymPy 工具层
│   ├── verifier.py         # 符号/数值验证
│   ├── benchmark.py        # 基准与错误注入
│   ├── llm.py              # 可选 LLM
│   ├── report.py           # 报告渲染
│   ├── demo.py             # 内置演示
│   ├── models.py           # 数据结构
│   └── cli.py              # 命令行
├── benchmark/problems.json # 37 题基准
├── tests/test_core.py      # 15 个单元测试
├── skill/SKILL.md          # 可选的 Claude Code skill 包装
├── docs/项目说明.md         # 给老师看的一页项目说明
└── reports/                # 运行产物
```

### 主要交付物

| 文件 | 说明 |
|---|---|
| `poster/VeriMath_poster.pdf` | A1 竖版海报（594×841mm，1:√2，矢量 PDF，11/8 截止） |
| `docs/VeriMath项目说明.pdf` | 项目说明（含背景、架构、评测、进度） |
| `docs/VeriMath一页纸.pdf` | 面谈/汇报用两页简介 |
| `docs/老师沟通提纲.md` | 和老师沟通的 30 秒开场、演示顺序、Q&A |
| `docs/汇报提纲.md` | 11/12 期末汇报的 6 分钟讲稿 |
| `submit/` | 按邮件要求命名的 poster / 项目说明副本 |
| `skill/SKILL.md` | 可选的 Claude Code skill 包装（如果课程要求 skill 形式） |

---

## 6. 测试

```bash
python -m unittest discover -s tests -v
```

覆盖：题目解析（7 类）、求导/不定积分/定积分/极限/线性方程组求解、漏根检测、漏特征值检测、错误积分检测、基准文件完整性。当前 15 个测试全部通过。

---

## 7. 局限与边界

1. **题型范围**：只覆盖微积分、线性代数、方程求解；不支持微分方程、级数敛散性、形式化证明、竞赛压轴题。
2. **自然语言解析**：规则解析器覆盖常见中文表述；更自由的表述需要 `--use-llm` 或结构化输入。
3. **SymPy 的局限**：求不出闭式解时会报 `ToolError`，agent 会重试其他策略，但不会假装给出答案。
4. **数值验证的盲区**：数值抽样可能漏掉孤立奇点或测度很小的错误；因此符号检验是主检查，数值检验是补充。
5. **不是形式化证明**：验证的是“答案/解集是否正确”，不是“每一步推理是否合法”。
6. **安全**：`parse_expr` 会执行表达式解析，不应把本工具暴露给不可信的公网输入。

---

## 8. 后续计划

- [ ] 扩充 benchmark 到 60 题，加入更难的积分与含参方程；
- [ ] 为“验证失败”生成更细的错误定位（哪一步、哪一项）；
- [ ] 接入 LLM 做题目结构化与自然语言讲解（接口已留好）；
- [ ] 海报（11/8）与院赛/期末汇报 PPT（11/12）；
- [ ] 整理 GitHub 仓库与 README（11/30）。
