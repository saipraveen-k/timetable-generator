'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  BarChart3,
  BookOpen,
  Building2,
  CalendarCheck,
  CalendarCog,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  LayoutDashboard,
  Menu,
  Moon,
  Settings,
  ShieldAlert,
  Sun,
  Users,
  Layers,
  X,
} from 'lucide-react';
import { getStoredRole, setStoredRole, UserRole } from '@/lib/api';

const NAV_ITEMS = [
  { href: '/', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/academic-data', label: 'Academic Data', icon: Database },
  { href: '/imports', label: 'Import Center', icon: FileSpreadsheet },
  { href: '/faculty', label: 'Faculty', icon: Users },
  { href: '/subjects', label: 'Subjects & LTPC', icon: BookOpen },
  { href: '/sections', label: 'Sections & Groups', icon: Layers },
  { href: '/rooms', label: 'Rooms & Laboratories', icon: Building2 },
  { href: '/generate', label: 'Generate Timetable', icon: CalendarCog },
  { href: '/workspace', label: 'Timetable Workspace', icon: CalendarCheck },
  { href: '/workload', label: 'Faculty Workload', icon: BarChart3 },
  { href: '/validation', label: 'Validation Reports', icon: ShieldAlert },
  { href: '/published', label: 'Published Timetables', icon: CheckCircle2 },
  { href: '/settings', label: 'Settings', icon: Settings },
];

export default function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [dark, setDark] = useState(false);
  const [role, setRole] = useState<UserRole>('HOD_ADMIN');

  useEffect(() => {
    setRole(getStoredRole());
    const savedTheme = window.localStorage.getItem('tt_theme');
    if (savedTheme === 'dark') {
      setDark(true);
      document.documentElement.classList.add('dark');
    }
  }, []);

  const toggleDark = () => {
    const next = !dark;
    setDark(next);
    document.documentElement.classList.toggle('dark', next);
    window.localStorage.setItem('tt_theme', next ? 'dark' : 'light');
  };

  const handleRoleChange = (nextRole: UserRole) => {
    setRole(nextRole);
    setStoredRole(nextRole);
    window.dispatchEvent(new CustomEvent('tt-role-change', { detail: nextRole }));
  };

  const sidebarContent = (
    <div className="flex h-full flex-col bg-white dark:bg-slate-900 border-r border-slate-200 dark:border-slate-800">
      <div className="flex items-center justify-between px-4 py-4 border-b border-slate-200 dark:border-slate-800">
        <div>
          <div className="text-sm font-bold tracking-tight text-brand-700 dark:text-brand-500">
            Timetable Generator
          </div>
          <div className="text-[11px] text-slate-500 dark:text-slate-400">
            AIML • Aditya University
          </div>
        </div>
        <button
          onClick={() => setMobileOpen(false)}
          className="lg:hidden p-1 rounded hover:bg-slate-100 dark:hover:bg-slate-800"
          aria-label="Close navigation"
        >
          <X className="h-5 w-5" />
        </button>
      </div>
      <nav className="flex-1 overflow-y-auto px-2 py-3 space-y-1">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              onClick={() => setMobileOpen(false)}
              className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? 'bg-brand-50 text-brand-700 dark:bg-brand-700/20 dark:text-brand-500'
                  : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </Link>
          );
        })}
      </nav>
      <div className="p-3 border-t border-slate-200 dark:border-slate-800 text-xs text-slate-500 dark:text-slate-400">
        Engine: OR-Tools CP-SAT
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-slate-950">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-64 shrink-0">{sidebarContent}</aside>

      {/* Mobile sidebar overlay */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/50" onClick={() => setMobileOpen(false)} />
          <div className="relative w-64 max-w-[80vw] h-full z-10">{sidebarContent}</div>
        </div>
      )}

      {/* Main area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 h-14 bg-white/95 dark:bg-slate-900/95 backdrop-blur border-b border-slate-200 dark:border-slate-800 px-4 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-slate-200 dark:border-slate-700"
              aria-label="Open navigation"
            >
              <Menu className="h-4 w-4" />
            </button>
            <span className="text-sm font-semibold text-slate-700 dark:text-slate-200 truncate">
              {NAV_ITEMS.find((n) => n.href === pathname)?.label || 'Timetable Generator'}
            </span>
          </div>

          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400">
              <span>Role:</span>
              <select
                value={role}
                onChange={(e) => handleRoleChange(e.target.value as UserRole)}
                className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-800 px-2 py-1 text-xs font-medium text-slate-800 dark:text-slate-100"
              >
                <option value="HOD_ADMIN">HOD / Admin</option>
                <option value="COORDINATOR">Academic Coordinator</option>
                <option value="FACULTY">Faculty</option>
                <option value="PROCTOR">Proctor</option>
              </select>
            </label>

            <button
              onClick={toggleDark}
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800"
              aria-label="Toggle theme"
              title="Toggle light/dark mode"
            >
              {dark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4 text-slate-600" />}
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 overflow-x-hidden">{children}</main>
      </div>
    </div>
  );
}
