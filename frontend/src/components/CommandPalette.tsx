import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import {
  BarChart3,
  Files,
  LayoutDashboard,
  Search,
  Settings2,
  Upload,
  UsersRound,
  X,
} from 'lucide-react'

interface PaletteCommand {
  id: string
  label: string
  description: string
  icon: typeof Search
  action: () => void
}

export default function CommandPalette({
  open,
  onClose,
  onNavigate,
  onUpload,
  isSuperadmin,
}: {
  open: boolean
  onClose: () => void
  onNavigate: (page: string) => void
  onUpload: () => void
  isSuperadmin: boolean
}) {
  const [query, setQuery] = useState('')
  const [activeIndex, setActiveIndex] = useState(0)
  const inputRef = useRef<HTMLInputElement>(null)

  const commands = useMemo<PaletteCommand[]>(() => {
    const items: PaletteCommand[] = [
      { id: 'overview', label: 'Go to overview', description: 'Open payroll summary', icon: LayoutDashboard, action: () => onNavigate('overview') },
      { id: 'runs', label: 'Go to payroll runs', description: 'Search all run history', icon: Files, action: () => onNavigate('runs') },
      { id: 'employees', label: 'Go to employee lookup', description: 'Find an employee record', icon: UsersRound, action: () => onNavigate('employees') },
      { id: 'reports', label: 'Go to reports', description: 'Download a payroll report', icon: BarChart3, action: () => onNavigate('reports') },
      { id: 'settings', label: 'Go to settings', description: 'View API connection', icon: Settings2, action: () => onNavigate('settings') },
      { id: 'upload', label: 'Upload payroll CSV', description: 'Create a new payroll draft', icon: Upload, action: onUpload },
    ]
    if (isSuperadmin) {
      items.push({
        id: 'admins',
        label: 'Manage administrators',
        description: 'Invite or deactivate payroll admins',
        icon: UsersRound,
        action: () => onNavigate('admins'),
      })
    }
    const normalized = query.trim().toLowerCase()
    const filtered = normalized
      ? items.filter((item) => `${item.label} ${item.description}`.toLowerCase().includes(normalized))
      : items
    if (normalized) {
      filtered.unshift({
        id: 'search',
        label: `Search payroll runs for “${query.trim()}”`,
        description: 'Apply a server-side search across all pages',
        icon: Search,
        action: () => onNavigate(`runs?search=${encodeURIComponent(query.trim())}`),
      })
    }
    return filtered
  }, [isSuperadmin, onNavigate, onUpload, query])

  useEffect(() => {
    if (open) {
      window.requestAnimationFrame(() => inputRef.current?.focus())
    }
  }, [open])

  if (!open) return null

  function execute(index: number) {
    const command = commands[index]
    if (!command) return
    onClose()
    command.action()
  }

  return createPortal(
    <div className="palette-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
      <section aria-label="Command palette" aria-modal="true" className="command-palette" role="dialog">
        <div className="command-palette__search">
          <Search size={19} aria-hidden="true" />
          <input
            aria-label="Search commands"
            onChange={(event) => {
              setQuery(event.target.value)
              setActiveIndex(0)
            }}
            onKeyDown={(event) => {
              if (event.key === 'ArrowDown') {
                event.preventDefault()
                setActiveIndex((index) => Math.min(index + 1, commands.length - 1))
              } else if (event.key === 'ArrowUp') {
                event.preventDefault()
                setActiveIndex((index) => Math.max(index - 1, 0))
              } else if (event.key === 'Enter') {
                event.preventDefault()
                execute(activeIndex)
              }
            }}
            placeholder="Search pages, actions, or runs…"
            ref={inputRef}
            value={query}
          />
          <button aria-label="Close command palette" className="icon-button" onClick={onClose} type="button"><X size={18} /></button>
        </div>
        <p className="command-palette__hint">Navigate with ↑ ↓ · Select with Enter · Close with Esc</p>
        <div className="command-palette__results" role="listbox" aria-label="Available commands">
          {commands.length === 0 ? <p className="command-palette__empty">No commands match your search.</p> : commands.map((command, index) => {
            const Icon = command.icon
            return (
              <button
                aria-selected={activeIndex === index}
                className={`command-palette__item ${activeIndex === index ? 'is-active' : ''}`}
                key={command.id}
                onClick={() => execute(index)}
                onMouseEnter={() => setActiveIndex(index)}
                role="option"
                type="button"
              >
                <Icon size={18} aria-hidden="true" />
                <span><strong>{command.label}</strong><small>{command.description}</small></span>
              </button>
            )
          })}
        </div>
      </section>
    </div>,
    document.body,
  )
}
