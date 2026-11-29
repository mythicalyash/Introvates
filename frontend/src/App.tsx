import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/shell/AppShell'
import { RootErrorBoundary } from './components/ui/ErrorBoundary'
import { Cases } from './pages/Cases'
import { Copilot } from './pages/Copilot'
import { Optimize } from './pages/Optimize'
import { Overview } from './pages/Overview'
import { ProcessMap } from './pages/ProcessMap'
import { Settings } from './pages/Settings'
import { Unseen } from './pages/Unseen'
import { Variants } from './pages/Variants'

export function App() {
  return (
    <RootErrorBoundary>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<AppShell />}>
            <Route index element={<Navigate to="/overview" replace />} />
            <Route path="overview" element={<Overview />} />
            <Route path="process-map" element={<ProcessMap />} />
            <Route path="cases" element={<Cases />} />
            <Route path="variants" element={<Variants />} />
            <Route path="optimize" element={<Optimize />} />
            <Route path="unseen" element={<Unseen />} />
            <Route path="copilot" element={<Copilot />} />
            <Route path="settings" element={<Settings />} />
            <Route path="*" element={<Navigate to="/overview" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </RootErrorBoundary>
  )
}

export default App
