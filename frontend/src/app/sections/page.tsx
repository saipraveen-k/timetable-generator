'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { Plus, Trash2 } from 'lucide-react';

export default function SectionsPage() {
  const [sections, setSections] = useState<any[]>([]);
  const [form, setForm] = useState({ name: '', category: 'NORMAL', is_six_day: true, periods_per_day: 7, semester_number: 4, student_strength: 60, group_code: '' });
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => setSections(await apiFetch('/sections'));
  useEffect(() => { load().catch((e) => setMsg(e.message)); }, []);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/sections', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          working_days: form.is_six_day ? [0, 1, 2, 3, 4, 5] : [0, 1, 2, 3, 4],
          group_code: form.group_code || null,
        }),
      });
      setForm({ ...form, name: '', group_code: '' });
      await load();
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Sections & Parallel Groups</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">Configure 5-day and 6-day sections, semester numbers, strength, and parallel groups (T1–T4, Minors).</p>
      </div>
      {msg && <div className="p-3 rounded-lg bg-red-50 text-sm text-red-600">{msg}</div>}

      <form onSubmit={create} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 grid sm:grid-cols-7 gap-3 items-center">
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required placeholder="Section Name" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="Category" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input type="number" min={1} max={8} value={form.semester_number} onChange={(e) => setForm({ ...form, semester_number: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" title="Semester" />
        <input type="number" min={10} max={200} value={form.student_strength} onChange={(e) => setForm({ ...form, student_strength: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" title="Strength" />
        <input value={form.group_code} onChange={(e) => setForm({ ...form, group_code: e.target.value })} placeholder="Group (e.g. T1)" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <label className="flex items-center gap-1.5 text-xs">
          <input type="checkbox" checked={form.is_six_day} onChange={(e) => setForm({ ...form, is_six_day: e.target.checked })} /> 6-Day Week
        </label>
        <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 text-white text-sm font-medium px-3 py-1.5">
          <Plus className="h-4 w-4" /> Add
        </button>
      </form>

      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2">Name</th>
              <th className="px-4 py-2">Category</th>
              <th className="px-4 py-2">Semester</th>
              <th className="px-4 py-2">Schedule</th>
              <th className="px-4 py-2">Strength</th>
              <th className="px-4 py-2">Group</th>
              <th className="px-4 py-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {sections.map((s) => (
              <tr key={s.id}>
                <td className="px-4 py-2 font-semibold">{s.name}</td>
                <td className="px-4 py-2">{s.category}</td>
                <td className="px-4 py-2">{s.semester_number ?? '—'}</td>
                <td className="px-4 py-2">{s.is_six_day ? '6 Days' : '5 Days'} × {s.periods_per_day} periods</td>
                <td className="px-4 py-2">{s.student_strength}</td>
                <td className="px-4 py-2">{s.group_code || '—'}</td>
                <td className="px-4 py-2">
                  <button onClick={async () => { await apiFetch(`/sections/${s.id}`, { method: 'DELETE' }); await load(); }} className="text-red-500">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
