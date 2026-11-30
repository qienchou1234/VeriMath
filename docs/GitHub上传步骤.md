# 把 VeriMath 上传到 GitHub（11/30 前）

## 1. 建一个空仓库

在 GitHub 网页点 **New repository**：

- Repository name：`VeriMath`（或 `verimath-math-agent`）
- 可见性：Public 或 Private（按课程要求）
- **不要**勾选 “Add a README / .gitignore / license”，保持空仓库

## 2. 在本机执行

```bash
cd C:\Users\zhoux\Desktop\VeriMath
git init
git add .
git commit -m "VeriMath: verification-first math agent"
git branch -M main
git remote add origin https://github.com/<你的用户名>/VeriMath.git
git push -u origin main
```

如果第一次用 Git，先设置用户名/邮箱：

```bash
git config --global user.name "周心泉"
git config --global user.email "你的邮箱"
```

## 3. 检查 README

GitHub 仓库首页的 README 应该包含：

- 项目名称与一句话介绍
- 团队/成员/学号
- 系统结构图
- 支持题型与验证策略
- 快速开始（安装、demo、benchmark、streamlit）
- 评测结果（37/37、95/95、15/15）
- 局限与边界

当前 `README.md` 已覆盖以上内容；上传后打开仓库首页确认排版正常。

## 4. 提交邮件

截止：**11 月 30 日**

- 收件人：`verymath_agent@163.com`
- 邮件名：`数学智能体期末大作业+周心泉`
- 正文：GitHub 仓库链接 + 一句话说明
- 附件：可选，附 `submit/数学智能体期末大作业+周心泉+项目说明.pdf`

## 5. 常见问题

- **push 需要 token**：GitHub 已不支持密码，使用 Personal Access Token 或 GitHub Desktop。
- **仓库太大**：`reports/` 和 `__pycache__/` 已加入 `.gitignore`，不会上传。
- **README 中文乱码**：GitHub 默认 UTF-8，当前文件是 UTF-8，没问题。
- **想改仓库名**：改 remote 地址即可：`git remote set-url origin <新地址>`。
