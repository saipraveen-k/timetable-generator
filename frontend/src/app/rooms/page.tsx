'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { Plus, Trash2 } from 'lucide-react';

export default function RoomsPage() {
  const [rooms, setRooms] = useState<any[]>([]);
  const [form, setForm] = useState({ code: '', name: '', room_type: 'CLASSROOM', capacity: 70, building: 'Block A' });
  const [msg, setMsg] = useState<string | null>(null);

  const load = async () => setRooms(await apiFetch('/rooms'));
  useEffect(() => { load().catch((e) => setMsg(e.message)); }, []);

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/rooms', { method: 'POST', body: JSON.stringify(form) });
      setForm({ code: '', name: '', room_type: 'CLASSROOM', capacity: 70, building: 'Block A' });
      await load();
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Classrooms & Laboratories</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">Manage rooms, lab designations, capacities, and buildings.</p>
      </div>
      {msg && <div className="p-3 rounded-lg bg-red-50 text-sm text-red-600">{msg}</div>}

      <form onSubmit={create} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 grid sm:grid-cols-6 gap-3">
        <input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required placeholder="Room Code" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required placeholder="Room Name" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <select value={form.room_type} onChange={(e) => setForm({ ...form, room_type: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm">
          <option value="CLASSROOM">CLASSROOM</option>
          <option value="LABORATORY">LABORATORY</option>
          <option value="SEMINAR">SEMINAR</option>
        </select>
        <input type="number" min={10} max={400} value={form.capacity} onChange={(e) => setForm({ ...form, capacity: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <input value={form.building} onChange={(e) => setForm({ ...form, building: e.target.value })} placeholder="Building" className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-sm" />
        <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 text-white text-sm font-medium px-3 py-1.5">
          <Plus className="h-4 w-4" /> Add Room
        </button>
      </form>

      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs text-slate-500">
            <tr>
              <th className="px-4 py-2">Code</th>
              <th className="px-4 py-2">Name</th>
              <th className="px-4 py-2">Type</th>
              <th className="px-4 py-2">Capacity</th>
              <th className="px-4 py-2">Building</th>
              <th className="px-4 py-2">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
            {rooms.map((r) => (
              <tr key={r.id}>
                <td className="px-4 py-2 font-mono font-semibold">{r.code}</td>
                <td className="px-4 py-2">{r.name}</td>
                <td className="px-4 py-2">
                  <span className={`px-2 py-0.5 rounded text-xs ${r.room_type === 'LABORATORY' ? 'bg-purple-100 text-purple-800' : 'bg-slate-100 dark:bg-slate-800'}`}>
                    {r.room_type}
                  </span>
                </td>
                <td className="px-4 py-2">{r.capacity}</td>
                <td className="px-4 py-2">{r.building || '—'}</td>
                <td className="px-4 py-2">
                  <button onClick={async () => { await apiFetch(`/rooms/${r.id}`, { method: 'DELETE' }); await load(); }} className="text-red-500">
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
