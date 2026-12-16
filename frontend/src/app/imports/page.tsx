'use client';

import React, { useEffect, useState } from 'react';
import { apiFetch } from '@/lib/api';
import { CheckCircle, FileSpreadsheet, FileText, RotateCcw, Upload } from 'lucide-react';

export default function ImportsPage() {
  const [file, setFile] = useState<File | null>(null);
  const [importType, setImportType] = useState('FACULTY');
  const [inspection, setInspection] = useState<any>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<any>(null);
  const [history, setHistory] = useState<any[]>([]);
  const [curriculum, setCurriculum] = useState<any[]>([]);
  const [semFilter, setSemFilter] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const loadMeta = async () => {
    const [h, c] = await Promise.all([
      apiFetch('/imports/history'),
      apiFetch(`/curriculum/courses${semFilter ? `?semester_number=${semFilter}` : ''}`),
    ]);
    setHistory(h);
    setCurriculum(c);
  };

  useEffect(() => {
    loadMeta().catch((e) => setMsg(e.message));
  }, [semFilter]);

  const handleInspect = async () => {
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('import_type', importType);
      const res = await apiFetch('/imports/inspect', { method: 'POST', body: fd });
      setInspection(res);
      setMapping(res.suggested_mapping || {});
      setPreview(null);
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handlePreviewOrCommit = async (commit: boolean) => {
    if (!file) return;
    setBusy(true);
    setMsg(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('import_type', importType);
      fd.append('mapping_json', JSON.stringify(mapping));
      if (inspection?.selected_sheet) fd.append('sheet_name', inspection.selected_sheet);
      if (inspection?.detected_header_row !== undefined) fd.append('header_row_index', String(inspection.detected_header_row));
      const res = await apiFetch(commit ? '/imports/commit' : '/imports/preview', { method: 'POST', body: fd });
      setPreview(res);
      if (commit) {
        setMsg(`Imported ${res.summary?.valid_count ?? res.extracted_count ?? 0} record(s).`);
        await loadMeta();
      }
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handleImportAUS24 = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const res = await apiFetch('/curriculum/import-aus24', { method: 'POST' });
      setMsg(`Extracted ${res.extracted_count} courses from ${res.source_pdf} (Inserted: ${res.inserted}, Updated: ${res.updated}).`);
      await loadMeta();
    } catch (e: any) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  };

  const handlePromote = async (courseId: string) => {
    try {
      const sub = await apiFetch(`/curriculum/courses/${courseId}/promote-subject`, { method: 'POST' });
      setMsg(`Promoted ${sub.code} (${sub.name}) to active Subjects catalog.`);
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  const handleRollback = async (batchId: string) => {
    try {
      const res = await apiFetch(`/imports/${batchId}/rollback`, { method: 'POST' });
      setMsg(`Rolled back batch (${res.deleted_count} records removed).`);
      await loadMeta();
    } catch (e: any) {
      setMsg(e.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">Universal Academic Import Center</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Inspect Excel/CSV workbooks, map columns, detect duplicates, rollback batches, and parse AUS24 curriculum PDF.
          </p>
        </div>
        <button
          onClick={handleImportAUS24}
          disabled={busy}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold"
        >
          <FileText className="h-4 w-4" />
          {busy ? 'Processing...' : 'Extract AUS24 curriculum.PDF'}
        </button>
      </div>

      {msg && <div className="p-3 rounded-lg bg-brand-50 dark:bg-brand-700/20 border border-brand-200 dark:border-brand-700 text-sm">{msg}</div>}

      {/* File Upload & Inspector */}
      <div className="p-4 rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 space-y-4">
        <div className="text-sm font-semibold flex items-center gap-2">
          <FileSpreadsheet className="h-4 w-4 text-brand-600" />
          1. Upload & Inspect Excel / CSV / PDF
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <select value={importType} onChange={(e) => setImportType(e.target.value)} className="rounded-lg border border-slate-300 dark:border-slate-700 bg-transparent px-3 py-2 text-sm">
            <option value="FACULTY">Faculty Master</option>
            <option value="SECTIONS">Sections & Groups</option>
            <option value="SUBJECTS">Subjects & LTPC</option>
            <option value="ROOMS">Rooms & Laboratories</option>
            <option value="ASSIGNMENTS">Course Allocations</option>
          </select>
          <input type="file" accept=".xlsx,.xls,.csv,.pdf" onChange={(e) => setFile(e.target.files?.[0] || null)} className="text-sm" />
          <button onClick={handleInspect} disabled={!file || busy} className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-slate-800 dark:bg-slate-700 text-white text-xs font-medium disabled:opacity-50">
            <Upload className="h-4 w-4" /> Inspect File
          </button>
        </div>

        {inspection && (
          <div className="space-y-3 pt-2 border-t border-slate-200 dark:border-slate-800">
            <div className="text-xs text-slate-500">
              Sheet: <strong>{inspection.selected_sheet}</strong> | Detected Header Row: <strong>{inspection.detected_header_row + 1}</strong> | Rows: <strong>{inspection.total_rows}</strong>
            </div>
            <div className="grid sm:grid-cols-3 gap-2">
              {Object.keys(mapping).map((field) => (
                <div key={field} className="flex items-center justify-between gap-2 text-xs p-2 rounded bg-slate-50 dark:bg-slate-800">
                  <span className="font-mono font-semibold">{field}</span>
                  <select value={mapping[field] || ''} onChange={(e) => setMapping({ ...mapping, [field]: e.target.value })} className="rounded border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1">
                    <option value="">(Unmapped)</option>
                    {inspection.headers.map((h: string) => <option key={h} value={h}>{h}</option>)}
                  </select>
                </div>
              ))}
            </div>
            <div className="flex gap-2">
              <button onClick={() => handlePreviewOrCommit(false)} disabled={busy} className="px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium">
                Preview & Validate
              </button>
              <button onClick={() => handlePreviewOrCommit(true)} disabled={busy} className="px-3 py-1.5 rounded-lg bg-brand-600 text-white text-xs font-semibold">
                Commit Import
              </button>
            </div>
          </div>
        )}

        {preview && (
          <div className="p-3 rounded-lg bg-slate-50 dark:bg-slate-800/60 text-xs space-y-2">
            <div>
              Valid: <strong>{preview.summary?.valid_count}</strong> | Duplicates: <strong>{preview.summary?.duplicate_count}</strong> | Errors: <strong>{preview.summary?.error_count}</strong>
            </div>
            {preview.errors?.length > 0 && (
              <div className="text-red-600">{preview.errors.map((e: any) => `Row ${e.row}: ${e.message}`).join(' ; ')}</div>
            )}
          </div>
        )}
      </div>

      {/* Extracted AUS24 Curriculum Courses */}
      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-semibold">AUS24 Extracted Curriculum ({curriculum.length})</span>
          <select value={semFilter} onChange={(e) => setSemFilter(e.target.value)} className="rounded border border-slate-300 dark:border-slate-700 bg-transparent px-2 py-1 text-xs">
            <option value="">All Semesters</option>
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => <option key={s} value={String(s)}>Semester {s}</option>)}
          </select>
        </div>
        <div className="overflow-x-auto max-h-96">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
              <tr>
                <th className="px-3 py-2">Sem</th>
                <th className="px-3 py-2">Code</th>
                <th className="px-3 py-2">Course Title</th>
                <th className="px-3 py-2">Cat</th>
                <th className="px-3 py-2">L-T-P-C</th>
                <th className="px-3 py-2">Declared Hrs</th>
                <th className="px-3 py-2">Source</th>
                <th className="px-3 py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {curriculum.map((c) => (
                <tr key={c.id}>
                  <td className="px-3 py-2">{c.semester_number ?? '—'}</td>
                  <td className="px-3 py-2 font-mono font-medium">{c.course_code}</td>
                  <td className="px-3 py-2">{c.course_title}</td>
                  <td className="px-3 py-2">{c.category}</td>
                  <td className="px-3 py-2">{c.l}-{c.t}-{c.p}-{c.c}</td>
                  <td className="px-3 py-2">{c.declared_total_hours ?? '—'}</td>
                  <td className="px-3 py-2">p.{c.source_page} ({Math.round((c.extraction_confidence || 0) * 100)}%)</td>
                  <td className="px-3 py-2 flex items-center gap-2">
                    <button onClick={() => handlePromote(c.id)} className="text-brand-600 hover:underline font-medium">
                      + Add to Subjects
                    </button>
                    {c.is_verified && <CheckCircle className="h-3.5 w-3.5 text-emerald-500" />}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Import History & Rollback */}
      <div className="rounded-xl bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 overflow-hidden">
        <div className="px-4 py-3 border-b border-slate-200 dark:border-slate-800 text-sm font-semibold">Import History & Rollback</div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500">
              <tr>
                <th className="px-3 py-2">Type</th>
                <th className="px-3 py-2">Filename</th>
                <th className="px-3 py-2">Status</th>
                <th className="px-3 py-2">Summary</th>
                <th className="px-3 py-2">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
              {history.map((b) => (
                <tr key={b.id}>
                  <td className="px-3 py-2 font-medium">{b.import_type}</td>
                  <td className="px-3 py-2">{b.filename}</td>
                  <td className="px-3 py-2">{b.status}</td>
                  <td className="px-3 py-2 font-mono">{JSON.stringify(b.summary_json)}</td>
                  <td className="px-3 py-2">
                    {b.status === 'COMPLETED' && b.import_type !== 'CURRICULUM_PDF' && (
                      <button onClick={() => handleRollback(b.id)} className="inline-flex items-center gap-1 text-red-500 hover:underline">
                        <RotateCcw className="h-3.5 w-3.5" /> Rollback
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
