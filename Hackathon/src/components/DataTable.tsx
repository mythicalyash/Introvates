import React, { useMemo, useState } from 'react';
import {
  Search,
  ArrowUpDown,
  Eye,
  Trash2,
  ChevronLeft,
  ChevronRight,
  X,
  Filter,
} from 'lucide-react';
import { ActivityLogRecord, ActivityStatus } from '../types';
import { formatDurationMinutes } from '../utils/formatters';
import { ConfirmDialog } from './ConfirmDialog';

interface DataTableProps {
  records: ActivityLogRecord[];
  onDeleteRecord: (id: string) => void;
  initialSearch?: string;
}

type SortField = 'caseId' | 'activityName' | 'department' | 'timestamp' | 'durationMinutes';

const STATUS_BADGE: Record<ActivityStatus, string> = {
  Completed: 'bg-emerald-100 text-emerald-800 border-emerald-300',
  Delayed: 'bg-[#F5B69E]/45 text-[#943F22] border-[#D96D47]/40',
  Bottleneck: 'bg-[#F5B69E] text-[#121C2D] border-[#D96D47]',
  Rework: 'bg-[#8DB9F0]/45 text-[#1E3F73] border-[#3974C6]/35',
  'In Progress': 'bg-[#E3EFFC] text-[#275599] border-[#8DB9F0]',
};

