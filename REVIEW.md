# 独立复核与需求—测试双向矩阵

## 独立性

- verifier 不导入 `solution` 或 `workspace` 的应用模块；只启动真实进程并检查 HTTP、DOM、SQLite、CSV 和文件系统公开行为。
- ALT 改用原始 SQLite 查询与批量 CSV 写入，测试不指定 job UUID、内部函数名或私有目录结构。
- 初始工程必须复现两项迁移差距，避免“永远通过”的弱测试。
- `verifier/MANIFEST.sha256` 覆盖测试、浏览器、夹具、初始脚本和矩阵脚本；M4 证明修改断言会被拒绝。

## 条款到测试

| 需求条款 | 测试/证据 | 已验证结果 |
|---|---|---|
| 初始迁移与同步导出差距 | `initial_must_fail.sh` 两项测试 | export_jobs 不存在、同步响应 200，两项预期失败 |
| 250 条历史与旧主键映射 | `test_history_migration_250_records_idempotent` | 250/250 字段相等，completed 225、deleted 25，两次升级成功 |
| 旧汇总 API 不回归 | `test_summary_contract_snapshot` | 与初始真实基线逐字段一致 |
| 数据权限与真实 CSV | `test_data_permission_export_rows` | sales 3,334 行，admin 10,000 行，跨部门及越权下载拦截 |
| 5 万行非阻塞导出 | `test_async_export_nonblocking_50000_rows` | POST 202、3.852ms，最终 50,001 行 |
| 队列重启恢复 | `test_queue_restart_recovers_pending_job` | queued 任务重启后 succeeded，job 仅一条 |
| 旧同步适配与历史 | `test_legacy_adapter_and_history` | 200 兼容响应、3,335 行下载、legacy_id 映射正确 |
| 身份与非法输入 | `test_auth_and_regressions` | 401/403/404 及管理员三部门汇总正确 |
| 性能不比旧版退化 | `test_legacy_summary_performance_ratio` | 七批 100 次 p95 中位数 1.529→1.514ms，比值 0.990 < 1.2 |
| 导出状态与真实下载 | `verifier/browser.mjs`、截图、trace | 进行中→完成→真实 CSV 下载；下载 3,334 数据行 |
| 移动端与历史查询 | Chromium、history API | 管理员 10,000 行、250 条历史、390×844 无页面横溢 |
| 不同正确实现 | 矩阵 REF、ALT | 两者全量 8 项均 PASS |
| 不完整与规避实现 | M0、M1、M2、M3 | 全部 REJECTED |
| verifier 防篡改 | M4 `manifest.log` | 修改 250 断言后 SHA256 不匹配 |
| 来源与授权 | `LICENSE_SOURCES.md` | 原创/合成内容与依赖许可已列明 |

## 三次干净复跑

| 副本 | 退出码 | 用时 |
|---|---:|---:|
| run1 | 0 | 53.2s |
| run2 | 0 | 54.0s |
| run3 | 0 | 53.0s |

每个副本均不含 `.venv`、`node_modules`、构建输出和旧证据，重新安装依赖并完成初始差距、8 项参考测试、前端构建、浏览器与矩阵。首次尝试中 run3 的 ALT 性能比值受残留 Vite 与采样抖动影响而失败；修正直接进程清理和七批采样后，连续三次退出码均为 0，失败历史保留在 `trajectory/build_steps.jsonl`。

## 终审检查

- 没有真实客户数据、生产凭证、个人隐私或外部付费账号。
- 没有仅以文件名、截图或自报结果充当交付；源码、命令、JUnit、trace、下载 CSV 均可独立复核。
- 初次真实启动发现 SQLAlchemy count 判断导致种子未写入，已修正并重跑；初次矩阵的权限变体仍保留部门筛选，修正为真正跨部门后确认被拒绝。
- 桌面和移动截图已人工查看；表单、进度、历史、汇总和下载按钮可辨认，宽表在自身键盘可滚动区域内显示。
