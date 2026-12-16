'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { Plus, Trash2 } from 'lucide-react';

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

export default function FacultyPage() {
  const [list, setList] = useState<any[]>([]);
  const [selected, setSelected] = useState<any>(null);
  const [form, setForm] = useState({ name: '', email: '', department: 'AIML', max_weekly_hours: 24, max_consecutive_periods: 3 });
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    const data = await apiFetch('/faculty');
    setList(data);
    if (!selected && data.length > 0) setSelected(data[0]);
  };

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  const createFaculty = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const created = await apiFetch('/faculty', { method: 'POST', body: JSON.stringify(form) });
      setForm({ name: '', email: '', department: 'AIML', max_weekly_hours: 24, max_consecutive_periods: 3 });
      await load();
      setSelected(created);
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const toggleSlot = async (d: number, p: number) => {
    if (!selected) return;
    const nextMatrix = selected.availability_matrix.map((row: boolean[], rIdx: number) =>
      rIdx === d ? row.map((v, cIdx) => (cIdx === p ? !v : v)) : [...row]
    );
    try {
      const updated = await apiFetch(`/faculty/${selected.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ availability_matrix: nextMatrix }),
      });
      setSelected(updated);
      setList((prev) => prev.map((f) => (f.id === updated.id ? updated : f)));
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Faculty & Availability Matrix</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Configure faculty limits (`max_weekly_hours`, `max_consecutive_periods`) and 6×7 slot availability.
        </p>
      </div>
      {msg && <div className="p-3 rounded-lg bg-red-50 dark:bg-red-950/40 text-sm text-red-600">{msg}</div>}

      <form onSubmit={createFaculty} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 grid sm:grid-cols-6 gap-3">
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required placeholder="Full Name" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required placeholder="Email" type="email" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} required placeholder="Department" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input type="number" min={1} max={42} value={form.max_weekly_hours} onChange={(e) => setForm({ ...form, max_weekly_hours: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" title="Max Weekly Hours" />
        <input type="number" min={1} max={7} value={form.max_consecutive_periods} onChange={(e) => setForm({ ...form, max_consecutive_periods: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" title="Max Consecutive Periods" />
        <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium px-3 py-1.5">
          <Plus className="h-4 w-4" /> Add Faculty
        </button>
      </form>

      <div className="grid lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 text-sm font-semibold">Faculty Roster ({list.length})</div>
          <div className="divide-y divide-slate-200 dark:divide-slate-800 max-h-[420px] overflow-y-auto">
            {list.map((f) => (
              <div
                key={f.id}
                onClick={() => setSelected(f)}
                className={`p-3 flex items-center justify-between cursor-pointer ${
                  selected?.id === f.id ? 'bg-brand-50 dark:bg-brand-700/20' : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                }`}
              >
                <div>
                  <div className="text-sm font-semibold">{f.name}</div>
                  <div className="text-xs text-slate-500">{f.email} • {f.department} • Max {f.max_weekly_hours}h/wk, {f.max_consecutive_periods} consec</div>
                </div>
                <button
                  onClick={async (e) => {
                    e.stopPropagation();
                    await apiFetch(`/faculty/${f.id}`, { method: 'DELETE' });
                    setSelected(null);
                    await load();
                  }}
                  className="text-red-500 hover:text-red-700 p-1"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
          <div className="text-sm font-semibold">
            {selected ? `Availability Matrix — ${selected.name}` : 'Select a faculty member'}
          </div>
          {selected && (
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-center border-collapse">
                <thead>
                  <tr>
                    <th className="p-1.5 text-left">Day</th>
                    {[1, 2, 3, 4, 5, 6, 7].map((p) => <th key={p} className="p-1.5">P{p}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {DAYS.map((day, dIdx) => (
                    <tr key={day}>
                      <td className="p-1.5 text-left font-medium">{day}</td>
                      {[0, 1, 2, 3, 4, 5, 6].map((pIdx) => {
                        const avail = selected.availability_matrix?.[dIdx]?.[pIdx] ?? true;
                        return (
                          <td key={pIdx} className="p-1">
                            <button
                              onClick={() => toggleSlot(dIdx, pIdx)}
                              className={`w-full py-1.5 rounded font-medium ${
                                avail
                                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/50 dark:text-emerald-200'
                                  : 'bg-rose-100 text-rose-800 dark:bg-rose-900/50 dark:text-rose-200'
                              }`}
                            >
                              {avail ? 'Avail' : 'Off'}
                            </button>
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
