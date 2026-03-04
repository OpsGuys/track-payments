import { useEffect, useState } from 'react'
import {
  getEmailSettings,
  saveEmailSettings,
  testEmailSettings,
  getGasSettings,
  saveGasSettings,
  testGasSettings,
  type EmailSettingsResponse,
  type GasSettingsResponse,
} from '../api/client'

function EmailSection() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<{ success: boolean; message: string } | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState<EmailSettingsResponse | null>(null)

  const [host, setHost] = useState('')
  const [port, setPort] = useState(993)
  const [useSsl, setUseSsl] = useState(true)
  const [user, setUser] = useState('')
  const [password, setPassword] = useState('')
  const [lookbackMonths, setLookbackMonths] = useState(1)

  useEffect(() => {
    getEmailSettings()
      .then((s) => {
        setStatus(s)
        setHost(s.email_host)
        setPort(s.email_port)
        setUseSsl(s.email_use_ssl)
        setUser(s.email_user)
        setLookbackMonths(s.email_lookback_months)
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false))
  }, [])

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    setError('')
    try {
      const result = await saveEmailSettings({
        email_host: host,
        email_port: port,
        email_use_ssl: useSsl,
        email_user: user,
        email_password: password,
        email_lookback_months: lookbackMonths,
      })
      setStatus(result)
      setPassword('')
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    } catch (e) {
      setError(String(e))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p className="text-slate-500 text-sm">Loading email settings...</p>

  return (
    <section className="bg-white rounded-lg shadow p-6">
      <h3 className="text-lg font-medium text-slate-800 mb-1">Email (IMAP)</h3>
      <p className="text-sm text-slate-500 mb-4">
        Configure the email account to fetch Electrohold electricity invoices from.
      </p>

      {status?.updated_at && (
        <div className="mb-4 flex items-center gap-2 text-sm">
          <span className={`inline-block w-2 h-2 rounded-full ${status.has_password ? 'bg-green-500' : 'bg-amber-400'}`} />
          <span className="text-slate-600">
            {status.has_password ? 'Configured' : 'Password not set'}
            {status.updated_at && <> &middot; last updated {new Date(status.updated_at).toLocaleString()}</>}
          </span>
        </div>
      )}

      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">IMAP Host</label>
            <input
              type="text"
              value={host}
              onChange={(e) => setHost(e.target.value)}
              placeholder="imap.mail.me.com"
              className="w-full border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Port</label>
            <input
              type="number"
              value={port}
              onChange={(e) => setPort(Number(e.target.value))}
              className="w-full border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
            />
          </div>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="checkbox"
            id="use-ssl"
            checked={useSsl}
            onChange={(e) => setUseSsl(e.target.checked)}
            className="rounded border-slate-300"
          />
          <label htmlFor="use-ssl" className="text-sm text-slate-700">Use SSL</label>
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Email address</label>
          <input
            type="email"
            value={user}
            onChange={(e) => setUser(e.target.value)}
            placeholder="user@example.com"
            className="w-full border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Password / App-specific password
            {status?.has_password && (
              <span className="ml-2 text-xs font-normal text-slate-400">(saved, leave blank to keep)</span>
            )}
          </label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={status?.has_password ? '\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022' : 'Enter password'}
            className="w-full border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Look back period (months)</label>
          <p className="text-xs text-slate-400 mb-1">How far back to search for invoices when fetching from email.</p>
          <input
            type="number"
            min={1}
            max={24}
            value={lookbackMonths}
            onChange={(e) => setLookbackMonths(Math.max(1, Number(e.target.value)))}
            className="w-24 border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>
      </div>

      {error && <div className="mt-4 p-3 bg-red-50 text-red-700 text-sm rounded">{error}</div>}
      {saved && <div className="mt-4 p-3 bg-green-50 text-green-700 text-sm rounded">Settings saved successfully.</div>}
      {testResult && (
        <div className={`mt-4 p-3 text-sm rounded ${testResult.success ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
          {testResult.message}
        </div>
      )}

      <div className="mt-6 flex gap-3">
        <button
          onClick={handleSave}
          disabled={saving || !host || !user}
          className="px-5 py-2 bg-slate-700 text-white rounded hover:bg-slate-600 disabled:opacity-50 text-sm"
        >
          {saving ? 'Saving...' : 'Save'}
        </button>
        <button
          onClick={async () => {
            setTesting(true)
            setTestResult(null)
            setError('')
            try {
              const result = await testEmailSettings()
              setTestResult(result)
            } catch (e) {
              setError(String(e))
            } finally {
              setTesting(false)
            }
          }}
          disabled={testing || !status?.has_password}
          className="px-5 py-2 border border-slate-300 text-slate-700 rounded hover:bg-slate-50 disabled:opacity-50 text-sm"
        >
          {testing ? 'Testing...' : 'Test connection'}
        </button>
      </div>
    </section>
  )
}

function GasSection() {
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [testing, setTesting] = useState(false)
  const [testResult, setTestResult] = useState<{ success: boolean; message: string } | null>(null)
  const [error, setError] = useState('')
  const [status, setStatus] = useState<GasSettingsResponse | null>(null)

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  useEffect(() => {
    getGasSettings()
      .then((s) => {
        setStatus(s)
        setUsername(s.gas_username)
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false))
  }, [])

  const handleSave = async () => {
    setSaving(true)
    setSaved(false)
    setError('')
    try {
      const result = await saveGasSettings({
        gas_username: username,
        gas_password: password,
      })
      setStatus(result)
      setPassword('')
      setSaved(true)
      setTimeout(() => setSaved(false), 3000)
    } catch (e) {
      setError(String(e))
    } finally {
      setSaving(false)
    }
  }

  if (loading) return <p className="text-slate-500 text-sm">Loading gas settings...</p>

  return (
    <section className="bg-white rounded-lg shadow p-6">
      <h3 className="text-lg font-medium text-slate-800 mb-1">Gas Portal</h3>
      <p className="text-sm text-slate-500 mb-4">
        Credentials for <a href="https://invoice.gas-elinpelin.eu" target="_blank" rel="noreferrer" className="text-blue-600 hover:underline">invoice.gas-elinpelin.eu</a> to fetch gas invoices.
      </p>

      {status?.updated_at && (
        <div className="mb-4 flex items-center gap-2 text-sm">
          <span className={`inline-block w-2 h-2 rounded-full ${status.has_password ? 'bg-green-500' : 'bg-amber-400'}`} />
          <span className="text-slate-600">
            {status.has_password ? 'Configured' : 'Password not set'}
            {status.updated_at && <> &middot; last updated {new Date(status.updated_at).toLocaleString()}</>}
          </span>
        </div>
      )}

      <div className="space-y-4">
        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">Username</label>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="Your gas portal username"
            className="w-full border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-slate-700 mb-1">
            Password
            {status?.has_password && (
              <span className="ml-2 text-xs font-normal text-slate-400">(saved, leave blank to keep)</span>
            )}
          </label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={status?.has_password ? '\u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022' : 'Enter password'}
            className="w-full border border-slate-300 rounded px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
          />
        </div>
      </div>

      {error && <div className="mt-4 p-3 bg-red-50 text-red-700 text-sm rounded">{error}</div>}
      {saved && <div className="mt-4 p-3 bg-green-50 text-green-700 text-sm rounded">Settings saved successfully.</div>}
      {testResult && (
        <div className={`mt-4 p-3 text-sm rounded ${testResult.success ? 'bg-green-50 text-green-700' : 'bg-red-50 text-red-700'}`}>
          {testResult.message}
        </div>
      )}

      <div className="mt-6 flex gap-3">
        <button
          onClick={handleSave}
          disabled={saving || !username}
          className="px-5 py-2 bg-slate-700 text-white rounded hover:bg-slate-600 disabled:opacity-50 text-sm"
        >
          {saving ? 'Saving...' : 'Save'}
        </button>
        <button
          onClick={async () => {
            setTesting(true)
            setTestResult(null)
            setError('')
            try {
              const result = await testGasSettings()
              setTestResult(result)
            } catch (e) {
              setError(String(e))
            } finally {
              setTesting(false)
            }
          }}
          disabled={testing || !status?.has_password}
          className="px-5 py-2 border border-slate-300 text-slate-700 rounded hover:bg-slate-50 disabled:opacity-50 text-sm"
        >
          {testing ? 'Testing...' : 'Test connection'}
        </button>
      </div>
    </section>
  )
}

export default function Settings() {
  return (
    <div className="max-w-2xl space-y-8">
      <h2 className="text-2xl font-semibold text-slate-800">Settings</h2>
      <EmailSection />
      <GasSection />
    </div>
  )
}
