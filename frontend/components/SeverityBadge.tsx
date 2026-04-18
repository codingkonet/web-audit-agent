import { clsx } from "clsx";
import type { Severity } from "@/lib/types";

export default function SeverityBadge({ severity }: { severity: Severity }) {
  return (
    <span
      className={clsx("text-xs font-bold uppercase px-2 py-0.5 rounded-full border", {
        "badge-critical": severity === "critical",
        "badge-warning": severity === "warning",
        "badge-info": severity === "info",
      })}
    >
      {severity}
    </span>
  );
}
