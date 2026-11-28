import React from 'react';

interface ChartCardProps {
  title: string;
  subtitle?: string;
  badge?: string;
  rightSlot?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export const ChartCard: React.FC<ChartCardProps> = ({
  title,
  subtitle,
  badge,
  rightSlot,
  children,
  className = '',
}) => {
  return (
    <div className={`glass-card glass-card-hover rounded-2xl p-5 flex flex-col ${className}`}>
      <div className="flex items-start justify-between gap-3 mb-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="text-sm sm:text-base font-bold text-[#121C2D]">{title}</h3>
            {badge && <span className="demo-badge">{badge}</span>}
          </div>
          {subtitle && <p className="mt-0.5 text-xs text-[#4A5973]">{subtitle}</p>}
        </div>
        {rightSlot && <div className="shrink-0">{rightSlot}</div>}
      </div>
      <div className="flex-1 w-full min-h-[220px]">{children}</div>
    </div>
  );
};
