'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { Calculator, Plus, Trash2 } from 'lucide-react';

export default function SubjectsPage() {
  const [subjects, setSubjects] = useState<any[]>([]);
  const [form, setForm] = useState({
    code: '',
    name: '',
    lecture_credits: 3,
    tutorial_credits: 0,
    practical_credits: 0,
    total_credits: 3,
    time_preference: 'NONE',
    preference_mode: 'SOFT',
    requires_lab: false,
    requires_supporting_faculty: false,
    is_heavy_analytical: false,
  });
  const [ltpcPreview, setLtpcPreview] = useState<any>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    setSubjects(await apiFetch('/subjects'));
  };

  useEffect(() => {
    load().catch((e) => setMsg(e.message));
  }, []);

  const previewLtpc = async () => {
    const res = await apiFetch('/ltpc/preview', {
      method: 'POST',
      body: JSON.stringify({
        l: form.lecture_credits,
        t: form.tutorial_credits,
        p: form.practical_credits,
        c: form.total_credits,
      }),
    });
    setLtpcPreview(res);
  };

  const createSubject = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const preview = await apiFetch('/ltpc/preview', {
        method: 'POST',
        body: JSON.stringify({
          l: form.lecture_credits,
          t: form.tutorial_credits,
          p: form.practical_credits,
          c: form.total_credits,
        }),
      });
      await apiFetch('/subjects', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          weekly_lectures: preview.lecture_periods,
          weekly_tutorials: preview.tutorial_periods,
          weekly_practicals: preview.practical_periods,
          practical_block_size: preview.practical_block_size,
          ltpc_confirmed: preview.status === 'CONFIRMED',
        }),
      });
      setForm({ ...form, code: '', name: '' });
      await load();
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Subjects, LTPC & Time Preferences</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Separate academic credits (C) from weekly L/T/P periods, configure HARD vs SOFT timing preferences, and lab requirements.
        </p>
      </div>
      {msg && <div className="p-3 rounded-lg bg-red-50 text-sm text-red-600">{msg}</div>}

      <form onSubmit={createSubject} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
        <div className="grid sm:grid-cols-6 gap-3">
          <input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required placeholder="Code (e.g. 241AI011)" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
          <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required placeholder="Course Title" className="sm:col-span-2 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
          <div className="flex gap-1">
            <input type="number" min={0} value={form.lecture_credits} onChange={(e) => setForm({ ...form, lecture_credits: Number(e.target.value) })} className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-sm" title="L" />
            <input type="number" min={0} value={form.tutorial_credits} onChange={(e) => setForm({ ...form, tutorial_credits: Number(e.target.value) })} className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-sm" title="T" />
            <input type="number" min={0} value={form.practical_credits} onChange={(e) => setForm({ ...form, practical_credits: Number(e.target.value) })} className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-sm" title="P" />
            <input type="number" min={0} value={form.total_credits} onChange={(e) => setForm({ ...form, total_credits: Number(e.target.value) })} className="w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-sm" title="C" />
          </div>
          <select value={form.time_preference} onChange={(e) => setForm({ ...form, time_preference: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-sm">
            <option value="NONE">No Time Pref</option>
            <option value="MORNING">Morning Only</option>
            <option value="AFTERNOON">Afternoon Only</option>
          </select>
          <select value={form.preference_mode} onChange={(e) => setForm({ ...form, preference_mode: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-sm">
            <option value="SOFT">SOFT Preference</option>
            <option value="HARD">HARD Constraint</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-4 text-xs">
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={form.requires_lab} onChange={(e) => setForm({ ...form, requires_lab: e.target.checked })} />
            Requires Laboratory Room
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={form.requires_supporting_faculty} onChange={(e) => setForm({ ...form, requires_supporting_faculty: e.target.checked })} />
            Requires Supporting Lab Faculty
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={form.is_heavy_analytical} onChange={(e) => setForm({ ...form, is_heavy_analytical: e.target.checked })} />
            Heavy Analytical
          </label>
          <button type="button" onClick={previewLtpc} className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 dark:border-slate-700">
            <Calculator className="h-3.5 w-3.5" /> Preview LTPC Periods
          </button>
          <button type="submit" className="ml-auto inline-flex items-center gap-1 px-4 py-1.5 rounded-lg bg-brand-600 text-white font-semibold">
            <Plus className="h-4 w-4" /> Add Subject
          </button>
        </div>

        {ltpcPreview && (
          <div className="p-2.5 rounded bg-slate-50 dark:bg-slate-800 text-xs">
            Computed Weekly Periods: <strong>{ltpcPreview.total_scheduled_periods}</strong> ({ltpcPreview.lecture_periods}L + {ltpcPreview.tutorial_periods}T + {ltpcPreview.practical_periods}P in blocks of {ltpcPreview.practical_block_size}) — Status: <strong>{ltpcPreview.status}</strong>
          </div>
        )}
      </form>

      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2">Code</th>
              <th className="px-4 py-2">Title</th>
              <th className="px-4 py-2">L-T-P-C</th>
              <th className="px-4 py-2">Weekly L/T/P</th>
              <th className="px-4 py-2">Timing</th>
              <th className="px-4 py-2">Lab / Sup</th>
              <th className="px-4 py-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {subjects.map((sub) => (
              <tr key={sub.id}>
                <td className="px-4 py-2 font-mono font-semibold">{sub.code}</td>
                <td className="px-4 py-2">{sub.name}</td>
                <td className="px-4 py-2">{sub.lecture_credits}-{sub.tutorial_credits}-{sub.practical_credits}-{sub.total_credits}</td>
                <td className="px-4 py-2">{sub.weekly_lectures ?? '—'}/{sub.weekly_tutorials ?? '—'}/{sub.weekly_practicals ?? '—'}</td>
                <td className="px-4 py-2">
                  <span className={`px-2 py-0.5 rounded text-xs ${sub.preference_mode === 'HARD' ? 'bg-amber-100 text-amber-800' : 'bg-slate-100 dark:bg-slate-800'}`}>
                    {sub.time_preference} ({sub.preference_mode})
                  </span>
                </td>
                <td className="px-4 py-2 text-xs">{sub.requires_lab ? 'Lab' : 'Theory'}{sub.requires_supporting_faculty ? ' + Sup' : ''}</td>
                <td className="px-4 py-2">
                  <button onClick={async () => { await apiFetch(`/subjects/${sub.id}`, { method: 'DELETE' }); await load(); }} className="text-red-500">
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
