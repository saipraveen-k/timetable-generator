'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';

export default function SettingsPage() {
  const [rules, setRules] = useState<any[]>([]);
  const [timeSlots, setTimeSlots] = useState<any[]>([]);
  const [form, setForm] = useState({ name: '', lecture_multiplier: 1, tutorial_multiplier: 1, practical_multiplier: 2, practical_block_size: 2, is_default: false, is_approved: true });
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => {
    const [r, ts] = await Promise.all([apiFetch('/ltpc/rules'), apiFetch('/time-slots')]);
    setRules(r);
    setTimeSlots(ts);
  };

  useEffect(() => { load().catch((e) => setMsg(e.message)); }, []);

  const addRule = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/ltpc/rules', { method: 'POST', body: JSON.stringify(form) });
      setForm({ ...form, name: '' });
      await load();
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">System & LTPC Conversion Settings</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">Configure institutional L-T-P-C period conversion multipliers and bell schedules.</p>
      </div>
      {msg && <div className="p-3 rounded-lg bg-red-50 text-sm text-red-600">{msg}</div>}

      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4">
        <div className="text-sm font-semibold">LTPC Period Conversion Rules</div>
        <form onSubmit={addRule} className="grid sm:grid-cols-6 gap-3 items-center">
          <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required placeholder="Rule Name" className="sm:col-span-2 rounded border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
          <input type="number" min={0} value={form.lecture_multiplier} onChange={(e) => setForm({ ...form, lecture_multiplier: Number(e.target.value) })} className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-sm" title="L multiplier" />
          <input type="number" min={0} value={form.tutorial_multiplier} onChange={(e) => setForm({ ...form, tutorial_multiplier: Number(e.target.value) })} className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-sm" title="T multiplier" />
          <input type="number" min={0} value={form.practical_multiplier} onChange={(e) => setForm({ ...form, practical_multiplier: Number(e.target.value) })} className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1.5 text-sm" title="P multiplier" />
          <button type="submit" className="rounded-lg bg-brand-600 text-white text-sm font-medium px-3 py-1.5">Add Rule</button>
        </form>
        <div className="divide-y divide-slate-200 dark:divide-slate-800 text-sm">
          {rules.map((r) => (
            <div key={r.id} className="py-2 flex justify-between">
              <span className="font-medium">{r.name}</span>
              <span className="text-xs text-slate-500">1L={r.lecture_multiplier}p, 1T={r.tutorial_multiplier}p, 1P={r.practical_multiplier}p (block {r.practical_block_size}) {r.is_default ? '• DEFAULT' : ''}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
        <div className="text-sm font-semibold">Bell Schedule / Period Timings</div>
        {timeSlots.map((ts) => (
          <div key={ts.id} className="space-y-2">
            <div className="text-xs font-semibold text-brand-600">{ts.name} ({ts.day_count} days × {ts.periods_per_day} periods)</div>
            <div className="grid grid-cols-2 sm:grid-cols-7 gap-2 text-xs">
              {(ts.period_timings_json || []).map((p: any) => (
                <div key={p.index} className="p-2 rounded bg-slate-50 dark:bg-slate-800 border border-slate-200 dark:border-slate-700">
                  <div className="font-bold">{p.label}</div>
                  <div>{p.start}–{p.end}</div>
                  <div className="text-[10px] text-slate-500">{p.session}</div>
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
