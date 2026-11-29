import { Outlet } from 'react-router-dom'
import { DockedCopilotPanel } from '../domain/DockedCopilotPanel'
import { Header } from './Header'
import { IconRail } from './IconRail'

export function AppShell() {
  return (
    <div className="flex min-h-screen bg-bg-app text-text-primary">
      <IconRail />
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <main className="mx-auto w-full max-w-[1440px] flex-1 px-6 py-6">
          <Outlet />
        </main>
      </div>
      <DockedCopilotPanel />
    </div>
  )
}
