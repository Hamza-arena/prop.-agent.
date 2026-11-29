"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Calculator,
  Compass,
  LayoutDashboard,
  MessageSquareText,
  Scale,
} from "lucide-react";

const MOBILE_ITEMS = [
  { href: "/", label: "Home", icon: LayoutDashboard },
  { href: "/discover", label: "Discover", icon: Compass },
  { href: "/assistant", label: "Research", icon: MessageSquareText },
  { href: "/compare", label: "Compare", icon: Scale },
  { href: "/simulator", label: "Yield", icon: Calculator },
];

export function MobileNav() {
  const pathname = usePathname();
  return (
    <nav
      className="md:hidden fixed bottom-0 inset-x-0 bg-navy text-white border-t border-white/10 flex justify-around py-2 z-50"
      aria-label="Mobile navigation"
    >
      {MOBILE_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = pathname === item.href;
        return (
          <Link
            key={item.href}
            href={item.href}
            className={`flex flex-col items-center gap-0.5 text-[11px] px-2 py-1 rounded ${
              active ? "text-emerald-400 font-semibold" : "text-slate-300"
            }`}
          >
            <Icon className="h-4 w-4" />
            <span>{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
