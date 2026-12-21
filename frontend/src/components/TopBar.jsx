import { Menu, Plus } from 'lucide-react'

const TODAY_LABEL = new Intl.DateTimeFormat('en-KE', {
  weekday: 'short',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
}).format(new Date())

const PAGE_CONTEXTS = {
  overview: 'Payroll overview',
  runs: 'Run history',
  employees: 'Employee records',
  reports: 'Reports',
  settings: 'Settings',
}

export default function TopBar({ activePage, onMenuClick, onUpload }) {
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
