"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Globe, List, Calendar } from "lucide-react";
import { clsx } from "clsx";

const NAV = [
  { href: "/", label: "New Scan", icon: <Globe className="w-4 h-4" /> },
  { href: "/scans", label: "History", icon: <List className="w-4 h-4" /> },
  { href: "/schedules", label: "Schedules", icon: <Calendar className="w-4 h-4" /> },
];

export default function Navbar() {
  const path = usePathname();
  return (
    <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur sticky top-0 z-40">
      <div className="max-w-7xl mx-auto px-4 flex items-center justify-between h-14">
        <Link href="/" className="flex items-center gap-2 font-bold text-white">
          <span className="text-blue-400">⚡</span> WebAudit
        </Link>
        <nav className="flex items-center gap-1">
          {NAV.map((n) => (
            <Link
              key={n.href}
              href={n.href}
              className={clsx(
                "flex items-center gap-2 px-3 py-1.5 rounded-lg text-sm transition-colors",
                path === n.href
                  ? "bg-slate-800 text-white"
                  : "text-slate-400 hover:text-white hover:bg-slate-800"
              )}
            >
              {n.icon}
              {n.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
