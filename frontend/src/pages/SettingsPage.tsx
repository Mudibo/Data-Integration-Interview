import { ExternalLink, ServerCog } from 'lucide-react'
import { getApiBaseUrl } from '../api/client'

export default function SettingsPage({
  docsUrl,
  connectionState,
}: {
  docsUrl: string
  connectionState: { label: string; detail: string; tone: string }
}) {
  return (
    <main className="page-content">
      <div className="page-heading page-heading--compact">
        <div>
          <p className="eyebrow">PREFERENCES</p>
          <h1>Settings</h1>
          <p>Review the connection used by this dashboard.</p>
        </div>
      </div>

      <section className="card settings-card">
        <span className="settings-card__icon">
          <ServerCog size={21} />
        </span>
        <div>
          <h2>Payroll API</h2>
          <p>Dashboard data is loaded from the configured payroll backend.</p>
          <dl className="settings-list">
            <div>
              <dt>Connection</dt>
              <dd>
                <span
                  className={`connection-card__dot connection-card__dot--${connectionState.tone}`}
                />
                {connectionState.label}
              </dd>
            </div>
            <div>
              <dt>API base URL</dt>
              <dd>
                <code>{getApiBaseUrl()}</code>
              </dd>
            </div>
          </dl>
          <a
            className="text-link"
            href={docsUrl}
            target="_blank"
            rel="noreferrer"
          >
            Open API documentation <ExternalLink size={15} />
          </a>
        </div>
      </section>
    </main>
  )
}
