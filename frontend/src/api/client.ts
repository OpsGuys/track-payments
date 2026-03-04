const API_BASE = import.meta.env.VITE_API_URL || ''

export interface Invoice {
  id: string
  invoice_type: string
  source: string
  external_id: string | null
  created_at: string
  updated_at: string
  due_date: string | null
  client_name: string | null
  address: string | null
  client_number: string | null
  total_amount: string | null
  total_consumption_kwh: string | null
  total_consumption_mwh: string | null
  currency: string | null
  billing_period: string | null
  billing_date: string | null
  contract_number: string | null
  contract_or_asset_description: string | null
  amount: string | null
  lease_type: string | null
  raw_metadata: Record<string, unknown> | null
}

export interface InvoiceListResponse {
  items: Invoice[]
  total: number
}

export async function fetchInvoices(params: {
  type?: string
  from?: string
  to?: string
  skip?: number
  limit?: number
}): Promise<InvoiceListResponse> {
  const sp = new URLSearchParams()
  if (params.type) sp.set('type', params.type)
  if (params.from) sp.set('from', params.from)
  if (params.to) sp.set('to', params.to)
  if (params.skip != null) sp.set('skip', String(params.skip))
  if (params.limit != null) sp.set('limit', String(params.limit))
  const res = await fetch(`${API_BASE}/api/invoices?${sp}`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function runEmailJob(): Promise<{ ok: boolean; processed: number }> {
  const res = await fetch(`${API_BASE}/api/jobs/run-email`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function runGasJob(): Promise<{ ok: boolean; processed: number }> {
  const res = await fetch(`${API_BASE}/api/jobs/run-gas`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function runLeasingJob(): Promise<{ ok: boolean; processed: number }> {
  const res = await fetch(`${API_BASE}/api/jobs/run-leasing`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// --- Settings ---

export interface EmailSettingsResponse {
  email_host: string
  email_port: number
  email_use_ssl: boolean
  email_user: string
  has_password: boolean
  email_lookback_months: number
  updated_at: string | null
}

export interface EmailSettingsPayload {
  email_host: string
  email_port: number
  email_use_ssl: boolean
  email_user: string
  email_password: string
  email_lookback_months: number
}

export async function getEmailSettings(): Promise<EmailSettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings/email`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function saveEmailSettings(data: EmailSettingsPayload): Promise<EmailSettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings/email`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export interface EmailTestResult {
  success: boolean
  message: string
}

export async function testEmailSettings(): Promise<EmailTestResult> {
  const res = await fetch(`${API_BASE}/api/settings/email/test`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

// --- Gas portal settings ---

export interface GasSettingsResponse {
  gas_username: string
  has_password: boolean
  updated_at: string | null
}

export interface GasSettingsPayload {
  gas_username: string
  gas_password: string
}

export interface GasTestResult {
  success: boolean
  message: string
}

export async function getGasSettings(): Promise<GasSettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings/gas`)
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function saveGasSettings(data: GasSettingsPayload): Promise<GasSettingsResponse> {
  const res = await fetch(`${API_BASE}/api/settings/gas`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
  })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}

export async function testGasSettings(): Promise<GasTestResult> {
  const res = await fetch(`${API_BASE}/api/settings/gas/test`, { method: 'POST' })
  if (!res.ok) throw new Error(await res.text())
  return res.json()
}
