import React from 'react';

interface LogoProps {
  collapsed?: boolean;
  size?: 'sm' | 'md' | 'lg';
}

export const Logo: React.FC<LogoProps> = ({ collapsed = false, size = 'md' }) => {
  const iconDim = size === 'sm' ? 'h-8 w-8' : size === 'lg' ? 'h-11 w-11' : 'h-9 w-9';

  return (
    <div className="flex items-center gap-3 select-none">
      <div
        className={`${iconDim} relative flex items-center justify-center rounded-xl bg-[#121C2D] p-[1.5px] shadow-soft`}
      >
        <div className="flex h-full w-full items-center justify-center rounded-[10px] bg-[#E9E8F8]">
          <svg viewBox="0 0 28 28" fill="none" className="h-5 w-5">
            <path
              d="M5 9C5 7.34315 6.34315 6 8 6H12C13.6569 6 15 7.34315 15 9V11C15 12.6569 13.6569 14 12 14H8C6.34315 14 5 12.6569 5 11V9Z"
              stroke="#275599"
              strokeWidth="2"
            />
            <path
              d="M15 17C15 15.3431 16.3431 14 18 14H20C21.6569 14 23 15.3431 23 17V19C23 20.6569 21.6569 22 20 22H18C16.3431 22 15 20.6569 15 19V17Z"
              stroke="#D96D47"
              strokeWidth="2"
            />
            <path
              d="M15 10H18.5C19.8807 10 21 11.1193 21 12.5V14"
              stroke="#5D97E3"
              strokeWidth="2"
              strokeLinecap="round"
            />
            <path
              d="M9.5 14V16.5C9.5 17.8807 10.6193 19 12 19H15"
              stroke="#275599"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </div>
      </div>

      {!collapsed && (
        <div className="flex flex-col leading-none">
          <div className="flex items-center gap-1.5">
            <span className="text-base font-bold tracking-tight text-[#121C2D]">Introvates</span>
            <span className="rounded bg-[#F5B69E] px-1.5 py-0.5 text-[10px] font-bold tracking-wider text-[#121C2D]">
              AI
            </span>
          </div>
          <span className="mt-0.5 text-[10px] font-semibold tracking-wide text-[#275599]">
            PROCESS INTELLIGENCE
          </span>
        </div>
      )}
    </div>
  );
};
