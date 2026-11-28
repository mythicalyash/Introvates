import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { ActivityLogRecord, DemoUser, ToastMessage, UploadedFileMeta } from '../types';
import { INITIAL_ACTIVITY_LOGS } from '../data/mockData';

interface AppContextValue {
  user: DemoUser | null;
  loginDemo: (email?: string, name?: string) => void;
  logout: () => void;
  logs: ActivityLogRecord[];
  addLogs: (newLogs: ActivityLogRecord[], fileMeta: UploadedFileMeta) => void;
  deleteLog: (id: string) => void;
  resetDemoLogs: () => void;
  uploadedFiles: UploadedFileMeta[];
  toasts: ToastMessage[];
  pushToast: (toast: Omit<ToastMessage, 'id'>) => void;
  dismissToast: (id: string) => void;
  globalSearch: string;
  setGlobalSearch: (q: string) => void;
  dateRange: string;
  setDateRange: (range: string) => void;
}

const AppContext = createContext<AppContextValue | undefined>(undefined);

const STORAGE_KEYS = {
  USER: 'introvates_demo_user',
  LOGS: 'introvates_demo_logs',
  FILES: 'introvates_demo_files',
};

const DEFAULT_DEMO_FILE: UploadedFileMeta = {
  id: 'file-demo-1',
  name: 'demo_order_logs_nov2026.csv',
  sizeBytes: 18420,
  uploadedAt: '2026-11-25 08:30',
  rowCount: INITIAL_ACTIVITY_LOGS.length,
  status: 'success',
  storageMode: 'local_browser_state',
};

export const AppProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<DemoUser | null>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEYS.USER);
      return saved ? JSON.parse(saved) : null;
    } catch {
      return null;
    }
  });

  const [logs, setLogs] = useState<ActivityLogRecord[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEYS.LOGS);
      return saved ? JSON.parse(saved) : INITIAL_ACTIVITY_LOGS;
    } catch {
      return INITIAL_ACTIVITY_LOGS;
    }
  });

  const [uploadedFiles, setUploadedFiles] = useState<UploadedFileMeta[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEYS.FILES);
      return saved ? JSON.parse(saved) : [DEFAULT_DEMO_FILE];
    } catch {
      return [DEFAULT_DEMO_FILE];
    }
  });

  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const [globalSearch, setGlobalSearch] = useState('');
  const [dateRange, setDateRange] = useState('Last 30 Days');

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEYS.LOGS, JSON.stringify(logs));
    } catch {
      // Ignore storage quota errors in demo mode
    }
  }, [logs]);

  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEYS.FILES, JSON.stringify(uploadedFiles));
    } catch {
      // Ignore storage quota errors
    }
  }, [uploadedFiles]);

  const dismissToast = useCallback((id: string) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback(
    (toast: Omit<ToastMessage, 'id'>) => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      setToasts((prev) => [...prev, { ...toast, id }]);
      setTimeout(() => {
        dismissToast(id);
      }, 4200);
    },
    [dismissToast]
  );

  const loginDemo = useCallback(
    (email = 'alex.mercer@introvates.ai', name = 'Alex Mercer') => {
      const demoUser: DemoUser = {
        name,
        email,
        role: 'VP of Process Intelligence',
        organization: 'NexaCorp Enterprise (Demo)',
      };
      setUser(demoUser);
      localStorage.setItem(STORAGE_KEYS.USER, JSON.stringify(demoUser));
      pushToast({
        type: 'success',
        title: 'Signed in (Demo Mode)',
        description: `Welcome back, ${demoUser.name}.`,
      });
    },
    [pushToast]
  );

  const logout = useCallback(() => {
    setUser(null);
    localStorage.removeItem(STORAGE_KEYS.USER);
    pushToast({
      type: 'info',
      title: 'Signed out',
      description: 'Your demo session has ended.',
    });
  }, [pushToast]);

  const addLogs = useCallback(
    (newLogs: ActivityLogRecord[], fileMeta: UploadedFileMeta) => {
      setLogs((prev) => [...newLogs, ...prev]);
      setUploadedFiles((prev) => [fileMeta, ...prev]);
    },
    []
  );

  const deleteLog = useCallback((id: string) => {
    setLogs((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const resetDemoLogs = useCallback(() => {
    setLogs(INITIAL_ACTIVITY_LOGS);
    setUploadedFiles([DEFAULT_DEMO_FILE]);
    pushToast({
      type: 'info',
      title: 'Demo repository reset',
      description: 'Restored default order-processing sample logs.',
    });
  }, [pushToast]);

  return (
    <AppContext.Provider
      value={{
        user,
        loginDemo,
        logout,
        logs,
        addLogs,
        deleteLog,
        resetDemoLogs,
        uploadedFiles,
        toasts,
        pushToast,
        dismissToast,
        globalSearch,
        setGlobalSearch,
        dateRange,
        setDateRange,
      }}
    >
      {children}
    </AppContext.Provider>
  );
};

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
