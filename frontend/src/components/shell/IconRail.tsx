import { Activity } from 'lucide-react'
import { NavLink } from 'react-router-dom'
import { NAV_ITEMS } from './navItems'

export function IconRail() {
  return (
    <aside
      aria-label="Primary navigation"
      className="sticky top-0 z-30 flex h-screen w-16 shrink-0 flex-col items-center justify-between bg-rail py-5 text-stone-300 shadow-sm"
    >
      <div className="flex flex-col items-center gap-6">
        <NavLink
          to="/overview"
          title="Innovedam Process Intelligence"
          className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-stone-950 shadow-xs transition hover:bg-primary-light"
        >
          <Activity className="h-5 w-5" />
        </NavLink>

        <nav className="flex flex-col items-center gap-2">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                to={item.to}
                title={item.label}
                aria-label={item.label}
                className={({ isActive }) =>
                  `group relative flex h-10 w-10 items-center justify-center rounded-xl transition ${
                    isActive
                      ? 'bg-rail-hover text-primary ring-1 ring-primary/40'
                      : 'text-stone-400 hover:bg-rail-hover hover:text-stone-100'
                  }`
                }
              >
                <Icon className="h-[18px] w-[18px]" />
                <span className="pointer-events-none absolute left-14 z-50 whitespace-nowrap rounded-lg bg-rail px-2.5 py-1 text-xs font-medium text-white opacity-0 shadow-md transition group-hover:opacity-100">
                  {item.label}
                </span>
              </NavLink>
            )
          })}
        </nav>
      </div>

      <div className="flex flex-col items-center gap-1 text-[10px] font-medium tracking-wider text-stone-500">
        <span>SOP</span>
        <span>v2</span>
      </div>
    </aside>
  )
}
