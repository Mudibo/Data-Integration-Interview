import { useCallback, useState } from 'react'
import RunDetailsDrawer from './components/RunDetailsDrawer'
import Sidebar from './components/Sidebar'
import Toast from './components/Toast'
import TopBar from './components/TopBar'
import UploadDialog from './components/UploadDialog'
import EmployeeLookupPage from './pages/EmployeeLookupPage'
import OverviewPage from './pages/OverviewPage'
import ReportsPage from './pages/ReportsPage'
import RunsPage from './pages/RunsPage'
import SettingsPage from './pages/SettingsPage'
import { useRunHistory } from './hooks/useRunHistory'
import './App.css'
import './responsive.css'

const API_DOCS_URL =
  import.meta.env.VITE_API_DOCS_URL || 'http://127.0.0.1:8000/docs'

function getConnectionState(loading, error, data) {
  if (error) {
    return { label: 'API unavailable', detail: 'Check the backend connection', tone: 'error' }
  }
  if (loading && !data) {
    return { label: 'Connecting', detail: 'Checking payroll API', tone: 'loading' }
  }
  return { label: 'API connected', detail: 'Payroll service is reachable', tone: 'success' }
}

function App() {
  const history = useRunHistory()
  const [activePage, setActivePage] = useState('overview')
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [selectedRunId, setSelectedRunId] = useState('')
  const [toastMessage, setToastMessage] = useState('')

  const connectionState = getConnectionState(
    history.loading,
    history.error,
    history.data,
  )

  const notify = useCallback((message) => {
    setToastMessage(message)
  }, [])

  const closeRunDetails = useCallback(() => {
    setSelectedRunId('')
  }, [])

  function toggleSidebar() {
    if (window.innerWidth <= 860) {
      setMobileSidebarOpen((open) => !open)
      return
    }

    setSidebarCollapsed((collapsed) => !collapsed)
  }

  function handleUploadComplete(run) {
    setUploadOpen(false)
    history.refresh()
    setSelectedRunId(run.id)
    notify(`Payroll run started for ${run.filename}.`)
  }

  function renderActivePage() {
    if (activePage === 'runs') {
      return (
        <RunsPage
          data={history.data}
          error={history.error}
          loading={history.loading}
          offset={history.offset}
          pageSize={history.pageSize}
          onRefresh={history.refresh}
          onNextPage={history.goToNextPage}
          onPreviousPage={history.goToPreviousPage}
          onSelectRun={(run) => setSelectedRunId(run.id)}
        />
      )
    }

    if (activePage === 'employees') {
      return <EmployeeLookupPage />
    }

    if (activePage === 'reports') {
      return (
        <ReportsPage
          runs={history.data?.items || []}
          onDownloaded={notify}
        />
      )
    }

    if (activePage === 'settings') {
      return (
        <SettingsPage
          docsUrl={API_DOCS_URL}
          connectionState={connectionState}
        />
      )
    }

    return (
      <OverviewPage
        data={history.data}
        error={history.error}
        loading={history.loading}
        onRefresh={history.refresh}
        onSelectRun={(run) => setSelectedRunId(run.id)}
        onViewRuns={() => setActivePage('runs')}
      />
    )
  }

  return (
    <div className="app-shell">
      <Sidebar
        activePage={activePage}
        collapsed={sidebarCollapsed}
        mobileOpen={mobileSidebarOpen}
        connectionState={connectionState}
        docsUrl={API_DOCS_URL}
        onNavigate={setActivePage}
        onToggle={toggleSidebar}
        onClose={() => setMobileSidebarOpen(false)}
      />

      {mobileSidebarOpen && (
        <button
          className="sidebar-backdrop"
          type="button"
          onClick={() => setMobileSidebarOpen(false)}
          aria-label="Close navigation"
        />
      )}

      <div
        className={`workspace ${sidebarCollapsed ? 'workspace--collapsed' : ''}`}
      >
        <TopBar
          activePage={activePage}
          onMenuClick={toggleSidebar}
          onUpload={() => setUploadOpen(true)}
        />
        {renderActivePage()}
      </div>

      {uploadOpen && (
        <UploadDialog
          onClose={() => setUploadOpen(false)}
          onUploaded={handleUploadComplete}
        />
      )}

      {selectedRunId && (
        <RunDetailsDrawer
          runId={selectedRunId}
          onClose={closeRunDetails}
          onRunUpdated={history.refresh}
          onNotify={notify}
        />
      )}

      <Toast message={toastMessage} onClose={() => setToastMessage('')} />
    </div>
  )
}

export default App
