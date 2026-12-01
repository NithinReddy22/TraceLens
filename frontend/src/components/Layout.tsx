import React from "react";
import { NavLink } from "react-router-dom";
import {
  Activity,
  BarChart3,
  Database,
  FileCode2,
  FlaskConical,
  GitCompare,
  Play,
  Settings,
  Terminal,
} from "lucide-react";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: BarChart3 },
  { to: "/playground", label: "Playground", icon: Play },
  { to: "/prompts", label: "Prompts", icon: FileCode2 },
  { to: "/datasets", label: "Datasets", icon: Database },
  { to: "/evaluations", label: "Evaluations", icon: FlaskConical },
  { to: "/compare", label: "Compare", icon: GitCompare },
  { to: "/traces", label: "Trace Explorer", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen bg-[#0b0d12] text-slate-100">
      <aside className="flex w-60 shrink-0 flex-col border-r border-[#1f2433] bg-[#0e1118]">
        <div className="flex items-center gap-2.5 border-b border-[#1f2433] px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <Terminal className="h-4 w-4" />
          </div>
          <div>
            <div className="text-sm font-semibold tracking-tight">TraceLens</div>
            <div className="text-[11px] text-slate-400">LLM Eval &amp; Observability</div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  isActive
                    ? "bg-[#1a1f2e] text-slate-100"
                    : "text-slate-400 hover:bg-[#141824] hover:text-slate-200"
                }`
              }
            >
              <Icon className="h-4 w-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-[#1f2433] p-3 text-xs text-slate-500">
          <div>Single-user workspace</div>
          <div className="mt-0.5 text-[11px] text-slate-600">Simulated &amp; live data labelled</div>
        </div>
      </aside>

      <main className="min-w-0 flex-1 overflow-y-auto p-6 lg:p-8">{children}</main>
    </div>
  );
}
