export type ScanStatus = "pending" | "running" | "completed" | "failed";
export type Severity = "critical" | "warning" | "info";

export type Category =
  | "broken_links"
  | "seo"
  | "performance"
  | "accessibility"
  | "security"
  | "html_validity"
  | "mobile"
  | "content_quality";

export const CATEGORY_LABELS: Record<Category | string, string> = {
  broken_links: "Broken Links",
  seo: "SEO",
  performance: "Performance",
  accessibility: "Accessibility",
  security: "Security",
  html_validity: "HTML/CSS",
  mobile: "Mobile",
  content_quality: "Content Quality",
};

export const CATEGORY_ICONS: Record<Category | string, string> = {
  broken_links: "🔗",
  seo: "🔍",
  performance: "⚡",
  accessibility: "♿",
  security: "🔒",
  html_validity: "📝",
  mobile: "📱",
  content_quality: "✍️",
};

export interface Scan {
  id: string;
  url: string;
  status: ScanStatus;
  progress: number;
  pages_crawled: number;
  max_pages: number;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  error_message: string | null;
  summary: ScanSummary | null;
}

export interface ScanSummary {
  overall_score: number;
  headline: string;
  top_priorities: string[];
  strengths: string[];
  estimated_fix_time: string;
  executive_summary: string;
  total_issues: number;
  pages_crawled: number;
  critical: number;
  warning: number;
  info: number;
  by_category: Record<string, number>;
}

export interface Issue {
  id: string;
  scan_id: string;
  page_url: string;
  category: string;
  severity: Severity;
  title: string;
  description: string;
  element: string | null;
  fix_suggestion: string;
  ai_suggestion: string | null;
}

export interface Page {
  id: string;
  url: string;
  status_code: number | null;
  title: string | null;
  depth: number;
  response_time_ms: number | null;
  word_count: number | null;
}

export interface Schedule {
  id: string;
  url: string;
  frequency: "daily" | "weekly" | "monthly";
  is_active: boolean;
  max_pages: number;
  max_depth: number;
  created_at: string;
  last_run: string | null;
  next_run: string | null;
  notify_email: string | null;
  notify_slack: string | null;
}

export interface DiffResult {
  scan_a_id: string;
  scan_b_id: string;
  new_issues: Issue[];
  resolved_issues: Issue[];
  persisting_issues: Issue[];
  summary_a: ScanSummary | null;
  summary_b: ScanSummary | null;
}
