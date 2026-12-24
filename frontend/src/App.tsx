import { lazy, useCallback, useEffect, useState } from 'react'
import { useAuth } from './auth/AuthProvider'
import CommandPalette from './components/CommandPalette'
import RunDetailsDrawer from './components/RunDetailsDrawer'
import SectionBoundary from './components/SectionBoundary'
import Sidebar from './components/Sidebar'
import Toast from './components/Toast'
import TopBar from './components/TopBar'
import UploadDialog from './components/UploadDialog'
import { useCommandPalette } from './hooks/useCommandPalette'
import { useRunHistory } from './hooks/useRunHistory'
import {
  ForcedPasswordChangePage,
  InvitationAcceptancePage,
  LoginPage,
  PasswordResetConfirmationPage,
  PasswordResetRequestPage,
} from './pages/PublicPages'
import { LandingPage } from './pages/LandingPage'
import { navigate, useBrowserLocation } from './routing/navigation'
import './App.css'
import './responsive.css'
import './auth.css'

const OverviewPage = lazy(() => import('./pages/OverviewPage'))
const RunsPage = lazy(() => import('./pages/RunsPage'))
const EmployeeLookupPage = lazy(() => import('./pages/EmployeeLookupPage'))
const ReportsPage = lazy(() => import('./pages/ReportsPage'))
const SettingsPage = lazy(() => import('./pages/SettingsPage'))
const AdminManagementPage = lazy(() => import('./pages/AdminManagementPage'))
const DemoPage = lazy(() => import('./pages/DemoPage'))

const API_DOCS_URL =
  import.meta.env.VITE_API_DOCS_URL || 'http://127.0.0.1:8000/docs'

function getConnectionState(loading: boolean, error: string, hasData: boolean) {
  if (error) {
    return { label: 'API unavailable', detail: 'Check the backend connection', tone: 'error' }
  }
  if (loading && !hasData) {
    return { label: 'Connecting', detail: 'Checking payroll API', tone: 'loading' }
  }
  return { label: 'API connected', detail: 'Payroll service is reachable', tone: 'success' }
}

/**
 * Glides the page back to the start of the selected section. Visitors who have
 * asked for reduced motion get an instant jump instead.
 */
function scrollWorkspaceToTop() {
  if (typeof window.scrollTo !== 'function') return
  const reduced =
    typeof window.matchMedia === 'function' &&
    window.matchMedia('(prefers-reduced-motion: reduce)').matches
  window.scrollTo({ top: 0, behavior: reduced ? 'auto' : 'smooth' })
}

function LoadingScreen({ label }: { label: string }) {
  return <main className="page-content"><div className="page-loading" role="status"><span className="spinner" />{label}</div></main>
}

