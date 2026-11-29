import {
  AlertTriangle,
  Bot,
  Briefcase,
  Database,
  FlaskConical,
  GitBranch,
  LayoutDashboard,
  TrendingUp,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  to: string
  label: string
  subtitle: string
  icon: LucideIcon
}

export const NAV_ITEMS: NavItem[] = [
  {
    to: '/overview',
    label: 'Overview',
    subtitle: 'Executive KPIs, health radar, throughput trends, and bottlenecks',
    icon: LayoutDashboard,
  },
  {
    to: '/process-map',
    label: 'Process Map',
    subtitle: 'Observed DFG, canonical SOP, structural diff, and handoffs',
    icon: GitBranch,
  },
  {
    to: '/cases',
    label: 'Cases',
    subtitle: 'Evidence-pinned case forensics, narratives, and SOP diffs',
    icon: Briefcase,
  },
  {
    to: '/variants',
    label: 'Variants & Deviations',
    subtitle: 'Trace variants, deviation patterns, rework, and SOP evolution',
    icon: AlertTriangle,
  },
  {
    to: '/optimize',
    label: 'Optimize',
    subtitle: 'Case-replay simulator with bootstrap CIs and ranked actions',
    icon: TrendingUp,
  },
  {
    to: '/unseen',
    label: 'Unseen Test',
    subtitle: 'Evaluate unseen event logs against the frozen domain baseline',
    icon: FlaskConical,
  },
  {
    to: '/copilot',
    label: 'Copilot',
    subtitle: 'Evidence-grounded Q&A anchored directly in live API metrics',
    icon: Bot,
  },
  {
    to: '/settings',
    label: 'Data & Assumptions',
    subtitle: 'Profile sources, data quality report, assumptions, and upload',
    icon: Database,
  },
]
