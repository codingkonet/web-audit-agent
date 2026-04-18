import axios from "axios";
import type { Scan, Issue, Page, Schedule, DiffResult } from "./types";

const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const api = axios.create({ baseURL: BASE });

// ── Scans ──────────────────────────────────────────────────────────────────────

export const createScan = (data: {
  url: string;
  max_pages?: number;
  max_depth?: number;
  use_playwright?: boolean;
  respect_robots_txt?: boolean;
  notify_email?: string;
  notify_slack?: string;
}) => api.post<Scan>("/api/scans", data).then((r) => r.data);

export const listScans = (skip = 0, limit = 20) =>
  api.get<Scan[]>("/api/scans", { params: { skip, limit } }).then((r) => r.data);

export const getScan = (id: string) =>
  api.get<Scan>(`/api/scans/${id}`).then((r) => r.data);

export const deleteScan = (id: string) =>
  api.delete(`/api/scans/${id}`);

// ── Issues ─────────────────────────────────────────────────────────────────────

export const getIssues = (
  scanId: string,
  params?: { category?: string; severity?: string; skip?: number; limit?: number }
) => api.get<Issue[]>(`/api/scans/${scanId}/issues`, { params }).then((r) => r.data);

// ── Pages ──────────────────────────────────────────────────────────────────────

export const getPages = (scanId: string, params?: { skip?: number; limit?: number }) =>
  api.get<Page[]>(`/api/scans/${scanId}/pages`, { params }).then((r) => r.data);

// ── Report & Export ────────────────────────────────────────────────────────────

export const getReport = (scanId: string) =>
  api.get(`/api/scans/${scanId}/report`).then((r) => r.data);

export const exportPDF = async (scanId: string) => {
  const resp = await api.post(`/api/scans/${scanId}/export`, null, {
    responseType: "blob",
  });
  const url = URL.createObjectURL(resp.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = `audit-${scanId}.pdf`;
  a.click();
  URL.revokeObjectURL(url);
};

// ── Diff ───────────────────────────────────────────────────────────────────────

export const diffScans = (idA: string, idB: string) =>
  api.get<DiffResult>(`/api/scans/${idA}/diff/${idB}`).then((r) => r.data);

// ── Schedules ──────────────────────────────────────────────────────────────────

export const createSchedule = (data: {
  url: string;
  frequency: string;
  max_pages?: number;
  max_depth?: number;
  use_playwright?: boolean;
  notify_email?: string;
  notify_slack?: string;
}) => api.post<Schedule>("/api/schedules", data).then((r) => r.data);

export const listSchedules = () =>
  api.get<Schedule[]>("/api/schedules").then((r) => r.data);

export const updateSchedule = (
  id: string,
  data: Partial<{ is_active: boolean; frequency: string; notify_email: string }>
) => api.patch<Schedule>(`/api/schedules/${id}`, null, { params: data }).then((r) => r.data);

export const deleteSchedule = (id: string) =>
  api.delete(`/api/schedules/${id}`);
