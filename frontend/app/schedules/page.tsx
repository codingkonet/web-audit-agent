"use client";
import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listSchedules, createSchedule, updateSchedule, deleteSchedule } from "@/lib/api";
import { formatDistanceToNow, format } from "date-fns";
import { Plus, Trash2, Pause, Play, Calendar } from "lucide-react";
import { clsx } from "clsx";

export default function SchedulesPage() {
  const qc = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [url, setUrl] = useState("");
  const [frequency, setFrequency] = useState("weekly");
  const [maxPages, setMaxPages] = useState(30);
  const [notifyEmail, setNotifyEmail] = useState("");

  const { data: schedules } = useQuery({
    queryKey: ["schedules"],
    queryFn: listSchedules,
  });

  const { mutate: create, isPending } = useMutation({
    mutationFn: createSchedule,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["schedules"] });
      setShowForm(false);
      setUrl("");
    },
  });

  const { mutate: remove } = useMutation({
    mutationFn: deleteSchedule,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["schedules"] }),
  });

  const { mutate: toggle } = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      updateSchedule(id, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["schedules"] }),
  });

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-white">Scheduled Scans</h1>
          <p className="text-slate-400 text-sm mt-1">Automatically audit websites on a recurring schedule.</p>
        </div>
        <button onClick={() => setShowForm(!showForm)} className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" /> New Schedule
        </button>
      </div>

      {/* Create form */}
      {showForm && (
        <div className="card mb-6 border-blue-800">
          <h3 className="text-white font-semibold mb-4">New Schedule</h3>
          <div className="grid grid-cols-2 gap-4">
            <div className="col-span-2">
              <label className="block text-xs text-slate-400 mb-1">Website URL</label>
              <input
                type="text"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="https://example.com"
                className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
              />
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Frequency</label>
              <select
                value={frequency}
                onChange={(e) => setFrequency(e.target.value)}
                className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
              </select>
            </div>
            <div>
              <label className="block text-xs text-slate-400 mb-1">Max pages</label>
              <input
                type="number"
                value={maxPages}
                onChange={(e) => setMaxPages(Number(e.target.value))}
                min={1}
                max={200}
                className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
              />
            </div>
            <div className="col-span-2">
              <label className="block text-xs text-slate-400 mb-1">Email notifications (optional)</label>
              <input
                type="email"
                value={notifyEmail}
                onChange={(e) => setNotifyEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full bg-slate-900 border border-slate-600 rounded-lg px-3 py-2 text-white text-sm"
              />
            </div>
          </div>
          <div className="flex gap-3 mt-4">
            <button
              onClick={() => create({ url, frequency, max_pages: maxPages, notify_email: notifyEmail || undefined })}
              disabled={isPending || !url.trim()}
              className="btn-primary text-sm disabled:opacity-50"
            >
              {isPending ? "Creating..." : "Create Schedule"}
            </button>
            <button onClick={() => setShowForm(false)} className="btn-ghost text-sm">Cancel</button>
          </div>
        </div>
      )}

      {/* Schedule list */}
      {!schedules?.length ? (
        <div className="card text-center py-12 text-slate-400">
          <Calendar className="w-10 h-10 mx-auto mb-3 text-slate-600" />
          <p>No schedules yet. Create one to automate recurring audits.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {schedules.map((sched) => (
            <div key={sched.id} className={clsx("card flex items-center gap-4", { "opacity-60": !sched.is_active })}>
              <div className={clsx("w-3 h-3 rounded-full shrink-0", sched.is_active ? "bg-green-500" : "bg-slate-600")} />

              <div className="flex-1 min-w-0">
                <p className="text-white font-medium truncate">{sched.url}</p>
                <p className="text-xs text-slate-400 mt-0.5">
                  <span className="capitalize font-semibold text-slate-300">{sched.frequency}</span>
                  {sched.last_run && <> · Last run {formatDistanceToNow(new Date(sched.last_run), { addSuffix: true })}</>}
                  {sched.next_run && <> · Next: {format(new Date(sched.next_run), "MMM d, HH:mm")}</>}
                  {sched.notify_email && <> · 📧 {sched.notify_email}</>}
                </p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  onClick={() => toggle({ id: sched.id, is_active: !sched.is_active })}
                  className="btn-ghost text-sm flex items-center gap-1"
                  title={sched.is_active ? "Pause" : "Resume"}
                >
                  {sched.is_active ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                </button>
                <button
                  onClick={() => remove(sched.id)}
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
