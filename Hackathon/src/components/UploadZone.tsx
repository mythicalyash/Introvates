import React, { useRef, useState } from 'react';
import { UploadCloud, FileSpreadsheet, CheckCircle2, AlertCircle, Download, Loader2 } from 'lucide-react';
import { parseActivityFile } from '../utils/fileParser';
import { formatBytes } from '../utils/formatters';
import { ActivityLogRecord, UploadedFileMeta } from '../types';
import { useApp } from '../context/AppContext';

interface UploadZoneProps {
  onParsedSuccess: (records: ActivityLogRecord[], meta: UploadedFileMeta) => void;
}

const MAX_FILE_BYTES = 10 * 1024 * 1024;

export const UploadZone: React.FC<UploadZoneProps> = ({ onParsedSuccess }) => {
  const { pushToast } = useApp();
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [status, setStatus] = useState<'idle' | 'uploading' | 'success' | 'error'>('idle');
  const [progress, setProgress] = useState(0);
  const [fileInfo, setFileInfo] = useState<{ name: string; size: number } | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [parsedCount, setParsedCount] = useState(0);

  const handleFile = async (file: File) => {
    setErrorMsg(null);
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (ext !== 'csv' && ext !== 'xlsx') {
      setStatus('error');
      setFileInfo({ name: file.name, size: file.size });
      setErrorMsg('Invalid file type. Please upload a .csv or .xlsx activity log file.');
      pushToast({
        type: 'error',
        title: 'Unsupported file format',
        description: 'Only CSV and XLSX files are supported.',
      });
      return;
    }

    if (file.size > MAX_FILE_BYTES) {
      setStatus('error');
      setFileInfo({ name: file.name, size: file.size });
      setErrorMsg('File exceeds the 10 MB browser demo limit.');
      return;
    }

    setFileInfo({ name: file.name, size: file.size });
    setStatus('uploading');
    setProgress(20);

    const timer = setInterval(() => {
      setProgress((prev) => (prev < 85 ? prev + 15 : prev));
    }, 120);

    try {
      const records = await parseActivityFile(file);
      clearInterval(timer);
      setProgress(100);
      setParsedCount(records.length);
      setStatus('success');

      const meta: UploadedFileMeta = {
        id: `file-${Date.now()}`,
        name: file.name,
        sizeBytes: file.size,
        uploadedAt: new Date().toISOString().slice(0, 16).replace('T', ' '),
        rowCount: records.length,
        status: 'success',
        storageMode: 'local_browser_state',
      };

      onParsedSuccess(records, meta);
      pushToast({
        type: 'success',
        title: 'Activity log parsed',
        description: `Added ${records.length} records from ${file.name} to local storage.`,
      });
    } catch (err) {
      clearInterval(timer);
      setProgress(0);
      setStatus('error');
      const message = err instanceof Error ? err.message : 'Unable to parse file.';
      setErrorMsg(message);
      pushToast({
        type: 'error',
        title: 'Upload failed',
        description: message,
      });
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  const downloadSampleCsv = () => {
    const sample = [
      'case_id,activity_name,employee_id,department,timestamp,status,duration_minutes,notes',
      'ORD-2026-9001,Order Received,EMP-102,Sales Ops,2026-11-27 09:10:00,Completed,15,Portal intake',
      'ORD-2026-9001,Credit Risk Verification,EMP-211,Finance,2026-11-27 09:40:00,Completed,65,Auto-verified',
      'ORD-2026-9001,Manager Approval,EMP-012,Management,2026-11-27 11:00:00,Bottleneck,780,Delayed in queue',
      'ORD-2026-9002,Order Received,EMP-105,Sales Ops,2026-11-27 10:15:00,Completed,12,Direct API',
      'ORD-2026-9002,Manual Invoice Reconciliation,EMP-224,Finance,2026-11-27 12:30:00,Rework,240,SKU mismatch',
    ].join('\n');

    const blob = new Blob([sample], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'introvates_sample_activity_logs.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="glass-card rounded-2xl p-5 sm:p-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
        <div>
          <h3 className="text-base font-bold text-[#121C2D]">Upload Activity Logs</h3>
          <p className="text-xs text-[#4A5973] mt-0.5">
            Parse CSV or XLSX event logs directly in your browser. Stored in local state (not a persistent backend DB).
          </p>
        </div>
        <button
          type="button"
          onClick={downloadSampleCsv}
          className="inline-flex items-center gap-1.5 rounded-xl border border-[#275599]/25 bg-white/80 px-3 py-1.5 text-xs font-semibold text-[#275599] hover:bg-[#8DB9F0]/30 transition-colors self-start sm:self-auto"
        >
          <Download className="h-3.5 w-3.5" />
          Download Sample CSV
        </button>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`relative rounded-2xl border-2 border-dashed p-6 sm:p-8 text-center transition-all ${
          isDragging
            ? 'border-[#275599] bg-[#8DB9F0]/35'
            : 'border-[#3974C6]/35 bg-white/60 hover:border-[#275599]'
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv,.xlsx"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleFile(file);
            e.target.value = '';
          }}
        />

        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#8DB9F0]/45 border border-[#3974C6]/30 text-[#1E3F73]">
          <UploadCloud className="h-6 w-6" />
        </div>

        <p className="mt-3 text-sm font-semibold text-[#121C2D]">
          Drag and drop your <span className="text-[#275599]">.CSV</span> or{' '}
          <span className="text-[#943F22]">.XLSX</span> activity log here
        </p>
        <p className="mt-1 text-xs text-[#4A5973]">
          Expected columns: case_id, activity_name, employee_id, department, timestamp, status, duration_minutes
        </p>

        <button
          type="button"
          onClick={() => inputRef.current?.click()}
          className="mt-4 inline-flex items-center gap-2 rounded-xl bg-[#275599] px-4 py-2 text-xs font-semibold text-white shadow-soft hover:bg-[#1E3F73] transition-colors"
        >
          <FileSpreadsheet className="h-4 w-4" />
          Browse Files
        </button>
      </div>

      {/* Upload Status & Progress */}
      {status !== 'idle' && fileInfo && (
        <div className="mt-4 rounded-xl border border-[#275599]/15 bg-white/80 p-3.5">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2.5 min-w-0">
              {status === 'uploading' && <Loader2 className="h-4 w-4 text-[#275599] animate-spin shrink-0" />}
              {status === 'success' && <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />}
              {status === 'error' && <AlertCircle className="h-4 w-4 text-rose-700 shrink-0" />}
              <div className="min-w-0">
                <p className="text-xs font-semibold text-[#121C2D] truncate">{fileInfo.name}</p>
                <p className="text-[11px] text-[#4A5973]">
                  {formatBytes(fileInfo.size)}
                  {status === 'success' && ` • ${parsedCount} activity records imported`}
                </p>
              </div>
            </div>
            <span className="text-xs font-mono font-semibold text-[#121C2D]">
              {status === 'uploading' ? `${progress}%` : status === 'success' ? 'Done' : 'Error'}
            </span>
          </div>

          {status === 'uploading' && (
            <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-[#C8DFF8]">
              <div
                className="h-full bg-[#275599] transition-all duration-150"
                style={{ width: `${progress}%` }}
              />
            </div>
          )}

          {status === 'error' && errorMsg && (
            <p className="mt-2 text-xs font-medium text-rose-700">{errorMsg}</p>
          )}
        </div>
      )}
    </div>
  );
};
