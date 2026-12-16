'use client';

import React, { Suspense, useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'next/navigation';
import { DndContext, DragEndEvent, useDraggable, useDroppable } from '@dnd-kit/core';
import { apiFetch } from '@/lib/api';
import { Check, Download, Lock, RefreshCw, Search, Undo2, Unlock, X } from 'lucide-react';

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const PALETTE = [
  'bg-emerald-50 border-emerald-200 dark:bg-emerald-950/40 dark:border-emerald-800',
  'bg-sky-50 border-sky-200 dark:bg-sky-950/40 dark:border-sky-800',
  'bg-amber-50 border-amber-200 dark:bg-amber-950/40 dark:border-amber-800',
  'bg-violet-50 border-violet-200 dark:bg-violet-950/40 dark:border-violet-800',
  'bg-rose-50 border-rose-200 dark:bg-rose-950/40 dark:border-rose-800',
  'bg-cyan-50 border-cyan-200 dark:bg-cyan-950/40 dark:border-cyan-800',
];

function DraggableSlotCard({ slot, colorClass, onClick }: { slot: any; colorClass: string; onClick: () => void }) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({
    id: slot.id,
    disabled: slot.is_locked,
    data: { slot },
  });
  const style = transform ? { transform: `translate3d(${transform.x}px, ${transform.y}px, 0)` } : undefined;

  return (
    <div
      ref={setNodeRef}
      style={style}
      {...listeners}
      {...attributes}
      onClick={onClick}
      className={`p-2 rounded-lg border text-xs cursor-pointer select-none transition-shadow ${colorClass} ${isDragging ? 'opacity-70 shadow-lg z-20 relative' : ''}`}
    >
      <div className="flex items-center justify-between gap-1 font-bold">
        <span className="truncate">{slot.subject_code}</span>
        {slot.is_locked && <Lock className="h-3 w-3 text-amber-600 shrink-0" />}
      </div>
      <div className="truncate text-[11px] opacity-90">{slot.faculty_name}</div>
      {slot.supporting_faculty_name && (
        <div className="truncate text-[10px] text-purple-700 dark:text-purple-300">+Sup: {slot.supporting_faculty_name}</div>
      )}
      <div className="flex items-center justify-between mt-1 text-[10px] opacity-75">
        <span>{slot.session_type}</span>
        <span>{slot.room_code || ''}</span>
      </div>
    </div>
  );
}

function DroppableCell({ id, children }: { id: string; children: React.ReactNode }) {
  const { setNodeRef, isOver } = useDroppable({ id });
  return (
    <td
      ref={setNodeRef}
      className={`p-1.5 border border-slate-200 dark:border-slate-800 align-top min-w-[130px] h-[88px] ${
        isOver ? 'bg-brand-50 dark:bg-brand-700/20' : ''
      }`}
    >
      {children}
    </td>
  );
}

