import React, { useMemo, useState } from 'react';
import { Database, FileText, Hash, Building2, HardDrive, RotateCcw } from 'lucide-react';
import { PageHeader } from '../components/PageHeader';
import { MetricCard } from '../components/MetricCard';
import { UploadZone } from '../components/UploadZone';
import { DataTable } from '../components/DataTable';
import { ConfirmDialog } from '../components/ConfirmDialog';
import { useApp } from '../context/AppContext';
import { formatBytes } from '../utils/formatters';

export const Logs: React.FC = () => {
  const {
    logs,
    addLogs,
    deleteLog,
    resetDemoLogs,
    uploadedFiles,
    globalSearch,
    pushToast,
  } = useApp();
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);

  const uniqueCases = useMemo(() => new Set(logs.map((l) => l.caseId)).size, [logs]);
  const uniqueDepts = useMemo(() => new Set(logs.map((l) => l.department)).size, [logs]);

  return (
    <div className="space-y-6">
      <PageHeader
        title="Process Data Repository"
        subtitle="Manage, upload and explore your organization's operational activity logs."
        badge="LOCAL BROWSER STORAGE"
        actions={
          <button
            onClick={() => setConfirmResetOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#275599]/20 bg-[#E9E8F8] px-3.5 py-2 text-xs font-semibold text-[#121C2D] hover:bg-white transition-colors shadow-sm"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#275599]" />
            Reset Demo Logs
          </button>
        }
      />

      {/* Local vs Persistent Database Notice */}
      <div className="glass-card rounded-2xl p-4 border border-[#275599]/20 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-start sm:items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#8DB9F0]/45 border border-[#3974C6]/30 text-[#1E3F73]">
            <HardDrive className="h-4 w-4" />
          </div>
          <div>
            <p className="text-xs font-bold text-[#121C2D]">
              Storage Mode: Local Browser State (Demo) vs Persistent Database
            </p>
            <p className="text-[11px] text-[#4A5973] mt-0.5">
              Uploaded CSV/XLSX records are parsed client-side and persisted in browser{' '}
              <code className="font-semibold text-[#275599]">localStorage</code>. No external MySQL or FastAPI database is connected in this demo.
            </p>
          </div>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-100 border border-emerald-300 px-2.5 py-1 text-[10px] font-bold text-emerald-800 shrink-0 self-start sm:self-auto">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
          Client-Side Active
        </span>
      </div>

      {/* Data Statistics */}
      <section className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          index={0}
          label="Total Activity Records"
          value={logs.length.toLocaleString()}
          subtitle="In local repository"
          accent="electric"
          icon={<Database className="h-5 w-5" />}
        />
        <MetricCard
          index={1}
          label="Unique Case IDs"
          value={uniqueCases.toLocaleString()}
          subtitle="Distinct process instances"
          accent="cyan"
          icon={<Hash className="h-5 w-5" />}
        />
        <MetricCard
          index={2}
          label="Departments"
          value={uniqueDepts.toLocaleString()}
          subtitle="Cross-functional teams"
          accent="violet"
          icon={<Building2 className="h-5 w-5" />}
        />
        <MetricCard
          index={3}
          label="Uploaded Files"
          value={uploadedFiles.length.toLocaleString()}
          subtitle="CSV / XLSX sources"
          accent="electric"
          icon={<FileText className="h-5 w-5" />}
        />
      </section>

      {/* Upload Zone & Uploaded Files List */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <div className="lg:col-span-8">
          <UploadZone onParsedSuccess={addLogs} />
        </div>

        <div className="lg:col-span-4 glass-card rounded-2xl p-5 flex flex-col">
          <h3 className="text-sm font-bold text-[#121C2D]">Source Files (Local State)</h3>
          <p className="text-xs text-[#4A5973] mt-0.5 mb-4">
            Files parsed into the active dataset
          </p>
          <div className="space-y-2.5 flex-1 overflow-y-auto max-h-[250px] pr-1">
            {uploadedFiles.map((f) => (
              <div
                key={f.id}
                className="rounded-xl border border-[#275599]/15 bg-white/75 p-3 flex items-start justify-between gap-2"
              >
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-[#121C2D] truncate">{f.name}</p>
                  <p className="text-[11px] text-[#4A5973] mt-0.5">
                    {formatBytes(f.sizeBytes)} • {f.rowCount} rows
                  </p>
                  <p className="text-[10px] font-mono text-[#64748B] mt-0.5">{f.uploadedAt}</p>
                </div>
                <span className="rounded bg-[#8DB9F0]/45 border border-[#3974C6]/25 px-1.5 py-0.5 text-[10px] font-bold text-[#1E3F73] shrink-0">
                  Local
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Activity Logs Table */}
      <DataTable
        records={logs}
        initialSearch={globalSearch}
        onDeleteRecord={(id) => {
          deleteLog(id);
          pushToast({
            type: 'info',
            title: 'Record deleted',
            description: 'Activity log entry removed from local repository.',
          });
        }}
      />

      <ConfirmDialog
        open={confirmResetOpen}
        title="Reset Demo Repository?"
        description="This will restore the default order-processing sample logs and clear any CSV/XLSX files you uploaded in this browser."
        confirmLabel="Reset Repository"
        onCancel={() => setConfirmResetOpen(false)}
        onConfirm={() => {
          resetDemoLogs();
          setConfirmResetOpen(false);
        }}
      />
    </div>
  );
};
