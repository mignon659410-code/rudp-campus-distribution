# ci/：为什么要单独放工作流文件

这个目录里放的是**待启用的 CI 配置**，不是 GitHub 会自动执行的目录。

## 原因

创建仓库时用的 `gh` 令牌只有 `repo` / `gist` / `read:org` 三个 scope，**没有 `workflow`**。
把 `.github/workflows/ci.yml` 推上去会被服务端拒绝：

```
! [remote rejected] main -> main
  (refusing to allow an OAuth App to create or update workflow
   '.github/workflows/ci.yml' without 'workflow' scope)
```

这是 GitHub 的限制：任何工具（含 OAuth App）都不能在没有 `workflow` scope 的情况下
创建或修改工作流文件。所以先把配置放在 `ci/`，由仓库所有者主动启用。

## 启用方式

**方式一：命令行（推荐，一步到位）**

```bash
gh auth refresh -s workflow          # 补授权，会打开浏览器
mkdir -p .github/workflows
git mv ci/github-actions-ci.yml .github/workflows/ci.yml
git commit -m "ci: 启用 GitHub Actions 工作流"
git push
```

**方式二：网页手动**

1. 打开仓库 → **Add file** → **Create new file**
2. 路径填 `.github/workflows/ci.yml`
3. 把 `ci/github-actions-ci.yml` 的内容粘进去，提交

## 工作流做了什么

| 步骤 | 命令 | 失败含义 |
| --- | --- | --- |
| 编译检查 | `python -m compileall -q rudp apps scripts tests` | 有语法错误 |
| 一键自检 | `python -m scripts.run_checks` | 单测失败或仿真传输未完成 |
| 基准可跑通 | `python -m apps.bench --only a --payload 65536` | 基准脚本异常 |
| 弱网端到端 | `python -m scripts.e2e_lossy --losses 0 0.05 --size 131072` | 真实 socket 链路回归 |

矩阵为 Python 3.10 / 3.12；基准产物 `results/` 会作为 artifact 上传，便于对比每次提交的数值变化。

## 本地等价命令

CI 不神秘，本地跑同样三行即可：

```bash
python -m compileall -q rudp apps scripts tests
python -m scripts.run_checks
python -m scripts.e2e_lossy --losses 0 0.05 --size 131072
```
