import { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom';

import ProtectedRoute from './ProtectedRoute';
import AdminRoute from './AdminRoute';
import Layout from '../components/shared/Layout';

const OverviewPage = lazy(() => import('../pages/OverviewPage'));
const AIWorkspacePage = lazy(() => import('../pages/AIWorkspacePage'));
const NewTaskPage = lazy(() => import('../pages/NewTaskPage'));
const TasksSessionsPage = lazy(() => import('../pages/TasksSessionsPage'));
const TaskDetailPage = lazy(() => import('../pages/TaskDetailPage'));
const AgentManagementPage = lazy(() => import('../pages/AgentManagementPage'));
const MultiAgentWorkspacePage = lazy(() => import('../pages/MultiAgentWorkspacePage'));
const InvestigationsWorkspacePage = lazy(() => import('../pages/InvestigationsWorkspacePage'));
const WorkflowBuilderPage = lazy(() => import('../pages/WorkflowBuilderPage'));
const ExplorationGraphPage = lazy(() => import('../pages/ExplorationGraphPage'));
const TrafficIntelligencePage = lazy(() => import('../pages/TrafficIntelligencePage'));
const EvidenceExplorerPage = lazy(() => import('../pages/EvidenceExplorerPage'));
const DecisionsPage = lazy(() => import('../pages/DecisionsPage'));
const DefenceReadinessPage = lazy(() => import('../pages/DefenceReadinessPage'));
const EvaluationsDashboardPage = lazy(() => import('../pages/EvaluationsDashboardPage'));
const RecoveryWorkspacePage = lazy(() => import('../pages/RecoveryWorkspacePage'));
const WorkersDispatchPage = lazy(() => import('../pages/WorkersDispatchPage'));
const KnowledgeMemoryPage = lazy(() => import('../pages/KnowledgeMemoryPage'));
const FindingsPage = lazy(() => import('../pages/FindingsPage'));
const ApprovalsPage = lazy(() => import('../pages/ApprovalsPage'));
const ModelProvidersPage = lazy(() => import('../pages/ModelProvidersPage'));
const ToolsPage = lazy(() => import('../pages/ToolsPage'));
const ActivityLogsPage = lazy(() => import('../pages/ActivityLogsPage'));

const Dashboard = lazy(() => import('../pages/Dashboard'));
const AlertsPage = lazy(() => import('../pages/AlertsPage'));
const LoginPage = lazy(() => import('../pages/Login'));
const RegisterPage = lazy(() => import('../pages/RegisterPage'));
const MFAChallengePage = lazy(() => import('../pages/MFAChallengePage'));
const ForgotPasswordPage = lazy(() => import('../pages/ForgotPasswordPage'));
const CaseManagementPage = lazy(() => import('../pages/CaseManagementPage'));
const ComplianceReportingPage = lazy(() => import('../pages/ComplianceReportingPage'));
const AdminDashboard = lazy(() => import('../pages/AdminDashboard'));
const EventStreamViewer = lazy(() => import('../pages/EventStreamViewer'));
const AgentsManagementPage = lazy(() => import('../pages/AgentsManagementPage'));
const ThreatGraphIntelligencePage = lazy(() => import('../pages/ThreatGraphIntelligencePage'));
const ThreatIntelOSINTPage = lazy(() => import('../pages/ThreatIntelOSINTPage'));
const ThreatHuntingPage = lazy(() => import('../pages/ThreatHuntingPage'));
const GraphInvestigationPage = lazy(() => import('../pages/GraphInvestigationPage'));
const VulnerabilityScannerPage = lazy(() => import('../pages/VulnerabilityScannerPage'));
const CloudSecurityPage = lazy(() => import('../pages/CloudSecurityPage'));
const SiemIntegrationPage = lazy(() => import('../pages/SiemIntegrationPage'));
const SandboxPage = lazy(() => import('../pages/SandboxPage'));
const SelfHealingConsolePage = lazy(() => import('../pages/SelfHealingConsolePage'));
const AIDecisionLogPage = lazy(() => import('../pages/AIDecisionLogPage'));
const Marketplace = lazy(() => import('../pages/Marketplace'));
const LogViewer = lazy(() => import('../pages/LogViewer'));
const ConfigurationSettingsPage = lazy(() => import('../pages/ConfigurationSettingsPage'));
const SOARPage = lazy(() => import('../pages/SOARPage'));
const VulnerabilityManagementPage = lazy(() => import('../pages/VulnerabilityManagementPage'));
const SIEMPage = lazy(() => import('../pages/SIEMPage'));
const CompliancePage = lazy(() => import('../pages/CompliancePage'));
const ForensicsPage = lazy(() => import('../pages/ForensicsPage'));
const AttackGraphPage = lazy(() => import('../pages/AttackGraphPage'));
const NetworkOverviewPage = lazy(() => import('../pages/network/NetworkOverviewPage'));
const NetworkSegmentationPage = lazy(() => import('../pages/network/NetworkSegmentationPage'));
const NetworkThreatsPage = lazy(() => import('../pages/network/NetworkThreatsPage'));
const RedTeamPlaybookUI = lazy(() => import('../pages/RedTeamPlaybookUI'));

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/register', element: <RegisterPage /> },
  { path: '/mfa-challenge', element: <MFAChallengePage /> },
  { path: '/forgot-password', element: <ForgotPasswordPage /> },
  {
    path: '/',
    element: (
      <ProtectedRoute>
        <Layout />
      </ProtectedRoute>
    ),
    children: [
      { index: true, element: <Navigate to="/overview" replace /> },
      { path: 'overview', element: <OverviewPage /> },
      { path: 'workspace', element: <AIWorkspacePage /> },
      { path: 'tasks/new', element: <NewTaskPage /> },
      { path: 'tasks', element: <TasksSessionsPage /> },
      { path: 'tasks/:taskId', element: <TaskDetailPage /> },
      { path: 'agent-management', element: <AgentManagementPage /> },
      { path: 'multi-agent', element: <MultiAgentWorkspacePage /> },
      { path: 'investigations', element: <InvestigationsWorkspacePage /> },
      { path: 'workflows', element: <WorkflowBuilderPage /> },
      { path: 'exploration-graph', element: <ExplorationGraphPage /> },
      { path: 'traffic-intelligence', element: <TrafficIntelligencePage /> },
      { path: 'evidence', element: <EvidenceExplorerPage /> },
      { path: 'decisions', element: <DecisionsPage /> },
      { path: 'defence-readiness', element: <DefenceReadinessPage /> },
      { path: 'evaluations', element: <EvaluationsDashboardPage /> },
      { path: 'recovery', element: <RecoveryWorkspacePage /> },
      { path: 'workers', element: <WorkersDispatchPage /> },
      { path: 'memory', element: <KnowledgeMemoryPage /> },
      { path: 'knowledge', element: <Navigate to="/memory" replace /> },
      { path: 'findings', element: <FindingsPage /> },
      { path: 'approvals', element: <ApprovalsPage /> },
      { path: 'providers', element: <ModelProvidersPage /> },
      { path: 'tools', element: <ToolsPage /> },
      { path: 'activity', element: <ActivityLogsPage /> },
      { path: 'dashboard', element: <Dashboard /> },
      { path: 'alerts', element: <AlertsPage /> },
      {
        path: 'admin/dashboard',
        element: (
          <AdminRoute>
            <AdminDashboard />
          </AdminRoute>
        ),
      },
      { path: 'events', element: <EventStreamViewer /> },
      { path: 'agents', element: <AgentsManagementPage /> },
      { path: 'threat-graph', element: <ThreatGraphIntelligencePage /> },
      { path: 'threat-intel', element: <ThreatIntelOSINTPage /> },
      { path: 'threat-hunting', element: <ThreatHuntingPage /> },
      { path: 'graph-investigation', element: <GraphInvestigationPage /> },
      { path: 'vulnerability-scanner', element: <VulnerabilityScannerPage /> },
      { path: 'cloud-security', element: <CloudSecurityPage /> },
      { path: 'siem-integration', element: <SiemIntegrationPage /> },
      { path: 'sandbox', element: <SandboxPage /> },
      { path: 'self-healing', element: <SelfHealingConsolePage /> },
      { path: 'ai-decision-log', element: <AIDecisionLogPage /> },
      { path: 'marketplace', element: <Marketplace /> },
      { path: 'logs', element: <LogViewer /> },
      { path: 'settings', element: <ConfigurationSettingsPage /> },
      { path: 'case-management', element: <CaseManagementPage /> },
      { path: 'compliance-reporting', element: <ComplianceReportingPage /> },
      { path: 'soar', element: <SOARPage /> },
      { path: 'vulnerabilities', element: <VulnerabilityManagementPage /> },
      { path: 'siem', element: <SIEMPage /> },
      { path: 'compliance', element: <CompliancePage /> },
      { path: 'forensics', element: <ForensicsPage /> },
      { path: 'attack-graph', element: <AttackGraphPage /> },
      { path: 'network/overview', element: <NetworkOverviewPage /> },
      { path: 'network/segmentation', element: <NetworkSegmentationPage /> },
      { path: 'network/threats', element: <NetworkThreatsPage /> },
      { path: 'bas-validation', element: <RedTeamPlaybookUI /> },
    ],
  },
]);

const AppRouter = () => (
  <Suspense fallback={<div className="min-h-screen bg-[var(--soc-canvas)]" aria-label="Loading dashboard" />}>
    <RouterProvider router={router} />
  </Suspense>
);

export default AppRouter;
