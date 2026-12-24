import { useEffect, useRef, useState, type RefObject } from 'react'

const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

function supportsMatchMedia(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function'
}

/** True when the visitor has asked the OS/browser to reduce motion. */
export function usePrefersReducedMotion(): boolean {
  const [reduced, setReduced] = useState(
    () => supportsMatchMedia() && window.matchMedia(REDUCED_MOTION_QUERY).matches,
  )

  useEffect(() => {
    if (!supportsMatchMedia()) return
    const query = window.matchMedia(REDUCED_MOTION_QUERY)
    const onChange = () => setReduced(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  return reduced
}

/**
 * Reports once an element has scrolled into view. When motion is disabled, or
 * IntersectionObserver is unavailable, the element is treated as shown so
 * content is never left hidden.
 */
export function useReveal<T extends Element>(enabled: boolean) {
  const ref = useRef<T>(null)
  const observerSupported = typeof IntersectionObserver !== 'undefined'
  const [shown, setShown] = useState(() => !enabled || !observerSupported)

  useEffect(() => {
    const node = ref.current
    if (!enabled || shown || !node || !observerSupported) return
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry?.isIntersecting) {
          setShown(true)
          observer.disconnect()
        }
      },
      { threshold: 0.12, rootMargin: '0px 0px -8% 0px' },
    )
    observer.observe(node)
    return () => observer.disconnect()
  }, [enabled, shown, observerSupported])

  return { ref, shown }
}

/**
 * Publishes scroll position to CSS custom properties on `target`
 * (--scroll-y in px, --scroll-progress from 0 to 1) and returns whether the
 * page has scrolled past the top. Updates are batched to one per frame.
 */
export function useScrollEffects(target: RefObject<HTMLElement | null>): boolean {
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const root = target.current
    if (!root) return

    let frame = 0
    const update = () => {
      frame = 0
      const y = window.scrollY
      const max = document.documentElement.scrollHeight - window.innerHeight
      root.style.setProperty('--scroll-progress', max > 0 ? (y / max).toFixed(4) : '0')
      root.style.setProperty('--scroll-y', `${Math.round(y)}px`)
      setScrolled(y > 8)
    }
    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(update)
    }

    frame = window.requestAnimationFrame(update)
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => {
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
      window.cancelAnimationFrame(frame)
    }
  }, [target])

  return scrolled
}
