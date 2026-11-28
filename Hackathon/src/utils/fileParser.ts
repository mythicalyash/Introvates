import Papa from 'papaparse';
import readXlsxFile from 'read-excel-file';
import { ActivityLogRecord, ActivityStatus } from '../types';

const VALID_STATUSES: ActivityStatus[] = ['Completed', 'Delayed', 'Bottleneck', 'Rework', 'In Progress'];

function normalizeStatus(raw: unknown): ActivityStatus {
  const val = String(raw ?? '').trim().toLowerCase();
  if (val.includes('bottleneck')) return 'Bottleneck';
  if (val.includes('delay')) return 'Delayed';
  if (val.includes('rework')) return 'Rework';
  if (val.includes('progress')) return 'In Progress';
  const exact = VALID_STATUSES.find((s) => s.toLowerCase() === val);
  return exact ?? 'Completed';
}

function mapRowToRecord(row: Record<string, unknown>, idx: number, fileName: string): ActivityLogRecord {
  const get = (keys: string[]): unknown => {
    for (const k of keys) {
      const foundKey = Object.keys(row).find((rk) => rk.trim().toLowerCase() === k.toLowerCase());
      if (foundKey && row[foundKey] !== undefined && row[foundKey] !== null && String(row[foundKey]).trim() !== '') {
        return row[foundKey];
      }
    }
    return undefined;
  };

  const rawDuration = get(['duration', 'duration_minutes', 'durationMinutes', 'duration (min)', 'minutes']);
  const parsedDuration = Number(String(rawDuration ?? '').replace(/[^\d.]/g, ''));

  return {
    id: `UP-${Date.now()}-${idx}`,
    caseId: String(get(['case_id', 'caseId', 'case id', 'order_id', 'id']) ?? `CASE-${1000 + idx}`),
    activityName: String(get(['activity', 'activity_name', 'activityName', 'activity name', 'step']) ?? 'Unlabeled Activity'),
    employeeId: String(get(['employee_id', 'employeeId', 'employee id', 'resource', 'user']) ?? 'EMP-000'),
    department: String(get(['department', 'dept', 'team']) ?? 'Operations'),
    timestamp: String(get(['timestamp', 'date', 'time', 'created_at']) ?? new Date().toISOString().slice(0, 19).replace('T', ' ')),
    status: normalizeStatus(get(['status', 'state'])),
    durationMinutes: Number.isFinite(parsedDuration) && parsedDuration > 0 ? Math.round(parsedDuration) : 45,
    notes: get(['notes', 'note', 'comment']) ? String(get(['notes', 'note', 'comment'])) : undefined,
    sourceFile: fileName,
  };
}

export async function parseActivityFile(file: File): Promise<ActivityLogRecord[]> {
  const ext = file.name.split('.').pop()?.toLowerCase();

  if (ext === 'csv') {
    return new Promise((resolve, reject) => {
      Papa.parse<Record<string, unknown>>(file, {
        header: true,
        skipEmptyLines: true,
        complete: (results) => {
          if (results.errors.length > 0 && results.data.length === 0) {
            reject(new Error(results.errors[0].message || 'Failed to parse CSV file.'));
            return;
          }
          const records = results.data
            .filter((row) => Object.values(row).some((v) => String(v ?? '').trim() !== ''))
            .map((row, idx) => mapRowToRecord(row, idx, file.name));
          if (records.length === 0) {
            reject(new Error('No valid activity rows found in the CSV file.'));
            return;
          }
          resolve(records);
        },
        error: (err) => reject(new Error(err.message || 'CSV parsing failed.')),
      });
    });
  }

  if (ext === 'xlsx') {
    const rows = await readXlsxFile(file);
    if (rows.length < 2) {
      throw new Error('XLSX file must contain a header row and at least one data row.');
    }
    const headers = rows[0].map((h) => String(h ?? '').trim());
    const records: ActivityLogRecord[] = [];
    for (let i = 1; i < rows.length; i++) {
      const rowObj: Record<string, unknown> = {};
      headers.forEach((h, colIdx) => {
        rowObj[h] = rows[i][colIdx];
      });
      if (Object.values(rowObj).some((v) => String(v ?? '').trim() !== '')) {
        records.push(mapRowToRecord(rowObj, i - 1, file.name));
      }
    }
    if (records.length === 0) {
      throw new Error('No valid activity rows found in the XLSX file.');
    }
    return records;
  }

  throw new Error('Unsupported file format. Please upload a .csv or .xlsx file.');
}
