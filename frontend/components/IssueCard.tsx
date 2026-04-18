"use client";
import { useState } from "react";
import { ChevronDown, ChevronRight, Sparkles } from "lucide-react";
import SeverityBadge from "./SeverityBadge";
import { CATEGORY_ICONS } from "@/lib/types";
import type { Issue } from "@/lib/types";
import { clsx } from "clsx";

export default function IssueCard({ issue }: { issue: Issue }) {
  const [open, setOpen] = useState(false);

  return (
    <div className="border border-slate-700 rounded-lg overflow-hidden">
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-start gap-3 px-4 py-3 text-left hover:bg-slate-700/30 transition-colors"
      >
        <span className="mt-0.5">{CATEGORY_ICONS[issue.category] || "🔍"}</span>
        <div className="flex-1 min-w-0">
          <p className="text-sm text-white font-medium leading-snug">{issue.title}</p>
          <p className="text-xs text-slate-400 mt-0.5 truncate">{issue.page_url}</p>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <SeverityBadge severity={issue.severity} />
          {open ? (
            <ChevronDown className="w-4 h-4 text-slate-500" />
          ) : (
            <ChevronRight className="w-4 h-4 text-slate-500" />
          )}
        </div>
      </button>

      {open && (
        <div className="px-4 pb-4 border-t border-slate-700 pt-3 space-y-3 bg-slate-800/50">
          <p className="text-sm text-slate-300">{issue.description}</p>

          {issue.element && (
            <pre className="text-xs bg-slate-900 border border-slate-700 rounded p-2 overflow-x-auto text-slate-400 whitespace-pre-wrap break-all">
              {issue.element}
            </pre>
          )}

          {/* AI Suggestion */}
          {issue.ai_suggestion && (
            <div className="flex gap-2 bg-blue-950/50 border border-blue-900 rounded-lg p-3">
              <Sparkles className="w-4 h-4 text-blue-400 shrink-0 mt-0.5" />
              <div>
                <p className="text-xs text-blue-400 font-semibold mb-1">AI Suggestion</p>
                <p className="text-sm text-blue-100">{issue.ai_suggestion}</p>
              </div>
            </div>
          )}

          {/* Standard fix */}
          {issue.fix_suggestion && !issue.ai_suggestion && (
            <div className="flex gap-2 bg-slate-900 border border-slate-700 rounded-lg p-3">
              <span className="text-green-400 text-sm shrink-0">→</span>
              <p className="text-sm text-slate-300">{issue.fix_suggestion}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
