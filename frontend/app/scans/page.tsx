"use client";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listScans, deleteScan } from "@/lib/api";
import Link from "next/link";
import { formatDistanceToNow } from "date-fns";
import { Trash2, ExternalLink, RefreshCw } from "lucide-react";
import ScoreGauge from "@/components/ScoreGauge";
import { clsx } from "clsx";
import type { Scan } from "@/lib/types";

function StatusPill({ status }: { status: Scan["status"] }) {
  return (
    <span className={clsx("text-xs font-semibold px-2 py-0.5 rounded-full", {
      "bg-yellow-900/40 text-yellow-400": status === "pending",
      "bg-blue-900/40 text-blue-400 animate-pulse": status === "running",
      "bg-green-900/40 text-green-400": status === "completed",
      "bg-red-900/40 text-red-400": status === "failed",
    })}>
      {status}
    </span>
  );
}

export default function ScansPage() {
  const qc = useQueryClient();
  const { data: scans, isLoading } = useQuery({
    queryKey: ["scans"],
    queryFn: () => listScans(0, 50),
    refetchInterval: (query) => {
      const scans = query.state.data as Scan[] | undefined;
      const hasActive = scans?.some((s) => s.status === "running" || s.status === "pending");
      return hasActive ? 3000 : false;
    },
  });

  const { mutate: remove } = useMutation({
    mutationFn: deleteScan,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["scans"] }),
  });

  if (isLoading) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-12">
        <div className="space-y-4">
          {[...Array(3)].map((_, i) => (
            <div key={i} className="card animate-pulse h-20 bg-slate-700" />
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="max-w-4xl mx-auto px-4 py-8">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-white">Scan History</h1>
        <Link href="/" className="btn-primary text-sm">+ New Scan</Link>
      </div>

      {!scans?.length ? (
        <div className="card text-center py-16 text-slate-400">
          <p className="text-lg">No scans yet.</p>
          <Link href="/" className="btn-primary mt-4 inline-block">Run your first scan</Link>
        </div>
      ) : (
        <div className="space-y-3">
          {scans.map((scan) => (
            <div key={scan.id} className="card flex items-center gap-4 hover:border-slate-600 transition-colors">
              {scan.status === "completed" && scan.summary ? (
                <ScoreGauge score={scan.summary.overall_score} size="sm" />
              ) : (
                <div className="w-16 h-16 rounded-full bg-slate-700 flex items-center justify-center">
                  {scan.status === "running" ? (
                    <RefreshCw className="w-6 h-6 text-blue-400 animate-spin" />
                  ) : (
                    <span className="text-slate-500 text-xl">—</span>
                  )}
                </div>
              )}

              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <p className="font-medium text-white truncate">{scan.url}</p>
                  <StatusPill status={scan.status} />
                </div>
                <p className="text-xs text-slate-400 mt-0.5">
                  {formatDistanceToNow(new Date(scan.created_at), { addSuffix: true })}
                  {scan.summary && (
                    <> · {scan.summary.total_issues} issues · {scan.pages_crawled} pages</>
                  )}
                  {scan.status === "running" && (
                    <> · {scan.progress}% ({scan.pages_crawled} pages crawled)</>
                  )}
                </p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <Link
                  href={`/scans/${scan.id}`}
                  className="btn-ghost text-sm flex items-center gap-1"
                >
                  <ExternalLink className="w-4 h-4" /> View
                </Link>
                <button
                  onClick={() => remove(scan.id)}
                  className="btn-ghost text-red-400 hover:text-red-300 hover:bg-red-900/20"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
