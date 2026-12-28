# 来源与授权

## 原创与合成内容

- 应用代码、界面、迁移脚本、任务说明、测试、CSV 结构及文档均由本任务 Agent 原创构建。
- 10,000/50,000 条订单和 250 条历史记录由 `workspace/backend/app/db.py` 中的固定循环生成；Northwind 在本包中是虚构业务名称，不声称来自真实企业系统脱敏。
- `sales-token`、`admin-token` 是仅用于本地演示的合成字符串，不是任何外部系统的有效凭证。
- 没有抓取第三方仓库、闭源项目、真实客户、生产数据或个人隐私。

授权：上述原创代码、文档、合成数据、截图、下载 CSV 及轨迹允许平台和客户用于 AI 模型训练、评测与改写加工，授权范围覆盖复制、修改和再分发。

## 第三方依赖

| 依赖 | 锁定版本 | 许可证 | 用途 |
|---|---:|---|---|
| FastAPI | 0.115.12 | MIT | HTTP API |
| Uvicorn | 0.34.2 | BSD-3-Clause | ASGI 服务 |
| SQLAlchemy | 2.0.40 | MIT | 数据模型与事务 |
| Alembic | 1.15.2 | MIT | 数据库版本迁移 |
| HTTPX | 0.28.1 | BSD-3-Clause | 独立 HTTP verifier |
| pytest | 8.3.5 | MIT | 测试运行器 |
| React / React DOM | 18.3.1 | MIT | 前端 UI |
| Vite | 6.1.0 | MIT | 前端构建与开发服务 |
| TypeScript | 5.7.3 | Apache-2.0 | 静态类型 |
| @vitejs/plugin-react | 4.3.4 | MIT | Vite React 集成 |
| Playwright | 1.51.1 | Apache-2.0 | Chromium 交互、下载与 trace |
| @types/react / react-dom | 18.3.18 / 18.3.5 | MIT | TypeScript 类型 |
| uv | 0.6.5（Docker） | Apache-2.0 或 MIT | Python 依赖安装 |

Python 间接依赖锁由 `requirements.lock` 的直接依赖精确版本约束，npm 完整依赖树及版本见 `package-lock.json`。`evidence/dependency_licenses.json` 记录本次实际安装的 23 个 Python 包和 71 个 npm 包的名称、版本及包元数据许可证。Playwright 下载的 Chromium 仅用于测试，其浏览器组件许可证随对应发行包提供。

## 执行证据

测试输出、性能 JSON、截图、下载文件、trace 与 trajectory 均由实际执行产生。文档中的数量、耗时和比率是本次真实结果，不构成对其他环境性能的承诺。
