"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation } from "@tanstack/react-query";
import { createScan } from "@/lib/api";
import { Globe, Zap, Shield, Search, Smartphone, FileCode } from "lucide-react";

const FEATURES = [
  { icon: <Search className="w-5 h-5" />, label: "SEO Analysis" },
  { icon: <Zap className="w-5 h-5" />, label: "Performance" },
  { icon: <Shield className="w-5 h-5" />, label: "Security" },
  { icon: <Globe className="w-5 h-5" />, label: "Broken Links" },
  { icon: <Smartphone className="w-5 h-5" />, label: "Mobile" },
  { icon: <FileCode className="w-5 h-5" />, label: "Accessibility" },
];

export default function HomePage() {
  const router = useRouter();
  const [url, setUrl] = useState("");
  const [maxPages, setMaxPages] = useState(30);
  const [maxDepth, setMaxDepth] = useState(3);
  const [usePlaywright, setUsePlaywright] = useState(false);
  const [notifyEmail, setNotifyEmail] = useState("");
  const [showAdvanced, setShowAdvanced] = useState(false);

  const { mutate, isPending, error } = useMutation({
    mutationFn: createScan,
    onSuccess: (scan) => router.push(`/scans/${scan.id}`),
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;
    const target = url.startsWith("http") ? url : `https://${url}`;
    mutate({
      url: target,
      max_pages: maxPages,
      max_depth: maxDepth,
      use_playwright: usePlaywright,
      notify_email: notifyEmail || undefined,
    });
  }

  return (
    <div className="flex flex-col items-center justify-center min-h-[90vh] px-4 py-16">
      {/* Hero */}
      <div className="text-center mb-12 max-w-2xl">
        <div className="inline-flex items-center gap-2 bg-blue-900/30 border border-blue-800 rounded-full px-4 py-1.5 text-blue-400 text-sm font-medium mb-6">
          <Zap className="w-4 h-4" /> AI-Powered Website Auditor
        </div>
        <h1 className="text-5xl font-bold text-white mb-4 leading-tight">
          Audit any website in seconds
        </h1>
        <p className="text-slate-400 text-lg">
          Scan for SEO issues, broken links, performance problems, accessibility
          gaps, security vulnerabilities, and more — with AI-generated fix suggestions.
        </p>
      </div>

      {/* Scan form */}
      <div className="w-full max-w-2xl">
        <form onSubmit={handleSubmit} className="card">
          <div className="flex gap-3">
            <div className="flex-1 flex items-center gap-2 bg-slate-900 border border-slate-600 rounded-lg px-4 focus-within:border-blue-500 transition-colors">
              <Globe className="w-5 h-5 text-slate-500 shrink-0" />
              <input
                type="text"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://yourwebsite.com"
                className="flex-1 bg-transparent py-3 text-white placeholder-slate-500 outline-none"
                autoFocus
              />
            </div>
            <button
              type="submit"
              disabled={isPending || !url.trim()}
              className="btn-primary disabled:opacity-50 disabled:cursor-not-allowed min-w-[120px]"
            >
              {isPending ? (
                <span className="flex items-center gap-2">
                  <span className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  Starting...
                </span>
              ) : (
                "Scan Now"
              )}
            </button>
          </div>

          {/* Advanced options toggle */}
          <button
            type="button"
            onClick={() => setShowAdvanced(!showAdvanced)}
            className="mt-3 text-sm text-slate-400 hover:text-slate-300 transition-colors"
          >
            {showAdvanced ? "▲ Hide" : "▼ Show"} advanced options
          </button>

          {showAdvanced && (
            <div className="mt-4 grid grid-cols-2 gap-4 border-t border-slate-700 pt-4">
              <div>
                <label className="block text-xs text-slate-400 mb-1">Max pages</label>
                <input
                  type="number"
                  value={maxPages}
                  onChange={(e) => setMaxPages(Number(e.target.value))}
                  min={1}
                  max={500}
                  className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Max depth</label>
                <input
                  type="number"
                  value={maxDepth}
                  onChange={(e) => setMaxDepth(Number(e.target.value))}
                  min={1}
                  max={10}
                  className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Email notification</label>
                <input
                  type="email"
                  value={notifyEmail}
                  onChange={(e) => setNotifyEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
                />
              </div>
              <div className="flex items-center gap-3 pt-5">
                <input
                  type="checkbox"
                  id="playwright"
                  checked={usePlaywright}
                  onChange={(e) => setUsePlaywright(e.target.checked)}
                  className="w-4 h-4 accent-blue-500"
                />
                <label htmlFor="playwright" className="text-sm text-slate-300">
                  Render JS (Playwright)
                </label>
              </div>
            </div>
          )}
        </form>

        {error && (
          <p className="mt-3 text-red-400 text-sm text-center">
            {(error as any)?.response?.data?.detail || "Failed to start scan. Check the URL and try again."}
          </p>
        )}
      </div>

      {/* Feature badges */}
      <div className="flex flex-wrap justify-center gap-3 mt-12">
        {FEATURES.map((f) => (
          <div
            key={f.label}
            className="flex items-center gap-2 bg-slate-800/50 border border-slate-700 rounded-full px-4 py-2 text-slate-400 text-sm"
          >
            {f.icon}
            {f.label}
          </div>
        ))}
      </div>
    </div>
  );
}
