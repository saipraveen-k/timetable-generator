'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { ArrowRight, CalendarCheck, Database, FileSpreadsheet, PlayCircle, Sparkles } from 'lucide-react';

export default function DashboardPage() {
  const [summary, setSummary] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);
  const [seedMsg, setSeedMsg] = useState<string | null>(null);

  const load = async () => {
    try {
      setErr(null);
      const data = await apiFetch('/dashboard/summary');
      setSummary(data);
    } catch (e: any) {
      setErr(e.message || 'Failed to load dashboard summary');
    }
  };

  useEffect(() => {
    load();
    const handler = () => load();
    window.addEventListener('tt-role-change', handler);
    return () => window.removeEventListener('tt-role-change', handler);
  }, []);

  const handleSeedDemo = async () => {
    setSeeding(true);
    setSeedMsg(null);
    try {
      const res = await apiFetch('/demo/seed-aiml-sample', { method: 'POST' });
      setSeedMsg(res.seeded ? `Seeded synthetic demo sections: ${res.sections.join(', ')}` : res.message);
      await load();
    } catch (e: any) {
      setSeedMsg(e.message);
    } finally {
      setSeeding(false);
    }
  };

  const counts = summary?.counts || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Academic Scheduling Dashboard</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            OR-Tools CP-SAT global scheduling, LTPC conversion, manual editing, and HOD publishing workflow.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleSeedDemo}
            disabled={seeding}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Sparkles className="h-4 w-4 text-brand-600" />
            {seeding ? 'Seeding...' : 'Load Synthetic AIML Demo'}
          </button>
          <Link
            href="/generate"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold"
          >
            <PlayCircle className="h-4 w-4" />
            Generate Timetable
          </Link>
        </div>
      </div>

      {err && (
        <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/50 border border-red-200 dark:border-red-900 text-sm text-red-700 dark:text-red-300">
          {err}
        </div>
      )}
      {seedMsg && (
        <div className="p-3 rounded-lg bg-brand-50 dark:bg-brand-700/20 border border-brand-200 dark:border-brand-700 text-sm text-brand-700 dark:text-brand-100">
          {seedMsg}
        </div>
      )}

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        {[
          { label: 'Faculty', value: counts.faculty ?? '—', href: '/faculty' },
          { label: 'Sections & Groups', value: counts.sections ?? '—', href: '/sections' },
          { label: 'Subjects', value: counts.subjects ?? '—', href: '/subjects' },
          { label: 'Course Allocations', value: counts.assignments ?? '—', href: '/academic-data' },
          { label: 'Rooms & Labs', value: counts.rooms ?? '—', href: '/rooms' },
          { label: 'AUS24 Curriculum Courses', value: counts.curriculum_courses ?? '—', href: '/imports' },
          { label: 'Timetable Runs', value: counts.timetables ?? '—', href: '/workspace' },
          { label: 'Published Schedules', value: counts.published_timetables ?? '—', href: '/published' },
        ].map((card) => (
          <Link
            key={card.label}
            href={card.href}
            className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 hover:border-brand-500 transition-colors"
          >
            <div className="text-xs font-medium text-slate-500 dark:text-slate-400">{card.label}</div>
            <div className="mt-1 text-2xl font-bold">{card.value}</div>
          </Link>
        ))}
      </div>

      <div className="grid md:grid-cols-3 gap-4">
        <Link href="/imports" className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex items-center justify-between hover:border-brand-500">
          <div className="flex items-center gap-3">
            <FileSpreadsheet className="h-5 w-5 text-brand-600" />
            <div>
              <div className="text-sm font-semibold">Import Center & AUS24 PDF</div>
              <div className="text-xs text-slate-500">Upload Excel/CSV or parse AUS24 curriculum.PDF</div>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-slate-400" />
        </Link>
        <Link href="/academic-data" className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex items-center justify-between hover:border-brand-500">
          <div className="flex items-center gap-3">
            <Database className="h-5 w-5 text-brand-600" />
            <div>
              <div className="text-sm font-semibold">Course Allocations</div>
              <div className="text-xs text-slate-500">Map sections, subjects, faculty & lab support</div>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-slate-400" />
        </Link>
        <Link href="/workspace" className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex items-center justify-between hover:border-brand-500">
          <div className="flex items-center gap-3">
            <CalendarCheck className="h-5 w-5 text-brand-600" />
            <div>
              <div className="text-sm font-semibold">Timetable Workspace</div>
              <div className="text-xs text-slate-500">Drag-and-drop edit, lock, validate & approve</div>
            </div>
          </div>
          <ArrowRight className="h-4 w-4 text-slate-400" />
        </Link>
      </div>

      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 font-semibold text-sm">
          Recent Timetable Runs
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2.5">Academic Term</th>
                <th className="px-4 py-2.5">Mode</th>
                <th className="px-4 py-2.5">Solver Status</th>
                <th className="px-4 py-2.5">Approval</th>
                <th className="px-4 py-2.5">Version</th>
                <th className="px-4 py-2.5">Time (ms)</th>
                <th className="px-4 py-2.5">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {(summary?.recent_timetables || []).map((t: any) => (
                <tr key={t.id}>
                  <td className="px-4 py-2.5 font-medium">{t.academic_term}</td>
                  <td className="px-4 py-2.5">{t.generation_mode}</td>
                  <td className="px-4 py-2.5">
                    <span className={`px-2 py-0.5 rounded text-xs font-medium ${
                      t.solver_status === 'OPTIMAL' || t.solver_status === 'FEASIBLE'
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                        : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                    }`}>
                      {t.solver_status || t.status}
                    </span>
                  </td>
                  <td className="px-4 py-2.5">{t.approval_status}</td>
                  <td className="px-4 py-2.5">v{t.version_number}</td>
                  <td className="px-4 py-2.5">{t.execution_time_ms ? t.execution_time_ms.toFixed(1) : '—'}</td>
                  <td className="px-4 py-2.5">
                    <Link href={`/workspace?id=${t.id}`} className="text-brand-600 hover:underline font-medium">
                      Open
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
