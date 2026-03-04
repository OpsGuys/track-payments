import { useEffect, useState, useCallback } from 'react'
import { fetchInvoices, runLeasingJob, type Invoice } from '../api/client'
import { Pagination, DateRange, PageSize } from '../components/TableControls'

export default function Leases() {
  const [data, setData] = useState<{ items: Invoice[]; total: number } | null>(null)
  const [loading, setLoading] = useState(true)
  const [jobLoading, setJobLoading] = useState(false)
  const [error, setError] = useState('')

  const [skip, setSkip] = useState(0)
  const [limit, setLimit] = useState(25)
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')

  const load = useCallback(() => {
    setLoading(true)
    setError('')
    fetchInvoices({ type: 'leasing', skip, limit, from: from || undefined, to: to || undefined })
      .then(setData)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false))
  }, [skip, limit, from, to])

  useEffect(() => { load() }, [load])

  const handleDateChange = (f: string, t: string) => {
    setFrom(f)
    setTo(t)
    setSkip(0)
  }

  const handlePageSize = (size: number) => {
    setLimit(size)
    setSkip(0)
  }

  const runJob = () => {
    setJobLoading(true)
    setError('')
    runLeasingJob()
      .then(() => { setSkip(0); load() })
      .catch((e) => setError(String(e)))
      .finally(() => setJobLoading(false))
  }

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-2xl font-semibold text-slate-800">Leases</h2>
        <button
          onClick={runJob}
          disabled={jobLoading}
          className="px-4 py-2 bg-slate-700 text-white rounded hover:bg-slate-600 disabled:opacity-50 text-sm"
        >
          {jobLoading ? 'Parsing\u2026' : 'Parse leasing PDFs'}
        </button>
      </div>

      <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
        <DateRange from={from} to={to} onChange={handleDateChange} />
        <PageSize value={limit} onChange={handlePageSize} />
      </div>

      {error && <div className="mb-4 p-3 bg-red-50 text-red-700 text-sm rounded">{error}</div>}

      {loading && <p className="text-slate-500">Loading\u2026</p>}
      {!loading && data && (
        <div className="bg-white rounded-lg shadow overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left">
              <thead className="bg-slate-100 border-b border-slate-200">
                <tr>
                  <th className="p-3 font-medium text-slate-700">ID / Ref</th>
                  <th className="p-3 font-medium text-slate-700">Contract</th>
                  <th className="p-3 font-medium text-slate-700">Amount (EUR)</th>
                  <th className="p-3 font-medium text-slate-700">Due date</th>
                  <th className="p-3 font-medium text-slate-700">Type</th>
                  <th className="p-3 font-medium text-slate-700">Description</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((inv) => (
                  <tr key={inv.id} className="border-b border-slate-100 hover:bg-slate-50">
                    <td className="p-3 text-slate-800">{inv.external_id ?? '\u2014'}</td>
                    <td className="p-3 text-slate-800">{inv.contract_number ?? '\u2014'}</td>
                    <td className="p-3 text-slate-800">{inv.amount ?? '\u2014'}</td>
                    <td className="p-3 text-slate-800">{inv.due_date ?? '\u2014'}</td>
                    <td className="p-3 text-slate-800 capitalize">{inv.lease_type ?? '\u2014'}</td>
                    <td className="p-3 text-slate-600 max-w-md truncate">{inv.contract_or_asset_description ?? '\u2014'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.items.length === 0 && (
            <p className="p-6 text-slate-500 text-center">No leasing invoices found for the selected range.</p>
          )}
          <Pagination skip={skip} limit={limit} total={data.total} onPage={setSkip} />
        </div>
      )}
    </div>
  )
}
