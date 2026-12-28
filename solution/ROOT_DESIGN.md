# 参考解设计说明

## 迁移边界

旧 `workspace` 中权限、汇总 SQL 和同步 CSV 都集中在路由内，新导出路径仍直接调用同步函数。参考解把 HTTP 适配留在 `main.py`，把数据范围抽到 `services/permission_scope.py`，把任务持久化、后台执行和恢复抽到 `services/export_service.py`。

## 数据兼容

`0002_export_jobs` 只新增任务表和状态索引，通过 `legacy_id` 保存旧主键，不删除或改写 `export_history_v1`。应用启动先升级到旧版本、生成旧基线，再升级到 head，模拟真实旧库迁移。重复执行 Alembic 由版本表保证幂等。回滚到 `0001_legacy` 删除新表，不影响旧订单和历史。

## 队列与恢复

POST 只提交一条 queued 任务便返回 202。后台线程独立查询权限范围内的订单、写 CSV，再更新 succeeded/failed。启动时将 queued/running 重新排队，停止时不伪造成功。`EXPORT_WORKER_AUTOSTART=0` 让 verifier 能制造真实 queued 任务并在下一次进程启动恢复。

## 旧接口适配

`POST /api/exports/legacy` 沿用同步等待语义和原响应字段，同时在新任务表保留记录并创建旧历史主键映射。`GET /api/reports/summary` 保持字段和值与初始快照一致。新队列接口与旧适配接口分离，避免旧客户端被迫理解轮询协议。

## ALT

`export_service_alt.py` 不改公开契约，改用原始 sqlite3 查询与批量 writerows 生成 CSV，证明 verifier 不绑定 SQLAlchemy 服务内部实现。M1–M3 只通过透明文本变更构造不完整实现，未修改 verifier 断言。
