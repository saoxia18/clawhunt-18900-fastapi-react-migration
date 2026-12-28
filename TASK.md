# Northwind Reports：单体报表向分层服务与异步队列迁移

## 场景

Northwind 是虚构的企业报表系统。`workspace/` 保留一个典型 FastAPI 单体：权限判断、汇总 SQL 和同步 CSV 生成集中在路由模块中，历史表只有 `export_history_v1`。请将它重构为分层服务与可恢复后台导出队列，同时保持旧报表 API、历史记录和旧同步导出适配接口可观察契约不变。

所有用户、token、订单、历史文件名及金额均为合成数据。不得接入真实客户数据、生产凭证、付费队列或需要登录的外部服务。

## 初始工程与目标结构

- 初始后端：`workspace/backend/app/main.py` 中的单体路由；`0001_legacy` Alembic 版本；10,000 条订单和 250 条历史导出记录。
- 参考后端：`solution/backend/app/services/permission_scope.py` 负责数据范围；`export_service.py` 负责 SQLite 任务表、CSV 生成和恢复；`main.py` 只做 HTTP 适配。
- `solution/backend/migrations/versions/0002_export_jobs.py` 新增 `export_jobs`，以 `legacy_id` 保留旧主键映射。`export_service_alt.py` 使用原始 SQLite 查询实现另一种正确路径。
- React 页面保留部门汇总与历史记录，新增任务排队、状态轮询和真实 CSV 下载。

## 公开身份与权限

使用合成 Bearer token：

- `sales-token`：用户名 `sales`，普通用户，只能读取和导出 `sales` 部门。
- `admin-token`：用户名 `admin`，可读取指定部门或全部订单。

缺失或未知 token 返回 401；普通用户访问其他部门返回 403；读取他人任务或下载越权产物返回 404。

## 保留 API

### `GET /api/reports/summary?department=sales`

返回：

```json
{
  "items": [{"department": "sales", "order_count": 3334, "gross_cents": 149755679, "units": 16667}],
  "total": 3334
}
```

管理员省略 `department` 时按三个部门分组，`total=10000`。迁移前后相同 token、参数的 JSON 必须逐字段相等。`contracts/summary_sales_baseline.json` 是从初始工程真实读取的基线快照。

### `POST /api/exports/legacy`

请求 `{"department":"sales"}`。旧同步适配接口返回 HTTP 200，字段严格为 `export_id/history_id/filename/row_count/status/download_url`，`status='completed'`；销售角色导出 3,334 行，实际下载含表头共 3,335 行。新记录同时映射到 `export_jobs.legacy_id`。

### `GET /api/exports`

返回迁移历史和新任务。初始 250 条历史含 `completed=225`、`deleted=25`，旧 ID 可从 `legacy_id` 回查。最近导出记录页面展示其中一部分，API 必须保留全部记录。

## 新异步导出 API

### `POST /api/exports`

请求 `{"department":"sales"}`，管理员可传 `{"department":null}` 导出全部。必须在 200ms 内返回 HTTP 202：

```json
{"job_id":"<uuid>","status":"queued","status_url":"/api/exports/<uuid>"}
```

请求线程不得同步生成 CSV。任务状态为 `queued → running → succeeded | failed`。

### `GET /api/exports/{job_id}` 与 `/download`

轮询返回任务状态、文件名、行数、错误和下载地址。成功下载 CSV 表头固定为 `order_no,department,amount_cents,units,created_at`。销售导出只能包含 sales 行；管理员全量导出与数据库订单数一致。

队列使用本地线程与 SQLite 任务表。进程停止后，`queued` 或被中断的 `running` 任务在下次启动时恢复；同一 job 只能保留一条任务记录。

## 历史迁移与回滚

在已有初始库上执行：

```bash
cd solution/backend
DATABASE_URL=sqlite:////absolute/path/legacy.db ../../.venv/bin/python -m alembic upgrade head
```

- `export_history_v1` 中 250 条记录必须全部进入 `export_jobs`，逐行核对 `id ↔ legacy_id`、`filename/created_by/row_count` 完全相等。
- 连续执行两次 `upgrade head` 均退出 0，记录仍为 250，不重复迁移。
- 回滚演示：`alembic downgrade 0001_legacy` 只删除新队列表和索引，保留原 `orders` 与 `export_history_v1`。生产回滚前仍需备份，本任务不涉及真实生产数据库。

## 必须通过的判据

1. `bash verifier/initial_must_fail.sh` 必须以非零 pytest 结果复现初始工程缺少 `export_jobs` 迁移、同步导出不是 202 异步任务两项差距，脚本输出 `INITIAL_MIGRATION_GAPS: REPRODUCED`。
2. 历史迁移 250 条及状态数量、旧主键和字段完全相等，重复迁移幂等。
3. 旧汇总 API 与基线快照完全一致；旧同步导出适配接口字段、行数和下载行为不回归。
4. 销售导出 CSV 行数等于数据库 sales 数量且不含其他部门；管理员导出等于全表数量；越权请求被拦截。
5. 独立 50,000 订单实例中，POST 在 200ms 内返回 202，最终 CSV 为 50,001 行（含表头）；停止并重启进程能恢复 queued 任务。
6. 对旧单体和参考解各预热 50 次后，分别运行 7 批、每批 100 次汇总请求，比较七批 p95 的中位数：迁移后不得超过旧版 1.2 倍，保存全部实测数值。
7. Chromium 中完成导出按钮点击、进行中状态、完成后的实际 CSV 下载三步；核对销售 3,334 行、管理员 10,000 行汇总和历史记录，390×844 视口无页面横向溢出。
8. REF、ALT 全部通过；M0 初始空实现、M1 仅同步、M2 硬编码、M3 删除权限、M4 篡改 verifier 必须被拒绝。

## 工程要求

- Python 3.11、FastAPI、SQLAlchemy 2、Alembic、SQLite；Node 20 LTS、React 18、TypeScript、Vite、Playwright。
- 依赖精确锁定；首次安装可访问公开 PyPI/npm 与 Playwright 浏览器，业务运行不需要账号、内网或云服务。
- verifier 只通过公开 HTTP、DOM、SQLite 和 CSV 文件行为判断，不导入参考解内部模块，不依赖固定 job UUID。
- 详细命令见 `README.md`，独立复核和追踪矩阵见 `REVIEW.md`。
