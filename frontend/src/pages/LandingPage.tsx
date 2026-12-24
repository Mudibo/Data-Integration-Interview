import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
} from 'react'
import {
  ArrowRight,
  Check,
  FileCheck,
  LayoutDashboard,
  Lock,
  Search,
  Send,
  ShieldCheck,
  Upload,
} from 'lucide-react'
import '../landing.css'
import { useReveal, usePrefersReducedMotion, useScrollEffects } from '../hooks/useMotion'
import { navigate } from '../routing/navigation'

const PREVIEW_PROGRESS = { 1: '33%', 2: '66%', 3: '100%' } as const
type PreviewStep = keyof typeof PREVIEW_PROGRESS

type RevealDirection = 'rise' | 'left' | 'right' | 'fly-left' | 'fly-right' | 'fly-up'

function goTo(path: string) {
  return (event: MouseEvent<HTMLAnchorElement>) => {
    event.preventDefault()
    navigate(path)
  }
}

/**
 * Class and inline style for a scroll reveal. When motion is off this returns
 * nothing, so the element renders fully visible with no hidden starting state.
 */
function revealProps(motion: boolean, direction: RevealDirection, shown: boolean, delay = 0) {
  if (!motion) return { className: '', style: undefined }
  return {
    className: `landing-reveal landing-reveal--${direction}${shown ? ' is-in' : ''}`,
    style: { '--delay': `${delay}ms` } as CSSProperties,
  }
}

/** Counts from 0 up to `to` once `active`. Renders the final value straight away when motion is off. */
function CountUp({
  to,
  decimals = 0,
  active,
  motion,
}: {
  to: number
  decimals?: number
  active: boolean
  motion: boolean
}) {
  const [value, setValue] = useState(motion ? 0 : to)

  useEffect(() => {
    if (!motion || !active) return
    let frame = 0
    const start = performance.now()
    const duration = 1400
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / duration)
      setValue(to * (1 - Math.pow(1 - t, 3)))
      if (t < 1) frame = window.requestAnimationFrame(tick)
    }
    frame = window.requestAnimationFrame(tick)
    return () => window.cancelAnimationFrame(frame)
  }, [active, motion, to])

  const shown = motion ? value : to
  return (
    <>
      {shown.toLocaleString('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
      })}
    </>
  )
}

function LandingStat({
  label,
  to,
  decimals,
  suffix = '',
  index,
  motion,
}: {
  label: string
  to: number
  decimals?: number
  suffix?: string
  index: number
  motion: boolean
}) {
  const { ref, shown } = useReveal<HTMLDivElement>(motion)
  const rv = revealProps(motion, 'rise', shown, index * 120)
  return (
    <div ref={ref} className={`landing-stat ${rv.className}`} style={rv.style}>
      <dt>{label}</dt>
      <dd>
        <CountUp to={to} decimals={decimals} active={shown} motion={motion} />
        {suffix}
      </dd>
    </div>
  )
}

function SectionHead({
  eyebrow,
  title,
  motion,
  children,
}: {
  eyebrow: string
  title: string
  motion: boolean
  children: ReactNode
}) {
  const { ref, shown } = useReveal<HTMLDivElement>(motion)
  const rv = revealProps(motion, 'rise', shown)
  return (
    <div ref={ref} className={`landing-section__head ${rv.className}`} style={rv.style}>
      <div>
        <p className="landing-eyebrow">{eyebrow}</p>
        <h2>{title}</h2>
      </div>
      <p>{children}</p>
    </div>
  )
}

function LandingStepCard({
  icon,
  num,
  title,
  index,
  motion,
  children,
}: {
  icon: ReactNode
  num: string
  title: string
  index: number
  motion: boolean
  children: ReactNode
}) {
  const { ref, shown } = useReveal<HTMLLIElement>(motion)
  const rv = revealProps(motion, 'rise', shown, index * 140)
  return (
    <li ref={ref} className={`landing-step ${rv.className}`} style={rv.style}>
      <div className="landing-step__top">
        <span className="landing-step__icon">{icon}</span>
        <span className="landing-step__num">{num}</span>
      </div>
      <h4>{title}</h4>
      <p>{children}</p>
    </li>
  )
}

