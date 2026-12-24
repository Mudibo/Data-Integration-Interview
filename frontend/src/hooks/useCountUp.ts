import { useEffect, useRef, useState } from 'react'
import { usePrefersReducedMotion } from './useMotion'

/**
 * Animates a number toward `target` with an ease-out curve. When the value
 * changes, the animation starts from the last displayed value. Reduced-motion
 * visitors, and environments without requestAnimationFrame, get the final
 * value immediately.
 */
export function useCountUp(target: number, duration = 900): number {
  const reduced = usePrefersReducedMotion()
  const [value, setValue] = useState(() => (reduced ? target : 0))
  const shownRef = useRef(value)

  useEffect(() => {
    const from = shownRef.current
    if (!Number.isFinite(target) || reduced || typeof requestAnimationFrame !== 'function') {
      shownRef.current = target
      setValue(target)
      return
    }
    if (from === target) return

    let frame = 0
    const start = performance.now()
    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration)
      const eased = 1 - Math.pow(1 - progress, 3)
      const next = Math.round(from + (target - from) * eased)
      shownRef.current = next
      setValue(next)
      if (progress < 1) frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [target, duration, reduced])

  return value
}
