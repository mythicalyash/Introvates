import React from 'react';
import { motion } from 'framer-motion';
import { ArrowUpRight, ArrowDownRight } from 'lucide-react';

interface MetricCardProps {
  label: string;
  value: string;
  trend?: string;
  trendUp?: boolean;
  subtitle?: string;
  icon: React.ReactNode;
  accent?: 'electric' | 'violet' | 'cyan';
  demoLabel?: boolean;
  index?: number;
}

export const MetricCard: React.FC<MetricCardProps> = ({
  label,
  value,
  trend,
  trendUp = true,
  subtitle,
  icon,
  accent = 'electric',
  demoLabel = false,
  index = 0,
}) => {
  const accentStyles = {
    electric: 'bg-[#8DB9F0]/45 text-[#1E3F73] border-[#3974C6]/25',
    violet: 'bg-[#F5B69E]/45 text-[#943F22] border-[#D96D47]/25',
    cyan: 'bg-[#8DB9F0]/35 text-[#275599] border-[#3974C6]/25',
  };

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: index * 0.05 }}
      className="glass-card glass-card-hover rounded-2xl p-5 flex flex-col justify-between relative overflow-hidden"
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-[#4A5973] truncate">{label}</span>
            {demoLabel && (
              <span className="rounded bg-[#8DB9F0]/35 border border-[#3974C6]/20 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-[#1E3F73]">
                DEMO
              </span>
            )}
          </div>
          <div className="mt-2.5 flex items-baseline gap-2.5">
            <span className="text-2xl sm:text-3xl font-bold tracking-tight text-[#121C2D]">
              {value}
            </span>
          </div>
        </div>
        <div
          className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border ${accentStyles[accent]}`}
        >
          {icon}
        </div>
      </div>

      <div className="mt-4 flex items-center justify-between gap-2 pt-3 border-t border-[#275599]/10">
        {trend ? (
          <span
            className={`inline-flex items-center gap-1 text-xs font-semibold ${
              trendUp ? 'text-emerald-700' : 'text-[#943F22]'
            }`}
          >
            {trendUp ? (
              <ArrowUpRight className="h-3.5 w-3.5" />
            ) : (
              <ArrowDownRight className="h-3.5 w-3.5" />
            )}
            {trend}
          </span>
        ) : (
          <span />
        )}
        {subtitle && <span className="text-[11px] text-[#4A5973] truncate">{subtitle}</span>}
      </div>
    </motion.div>
  );
};
