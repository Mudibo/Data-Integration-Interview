import { Command, Menu, Plus } from 'lucide-react'

const TODAY_LABEL = new Intl.DateTimeFormat('en-KE', {
  weekday: 'short',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
}).format(new Date())

const PAGE_CONTEXTS: Record<string, string> = {
  overview: 'Payroll overview',
  runs: 'Run history',
  employees: 'Employee records',
  reports: 'Reports',
  settings: 'Settings',
  admins: 'Administrator access',
}

interface TopBarProps {
  activePage: string
  userEmail: string
  onMenuClick: () => void
  onUpload: () => void
  onOpenCommands: () => void
}

export default function TopBar({ activePage, userEmail, onMenuClick, onUpload, onOpenCommands }: TopBarProps) {
  return (
    <header className="topbar">
      <button
        className="icon-button topbar__menu"
        type="button"
        onClick={onMenuClick}
        aria-label="Open navigation"
      >
        <Menu size={21} />
      </button>

      <div className="topbar__page-context">
        <span>{PAGE_CONTEXTS[activePage] || PAGE_CONTEXTS.overview}</span>
      </div>

      <div className="topbar__actions">
        <span className="topbar__date">{TODAY_LABEL}</span>
        <span className="topbar__user">{userEmail}</span>
        <button className="button button--secondary topbar__commands" onClick={onOpenCommands} type="button" aria-label="Open command palette">
          <Command size={16} /><span>Search</span><kbd>Ctrl K</kbd>
        </button>
        <button
          aria-label="Upload payroll"
          className="button button--primary topbar__upload"
          onClick={onUpload}
        >
          <Plus size={17} />
          <span className="topbar__upload-full">Upload payroll</span>
          <span className="topbar__upload-short">Upload</span>
        </button>
      </div>
    </header>
  )
}
