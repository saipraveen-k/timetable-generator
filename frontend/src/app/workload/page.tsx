'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';

export default function WorkloadPage() {
  const [timetables, setTimetables] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [rows, setRows] = useState<any[]>([]);

  useEffect(() => {
    apiFetch('/timetables').then((tts) => {
      setTimetables(tts);
      if (tts.length > 0) setSelectedId(tts[0].id);
    });
  }, []);

  useEffect(() => {
    if (selectedId) {
      apiFetch(`/timetables/${selectedId}/workload`).then(setRows);
    }
  }, [selectedId]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Faculty Workload & Utilization Report</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Tracks regular teaching periods (L/T/P), supporting lab hours separately, available periods, and true free hours.
          </p>
        </div>
        <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs">
          {timetables.map((t) => <option key={t.id} value={t.id}>{t.academic_term} (v{t.version_number})</option>)}
        </select>
      </div>

      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto">
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
            <tr>
              <th className="px-3 py-2.5">Faculty</th>
              <th className="px-3 py-2.5">Teaching Hrs</th>
              <th className="px-3 py-2.5">L / T / P</th>
              <th className="px-3 py-2.5">Supporting Lab Hrs</th>
              <th className="px-3 py-2.5">Available</th>
              <th className="px-3 py-2.5">Free Hours</th>
              <th className="px-3 py-2.5">Unavailable</th>
              <th className="px-3 py-2.5">Max Cap</th>
              <th className="px-3 py-2.5">Utilization</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {rows.map((r) => (
              <tr key={r.faculty_id}>
                <td className="px-3 py-2.5 font-semibold">{r.name}<div className="text-[10px] font-normal text-slate-500">{r.department}</div></td>
                <td className="px-3 py-2.5 font-bold">{r.weekly_teaching_periods}</td>
                <td className="px-3 py-2.5">{r.lecture_workload} / {r.tutorial_workload} / {r.practical_workload}</td>
                <td className="px-3 py-2.5 text-purple-600 dark:text-purple-300 font-medium">{r.supporting_laboratory_assignments}</td>
                <td className="px-3 py-2.5">{r.available_periods}</td>
                <td className="px-3 py-2.5 text-emerald-600 font-semibold">{r.free_hours}</td>
                <td className="px-3 py-2.5">{r.unavailable_periods}</td>
                <td className="px-3 py-2.5">{r.max_weekly_hours}</td>
                <td className="px-3 py-2.5">{r.utilization_of_available_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
