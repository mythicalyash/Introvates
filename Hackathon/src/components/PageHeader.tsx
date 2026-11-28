import React from 'react';

interface PageHeaderProps {
  title: string;
  subtitle: string;
  badge?: string;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({ title, subtitle, badge, actions }) => {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between mb-6">
      <div>
        <div className="flex items-center gap-2.5 flex-wrap">
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-[#121C2D]">{title}</h1>
          {badge && (
            <span className="inline-flex items-center gap-1 rounded-full border border-[#121C2D]/15 bg-[#E9E8F8] px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-[#121C2D] shadow-sm">
              {badge}
            </span>
          )}
        </div>
        <p className="mt-1.5 text-sm text-[#1E3354] font-medium max-w-2xl">{subtitle}</p>
      </div>
      {actions && <div className="flex items-center gap-2.5 flex-wrap">{actions}</div>}
    </div>
  );
};
