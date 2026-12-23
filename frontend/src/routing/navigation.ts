import { useEffect, useState } from 'react'

export function navigate(path: string, replace = false): void {
  if (replace) {
    window.history.replaceState(null, '', path)
  } else {
    window.history.pushState(null, '', path)
  }
  window.dispatchEvent(new PopStateEvent('popstate'))
}

export function useBrowserLocation(): string {
  const [location, setLocation] = useState(
    () => window.location.pathname + window.location.search,
  )

  useEffect(() => {
    const update = () =>
      setLocation(window.location.pathname + window.location.search)
    window.addEventListener('popstate', update)
    return () => window.removeEventListener('popstate', update)
  }, [])

  return location
}
