'use client';

import React, { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { apiFetch } from '@/lib/api';
import { AlertTriangle, CheckCircle2, Play, ShieldCheck } from 'lucide-react';

export default function GeneratePage() {
  const router = useRouter();
  const [sections, setSections] = useState<any[]>([]);
  const [rules, setRules] = useState<any[]>([]);
  const [readiness, setReadiness] = useState<any>(null);
  const [result, setResult] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const [academicTerm, setAcademicTerm] = useState('2026-27 Odd/Even');
  const [mode, setMode] = useState<'SEMESTER' | 'DEPARTMENT'>('SEMESTER');
  const [selectedSections, setSelectedSections] = useState<string[]>([]);
  const [enforceRooms, setEnforceRooms] = useState(true);
  const [ltpcRuleId, setLtpcRuleId] = useState('');
  const [maxTime, setMaxTime] = useState(20);
  const [weights, setWeights] = useState({
    faculty_utilization: 10,
    minimize_student_gaps: 20,
    even_subject_spread: 12,
    subject_time_preferences: 15,
    lab_efficiency: 10,
    faculty_workload_balance: 8,
    room_utilization: 5,
  });

  useEffect(() => {
    Promise.all([apiFetch('/sections'), apiFetch('/ltpc/rules')])
      .then(([secs, rls]) => {
        setSections(secs);
        setRules(rls);
        const def = rls.find((r: any) => r.is_default);
        if (def) setLtpcRuleId(def.id);
      })
      .catch((e) => setErr(e.message));
  }, []);

  const checkReadiness = async () => {
    setErr(null);
    try {
      const res = await apiFetch('/timetables/readiness', {
        method: 'POST',
        body: JSON.stringify({
          section_ids: selectedSections.length ? selectedSections : null,
          enforce_rooms: enforceRooms,
          ltpc_rule_id: ltpcRuleId || null,
        }),
      });
      setReadiness(res);
    } catch (e: any) {
      setErr(e.message);
    }
  };

  useEffect(() => {
    apiFetch('/timetables/readiness', {
      method: 'POST',
      body: JSON.stringify({
        section_ids: selectedSections.length ? selectedSections : null,
        enforce_rooms: enforceRooms,
        ltpc_rule_id: ltpcRuleId || null,
      }),
    }).then(setReadiness).catch(() => {});
  }, [enforceRooms, selectedSections, ltpcRuleId]);

  const handleGenerate = async () => {
    setRunning(true);
    setErr(null);
    setResult(null);
    try {
      const res = await apiFetch('/timetables/generate', {
        method: 'POST',
        body: JSON.stringify({
          academic_term: academicTerm,
          generation_mode: mode,
          section_ids: selectedSections.length > 0 ? selectedSections : null,
          max_time_seconds: maxTime,
          enforce_rooms: enforceRooms,
          ltpc_rule_id: ltpcRuleId || null,
          weights,
        }),
      });
      setResult(res);
    } catch (e: any) {
      setErr(e.message);
      if (e.detail?.readiness) setReadiness(e.detail.readiness);
    } finally {
      setRunning(false);
    }
  };

  const toggleSec = (id: string) => {
    setSelectedSections((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Generate Timetable (OR-Tools CP-SAT)</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Global simultaneous optimization across connected sections, faculty, classrooms, laboratories, and supporting faculty.
        </p>
      </div>

      {err && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 border border-red-200 dark:border-red-900 text-sm text-red-700 dark:text-red-300">{err}</div>}

      <div className="grid lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4 p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="grid sm:grid-cols-3 gap-3">
            <div>
              <label className="text-xs font-medium text-slate-500">Academic Term</label>
              <input value={academicTerm} onChange={(e) => setAcademicTerm(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
            </div>
            <div>
              <label className="text-xs font-medium text-slate-500">Generation Mode</label>
              <select value={mode} onChange={(e) => setMode(e.target.value as any)} className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm">
                <option value="SEMESTER">Mode A: Semester-wise (checks active cross-sem clashes)</option>
                <option value="DEPARTMENT">Mode B: Full-Department Simultaneous</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-medium text-slate-500">LTPC Conversion Rule</label>
              <select value={ltpcRuleId} onChange={(e) => setLtpcRuleId(e.target.value)} className="mt-1 w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm">
                {rules.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
              </select>
            </div>
          </div>

          <div>
            <div className="text-xs font-medium text-slate-500 mb-2">
              Target Sections (leave empty to include all {sections.length} sections)
            </div>
            <div className="flex flex-wrap gap-2">
              {sections.map((s) => {
                const active = selectedSections.includes(s.id);
                return (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => toggleSec(s.id)}
                    className={`px-3 py-1 rounded-full text-xs font-medium border ${
                      active
                        ? 'bg-brand-600 text-white border-brand-600'
                        : 'border-slate-300 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800'
                    }`}
                  >
                    {s.name} {s.semester_number ? `(S${s.semester_number})` : ''}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid sm:grid-cols-2 gap-4 pt-2 border-t border-slate-200 dark:border-slate-800">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={enforceRooms} onChange={(e) => setEnforceRooms(e.target.checked)} />
              Enforce Classroom & Lab Room Capacity / Allocation
            </label>
            <div className="flex items-center gap-2 text-sm">
              <span>Solver Timeout (sec):</span>
              <input type="number" min={5} max={120} value={maxTime} onChange={(e) => setMaxTime(Number(e.target.value))} className="w-20 rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-sm" />
            </div>
          </div>

          <div className="pt-2 border-t border-slate-200 dark:border-slate-800 space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">Optimization Objective Weights</div>
            <div className="grid sm:grid-cols-2 gap-3 text-xs">
              {Object.entries(weights).map(([key, val]) => (
                <div key={key} className="flex items-center justify-between gap-2">
                  <span className="capitalize">{key.replace(/_/g, ' ')}</span>
                  <div className="flex items-center gap-2">
                    <input
                      type="range"
                      min={0}
                      max={40}
                      value={val}
                      onChange={(e) => setWeights({ ...weights, [key]: Number(e.target.value) })}
                    />
                    <span className="w-6 text-right font-mono">{val}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="pt-2 flex gap-3">
            <button
              onClick={handleGenerate}
              disabled={running || (readiness && !readiness.ready)}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-semibold disabled:opacity-50"
            >
              <Play className="h-4 w-4" />
              {running ? 'Running CP-SAT Solver...' : 'Generate Global Timetable'}
            </button>
            <button onClick={checkReadiness} type="button" className="px-4 py-2.5 rounded-lg border border-slate-300 dark:border-slate-700 text-sm">
              Refresh Checklist
            </button>
          </div>
        </div>

        {/* Data Readiness Checklist */}
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold">
            <ShieldCheck className="h-4 w-4 text-brand-600" />
            Data Readiness Checklist
          </div>
          {readiness ? (
            <div className="space-y-2 text-xs">
              {readiness.checklist.map((item: any) => (
                <div key={item.item} className="flex items-center justify-between p-2 rounded bg-slate-50 dark:bg-slate-800/60">
                  <span>{item.item}</span>
                  <span className={item.ok ? 'text-emerald-600 font-semibold' : 'text-red-500 font-semibold'}>
                    {item.ok ? `OK (${item.count})` : 'Missing'}
                  </span>
                </div>
              ))}
              {readiness.blockers?.map((b: any) => (
                <div key={b.code} className="p-2 rounded bg-red-50 dark:bg-red-950/40 text-red-700 dark:text-red-300">
                  <strong>Blocker:</strong> {b.message}
                </div>
              ))}
              {readiness.warnings?.map((w: any) => (
                <div key={w.code} className="p-2 rounded bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300">
                  <strong>Note:</strong> {w.message}
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-slate-500">Loading checklist...</div>
          )}
        </div>
      </div>

      {/* Solver Result or Infeasibility Diagnostics */}
      {result && (
        <div className={`p-4 rounded-xl border ${result.status === 'GENERATED' ? 'bg-emerald-50 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800' : 'bg-red-50 dark:bg-red-950/30 border-red-200 dark:border-red-900'} space-y-3`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 font-semibold">
              {result.status === 'GENERATED' ? <CheckCircle2 className="h-5 w-5 text-emerald-600" /> : <AlertTriangle className="h-5 w-5 text-red-600" />}
              <span>
                Result: {result.status} (Solver: {result.solver_status}) • {result.execution_time_ms} ms • {result.slots_created} slots
              </span>
            </div>
            {result.status === 'GENERATED' && (
              <button
                onClick={() => router.push(`/workspace?id=${result.timetable_id}`)}
                className="px-4 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-semibold"
              >
                Open in Timetable Workspace →
              </button>
            )}
          </div>

          {result.diagnostics?.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-bold uppercase text-red-700 dark:text-red-300">Infeasibility Diagnostics</div>
              {result.diagnostics.map((d: any, idx: number) => (
                <div key={idx} className="p-3 rounded-lg bg-white dark:bg-slate-900 border border-red-200 dark:border-red-900 text-xs space-y-1">
                  <div className="font-semibold text-red-700 dark:text-red-300">[{d.error_id}] {d.constraint_category}</div>
                  <div>{d.explanation}</div>
                  <div className="text-slate-500">Suggested Correction: {d.suggested_correction}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
