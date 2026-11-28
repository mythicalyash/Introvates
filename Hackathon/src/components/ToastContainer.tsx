import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CheckCircle2, AlertCircle, Info, AlertTriangle, X } from 'lucide-react';
import { useApp } from '../context/AppContext';

export const ToastContainer: React.FC = () => {
  const { toasts, dismissToast } = useApp();

  const iconMap = {
    success: <CheckCircle2 className="h-4 w-4 text-emerald-700 shrink-0" />,
    error: <AlertCircle className="h-4 w-4 text-rose-700 shrink-0" />,
    warning: <AlertTriangle className="h-4 w-4 text-[#943F22] shrink-0" />,
    info: <Info className="h-4 w-4 text-[#275599] shrink-0" />,
  };

  return (
    <div className="fixed bottom-5 right-5 z-50 flex flex-col gap-2.5 max-w-sm w-full pointer-events-none px-4 sm:px-0">
      <AnimatePresence>
        {toasts.map((toast) => (
          <motion.div
            key={toast.id}
            initial={{ opacity: 0, y: 16, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.96 }}
            transition={{ duration: 0.2 }}
            className="pointer-events-auto glass-card rounded-xl p-3.5 flex items-start gap-3 border border-[#275599]/20 shadow-soft-lg"
          >
            <div className="mt-0.5">{iconMap[toast.type]}</div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-[#121C2D]">{toast.title}</p>
              {toast.description && (
                <p className="mt-0.5 text-xs text-[#4A5973] leading-relaxed">{toast.description}</p>
              )}
            </div>
            <button
              onClick={() => dismissToast(toast.id)}
              className="text-[#4A5973] hover:text-[#121C2D] transition-colors p-0.5"
              aria-label="Dismiss notification"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
};
