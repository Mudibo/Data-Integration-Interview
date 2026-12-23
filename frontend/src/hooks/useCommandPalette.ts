import { useCallback, useEffect, useState } from 'react'

export function useCommandPalette() {
  const [open, setOpen] = useState(false)
  const [session, setSession] = useState(0)
  const show = useCallback(() => {
    setSession((current) => current + 1)
    setOpen(true)
  }, [])
  const hide = useCallback(() => setOpen(false), [])

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSession((current) => current + 1)
        setOpen((current) => !current)
      }
      if (event.key === 'Escape') setOpen(false)
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [])

  return { open, show, hide, session }
}
