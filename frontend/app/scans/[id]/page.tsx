"use client";
import { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { getScan, getIssues, getPages, exportPDF } from "@/lib/api";
import ScanProgress from "@/components/ScanProgress";
import ScoreGauge from "@/components/ScoreGauge";
import IssueCard from "@/components/IssueCard";
import CategoryChart from "@/components/CategoryChart";
import SeverityBadge from "@/components/SeverityBadge";
import { Download, RefreshCw, ChevronLeft, Globe } from "lucide-react";
import { formatDistanceToNow } from "date-fns";
import { clsx } from "clsx";
import { CATEGORY_LABELS } from "@/lib/types";
import type { Severity, Category } from "@/lib/types";

const SEVERITIES: Severity[] = ["critical", "warning", "info"];

export default function ScanDetailPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [filterSeverity, setFilterSeverity] = useState<Severity | "all">("all");
  const [filterCategory, setFilterCategory] = useState<Category | "all">("all");
  const [tab, setTab] = useState<"issues" | "pages" | "summary">("issues");
  const [exporting, setExporting] = useState(false);

  const { data: scan, refetch: refetchScan } = useQuery({
    queryKey: ["scan", id],
    queryFn: () => getScan(id),
    refetchInterval: (query) => {
      const s = query.state.data;
      return s?.status === "running" || s?.status === "pending" ? 3000 : false;
    },
  });

  const { data: issues } = useQuery({
    queryKey: ["issues", id],
    queryFn: () => getIssues(id, { limit: 500 }),
    enabled: scan?.status === "completed",
  });

  const { data: pages } = useQuery({
    queryKey: ["pages", id],
    queryFn: () => getPages(id, { limit: 500 }),
    enabled: tab === "pages" && scan?.status === "completed",
  });

  const handleExport = async () => {
    setExporting(true);
    try {
      await exportPDF(id);
    } finally {
      setExporting(false);
    }
  };

  if (!scan) {
    return (
      <div className="max-w-5xl mx-auto px-4 py-12 text-center text-slate-400">
        <div className="w-8 h-8 border-2 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto mb-4" />
        Loading scan...
      </div>
    );
  }

  // ── In progress view ──────────────────────────────────────────────────────
  if (scan.status === "pending" || scan.status === "running") {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16 text-center">
        <ScanProgress scanId={id} onComplete={() => refetchScan()} />
        <div className="w-16 h-16 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto mb-6" />
        <h2 className="text-xl font-bold text-white mb-2">Auditing {scan.url}</h2>
        <p className="text-slate-400 mb-6">
          {scan.status === "pending" ? "Waiting to start..." : `${scan.progress}% complete — ${scan.pages_crawled} pages crawled`}
        </p>
        {scan.status === "running" && (
          <div className="w-full bg-slate-700 rounded-full h-2">
            <div
              className="bg-blue-500 h-2 rounded-full transition-all duration-500"
              style={{ width: `${scan.progress}%` }}
            />
          </div>
        )}
      </div>
    );
  }

  // ── Failed view ───────────────────────────────────────────────────────────
  if (scan.status === "failed") {
    return (
      <div className="max-w-2xl mx-auto px-4 py-16 text-center">
        <div className="text-red-400 text-5xl mb-4">✗</div>
        <h2 className="text-xl font-bold text-white mb-2">Scan Failed</h2>
        <p className="text-slate-400 mb-2">{scan.url}</p>
        <p className="text-red-400 text-sm mb-6">{scan.error_message}</p>
        <button onClick={() => router.push("/")} className="btn-primary">Try Again</button>
      </div>
    );
  }

  // ── Completed view ────────────────────────────────────────────────────────
  const summary = scan.summary!;
  const filteredIssues = (issues || []).filter((i) => {
    if (filterSeverity !== "all" && i.severity !== filterSeverity) return false;
    if (filterCategory !== "all" && i.category !== filterCategory) return false;
    return true;
  });

  const categories = Object.keys(summary.by_category || {}) as Category[];

  return (
    <div className="max-w-5xl mx-auto px-4 py-8">
      {/* Back + header */}
      <div className="flex items-center gap-3 mb-6">
        <button onClick={() => router.push("/scans")} className="btn-ghost text-sm flex items-center gap-1">
          <ChevronLeft className="w-4 h-4" /> Back
        </button>
        <Globe className="w-4 h-4 text-slate-400" />
        <span className="text-slate-400 text-sm truncate">{scan.url}</span>
        <span className="ml-auto text-slate-500 text-xs">
          {formatDistanceToNow(new Date(scan.created_at), { addSuffix: true })}
        </span>
        <button
          onClick={handleExport}
          disabled={exporting}
          className="btn-primary text-sm flex items-center gap-2"
        >
          {exporting ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
          Export PDF
        </button>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
        <div className="card flex items-center gap-4 col-span-2 md:col-span-1">
          <ScoreGauge score={summary.overall_score} />
          <div>
            <p className="text-xs text-slate-400">Overall Score</p>
            <p className="text-white text-sm font-medium mt-1">{summary.headline}</p>
          </div>
        </div>
        {[
          { label: "Critical", count: summary.critical, cls: "text-red-400" },
          { label: "Warnings", count: summary.warning, cls: "text-amber-400" },
          { label: "Info", count: summary.info, cls: "text-blue-400" },
        ].map((s) => (
          <div key={s.label} className="card text-center">
            <div className={`text-4xl font-bold ${s.cls}`}>{s.count}</div>
            <div className="text-slate-400 text-sm mt-1">{s.label}</div>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex gap-1 border-b border-slate-700 mb-6">
        {(["issues", "pages", "summary"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={clsx("px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors capitalize", {
              "border-blue-500 text-white": tab === t,
              "border-transparent text-slate-400 hover:text-white": tab !== t,
            })}
          >
            {t}
            {t === "issues" && ` (${summary.total_issues})`}
            {t === "pages" && ` (${scan.pages_crawled})`}
          </button>
        ))}
      </div>

      {/* Issues tab */}
      {tab === "issues" && (
        <>
          {/* Filters */}
          <div className="flex flex-wrap gap-2 mb-4">
            <button
              onClick={() => setFilterSeverity("all")}
              className={clsx("btn-ghost text-sm", { "bg-slate-700 text-white": filterSeverity === "all" })}
            >
              All
            </button>
            {SEVERITIES.map((s) => (
              <button
                key={s}
                onClick={() => setFilterSeverity(filterSeverity === s ? "all" : s)}
                className={clsx("btn-ghost text-sm", { "bg-slate-700": filterSeverity === s })}
              >
                <SeverityBadge severity={s} />
              </button>
            ))}
            <div className="w-px bg-slate-700" />
            {categories.map((cat) => (
              <button
                key={cat}
                onClick={() => setFilterCategory(filterCategory === cat ? "all" : cat)}
                className={clsx("btn-ghost text-sm", { "bg-slate-700 text-white": filterCategory === cat })}
              >
                {CATEGORY_LABELS[cat] || cat}
              </button>
            ))}
          </div>

          <p className="text-slate-500 text-xs mb-3">{filteredIssues.length} issue{filteredIssues.length !== 1 ? "s" : ""} shown</p>

          <div className="space-y-2">
            {filteredIssues.length === 0 && (
              <div className="card text-center text-slate-400 py-8">No issues match the selected filters.</div>
            )}
            {filteredIssues.map((issue) => (
              <IssueCard key={issue.id} issue={issue} />
            ))}
          </div>
        </>
      )}

      {/* Pages tab */}
      {tab === "pages" && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-slate-400 border-b border-slate-700">
                <th className="pb-2 pr-4">URL</th>
                <th className="pb-2 pr-4">Status</th>
                <th className="pb-2 pr-4">Title</th>
                <th className="pb-2 pr-4">TTFB</th>
                <th className="pb-2">Words</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {(pages || []).map((p) => (
                <tr key={p.id} className="hover:bg-slate-800/30">
                  <td className="py-2 pr-4 max-w-xs">
                    <a href={p.url} target="_blank" rel="noreferrer" className="text-blue-400 hover:underline truncate block">
                      {p.url}
                    </a>
                  </td>
                  <td className="py-2 pr-4">
                    <span className={clsx("font-mono text-xs", {
                      "text-green-400": (p.status_code || 0) < 300,
                      "text-amber-400": (p.status_code || 0) >= 300 && (p.status_code || 0) < 400,
                      "text-red-400": (p.status_code || 0) >= 400,
                    })}>
                      {p.status_code || "—"}
                    </span>
                  </td>
                  <td className="py-2 pr-4 text-slate-300 max-w-[200px] truncate">{p.title || "—"}</td>
                  <td className="py-2 pr-4 text-slate-400">
                    {p.response_time_ms != null ? `${p.response_time_ms.toFixed(0)}ms` : "—"}
                  </td>
                  <td className="py-2 text-slate-400">{p.word_count ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Summary tab */}
      {tab === "summary" && (
        <div className="space-y-6">
          {summary.executive_summary && (
            <div className="card">
              <h3 className="text-white font-semibold mb-3">Executive Summary</h3>
              <p className="text-slate-300 text-sm leading-relaxed whitespace-pre-line">
                {summary.executive_summary}
              </p>
            </div>
          )}

          {summary.top_priorities?.length > 0 && (
            <div className="card">
              <h3 className="text-white font-semibold mb-3">Top Priorities</h3>
              <ol className="space-y-2">
                {summary.top_priorities.map((p, i) => (
                  <li key={i} className="flex gap-2 text-sm text-slate-300">
                    <span className="text-blue-400 font-bold shrink-0">{i + 1}.</span>
                    {p}
                  </li>
                ))}
              </ol>
            </div>
          )}

          {summary.strengths?.length > 0 && (
            <div className="card">
              <h3 className="text-white font-semibold mb-3">Strengths</h3>
              <ul className="space-y-2">
                {summary.strengths.map((s, i) => (
                  <li key={i} className="flex gap-2 text-sm text-slate-300">
                    <span className="text-green-400">✓</span>
                    {s}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="card">
            <h3 className="text-white font-semibold mb-4">Issues by Category</h3>
            <CategoryChart data={summary.by_category} />
          </div>

          <div className="card">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 text-sm">Estimated fix time</span>
              <span className="text-white font-semibold">{summary.estimated_fix_time}</span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