export const DataTable: React.FC<DataTableProps> = ({
  records,
  onDeleteRecord,
  initialSearch = '',
}) => {
  const [search, setSearch] = useState(initialSearch);
  const [deptFilter, setDeptFilter] = useState('All');
  const [activityFilter, setActivityFilter] = useState('All');
  const [dateFilter, setDateFilter] = useState('');
  const [sortField, setSortField] = useState<SortField>('timestamp');
  const [sortAsc, setSortAsc] = useState(false);
  const [page, setPage] = useState(1);
  const [selectedRecord, setSelectedRecord] = useState<ActivityLogRecord | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ActivityLogRecord | null>(null);

  const pageSize = 8;

  const departments = useMemo(
    () => ['All', ...Array.from(new Set(records.map((r) => r.department)))],
    [records]
  );

  const activities = useMemo(
    () => ['All', ...Array.from(new Set(records.map((r) => r.activityName)))],
    [records]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return records
      .filter((r) => {
        if (deptFilter !== 'All' && r.department !== deptFilter) return false;
        if (activityFilter !== 'All' && r.activityName !== activityFilter) return false;
        if (dateFilter && !r.timestamp.startsWith(dateFilter)) return false;
        if (!q) return true;
        return (
          r.caseId.toLowerCase().includes(q) ||
          r.activityName.toLowerCase().includes(q) ||
          r.employeeId.toLowerCase().includes(q) ||
          r.department.toLowerCase().includes(q) ||
          r.status.toLowerCase().includes(q)
        );
      })
      .sort((a, b) => {
        const av = a[sortField];
        const bv = b[sortField];
        if (typeof av === 'number' && typeof bv === 'number') {
          return sortAsc ? av - bv : bv - av;
        }
        return sortAsc
          ? String(av).localeCompare(String(bv))
          : String(bv).localeCompare(String(av));
      });
  }, [records, search, deptFilter, activityFilter, dateFilter, sortField, sortAsc]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const paginated = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  const toggleSort = (field: SortField) => {
    if (sortField === field) {
      setSortAsc((s) => !s);
    } else {
      setSortField(field);
      setSortAsc(true);
    }
  };

  return (
    <div className="glass-card rounded-2xl p-5">
      {/* Filter Toolbar */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 mb-4">
        <div className="relative flex-1 max-w-sm">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4A5973]" />
          <input
            type="text"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
            placeholder="Filter by Case ID, Employee, Activity..."
            className="w-full rounded-xl border border-[#275599]/15 bg-white/80 py-2 pl-9 pr-3 text-xs text-[#121C2D] placeholder-[#64748B] focus:border-[#3974C6] focus:outline-none"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1.5 text-xs text-[#4A5973] mr-1 font-medium">
            <Filter className="h-3.5 w-3.5 text-[#275599]" />
            <span>Filters:</span>
          </div>

          <select
            value={deptFilter}
            onChange={(e) => {
              setDeptFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-[#275599]/15 bg-white/80 px-3 py-2 text-xs text-[#121C2D] focus:border-[#3974C6] focus:outline-none"
            aria-label="Filter by department"
          >
            {departments.map((d) => (
              <option key={d} value={d}>
                {d === 'All' ? 'All Departments' : d}
              </option>
            ))}
          </select>

          <select
            value={activityFilter}
            onChange={(e) => {
              setActivityFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-[#275599]/15 bg-white/80 px-3 py-2 text-xs text-[#121C2D] focus:border-[#3974C6] focus:outline-none"
            aria-label="Filter by activity"
          >
            {activities.map((a) => (
              <option key={a} value={a}>
                {a === 'All' ? 'All Activities' : a}
              </option>
            ))}
          </select>

          <input
            type="date"
            value={dateFilter}
            onChange={(e) => {
              setDateFilter(e.target.value);
              setPage(1);
            }}
            className="rounded-xl border border-[#275599]/15 bg-white/80 px-3 py-1.5 text-xs text-[#121C2D] focus:border-[#3974C6] focus:outline-none"
            aria-label="Filter by date"
          />

          {(deptFilter !== 'All' || activityFilter !== 'All' || dateFilter || search) && (
            <button
              type="button"
              onClick={() => {
                setDeptFilter('All');
                setActivityFilter('All');
                setDateFilter('');
                setSearch('');
                setPage(1);
              }}
              className="rounded-xl border border-[#275599]/15 bg-white/80 px-2.5 py-2 text-xs font-medium text-[#275599] hover:bg-white"
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {/* Table */}
      <div className="overflow-x-auto rounded-xl border border-[#275599]/15 bg-white/70">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-[#275599]/10 bg-[#8DB9F0]/25 text-[11px] font-bold uppercase tracking-wider text-[#1E3F73]">
              <th className="px-4 py-3">
                <button
                  onClick={() => toggleSort('caseId')}
                  className="inline-flex items-center gap-1 hover:text-[#121C2D]"
                >
                  Case ID <ArrowUpDown className="h-3 w-3" />
                </button>
              </th>
              <th className="px-4 py-3">
                <button
                  onClick={() => toggleSort('activityName')}
                  className="inline-flex items-center gap-1 hover:text-[#121C2D]"
                >
                  Activity Name <ArrowUpDown className="h-3 w-3" />
                </button>
              </th>
              <th className="px-4 py-3">Employee ID</th>
              <th className="px-4 py-3">
                <button
                  onClick={() => toggleSort('department')}
                  className="inline-flex items-center gap-1 hover:text-[#121C2D]"
                >
                  Department <ArrowUpDown className="h-3 w-3" />
                </button>
              </th>
              <th className="px-4 py-3">
                <button
                  onClick={() => toggleSort('timestamp')}
                  className="inline-flex items-center gap-1 hover:text-[#121C2D]"
                >
                  Timestamp <ArrowUpDown className="h-3 w-3" />
                </button>
              </th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">
                <button
                  onClick={() => toggleSort('durationMinutes')}
                  className="inline-flex items-center gap-1 hover:text-[#121C2D]"
                >
                  Duration <ArrowUpDown className="h-3 w-3" />
                </button>
              </th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#275599]/10 text-xs">
            {paginated.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-[#4A5973]">
                  No activity log records match your current filters.
                </td>
              </tr>
            ) : (
              paginated.map((row) => (
                <tr key={row.id} className="hover:bg-[#8DB9F0]/15 transition-colors">
                  <td className="px-4 py-3 font-mono font-semibold text-[#275599] whitespace-nowrap">
                    {row.caseId}
                  </td>
                  <td className="px-4 py-3 font-semibold text-[#121C2D]">{row.activityName}</td>
                  <td className="px-4 py-3 font-mono text-[#4A5973]">{row.employeeId}</td>
                  <td className="px-4 py-3 text-[#32425C]">{row.department}</td>
                  <td className="px-4 py-3 font-mono text-[#4A5973] whitespace-nowrap">
                    {row.timestamp}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                        STATUS_BADGE[row.status]
                      }`}
                    >
                      {row.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono font-semibold text-[#121C2D] whitespace-nowrap">
                    {formatDurationMinutes(row.durationMinutes)}
                  </td>
                  <td className="px-4 py-3 text-right whitespace-nowrap">
                    <div className="inline-flex items-center gap-1.5">
                      <button
                        onClick={() => setSelectedRecord(row)}
                        className="rounded-lg border border-[#275599]/15 bg-white p-1.5 text-[#275599] hover:bg-[#8DB9F0]/30 transition-colors"
                        title="View record details"
                        aria-label="View record details"
                      >
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => setDeleteTarget(row)}
                        className="rounded-lg border border-[#275599]/15 bg-white p-1.5 text-[#4A5973] hover:border-[#D96D47] hover:bg-[#F5B69E]/40 hover:text-[#943F22] transition-colors"
                        title="Delete record"
                        aria-label="Delete record"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="mt-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs text-[#4A5973]">
        <span>
          Showing {filtered.length === 0 ? 0 : (currentPage - 1) * pageSize + 1}–
          {Math.min(currentPage * pageSize, filtered.length)} of {filtered.length} records
        </span>
        <div className="flex items-center gap-2">
          <button
            disabled={currentPage <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="inline-flex items-center gap-1 rounded-lg border border-[#275599]/15 bg-white/80 px-2.5 py-1.5 text-[#121C2D] disabled:opacity-40 hover:bg-white"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            Prev
          </button>
          <span className="font-mono font-semibold text-[#121C2D]">
            Page {currentPage} / {totalPages}
          </span>
          <button
            disabled={currentPage >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="inline-flex items-center gap-1 rounded-lg border border-[#275599]/15 bg-white/80 px-2.5 py-1.5 text-[#121C2D] disabled:opacity-40 hover:bg-white"
          >
            Next
            <ChevronRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* View Record Details Modal */}
      {selectedRecord && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div
            className="absolute inset-0 bg-[#121C2D]/45 backdrop-blur-sm"
            onClick={() => setSelectedRecord(null)}
          />
          <div className="relative w-full max-w-lg glass-card rounded-2xl p-6 border border-[#275599]/25 shadow-soft-lg">
            <div className="flex items-center justify-between pb-3 border-b border-[#275599]/10">
              <div>
                <span className="text-[11px] font-mono font-semibold text-[#275599]">
                  {selectedRecord.caseId}
                </span>
                <h3 className="text-base font-bold text-[#121C2D]">
                  {selectedRecord.activityName}
                </h3>
              </div>
              <button
                onClick={() => setSelectedRecord(null)}
                className="rounded-lg p-1 text-[#4A5973] hover:text-[#121C2D]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-xl bg-white/80 p-3 border border-[#275599]/10">
                <span className="text-[#4A5973]">Employee ID</span>
                <p className="mt-1 font-mono font-semibold text-[#121C2D]">
                  {selectedRecord.employeeId}
                </p>
              </div>
              <div className="rounded-xl bg-white/80 p-3 border border-[#275599]/10">
                <span className="text-[#4A5973]">Department</span>
                <p className="mt-1 font-semibold text-[#121C2D]">{selectedRecord.department}</p>
              </div>
              <div className="rounded-xl bg-white/80 p-3 border border-[#275599]/10">
                <span className="text-[#4A5973]">Timestamp</span>
                <p className="mt-1 font-mono text-[#121C2D]">{selectedRecord.timestamp}</p>
              </div>
              <div className="rounded-xl bg-white/80 p-3 border border-[#275599]/10">
                <span className="text-[#4A5973]">Duration</span>
                <p className="mt-1 font-mono font-bold text-[#275599]">
                  {formatDurationMinutes(selectedRecord.durationMinutes)}
                </p>
              </div>
              <div className="col-span-2 rounded-xl bg-white/80 p-3 border border-[#275599]/10">
                <span className="text-[#4A5973]">Source File (Local Browser State)</span>
                <p className="mt-1 font-mono text-[#121C2D]">
                  {selectedRecord.sourceFile ?? 'demo_order_logs_nov2026.csv'}
                </p>
              </div>
              {selectedRecord.notes && (
                <div className="col-span-2 rounded-xl bg-white/80 p-3 border border-[#275599]/10">
                  <span className="text-[#4A5973]">Notes</span>
                  <p className="mt-1 text-[#121C2D]">{selectedRecord.notes}</p>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Confirm Delete Dialog */}
      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Activity Record?"
        description={
          deleteTarget
            ? `Are you sure you want to remove "${deleteTarget.activityName}" (${deleteTarget.caseId}) from local storage?`
            : ''
        }
        confirmLabel="Delete Record"
        danger
        onCancel={() => setDeleteTarget(null)}
        onConfirm={() => {
          if (deleteTarget) {
            onDeleteRecord(deleteTarget.id);
            setDeleteTarget(null);
          }
        }}
      />
    </div>
  );
};
