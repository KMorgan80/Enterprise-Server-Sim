import { Routes, Route } from 'react-router-dom'
import NavBar from './components/NavBar'
import NotificationTray from './components/NotificationTray'
import { usePolling } from './hooks/usePolling'
import OverviewPage    from './pages/OverviewPage'
import ServersPage     from './pages/ServersPage'
import GatewayPage     from './pages/GatewayPage'
import UsersPage       from './pages/UsersPage'
import UserDetailPage  from './pages/UserDetailPage'
import DevelopersPage  from './pages/DevelopersPage'
import AnomaliesPage   from './pages/AnomaliesPage'
import ConfigPage      from './pages/ConfigPage'

export default function App() {
  const { data: summary } = usePolling('/api/overview/summary', 10_000)
  const criticalCount = summary?.critical_alerts ?? 0

  return (
    <div className="flex min-h-screen bg-gray-900">
      <NavBar criticalCount={criticalCount} />
      <main className="ml-48 flex-1 p-6 overflow-auto">
        <Routes>
          <Route path="/"              element={<OverviewPage />}   />
          <Route path="/servers"       element={<ServersPage />}    />
          <Route path="/gateway"       element={<GatewayPage />}    />
          <Route path="/users"         element={<UsersPage />}      />
          <Route path="/users/:userId" element={<UserDetailPage />} />
          <Route path="/developers"    element={<DevelopersPage />} />
          <Route path="/anomalies"     element={<AnomaliesPage />}  />
          <Route path="/config"        element={<ConfigPage />}     />
        </Routes>
      </main>
      <NotificationTray />
    </div>
  )
}
