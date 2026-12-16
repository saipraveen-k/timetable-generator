'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { apiFetch } from '@/lib/api';
import { Download } from 'lucide-react';

export default function PublishedPage() {
  const [list, setList] = useState<any[]>([]);

  useEffect(() => {
    apiFetch('/timetables?approval_status=PUBLISHED').then(setList);
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Published Official Timetables</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Only HOD-approved, conflict-free timetables appear here for Faculty, Proctors, and printable exports.
        </p>
      </div>

      {list.length === 0 ? (
        <div className="p-6 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 text-sm text-slate-500">
          No published timetables yet. Approve and publish a valid schedule in the <Link href="/workspace" className="text-brand-600 underline">Timetable Workspace</Link>.
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {list.map((t) => (
            <div key={t.id} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-2">
              <div className="flex items-center justify-between">
                <div className="font-bold">{t.academic_term} (v{t.version_number})</div>
                <span className="px-2 py-0.5 rounded bg-emerald-100 text-emerald-800 text-xs font-semibold">PUBLISHED</span>
              </div>
              <div className="text-xs text-slate-500">
                Approved by: {t.approved_by || 'HOD'} • Published: {t.published_at || '—'}
              </div>
              <div className="flex gap-2 pt-2">
                <Link href={`/workspace?id=${t.id}`} className="px-3 py-1.5 rounded bg-brand-600 text-white text-xs font-semibold">View Schedule</Link>
                <a href={`/api/timetables/${t.id}/export/excel`} className="inline-flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-xs"><Download className="h-3.5 w-3.5" /> Excel</a>
                <a href={`/api/timetables/${t.id}/export/pdf`} className="inline-flex items-center gap-1 px-3 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-xs"><Download className="h-3.5 w-3.5" /> PDF</a>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