function WorkspaceInner() {
  const params = useSearchParams();
  const initialId = params.get('id') || '';

  const [timetables, setTimetables] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState(initialId);
  const [detail, setDetail] = useState<any>(null);
  const [sections, setSections] = useState<any[]>([]);
  const [faculty, setFaculty] = useState<any[]>([]);
  const [subjects, setSubjects] = useState<any[]>([]);
  const [rooms, setRooms] = useState<any[]>([]);

  const [viewMode, setViewMode] = useState<'SECTION' | 'FACULTY' | 'COMBINED'>('SECTION');
  const [selectedSectionId, setSelectedSectionId] = useState('');
  const [selectedFacultyId, setSelectedFacultyId] = useState('');
  const [searchTerm, setSearchTerm] = useState('');
  const [editingSlot, setEditingSlot] = useState<any>(null);
  const [editForm, setEditForm] = useState({ subject_id: '', faculty_id: '', supporting_faculty_id: '', room_id: '' });
  const [approvalComment, setApprovalComment] = useState('');
  const [msg, setMsg] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const loadList = async () => {
    const [tts, secs, facs, subs, rms] = await Promise.all([
      apiFetch('/timetables'),
      apiFetch('/sections'),
      apiFetch('/faculty'),
      apiFetch('/subjects'),
      apiFetch('/rooms'),
    ]);
    setTimetables(tts);
    setSections(secs);
    setFaculty(facs);
    setSubjects(subs);
    setRooms(rms);
    if (!selectedId && tts.length > 0) {
      const target = initialId || tts[0].id;
      setSelectedId(target);
    }
    if (!selectedSectionId && secs.length > 0) setSelectedSectionId(secs[0].id);
    if (!selectedFacultyId && facs.length > 0) setSelectedFacultyId(facs[0].id);
  };

  const loadDetail = async (id: string) => {
    if (!id) return;
    const data = await apiFetch(`/timetables/${id}`);
    setDetail(data);
  };

  useEffect(() => {
    loadList().catch((e) => setMsg({ type: 'err', text: e.message }));
  }, []);

  useEffect(() => {
    if (selectedId) {
      loadDetail(selectedId).catch((e) => setMsg({ type: 'err', text: e.message }));
    }
  }, [selectedId]);

  const subjectColorMap = useMemo(() => {
    const m: Record<string, string> = {};
    subjects.forEach((s, idx) => {
      m[s.id] = PALETTE[idx % PALETTE.length];
    });
    return m;
  }, [subjects]);

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    if (!over || !selectedId) return;
    const slotId = String(active.id);
    const [dayStr, periodStr] = String(over.id).split('-');
    const day = Number(dayStr);
    const period = Number(periodStr);
    const slot = (detail?.slots || []).find((s: any) => s.id === slotId);
    if (!slot || (slot.day_of_week === day && slot.period_index === period)) return;

    try {
      setMsg(null);
      await apiFetch(`/timetables/${selectedId}/slots/${slotId}`, {
        method: 'PUT',
        body: JSON.stringify({ day_of_week: day, period_index: period }),
      });
      await loadDetail(selectedId);
      setMsg({ type: 'ok', text: `Moved ${slot.subject_code} to ${DAYS[day]} P${period + 1}.` });
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    }
  };

  const openEditModal = (slot: any) => {
    setEditingSlot(slot);
    setEditForm({
      subject_id: slot.subject_id,
      faculty_id: slot.faculty_id,
      supporting_faculty_id: slot.supporting_faculty_id || '',
      room_id: slot.room_id || '',
    });
  };

  const saveEditModal = async () => {
    if (!editingSlot || !selectedId) return;
    try {
      await apiFetch(`/timetables/${selectedId}/slots/${editingSlot.id}`, {
        method: 'PUT',
        body: JSON.stringify({
          subject_id: editForm.subject_id,
          faculty_id: editForm.faculty_id,
          supporting_faculty_id: editForm.supporting_faculty_id || null,
          room_id: editForm.room_id || null,
        }),
      });
      setEditingSlot(null);
      await loadDetail(selectedId);
      setMsg({ type: 'ok', text: 'Slot updated and validated.' });
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    }
  };

  const toggleLock = async (scope: 'CELL' | 'SUBJECT' | 'SECTION', isLocked: boolean, slot?: any) => {
    if (!selectedId) return;
    try {
      const res = await apiFetch(`/timetables/${selectedId}/locks`, {
        method: 'POST',
        body: JSON.stringify({
          is_locked: isLocked,
          lock_scope: scope,
          slot_id: slot?.id || null,
          section_id: slot?.section_id || selectedSectionId || null,
          subject_id: slot?.subject_id || null,
        }),
      });
      setEditingSlot(null);
      await loadDetail(selectedId);
      setMsg({ type: 'ok', text: `${isLocked ? 'Locked' : 'Unlocked'} ${res.affected_count} slot(s) (${scope}).` });
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    }
  };

  const handleUndo = async () => {
    if (!selectedId) return;
    try {
      const res = await apiFetch(`/timetables/${selectedId}/undo`, { method: 'POST' });
      await loadDetail(selectedId);
      setMsg({ type: res.undone ? 'ok' : 'err', text: res.undone ? 'Reverted last slot edit.' : res.message });
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    }
  };

  const handlePartialRegen = async () => {
    if (!selectedId || !detail?.timetable) return;
    try {
      const res = await apiFetch('/timetables/generate', {
        method: 'POST',
        body: JSON.stringify({
          academic_term: detail.timetable.academic_term,
          generation_mode: detail.timetable.generation_mode || 'SEMESTER',
          base_timetable_id: selectedId,
          respect_locks: true,
          enforce_rooms: true,
        }),
      });
      setSelectedId(res.timetable_id);
      await loadList();
      await loadDetail(res.timetable_id);
      setMsg({ type: 'ok', text: `Partial regeneration complete (v${detail.timetable.version_number + 1}, ${res.solver_status}). Locked cells preserved.` });
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    }
  };

  const handleApproval = async (action: string) => {
    if (!selectedId) return;
    try {
      const res = await apiFetch(`/timetables/${selectedId}/approval`, {
        method: 'POST',
        body: JSON.stringify({ action, comments: approvalComment || null }),
      });
      await loadDetail(selectedId);
      setMsg({ type: 'ok', text: `Workflow status updated to ${res.approval_status}.` });
    } catch (e: any) {
      setMsg({ type: 'err', text: e.message });
    }
  };

  const slots = detail?.slots || [];
  const filteredSlots = slots.filter((sl: any) => {
    if (viewMode === 'SECTION' && sl.section_id !== selectedSectionId) return false;
    if (viewMode === 'FACULTY' && sl.faculty_id !== selectedFacultyId && sl.supporting_faculty_id !== selectedFacultyId) return false;
    if (searchTerm) {
      const q = searchTerm.toLowerCase();
      return (
        (sl.subject_code || '').toLowerCase().includes(q) ||
        (sl.subject_name || '').toLowerCase().includes(q) ||
        (sl.faculty_name || '').toLowerCase().includes(q) ||
        (sl.section_name || '').toLowerCase().includes(q)
      );
    }
    return true;
  });

  const tt = detail?.timetable;
  const val = detail?.validation;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Timetable Workspace</h1>
          <p className="text-xs text-slate-500">
            Drag-and-drop editing with live hard-constraint validation, cell/subject/section locking, partial regeneration, and HOD approval.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-xs font-medium">
            {timetables.map((t) => (
              <option key={t.id} value={t.id}>
                {t.academic_term} (v{t.version_number} • {t.approval_status} • {t.solver_status || t.status})
              </option>
            ))}
          </select>
          {selectedId && (
            <>
              <a href={`/api/timetables/${selectedId}/export/excel`} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium">
                <Download className="h-3.5 w-3.5" /> Excel
              </a>
              <a href={`/api/timetables/${selectedId}/export/pdf`} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-xs font-medium">
                <Download className="h-3.5 w-3.5" /> PDF
              </a>
            </>
          )}
        </div>
      </div>

      {msg && (
        <div className={`p-3 rounded-lg text-sm border ${msg.type === 'ok' ? 'bg-emerald-50 border-emerald-200 text-emerald-800 dark:bg-emerald-950/40 dark:border-emerald-800 dark:text-emerald-200' : 'bg-red-50 border-red-200 text-red-700 dark:bg-red-950/40 dark:border-red-900 dark:text-red-300'}`}>
          {msg.text}
        </div>
      )}

      {/* Toolbar */}
      <div className="p-3 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-slate-300 dark:border-slate-700 overflow-hidden text-xs">
            {(['SECTION', 'FACULTY', 'COMBINED'] as const).map((m) => (
              <button key={m} onClick={() => setViewMode(m)} className={`px-3 py-1.5 font-medium ${viewMode === m ? 'bg-brand-600 text-white' : 'hover:bg-slate-100 dark:hover:bg-slate-800'}`}>
                {m}
              </button>
            ))}
          </div>

          {viewMode === 'SECTION' && (
            <select value={selectedSectionId} onChange={(e) => setSelectedSectionId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs">
              {sections.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          )}
          {viewMode === 'FACULTY' && (
            <select value={selectedFacultyId} onChange={(e) => setSelectedFacultyId(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5 text-xs">
              {faculty.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          )}

          <div className="relative">
            <Search className="h-3.5 w-3.5 absolute left-2.5 top-2 text-slate-400" />
            <input value={searchTerm} onChange={(e) => setSearchTerm(e.target.value)} placeholder="Filter subject/faculty..." className="pl-7 pr-2.5 py-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent text-xs" />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button onClick={handleUndo} className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs">
            <Undo2 className="h-3.5 w-3.5" /> Undo
          </button>
          {viewMode === 'SECTION' && (
            <>
              <button onClick={() => toggleLock('SECTION', true)} className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs">
                <Lock className="h-3.5 w-3.5" /> Lock Section
              </button>
              <button onClick={() => toggleLock('SECTION', false)} className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs">
                <Unlock className="h-3.5 w-3.5" /> Unlock Section
              </button>
            </>
          )}
          <button onClick={handlePartialRegen} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 dark:bg-slate-700 text-white text-xs font-medium">
            <RefreshCw className="h-3.5 w-3.5" /> Regenerate Unlocked
          </button>
        </div>
      </div>

      {/* Interactive Timetable Grid */}
      {viewMode !== 'COMBINED' ? (
        <DndContext onDragEnd={handleDragEnd}>
          <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto">
            <table className="w-full border-collapse text-xs">
              <thead>
                <tr className="bg-slate-50 dark:bg-slate-800/70">
                  <th className="p-2 border border-slate-200 dark:border-slate-800 text-left w-24">Day</th>
                  {[0, 1, 2, 3, 4, 5, 6].map((p) => (
                    <th key={p} className="p-2 border border-slate-200 dark:border-slate-800 text-center">Period {p + 1}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {DAYS.map((dayName, dIdx) => (
                  <tr key={dayName}>
                    <td className="p-2 border border-slate-200 dark:border-slate-800 font-semibold">{dayName}</td>
                    {[0, 1, 2, 3, 4, 5, 6].map((pIdx) => {
                      const slot = filteredSlots.find((s: any) => s.day_of_week === dIdx && s.period_index === pIdx);
                      return (
                        <DroppableCell key={`${dIdx}-${pIdx}`} id={`${dIdx}-${pIdx}`}>
                          {slot ? (
                            <DraggableSlotCard
                              slot={slot}
                              colorClass={subjectColorMap[slot.subject_id] || PALETTE[0]}
                              onClick={() => openEditModal(slot)}
                            />
                          ) : (
                            <div className="h-full flex items-center justify-center text-[11px] text-slate-300 dark:text-slate-700">—</div>
                          )}
                        </DroppableCell>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </DndContext>
      ) : (
        <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-x-auto max-h-[480px]">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/70">
              <tr>
                <th className="px-3 py-2">Section</th>
                <th className="px-3 py-2">Day</th>
                <th className="px-3 py-2">Period</th>
                <th className="px-3 py-2">Subject</th>
                <th className="px-3 py-2">Faculty</th>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Room</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {filteredSlots.map((s: any) => (
                <tr key={s.id} onClick={() => openEditModal(s)} className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-800/40">
                  <td className="px-3 py-2 font-semibold">{s.section_name}</td>
                  <td className="px-3 py-2">{DAYS[s.day_of_week]}</td>
                  <td className="px-3 py-2">P{s.period_index + 1}</td>
                  <td className="px-3 py-2">{s.subject_code} — {s.subject_name}</td>
                  <td className="px-3 py-2">{s.faculty_name}</td>
                  <td className="px-3 py-2">{s.session_type}</td>
                  <td className="px-3 py-2">{s.room_code || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Validation & Approval Workflow Bar */}
      {tt && (
        <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-4">
          <div className="text-xs space-y-1">
            <div>
              <strong>Validation:</strong>{' '}
              <span className={val?.is_valid ? 'text-emerald-600 font-semibold' : 'text-red-600 font-semibold'}>
                {val ? (val.is_valid ? 'VALID (0 Hard Errors)' : `INVALID (${val.hard_error_count} Hard Errors)`) : 'No slots'}
              </span>{' '}
              • Student Gaps: {val?.total_student_gaps ?? 0}
            </div>
            <div>
              <strong>Approval Status:</strong> {tt.approval_status} {tt.approved_by ? `by ${tt.approved_by}` : ''}
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input value={approvalComment} onChange={(e) => setApprovalComment(e.target.value)} placeholder="Review / HOD comments..." className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-1.5 text-xs" />
            <button onClick={() => handleApproval('REQUEST_APPROVAL')} className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium">Request Approval</button>
            <button onClick={() => handleApproval('APPROVE')} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold"><Check className="h-3.5 w-3.5" /> Approve</button>
            <button onClick={() => handleApproval('REJECT')} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold"><X className="h-3.5 w-3.5" /> Reject</button>
            <button onClick={() => handleApproval('PUBLISH')} className="px-3 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-semibold">Publish Official</button>
            <button onClick={() => handleApproval('RESTORE')} className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs">Restore Draft</button>
          </div>
        </div>
      )}

      {/* Slot Edit Modal */}
      {editingSlot && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="font-semibold text-sm">
                Edit Slot: {editingSlot.section_name} • {DAYS[editingSlot.day_of_week]} P{editingSlot.period_index + 1}
              </div>
              <button onClick={() => setEditingSlot(null)} className="text-slate-400 hover:text-slate-600"><X className="h-4 w-4" /></button>
            </div>

            <div className="space-y-3 text-xs">
              <div>
                <label className="text-slate-500">Subject</label>
                <select value={editForm.subject_id} onChange={(e) => setEditForm({ ...editForm, subject_id: e.target.value })} className="mt-1 w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5">
                  {subjects.map((s) => <option key={s.id} value={s.id}>{s.code} — {s.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-slate-500">Primary Faculty</label>
                <select value={editForm.faculty_id} onChange={(e) => setEditForm({ ...editForm, faculty_id: e.target.value })} className="mt-1 w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5">
                  {faculty.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-slate-500">Supporting Lab Faculty</label>
                <select value={editForm.supporting_faculty_id} onChange={(e) => setEditForm({ ...editForm, supporting_faculty_id: e.target.value })} className="mt-1 w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5">
                  <option value="">None</option>
                  {faculty.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                </select>
              </div>
              <div>
                <label className="text-slate-500">Room / Lab</label>
                <select value={editForm.room_id} onChange={(e) => setEditForm({ ...editForm, room_id: e.target.value })} className="mt-1 w-full rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2.5 py-1.5">
                  <option value="">Unassigned</option>
                  {rooms.map((r) => <option key={r.id} value={r.id}>{r.code} ({r.room_type}, cap {r.capacity})</option>)}
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200 dark:border-slate-800">
              <div className="flex gap-1.5">
                <button onClick={() => toggleLock('CELL', !editingSlot.is_locked, editingSlot)} className="px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-xs">
                  {editingSlot.is_locked ? 'Unlock Cell' : 'Lock Cell'}
                </button>
                <button onClick={() => toggleLock('SUBJECT', true, editingSlot)} className="px-2.5 py-1.5 rounded border border-slate-300 dark:border-slate-700 text-xs">
                  Lock Subject
                </button>
              </div>
              <button onClick={saveEditModal} disabled={editingSlot.is_locked} className="px-4 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-semibold disabled:opacity-50">
                Save & Validate
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function WorkspacePage() {
  return (
    <Suspense fallback={<div className="text-sm text-slate-500">Loading workspace...</div>}>
      <WorkspaceInner />
    </Suspense>
  );
}
