import {
  BarChart3,
  CircleHelp,
  Files,
  LayoutDashboard,
  LogOut,
  PanelLeftClose,
  PanelLeftOpen,
  Settings2,
  UsersRound,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'

const navigation: Array<{ id: string; label: string; icon: LucideIcon }> = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'runs', label: 'Payroll runs', icon: Files },
  { id: 'employees', label: 'Employees', icon: UsersRound },
  { id: 'reports', label: 'Reports', icon: BarChart3 },
  { id: 'settings', label: 'Settings', icon: Settings2 },
]

interface SidebarProps {
  activePage: string
  collapsed: boolean
  mobileOpen: boolean
  connectionState: { label: string; detail: string; tone: string }
  docsUrl: string
  isSuperadmin: boolean
  onNavigate: (page: string) => void
  onToggle: () => void
  onClose: () => void
  onSignOut: () => void
}

export default function Sidebar({
  activePage,
  collapsed,
  mobileOpen,
  connectionState,
  docsUrl,
  isSuperadmin,
  onNavigate,
  onToggle,
  onClose,
  onSignOut,
}: SidebarProps) {
  const visibleNavigation = isSuperadmin
    ? [...navigation, { id: 'admins', label: 'Administrators', icon: UsersRound }]
    : navigation
  const sidebarClass = [
    'sidebar',
    collapsed ? 'sidebar--collapsed' : '',
    mobileOpen ? 'sidebar--mobile-open' : '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <aside className={sidebarClass} aria-label="Main navigation">
      <div className="sidebar__brand">
        <span className="brand-mark" aria-hidden="true">
          e
        </span>
        <span className="brand-copy">
          <strong>ETAXFILER</strong>
        </span>
      </div>

      <div className="sidebar__section-label">
        <span>WORKSPACE</span>
        <button
          className="sidebar__collapse-button"
          type="button"
          onClick={onToggle}
          aria-label={
            mobileOpen
              ? 'Close navigation'
              : collapsed
                ? 'Expand sidebar'
                : 'Collapse sidebar'
          }
          title={
            mobileOpen
              ? 'Close navigation'
              : collapsed
                ? 'Expand sidebar'
                : 'Collapse sidebar'
          }
        >
          {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
        </button>
      </div>

      <nav className="sidebar__nav">
        {visibleNavigation.map(({ id, label, icon: Icon }) => (
          <button
            className={`sidebar__link ${activePage === id ? 'is-active' : ''}`}
            key={id}
            type="button"
            onClick={() => {
              onNavigate(id)
              onClose()
            }}
            title={collapsed ? label : undefined}
            aria-current={activePage === id ? 'page' : undefined}
          >
            <span className="sidebar__icon">
              <Icon size={18} strokeWidth={1.8} />
            </span>
            <span className="sidebar__link-label">{label}</span>
          </button>
        ))}
      </nav>

      <div className="sidebar__bottom">
        <a
          className="sidebar__help"
          href={docsUrl}
          target="_blank"
          rel="noreferrer"
        >
          <CircleHelp size={17} />
          <span>Help &amp; API docs</span>
        </a>
        <button
          className="sidebar__help sidebar__signout"
          onClick={onSignOut}
          title={collapsed ? 'Sign out' : undefined}
          type="button"
        >
          <LogOut size={17} aria-hidden="true" />
          <span>Sign out</span>
        </button>
        <div className="connection-card" title={connectionState.label}>
          <span
            className={`connection-card__dot connection-card__dot--${connectionState.tone}`}
          />
          <span className="connection-card__copy">
            <strong>{connectionState.label}</strong>
            <small>{connectionState.detail}</small>
          </span>
        </div>
      </div>
    </aside>
  )
}