function LandingPathCard({
  tone,
  href,
  icon,
  title,
  description,
  points,
  cta,
  direction,
  motion,
}: {
  tone: 'demo' | 'admin'
  href: string
  icon: ReactNode
  title: string
  description: string
  points: string[]
  cta: string
  direction: RevealDirection
  motion: boolean
}) {
  const { ref, shown } = useReveal<HTMLAnchorElement>(motion)
  const rv = revealProps(motion, direction, shown)

  // Mouse-only 3D tilt and cursor spotlight. Touch and pen input is ignored.
  function handlePointerMove(event: PointerEvent<HTMLAnchorElement>) {
    if (!motion || event.pointerType !== 'mouse') return
    const el = event.currentTarget
    const rect = el.getBoundingClientRect()
    const x = (event.clientX - rect.left) / rect.width
    const y = (event.clientY - rect.top) / rect.height
    el.style.transform =
      `perspective(900px) rotateX(${((0.5 - y) * 6).toFixed(2)}deg) ` +
      `rotateY(${((x - 0.5) * 8).toFixed(2)}deg) translateY(-4px)`
    el.style.setProperty('--spot-x', `${(x * 100).toFixed(1)}%`)
    el.style.setProperty('--spot-y', `${(y * 100).toFixed(1)}%`)
  }

  function resetTilt(event: PointerEvent<HTMLAnchorElement>) {
    event.currentTarget.style.transform = ''
  }

  return (
    <a
      ref={ref}
      className={`landing-path${tone === 'demo' ? ' landing-path--demo' : ''} ${rv.className}`}
      href={href}
      onClick={goTo(href)}
      onPointerLeave={resetTilt}
      onPointerMove={handlePointerMove}
      style={rv.style}
    >
      <span className="landing-path__icon">{icon}</span>
      <h3>{title}</h3>
      <p>{description}</p>
      <ul>
        {points.map((point) => (
          <li key={point}>
            <Check size={17} aria-hidden="true" /> {point}
          </li>
        ))}
      </ul>
      <span className="landing-path__cta">
        {cta} <ArrowRight size={19} aria-hidden="true" />
      </span>
    </a>
  )
}

