'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { Plus, Trash2 } from 'lucide-react';

export default function AcademicDataPage() {
  const [departments, setDepartments] = useState<any[]>([]);
  const [programs, setPrograms] = useState<any[]>([]);
  const [regulations, setRegulations] = useState<any[]>([]);
  const [semesters, setSemesters] = useState<any[]>([]);
  const [sections, setSections] = useState<any[]>([]);
  const [subjects, setSubjects] = useState<any[]>([]);
  const [faculty, setFaculty] = useState<any[]>([]);
  const [assignments, setAssignments] = useState<any[]>([]);
  const [fixedActivities, setFixedActivities] = useState<any[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const [form, setForm] = useState({
    section_id: '',
    subject_id: '',
    faculty_id: '',
    supporting_faculty_id: '',
    weekly_hours: 4,
    allow_consecutive_double: false,
  });

  const [faForm, setFaForm] = useState({
    day_of_week: 0,
    period_index: 3,
    label: 'Institutional Activity',
    activity_type: 'INSTITUTIONAL',
  });

  const loadAll = async () => {
    const [d, p, r, sem, sec, sub, fac, asg, fa] = await Promise.all([
      apiFetch('/departments'),
      apiFetch('/programs'),
      apiFetch('/regulations'),
      apiFetch('/semesters'),
      apiFetch('/sections'),
      apiFetch('/subjects'),
      apiFetch('/faculty'),
      apiFetch('/assignments'),
      apiFetch('/fixed-activities'),
    ]);
    setDepartments(d);
    setPrograms(p);
    setRegulations(r);
    setSemesters(sem);
    setSections(sec);
    setSubjects(sub);
    setFaculty(fac);
    setAssignments(asg);
    setFixedActivities(fa);
  };

  useEffect(() => {
    loadAll().catch((e) => setMsg(e.message));
  }, []);

  const createAssignment = async (e: React.FormEvent) => {
    e.preventDefault();
    setMsg(null);
    try {
      await apiFetch('/assignments', {
        method: 'POST',
        body: JSON.stringify({
          ...form,
          supporting_faculty_id: form.supporting_faculty_id || null,
        }),
      });
      await loadAll();
      setMsg('Course allocation saved.');
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const deleteAssignment = async (id: string) => {
    try {
      await apiFetch(`/assignments/${id}`, { method: 'DELETE' });
      await loadAll();
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  const createFixedActivity = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiFetch('/fixed-activities', { method: 'POST', body: JSON.stringify(faForm) });
      await loadAll();
      setMsg('Fixed activity added.');
    } catch (err: any) {
      setMsg(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Academic Data & Course Allocations</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Manage departments, programs, regulations, course-to-faculty allocations, and fixed institutional activities.
        </p>
      </div>

      {msg && <div className="p-3 rounded-lg bg-slate-100 dark:bg-slate-800 text-sm">{msg}</div>}

      <div className="grid md:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Departments</div>
          <div className="mt-1 font-semibold">{departments.map((d) => d.code).join(', ') || 'None'}</div>
        </div>
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Programs</div>
          <div className="mt-1 font-semibold">{programs.map((p) => p.code).join(', ') || 'None'}</div>
        </div>
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Regulations</div>
          <div className="mt-1 font-semibold">{regulations.map((r) => r.code).join(', ') || 'None'}</div>
        </div>
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800">
          <div className="text-xs text-slate-500">Active Semesters</div>
          <div className="mt-1 font-semibold">{semesters.map((s) => s.label).join(', ') || 'None'}</div>
        </div>
      </div>

      <form onSubmit={createAssignment} className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
        <div className="text-sm font-semibold">Assign Subject & Faculty to Section</div>
        <div className="grid sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <select value={form.section_id} onChange={(e) => setForm({ ...form, section_id: e.target.value })} required className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm">
            <option value="">Select Section</option>
            {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <select value={form.subject_id} onChange={(e) => setForm({ ...form, subject_id: e.target.value })} required className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm">
            <option value="">Select Subject</option>
            {subjects.map((sub) => <option key={sub.id} value={sub.id}>{sub.code} — {sub.name}</option>)}
          </select>
          <select value={form.faculty_id} onChange={(e) => setForm({ ...form, faculty_id: e.target.value })} required className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm">
            <option value="">Primary Faculty</option>
            {faculty.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
          <select value={form.supporting_faculty_id} onChange={(e) => setForm({ ...form, supporting_faculty_id: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm">
            <option value="">Supporting Lab Faculty (Optional)</option>
            {faculty.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
          </select>
          <input type="number" min={1} max={15} value={form.weekly_hours} onChange={(e) => setForm({ ...form, weekly_hours: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm" placeholder="Weekly Hrs" />
          <button type="submit" className="inline-flex items-center justify-center gap-1 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-sm font-medium px-3 py-1.5">
            <Plus className="h-4 w-4" /> Assign
          </button>
        </div>
      </form>

      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 text-sm font-semibold">
          Course Allocations ({assignments.length})
        </div>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-sm text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2">Section</th>
                <th className="px-4 py-2">Subject</th>
                <th className="px-4 py-2">Primary Faculty</th>
                <th className="px-4 py-2">Supporting Lab Faculty</th>
                <th className="px-4 py-2">Weekly Hrs</th>
                <th className="px-4 py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {assignments.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-2 font-medium">{a.section_name}</td>
                  <td className="px-4 py-2">{a.subject_code} — {a.subject_name}</td>
                  <td className="px-4 py-2">{a.faculty_name}</td>
                  <td className="px-4 py-2 text-slate-500">{a.supporting_faculty_name || '—'}</td>
                  <td className="px-4 py-2">{a.weekly_hours}</td>
                  <td className="px-4 py-2">
                    <button onClick={() => deleteAssignment(a.id)} className="text-red-500 hover:text-red-700" title="Remove">
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-3">
        <div className="text-sm font-semibold">Fixed Institutional Activities / Blocked Periods</div>
        <form onSubmit={createFixedActivity} className="grid sm:grid-cols-5 gap-3">
          <select value={faForm.day_of_week} onChange={(e) => setFaForm({ ...faForm, day_of_week: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm">
            {['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'].map((d, i) => <option key={d} value={i}>{d}</option>)}
          </select>
          <input type="number" min={0} max={6} value={faForm.period_index} onChange={(e) => setFaForm({ ...faForm, period_index: Number(e.target.value) })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm" placeholder="Period (0-6)" />
          <input value={faForm.label} onChange={(e) => setFaForm({ ...faForm, label: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm" placeholder="Activity label" />
          <select value={faForm.activity_type} onChange={(e) => setFaForm({ ...faForm, activity_type: e.target.value })} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-sm">
            <option value="INSTITUTIONAL">INSTITUTIONAL</option>
            <option value="LUNCH">LUNCH</option>
            <option value="FIXED_CLASS">FIXED_CLASS</option>
          </select>
          <button type="submit" className="rounded-lg bg-slate-800 dark:bg-slate-700 text-white text-sm font-medium px-3 py-1.5">Add Fixed Slot</button>
        </form>
        {fixedActivities.length > 0 && (
          <div className="flex flex-wrap gap-2 pt-2">
            {fixedActivities.map((fa) => (
              <span key={fa.id} className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-xs">
                Day {fa.day_of_week} P{fa.period_index + 1}: {fa.label} ({fa.activity_type})
                <button onClick={async () => { await apiFetch(`/fixed-activities/${fa.id}`, { method: 'DELETE' }); await loadAll(); }} className="text-red-500">×</button>
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
