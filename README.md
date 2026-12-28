# Northwind Reports · FastAPI + React 重构迁移题包

一套可独立复现的困难级重构迁移任务，包含旧单体、分层参考解、Alembic 数据迁移、可恢复异步队列、独立 verifier、真实重构轨迹和原始执行证据。

## 目录

- `TASK.md`：公开契约、权限、迁移、性能与交互判据。
- `workspace/`：保留同步导出与旧表结构的初始 FastAPI + React 工程。
- `solution/`：服务分层、SQLite 后台队列、迁移与旧 API 适配参考解。
- `verifier/`：迁移、契约、权限、5 万行导出、重启恢复、性能及真实 Chromium 检查。
- `contracts/`：初始工程真实生成的汇总 API 基线快照。
- `variants/`：同步、硬编码和删除权限三类变体的透明文本变更。
- `trajectory/steps.jsonl`：实际执行命令与退出码。
- `evidence/`：JUnit、日志、矩阵、迁移、性能、截图、trace 和真实下载 CSV。

## 环境

- Python 3.11（本地实测 3.11.15）
- Node 20 LTS（本地另以 Node 22.23.2 实测；CI 使用 Node 20）
- uv、npm、Playwright Chromium、Docker Compose
- 无 Redis、云数据库、真实邮箱、客户账号或生产数据依赖

## 一键验收

```bash
bash scripts/verify_all.sh
```

脚本安装锁定依赖并依次执行：verifier 哈希校验、初始两项差距复现、8 项参考测试、React 生产构建、真实浏览器、REF/ALT/M0–M4 矩阵。最后必须输出 `OVERALL: PASS` 且退出码为 0。

## 单独复现

```bash
bash verifier/initial_must_fail.sh
TARGET=solution .venv/bin/python -m pytest verifier -q
EXPORT_IMPLEMENTATION=alt TARGET=solution .venv/bin/python -m pytest verifier -q
.venv/bin/python verifier/run_matrix.py
node verifier/browser.mjs  # 需先启动 8000 API 与 5173 前端
```

服务启动：

```bash
DATABASE_URL="sqlite:///$PWD/dev.db" .venv/bin/python -m uvicorn app.main:app --app-dir solution/backend --port 8000
cd solution/frontend && npm run dev
```

合成身份仅为 `sales-token` 和 `admin-token`，不是有效外部凭证。默认 10,000 条订单；设置 `SEED_ORDER_COUNT=50000` 可创建独立 5 万订单实例。`EXPORT_WORKER_AUTOSTART=0` 仅用于测试 queued 任务的重启恢复。

## 三次干净复跑

```bash
.venv/bin/python scripts/clean_runs.py
```

创建三个不含 `.venv`、`node_modules`、构建输出和旧证据的副本，逐次执行完整验收，原始输出保存在 `evidence/clean_runs/run{1,2,3}/verify_all_full.log`。

## Docker / Compose

```bash
docker compose -f docker-compose.test.yml up --build --exit-code-from verifier --abort-on-container-exit
```

Compose 构建同一 Node 20 + Python 3.11 镜像并执行完整验收。首次构建需要下载基础镜像、依赖和 Chromium。

## 实测证据摘要

- 初始工程：两项迁移差距按预期失败。
- 参考解与 ALT：各 8 项测试通过。
- 真实 50,000 行异步导出：POST 202，实测 3.852ms；最终 CSV 50,001 行。
- 性能：旧版 p95 1.529ms，参考解 1.514ms，比值 0.990 < 1.2（七批 p95 中位数）。
- 浏览器：`BROWSER: PASS`，实际下载销售 CSV 3,334 数据行。
- 矩阵：REF/ALT 通过，M0–M4 全部拒绝。

所有证据来自实际执行；云端结果以交付正文列出的最终 commit GitHub Actions run 为准。