export function LandingPage({ docsUrl }: { docsUrl: string }) {
  const rootRef = useRef<HTMLDivElement>(null)
  const motion = !usePrefersReducedMotion()
  const scrolled = useScrollEffects(rootRef)
  const [previewStep, setPreviewStep] = useState<PreviewStep>(2)

  // Publish the real header height so the phone hero can fill exactly the rest of the screen.
  const navRef = useRef<HTMLElement>(null)
  useEffect(() => {
    const root = rootRef.current
    const nav = navRef.current
    if (!root || !nav) return
    const sync = () => root.style.setProperty('--landing-nav-h', `${nav.offsetHeight}px`)
    sync()
    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', sync)
      return () => window.removeEventListener('resize', sync)
    }
    const observer = new ResizeObserver(sync)
    observer.observe(nav)
    return () => observer.disconnect()
  }, [])

  const heroText = useReveal<HTMLDivElement>(motion)
  const card = useReveal<HTMLDivElement>(motion)
  const receipt = useReveal<HTMLDivElement>(motion)
  const stepsGrid = useReveal<HTMLOListElement>(motion)
  const proof = useReveal<HTMLDivElement>(motion)

  const heroTextRv = revealProps(motion, 'left', heroText.shown)
  const cardRv = revealProps(motion, 'fly-right', card.shown, 120)
  const receiptRv = revealProps(motion, 'fly-up', receipt.shown, 380)
  const proofRv = revealProps(motion, 'rise', proof.shown)

  return (
    <div ref={rootRef} className={`landing${motion ? ' landing--motion' : ''}`}>
      <header ref={navRef} className={`landing-nav${scrolled ? ' is-scrolled' : ''}`}>
        <div className="landing-wrap landing-nav__inner">
          <a className="landing-brand" href="/" onClick={goTo('/')}>
            <span className="landing-brand__mark" aria-hidden="true">e</span>
            <span>
              <strong>ETAXFILER</strong>
              <small>PAYROLL OPERATIONS</small>
            </span>
          </a>
          <nav className="landing-nav__links" aria-label="Primary">
            <a className="is-current" href="#how">How it works</a>
            <a href="#paths">Explore</a>
            <a href="#proof">Demo numbers</a>
            <a href={docsUrl} rel="noopener noreferrer" target="_blank">Help &amp; API docs</a>
          </nav>
          <div className="landing-nav__actions">
            <a className="landing-btn landing-btn--ghost landing-btn--sm" href="/login" onClick={goTo('/login')}>
              <ShieldCheck size={16} aria-hidden="true" /> Admin sign in
            </a>
          </div>
        </div>
      </header>

      <section className="landing-hero">
        <div className="landing-wrap landing-hero__grid">
          <div ref={heroText.ref} className={`landing-hero__text ${heroTextRv.className}`} style={heroTextRv.style}>
            <div className="landing-hero__copy">
              <span className="landing-pill">
                <span className="landing-pill__dot" aria-hidden="true" />
                Gateway connected · all systems operational
              </span>
              <h1 className="landing-hero__title">
                Payroll you can <em>check</em>, trust and submit in one calm workspace.
              </h1>
              <p className="landing-hero__lede">
                Upload a payroll file, catch rejected rows before they reach the gateway,
                and keep a clear receipt for every batch. Start with the synthetic demo,
                or sign in to the protected admin workspace.
              </p>
            </div>
            <div className="landing-hero__ctas">
              <a className="landing-btn landing-btn--primary landing-btn--lg" href="/demo" onClick={goTo('/demo')}>
                Explore the live demo <ArrowRight size={18} aria-hidden="true" />
              </a>
              <a className="landing-btn landing-btn--ghost landing-btn--lg" href="/login" onClick={goTo('/login')}>
                <Lock size={17} aria-hidden="true" /> Admin sign in
              </a>
            </div>
            <ul className="landing-trust">
              <li><span className="landing-tick"><Check size={14} aria-hidden="true" /></span> Read-only demo</li>
              <li><span className="landing-tick"><Check size={14} aria-hidden="true" /></span> Email OTP sign-in</li>
              <li><span className="landing-tick"><Check size={14} aria-hidden="true" /></span> Receipt per batch</li>
            </ul>
          </div>

          <div className="landing-preview">
            <div ref={card.ref} className={`landing-card ${cardRv.className}`} style={cardRv.style}>
              <div className="landing-card__greet">
                <div>
                  <p className="landing-eyebrow landing-eyebrow--small">GOOD MORNING</p>
                  <h3>Your November payroll is almost ready</h3>
                  <small>
                    Step <b>{previewStep} of 3</b> · click a step to see what happens there
                  </small>
                </div>
                <span className="landing-badge landing-badge--warn">3 to review</span>
              </div>

              <div className="landing-steps" role="tablist" aria-label="Payroll steps">
                {([
                  [1, 'Upload'],
                  [2, 'Review'],
                  [3, 'Submit'],
                ] as const).map(([step, label]) => (
                  <button
                    key={step}
                    aria-controls="landing-preview-panel"
                    aria-selected={previewStep === step}
                    className={previewStep === step ? 'landing-steps__tab is-active' : 'landing-steps__tab'}
                    onClick={() => setPreviewStep(step)}
                    role="tab"
                    type="button"
                  >
                    <span className="landing-steps__n">{step}</span>
                    {label}
                  </button>
                ))}
              </div>

              <div className="landing-preview__panel" id="landing-preview-panel" role="tabpanel">
                {previewStep === 1 && (
                  <>
                    <div className="landing-panel-title">November payroll.csv <span>186 rows read</span></div>
                    <div className="landing-row">
                      <span className="landing-file-icon">CSV</span>
                      <div><strong>File checked</strong><small>Headers and row counts match the template</small></div>
                      <span className="landing-badge landing-badge--ok">Passed</span>
                    </div>
                  </>
                )}
                {previewStep === 2 && (
                  <>
                    <div className="landing-panel-title">Exceptions to review <span>3 of 186 rows</span></div>
                    <div className="landing-row">
                      <span className="landing-file-icon">!</span>
                      <div><strong>Missing tax code</strong><small>Row 42 · held back, clean rows stay saved</small></div>
                      <span className="landing-badge landing-badge--warn">Review</span>
                    </div>
                    <div className="landing-row">
                      <span className="landing-file-icon">!</span>
                      <div><strong>Duplicate employee ID</strong><small>Row 97 · matches an existing record</small></div>
                      <span className="landing-badge landing-badge--warn">Review</span>
                    </div>
                  </>
                )}
                {previewStep === 3 && (
                  <>
                    <div className="landing-panel-title">Gateway submission <span>Starts after review</span></div>
                    <div className="landing-row">
                      <span className="landing-file-icon"><Send size={16} aria-hidden="true" /></span>
                      <div><strong>183 rows ready</strong><small>Batches are sent in order with a receipt each</small></div>
                      <span className="landing-badge landing-badge--info">Ready</span>
                    </div>
                  </>
                )}
                <div className="landing-progress" aria-hidden="true">
                  <i style={{ width: PREVIEW_PROGRESS[previewStep] }} />
                </div>
                <div className="landing-progress-labels">
                  <span>{['Step 1 complete', 'Data review', 'Ready to submit'][previewStep - 1]}</span>
                  <span>{previewStep === 2 ? 'Takes about 2 minutes' : PREVIEW_PROGRESS[previewStep]}</span>
                </div>
              </div>
            </div>

            <div ref={receipt.ref} className={`landing-receipt ${receiptRv.className}`} style={receiptRv.style}>
              <small>GATEWAY RECEIPT · BATCH 1</small>
              <strong>186 / 186 accepted</strong>
              <p>Receipt saved to the audit trail.</p>
              <div className="landing-receipt__bar" aria-hidden="true"><i /><i /><i /><i /></div>
            </div>
          </div>
        </div>
      </section>

      <section className="landing-section" id="paths">
        <div className="landing-wrap">
          <SectionHead eyebrow="CHOOSE YOUR PATH" title="Are you looking around, or running payroll today?" motion={motion}>
            Both paths use the same interface. The demo is read-only and synthetic,
            so you can explore without touching real employee data.
          </SectionHead>
          <div className="landing-paths">
            <LandingPathCard
              tone="demo"
              href="/demo"
              icon={<LayoutDashboard size={26} aria-hidden="true" />}
              title="I want to explore"
              description="Browse sample runs, search the synthetic history and preview a sanitized processing report."
              points={[
                'Sample run history with search and filters',
                'Validation examples and gateway receipts',
                'No sign-in required',
              ]}
              cta="Open the demo workspace"
              direction="fly-left"
              motion={motion}
            />
            <LandingPathCard
              tone="admin"
              href="/login"
              icon={<ShieldCheck size={26} aria-hidden="true" />}
              title="I run payroll"
              description="Sign in with your administrator account. Every sign-in is confirmed with a one-time code sent to your email."
              points={[
                'Upload and validate payroll files',
                'Resolve exceptions before submission',
                'Full audit trail for every run',
              ]}
              cta="Sign in to your workspace"
              direction="fly-right"
              motion={motion}
            />
          </div>
        </div>
      </section>

      <section className="landing-section landing-section--tight" id="how">
        <div className="landing-wrap">
          <SectionHead eyebrow="HOW IT WORKS" title="From upload to submission, one step at a time." motion={motion}>
            Each stage tells you what is done, what needs attention and what happens
            next, so nothing is submitted by surprise.
          </SectionHead>
          <ol
            ref={stepsGrid.ref}
            className={`landing-steps-grid${motion && stepsGrid.shown ? ' is-drawn' : ''}`}
          >
            <LandingStepCard
              index={0}
              motion={motion}
              icon={<Upload size={24} aria-hidden="true" />}
              num="STEP 01"
              title="Upload your file"
            >
              Drop in a CSV. We check the headers and row count against the template before anything else happens.
            </LandingStepCard>
            <LandingStepCard
              index={1}
              motion={motion}
              icon={<Search size={24} aria-hidden="true" />}
              num="STEP 02"
              title="Review exceptions"
            >
              Rejected or conflicting rows are held back with a plain-language reason. Clean rows stay saved while you work.
            </LandingStepCard>
            <LandingStepCard
              index={2}
              motion={motion}
              icon={<FileCheck size={24} aria-hidden="true" />}
              num="STEP 03"
              title="Submit with a receipt"
            >
              Batches go to the payroll gateway in order. Every accepted or rejected batch gets a receipt for your audit trail.
            </LandingStepCard>
          </ol>
        </div>
      </section>

      <section className="landing-section landing-section--tight" id="proof">
        <div className="landing-wrap">
          <div ref={proof.ref} className={`landing-proof ${proofRv.className}`} style={proofRv.style}>
            <div>
              <p className="landing-eyebrow">FROM THE DEMO DATASET</p>
              <h2>Numbers you can explore, all synthetic.</h2>
              <p>Figures come from the isolated demo dataset. No real employee records are used or shown.</p>
            </div>
            <dl className="landing-stats">
              <LandingStat index={0} motion={motion} to={128} label="sample runs in the demo" />
              <LandingStat index={1} motion={motion} to={4820} label="rows processed across 24 files" />
              <LandingStat index={2} motion={motion} to={97.8} decimals={1} suffix="%" label="gateway acceptance rate" />
              <LandingStat index={3} motion={motion} to={0} label="employee-level records exposed" />
            </dl>
          </div>
        </div>
      </section>

      <footer className="landing-footer">
        <div className="landing-wrap landing-footer__inner">
          <div className="landing-brand landing-brand--footer">
            <span className="landing-brand__mark" aria-hidden="true">e</span>
            <span>
              <strong>ETAXFILER</strong>
              <small>PAYROLL OPERATIONS</small>
            </span>
          </div>
          <nav className="landing-footer__links" aria-label="Footer">
            <a href="/demo" onClick={goTo('/demo')}>Demo</a>
            <a href="/login" onClick={goTo('/login')}>Admin sign in</a>
            <a href={docsUrl} rel="noopener noreferrer" target="_blank">Help &amp; API docs</a>
          </nav>
          <p>© 2026 Etaxfiler · Demo data is synthetic</p>
        </div>
      </footer>
    </div>
  )
}
