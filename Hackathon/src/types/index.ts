export type DeviationCategory = 'harmful' | 'beneficial' | 'uncertain';
export type EpistemicLabel = 'Evidence' | 'Inference' | 'Assumption';
export type ActivityStatus = 'Completed' | 'Delayed' | 'Bottleneck' | 'Rework' | 'In Progress';

export interface ActivityLogRecord {
  id: string;
  caseId: string;
  activityName: string;
  employeeId: string;
  department: string;
  timestamp: string;
  status: ActivityStatus;
  durationMinutes: number;
  notes?: string;
  sourceFile?: string;
}

export interface UploadedFileMeta {
  id: string;
  name: string;
  sizeBytes: number;
  uploadedAt: string;
  rowCount: number;
  status: 'success' | 'error';
  storageMode: 'local_browser_state';
}

export interface WorkflowNodeData {
  id: string;
  label: string;
  department: string;
  avgTimeHours: number;
  occurrences: number;
  isBottleneck?: boolean;
  deviationTag?: 'expected' | 'missing' | 'additional' | 'repeated' | 'reordered';
  waitTimeHours?: number;
}

export interface WorkflowEdgeData {
  id: string;
  source: string;
  target: string;
  label?: string;
  frequency?: number;
  isBottleneckPath?: boolean;
  isDeviationPath?: boolean;
}

export interface DeviationItem {
  id: string;
  title: string;
  type: 'Missing Activity' | 'Additional Activity' | 'Repeated Task' | 'Reordered Sequence' | 'Parallel Bypass';
  frequency: number;
  frequencyPercent: number;
  impact: string;
  severity: 'High' | 'Medium' | 'Low';
  classification: DeviationCategory;
  description: string;
}

export interface AIInsightStatement {
  id: string;
  label: EpistemicLabel;
  text: string;
  reference?: string;
}

export interface AIInsight {
  id: string;
  title: string;
  summary: string;
  confidence: number;
  impactEstimate: string;
  recommendation: string;
  statements: AIInsightStatement[];
}

export interface SimulatorActivity {
  id: string;
  name: string;
  department: string;
  currentHours: number;
  minHours: number;
  maxHours: number;
  isBottleneck?: boolean;
}

export interface ProcessDefinition {
  id: string;
  name: string;
  department: string;
  totalCases: number;
  avgCompletionHours: number;
  efficiencyScore: number;
  expectedStepsCount: number;
  actualStepsCount: number;
  bottleneckCount: number;
  actualNodes: WorkflowNodeData[];
  actualEdges: WorkflowEdgeData[];
  expectedNodes: WorkflowNodeData[];
  expectedEdges: WorkflowEdgeData[];
  bottleneckMetrics: {
    activity: string;
    avgWaitHours: number;
    avgProcessHours: number;
    reworkRate: number;
    delayShare: number;
  }[];
  deviations: DeviationItem[];
  aiInsights: AIInsight[];
  simulatorActivities: SimulatorActivity[];
}

export interface ToastMessage {
  id: string;
  type: 'success' | 'error' | 'info' | 'warning';
  title: string;
  description?: string;
}

export interface DemoUser {
  name: string;
  email: string;
  role: string;
  organization: string;
}
