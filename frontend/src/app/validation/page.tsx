'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';

export default function ValidationPage() {
  const [timetables, setTimetables] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [detail, setDetail] = useState<any>(null);

  useEffect(() => {
    apiFetch('/timetables').then((tts) => {
      setTimetables(tts);
      if (tts.length > 0) setSelectedId(tts[0].id);
    });
  }, []);

  useEffect(() => {
    if (selectedId) {
      apiFetch(`/timetables/${selectedId}`).then(setDetail);
    }
  }, [selectedId]);

  const val = detail?.validation;
  const reports = detail?.infeasibility_reports || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Validation & Infeasibility Reports</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">Independent constraint audit, soft warnings, student gaps, and solver infeasibility explanations.</p>
        </div>
        <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs">
          {timetables.map((t) => <option key={t.id} value={t.id}>{t.academic_term} ({t.solver_status || t.status})</option>)}
        </select>
      </div>

      {val && (
        <div className="space-y-4">
          <div className="grid sm:grid-cols-4 gap-4">
            <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Publishable</div>
              <div className={`text-xl font-bold ${val.publishable ? 'text-emerald-600' : 'text-red-600'}`}>{val.publishable ? 'YES' : 'NO'}</div>
            </div>
            <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Hard Violations</div>
              <div className="text-xl font-bold">{val.hard_error_count}</div>
            </div>
            <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Soft Warnings</div>
              <div className="text-xl font-bold">{val.soft_warning_count}</div>
            </div>
            <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
              <div className="text-xs text-slate-500">Total Student Gaps</div>
              <div className="text-xl font-bold">{val.total_student_gaps}</div>
            </div>
          </div>

          {val.errors.length > 0 && (
            <div className="p-4 rounded-xl bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900 space-y-2">
              <div className="text-sm font-semibold text-red-700 dark:text-red-300">Hard Constraint Violations</div>
              {val.errors.map((e: any, i: number) => (
                <div key={i} className="text-xs p-2 rounded bg-white dark:bg-slate-900 border border-red-200 dark:border-red-900">
                  <strong>[{e.code}] {e.category}:</strong> {e.message}
                </div>
              ))}
            </div>
          )}

          {val.warnings.length > 0 && (
            <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-900 space-y-2">
              <div className="text-sm font-semibold text-amber-800 dark:text-amber-300">Soft Optimization Warnings</div>
              {val.warnings.map((w: any, i: number) => (
                <div key={i} className="text-xs p-2 rounded bg-white dark:bg-slate-900 border border-amber-200 dark:border-amber-900">
                  <strong>[{w.code}] {w.category}:</strong> {w.message}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {reports.length > 0 && (
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
          <div className="text-sm font-semibold">Infeasibility Reports</div>
          {reports.map((r: any) => (
            <div key={r.id} className="text-xs space-y-2">
              <div className="font-bold">Bottleneck: {r.bottleneck_type}</div>
              {(r.diagnostic_payload?.issues || []).map((iss: any, i: number) => (
                <div key={i} className="p-2.5 rounded bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900">
                  <div className="font-semibold">[{iss.error_id}] {iss.constraint_category}</div>
                  <div>{iss.explanation}</div>
                  <div className="text-slate-500">Fix: {iss.suggested_correction}</div>
                </div>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
