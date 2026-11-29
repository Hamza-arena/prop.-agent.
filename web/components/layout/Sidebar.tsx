"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Building2,
  Calculator,
  Compass,
  FileSearch,
  LayoutDashboard,
  MessageSquareText,
  Scale,
  Settings,
  ShieldAlert,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/discover", label: "Property Discovery", icon: Compass },
  { href: "/assistant", label: "AI Research", icon: MessageSquareText },
  { href: "/compare", label: "Compare", icon: Scale },
  { href: "/simulator", label: "Investment", icon: Calculator },
  { href: "/documents", label: "Document Review", icon: FileSearch },
  { href: "/admin", label: "Admin", icon: ShieldAlert },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function Sidebar() {
  const pathname = usePathname();

  return (
    <aside className="hidden md:flex md:w-64 md:flex-col bg-navy text-white min-h-screen shrink-0">
      <div className="flex items-center gap-2.5 px-6 py-5 border-b border-white/10">
        <Building2 className="h-6 w-6 text-emerald-400" />
        <div>
          <p className="font-semibold tracking-tight text-base">PropAgent AI</p>
          <p className="text-xs text-slate-300">Lahore Research</p>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1" aria-label="Main navigation">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-emerald-400 ${
                active
                  ? "bg-navy-light text-white border-l-4 border-emerald-400"
                  : "text-slate-200 hover:bg-navy-light/60 hover:text-white"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-white/10 text-xs text-slate-300">
        Decision-support tool only. Not legal or brokerage advice.
      </div>
    </aside>
  );
}
