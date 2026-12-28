import { FormEvent, useCallback, useEffect, useState } from "react";

type SummaryRow = { department: string; order_count: number; gross_cents: number; units: number };
type ExportJob = { job_id: string; filename: string; status: string; row_count: number | null; created_at: string; download_url: string | null; legacy_id: number | null };

const money = (cents: number) => `$${(cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })}`;

export default function App() {
  const [role, setRole] = useState("sales");
  const [department, setDepartment] = useState("sales");
  const [appliedRole, setAppliedRole] = useState("sales");
  const [appliedDepartment, setAppliedDepartment] = useState("sales");
  const [rows, setRows] = useState<SummaryRow[]>([]);
  const [history, setHistory] = useState<ExportJob[]>([]);
  const [job, setJob] = useState<ExportJob | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("准备导出");
  const [error, setError] = useState("");
  const token = appliedRole === "admin" ? "admin-token" : "sales-token";
  const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };

  const refresh = useCallback(async () => {
    const suffix = appliedRole === "admin" && appliedDepartment === "all" ? "" : `?department=${appliedDepartment}`;
    const exportDepartment = appliedRole === "admin" && appliedDepartment === "all" ? null : appliedDepartment;
    const [summaryResponse, historyResponse] = await Promise.all([
      fetch(`/api/reports/summary${suffix}`, { headers }),
      fetch("/api/exports", { headers }),
    ]);
    if (!summaryResponse.ok || !historyResponse.ok) throw new Error("无法读取报表或导出历史");
    const summary = await summaryResponse.json();
    setRows(summary.items);
    const historyData = await historyResponse.json();
    setHistory(historyData.items.filter((item: ExportJob) => !item.legacy_id || item.job_id).slice(0, 8));
    return exportDepartment;
  }, [appliedRole, appliedDepartment, token]);

  useEffect(() => { refresh().catch((reason) => setError(reason.message)); }, [refresh]);

  async function startExport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setMessage("导出任务进行中");
    try {
      const exportDepartment = appliedRole === "admin" && appliedDepartment === "all" ? null : appliedDepartment;
      const response = await fetch("/api/exports", { method: "POST", headers, body: JSON.stringify({ department: exportDepartment }) });
      if (response.status !== 202) throw new Error(`创建导出任务失败（HTTP ${response.status}）`);
      const created = await response.json();
      let current: ExportJob;
      do {
        await new Promise((resolve) => setTimeout(resolve, 100));
        const statusResponse = await fetch(`/api/exports/${created.job_id}`, { headers });
        if (!statusResponse.ok) throw new Error("查询导出任务失败");
        current = await statusResponse.json();
        setJob(current);
      } while (["queued", "running"].includes(current!.status));
      if (current!.status !== "succeeded") throw new Error(current!.status === "failed" ? "导出任务失败" : "导出接口未进入异步任务终态");
      setMessage(`导出完成：${current!.row_count?.toLocaleString()} 行`);
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "导出失败");
      setMessage("导出未完成");
    } finally {
      setBusy(false);
    }
  }

  async function downloadCsv() {
    if (!job?.download_url) return;
    const response = await fetch(job.download_url, { headers });
    if (!response.ok) { setError("下载失败"); return; }
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = job.filename;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  const progress = job?.status === "succeeded" ? 100 : job?.status === "running" ? 65 : busy ? 20 : 0;

  return <>
    <header className="topbar"><div className="brand"><span className="brand-mark" aria-hidden="true">N</span><div><strong>Northwind</strong><span>REPORT OPERATIONS</span></div></div><span className="architecture">分层服务 · SQLite 可恢复队列</span></header>
    <main>
      <section className="hero" aria-labelledby="page-title"><p className="eyebrow">LEGACY MODERNIZATION / 09887</p><h1 id="page-title">报表迁移工作台</h1><p>保留旧 API 与 250 条历史记录，将权限和导出迁移到可独立验证的服务层。</p></section>
      <section className="panel" aria-labelledby="export-title">
        <div className="section-heading"><div><p className="eyebrow">ASYNC EXPORT</p><h2 id="export-title">创建报表导出</h2></div><span className={`status-badge ${busy ? "working" : ""}`}>{busy ? "处理中" : "队列就绪"}</span></div>
        <form action="/api/exports" method="post" onSubmit={startExport} className="controls" aria-label="导出设置">
          <div className="field"><label htmlFor="role">演示角色</label><select id="role" name="role" value={role} onChange={(e) => setRole(e.target.value)}><option value="sales">销售部门用户</option><option value="admin">全局管理员</option></select></div>
          <div className="field"><label htmlFor="department">数据范围</label><select id="department" name="department" value={department} onChange={(e) => setDepartment(e.target.value)}><option value="sales">sales</option><option value="support">support</option><option value="finance">finance</option>{role === "admin" && <option value="all">全部部门</option>}</select></div>
          <button type="button" className="secondary" onClick={() => { setAppliedRole(role); setAppliedDepartment(department); }}>应用查询范围</button>
          <button type="submit" className="primary" disabled={busy}>导出报表</button>
        </form>
        <div className="progress-block"><div><label htmlFor="export-progress">任务进度</label><span>{job ? `${job.status} · ${job.job_id.slice(0, 8)}` : "尚未创建任务"}</span></div><progress id="export-progress" max="100" value={progress} /><p role="status" aria-live="polite">{message}</p>{error && <p role="alert" className="error">{error}</p>}{job?.download_url && <button type="button" className="download" onClick={downloadCsv}>下载 CSV</button>}</div>
      </section>
      <section className="panel" aria-labelledby="summary-title"><div className="section-heading"><div><p className="eyebrow">COMPATIBLE API</p><h2 id="summary-title">部门订单汇总</h2></div><span className="record-count">{rows.reduce((sum, row) => sum + row.order_count, 0).toLocaleString()} 笔订单</span></div><div className="table-wrapper" role="region" aria-labelledby="summary-title" tabIndex={0}><table><thead><tr><th scope="col">部门</th><th scope="col">订单数</th><th scope="col">销售金额</th><th scope="col">商品件数</th></tr></thead><tbody>{rows.map((row) => <tr key={row.department}><th scope="row">{row.department}</th><td>{row.order_count.toLocaleString()}</td><td>{money(row.gross_cents)}</td><td>{row.units.toLocaleString()}</td></tr>)}</tbody></table></div></section>
      <section className="panel" aria-labelledby="history-title"><div className="section-heading"><div><p className="eyebrow">MIGRATED HISTORY</p><h2 id="history-title">最近导出记录</h2></div><span className="record-count">历史记录可回查</span></div><div className="table-wrapper" role="region" aria-labelledby="history-title" tabIndex={0}><table><thead><tr><th scope="col">文件</th><th scope="col">状态</th><th scope="col">数据行</th><th scope="col">创建时间</th></tr></thead><tbody>{history.map((item) => <tr key={item.job_id}><th scope="row">{item.filename}</th><td><span className={`job-status ${item.status}`}>{item.status}</span></td><td>{item.row_count?.toLocaleString() ?? "—"}</td><td>{item.created_at.slice(0, 10)}</td></tr>)}</tbody></table></div></section>
    </main>
    <footer>所有订单、用户与导出记录均为固定规则生成的合成数据 · 无外部账号或云服务依赖</footer>
  </>;
}
