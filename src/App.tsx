import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { AiAssistantPage } from './pages/AiAssistantPage'
import { AutomationsPage } from './pages/AutomationsPage'
import { CustomersPage } from './pages/CustomersPage'
import { DashboardPage } from './pages/DashboardPage'
import { InvoicesPage } from './pages/InvoicesPage'
import { ReportsPage } from './pages/ReportsPage'
import { SettingsPage } from './pages/SettingsPage'
import { TasksPage } from './pages/TasksPage'

function App() {
  return <Routes><Route element={<AppShell />}><Route index element={<DashboardPage />} /><Route path="invoices" element={<InvoicesPage />} /><Route path="customers" element={<CustomersPage />} /><Route path="tasks" element={<TasksPage />} /><Route path="ai-assistant" element={<AiAssistantPage />} /><Route path="automations" element={<AutomationsPage />} /><Route path="reports" element={<ReportsPage />} /><Route path="settings" element={<SettingsPage />} /></Route><Route path="*" element={<Navigate to="/" replace />} /></Routes>
}

export default App