function App() {
  const location = useBrowserLocation()
  const pathname = window.location.pathname
  const { user, loading: authLoading, restoreError, signOut } = useAuth()
  const history = useRunHistory(Boolean(user))
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false)
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [selectedRunId, setSelectedRunId] = useState('')
  const [toastMessage, setToastMessage] = useState('')
  const palette = useCommandPalette()
  const activePage = pathname.startsWith('/admin/')
    ? pathname.slice('/admin/'.length).split('/')[0]
    : 'overview'

  useEffect(() => {
    if (authLoading) return
    if (pathname.startsWith('/admin') && !user) {
      navigate('/login', true)
      return
    }
    if (pathname.startsWith('/admin') && user?.must_change_password) {
      navigate('/change-password', true)
      return
    }
    if (pathname === '/change-password' && !user) {
      navigate('/login', true)
      return
    }
    if (pathname === '/change-password' && user && !user.must_change_password) {
      navigate('/admin', true)
      return
    }
    if (pathname === '/admin/admins' && user?.role !== 'superadmin') {
      navigate('/admin/overview', true)
    }
    if (pathname === '/login' && user) {
      navigate(user.must_change_password ? '/change-password' : '/admin', true)
    }
  }, [authLoading, location, pathname, user])

  const notify = useCallback((message: string) => {
    setToastMessage(message)
  }, [])

  const closeRunDetails = useCallback(() => {
    setSelectedRunId('')
  }, [])

  const openWorkspacePage = useCallback((page: string) => {
    navigate(`/admin/${page}`)
    setMobileSidebarOpen(false)
    scrollWorkspaceToTop()
  }, [])

  function toggleSidebar() {
    if (window.innerWidth <= 860) {
      setMobileSidebarOpen((open) => !open)
      return
    }
    setSidebarCollapsed((collapsed) => !collapsed)
  }

  function handleUploadComplete(run: { id: string; filename: string }) {
    setUploadOpen(false)
    history.refresh()
    setSelectedRunId(run.id)
    notify(`Draft created for ${run.filename}. Review it before processing.`)
  }

  async function handleSignOut() {
    try {
      await signOut()
      navigate('/', true)
    } catch (error) {
      notify(error instanceof Error ? error.message : 'Signed out locally; the server session could not be cleared.')
      navigate('/', true)
    }
  }

  if (authLoading && (pathname.startsWith('/admin') || pathname === '/change-password')) {
    return <LoadingScreen label="Restoring administrator session…" />
  }

  if (pathname === '/demo') {
    return (
      <SectionBoundary label="public demo">
        <DemoPage />
      </SectionBoundary>
    )
  }
  if (pathname === '/login') {
    const params = new URLSearchParams(window.location.search)
    const initialNotice = params.has('passwordChanged')
      ? 'Your password was updated. Sign in with your new password.'
      : params.has('registered')
        ? 'Your invitation was accepted. Sign in to continue.'
        : restoreError
    return <LoginPage initialNotice={initialNotice} />
  }
  if (pathname === '/register') return <InvitationAcceptancePage />
  if (pathname === '/forgot-password') return <PasswordResetRequestPage />
  if (pathname === '/reset-password') return <PasswordResetConfirmationPage />
  if (pathname === '/change-password') {
    return user ? <ForcedPasswordChangePage /> : <LoadingScreen label="Redirecting to sign in…" />
  }
  if (!pathname.startsWith('/admin')) return <LandingPage docsUrl={API_DOCS_URL} />
  if (!user) return <LoadingScreen label="Redirecting to sign in…" />
  const currentUser = user
  if (currentUser.must_change_password) return <LoadingScreen label="Opening password setup…" />

  const connectionState = getConnectionState(
    history.loading,
    history.error,
    Boolean(history.data),
  )

  function renderActivePage() {
    if (activePage === 'runs') {
      return (
        <RunsPage
          data={history.data}
          error={history.error}
          loading={history.loading}
          offset={history.offset}
          pageSize={history.pageSize}
          search={history.search}
          status={history.status}
          onRefresh={history.refresh}
          onSearch={history.updateSearch}
          onStatus={history.updateStatus}
          onNextPage={history.goToNextPage}
          onPreviousPage={history.goToPreviousPage}
          onSelectRun={(run) => setSelectedRunId(run.id)}
        />
      )
    }
    if (activePage === 'employees') return <EmployeeLookupPage />
    if (activePage === 'reports') {
      return <ReportsPage runs={history.data?.items || []} onDownloaded={notify} />
    }
    if (activePage === 'settings') {
      return <SettingsPage docsUrl={API_DOCS_URL} connectionState={connectionState} />
    }
    if (activePage === 'admins' && currentUser.role === 'superadmin') {
      return <AdminManagementPage />
    }
    return (
      <OverviewPage
        data={history.data}
        error={history.error}
        loading={history.loading}
        onRefresh={history.refresh}
        onSelectRun={(run) => setSelectedRunId(run.id)}
        onViewRuns={() => openWorkspacePage('runs')}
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
        isSuperadmin={currentUser.role === 'superadmin'}
        onNavigate={openWorkspacePage}
        onToggle={toggleSidebar}
        onClose={() => setMobileSidebarOpen(false)}
        onSignOut={() => void handleSignOut()}
      />
      {mobileSidebarOpen && <button className="sidebar-backdrop" type="button" onClick={() => setMobileSidebarOpen(false)} aria-label="Close navigation" />}
      <div className={`workspace ${sidebarCollapsed ? 'workspace--collapsed' : ''}`}>
        <TopBar
          activePage={activePage}
          onMenuClick={toggleSidebar}
          onUpload={() => setUploadOpen(true)}
          onOpenCommands={palette.show}
          userEmail={currentUser.email}
        />
        <SectionBoundary key={activePage} label={activePage}>
          {renderActivePage()}
        </SectionBoundary>
      </div>
      {uploadOpen && <UploadDialog onClose={() => setUploadOpen(false)} onUploaded={handleUploadComplete} />}
      {selectedRunId && <RunDetailsDrawer runId={selectedRunId} onClose={closeRunDetails} onRunUpdated={history.refresh} onNotify={notify} />}
      <Toast message={toastMessage} onClose={() => setToastMessage('')} />
      <CommandPalette
        key={palette.session}
        open={palette.open}
        onClose={palette.hide}
        onNavigate={(page) => {
          const [section, search] = page.split('?search=')
          if (section === 'runs' && search) {
            history.updateSearch(decodeURIComponent(search))
          }
          openWorkspacePage(section)
        }}
        onUpload={() => setUploadOpen(true)}
        isSuperadmin={currentUser.role === 'superadmin'}
      />
    </div>
  )
}

export default App
