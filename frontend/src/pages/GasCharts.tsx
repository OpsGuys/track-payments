import { useEffect, useState, useMemo, useCallback } from 'react'
import { fetchInvoices, type Invoice } from '../api/client'
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Tooltip, Legend,
} from 'recharts'

const MONTHS = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
const MONTHS_FULL = ['January','February','March','April','May','June','July','August','September','October','November','December']

const tooltipStyle = { fontSize: 12, borderRadius: 6, border: '1px solid #e2e8f0' }

type RangePreset = '1m' | '3m' | '6m' | '1y' | 'all' | 'custom'
const PRESETS: { key: RangePreset; label: string }[] = [
  { key: '1m', label: '1M' },
  { key: '3m', label: '3M' },
  { key: '6m', label: '6M' },
  { key: '1y', label: '1Y' },
  { key: 'all', label: 'All' },
  { key: 'custom', label: 'Custom' },
]

function presetToSortKey(preset: RangePreset): string | null {
  if (preset === 'all') return null
  const now = new Date()
  const months = preset === '1m' ? 1 : preset === '3m' ? 3 : preset === '6m' ? 6 : 12
  now.setMonth(now.getMonth() - months)
  return `${now.getFullYear()}-${String(now.getMonth()).padStart(2, '0')}`
}

function dateToSortKey(d: string): string {
  const dt = new Date(d)
  return `${dt.getFullYear()}-${String(dt.getMonth()).padStart(2, '0')}`
}

function usePeriodFilter(data: AggregatedPeriod[]) {
  const [preset, setPreset] = useState<RangePreset>('all')
  const [customFrom, setCustomFrom] = useState('')
  const [customTo, setCustomTo] = useState('')

  const filtered = useMemo(() => {
    if (preset === 'custom') {
      const from = customFrom ? dateToSortKey(customFrom) : null
      const to = customTo ? dateToSortKey(customTo) : null
      return data.filter((p) => {
        if (from && p.sortKey < from) return false
        if (to && p.sortKey > to) return false
        return true
      })
    }
    const minKey = presetToSortKey(preset)
    if (!minKey) return data
    return data.filter((p) => p.sortKey >= minKey)
  }, [data, preset, customFrom, customTo])

  return { filtered, preset, setPreset, customFrom, setCustomFrom, customTo, setCustomTo }
}

function PeriodPicker({
  preset, onPreset, customFrom, customTo, onCustomFrom, onCustomTo,
}: {
  preset: RangePreset
  onPreset: (p: RangePreset) => void
  customFrom: string
  customTo: string
  onCustomFrom: (v: string) => void
  onCustomTo: (v: string) => void
}) {
  return (
    <div className="flex items-center gap-1.5 flex-wrap">
      {PRESETS.map((p) => (
        <button
          key={p.key}
          onClick={() => onPreset(p.key)}
          className={`px-2 py-0.5 text-xs rounded border transition-colors ${
            preset === p.key
              ? 'bg-slate-700 text-white border-slate-700'
              : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
          }`}
        >
          {p.label}
        </button>
      ))}
      {preset === 'custom' && (
        <div className="flex items-center gap-1 ml-1">
          <input type="date" value={customFrom} onChange={(e) => onCustomFrom(e.target.value)}
            className="text-xs border border-slate-300 rounded px-1.5 py-0.5 text-slate-600" />
          <span className="text-xs text-slate-400">&ndash;</span>
          <input type="date" value={customTo} onChange={(e) => onCustomTo(e.target.value)}
            className="text-xs border border-slate-300 rounded px-1.5 py-0.5 text-slate-600" />
        </div>
      )}
    </div>
  )
}

function billingKey(inv: Invoice): string {
  return inv.billing_date ?? inv.due_date ?? ''
}

interface AggregatedPeriod {
  period: string
  sortKey: string
  mwh: number
  cost: number
  year: number
  month: number
}

function aggregateByPeriod(invoices: Invoice[]): AggregatedPeriod[] {
  const map = new Map<string, { period: string; sortKey: string; mwh: number; cost: number; year: number; month: number }>()

  for (const inv of invoices) {
    const key = billingKey(inv)
    if (!key) continue
    const d = new Date(key)
    const y = d.getFullYear()
    const m = d.getMonth()
    const periodLabel = inv.billing_period ?? `${MONTHS_FULL[m]} ${y}`
    const mapKey = `${y}-${String(m).padStart(2, '0')}`

    const existing = map.get(mapKey)
    const mwh = parseFloat(inv.total_consumption_mwh ?? '0')
    const cost = parseFloat(inv.total_amount ?? '0')

    if (existing) {
      existing.cost += cost
      existing.mwh = Math.max(existing.mwh, mwh)
    } else {
      map.set(mapKey, { period: periodLabel, sortKey: mapKey, mwh, cost, year: y, month: m })
    }
  }

  return Array.from(map.values())
    .sort((a, b) => a.sortKey.localeCompare(b.sortKey))
    .map((p) => ({ ...p, cost: Math.round(p.cost * 100) / 100, mwh: Math.round(p.mwh * 1000) / 1000 }))
}

// ---------------------------------------------------------------------------
// Hook: load all gas invoices once
// ---------------------------------------------------------------------------
function useGasInvoices() {
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [loading, setLoading] = useState(true)

  const reload = useCallback(() => {
    setLoading(true)
    fetchInvoices({ type: 'gas', limit: 200 })
      .then((d) => setInvoices(d.items))
      .catch(() => {})
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => { reload() }, [reload])

  const aggregated = useMemo(() => aggregateByPeriod(invoices), [invoices])

  return { aggregated, loading, reload }
}

// ---------------------------------------------------------------------------
// Chart 1: Consumption over time
// ---------------------------------------------------------------------------
function ConsumptionChart({ data }: { data: AggregatedPeriod[] }) {
  const { filtered, preset, setPreset, customFrom, setCustomFrom, customTo, setCustomTo } = usePeriodFilter(data)
  if (data.length < 2) return null
  return (
    <div className="bg-white rounded-lg shadow p-5">
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h3 className="text-sm font-medium text-slate-700">Consumption (MWh)</h3>
        <PeriodPicker preset={preset} onPreset={setPreset}
          customFrom={customFrom} customTo={customTo} onCustomFrom={setCustomFrom} onCustomTo={setCustomTo} />
      </div>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={filtered} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="period" tick={{ fontSize: 10, fill: '#64748b' }} angle={-30} textAnchor="end" height={50} />
          <YAxis tick={{ fontSize: 11, fill: '#0ea5e9' }} />
          <Tooltip contentStyle={tooltipStyle} />
          <Line type="monotone" dataKey="mwh" name="MWh" stroke="#0ea5e9" strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Chart 2: Cost over time
// ---------------------------------------------------------------------------
function CostChart({ data }: { data: AggregatedPeriod[] }) {
  const { filtered, preset, setPreset, customFrom, setCustomFrom, customTo, setCustomTo } = usePeriodFilter(data)
  if (data.length < 2) return null
  return (
    <div className="bg-white rounded-lg shadow p-5">
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h3 className="text-sm font-medium text-slate-700">Cost (EUR)</h3>
        <PeriodPicker preset={preset} onPreset={setPreset}
          customFrom={customFrom} customTo={customTo} onCustomFrom={setCustomFrom} onCustomTo={setCustomTo} />
      </div>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={filtered} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="period" tick={{ fontSize: 10, fill: '#64748b' }} angle={-30} textAnchor="end" height={50} />
          <YAxis tick={{ fontSize: 11, fill: '#f97316' }} />
          <Tooltip contentStyle={tooltipStyle} />
          <Line type="monotone" dataKey="cost" name="Cost" stroke="#f97316" strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Chart 3: Unit price (cost / MWh) over time
// ---------------------------------------------------------------------------
function UnitPriceChart({ data }: { data: AggregatedPeriod[] }) {
  const { filtered, preset, setPreset, customFrom, setCustomFrom, customTo, setCustomTo } = usePeriodFilter(data)
  const points = useMemo(
    () => filtered
      .map((p) => ({
        period: p.period,
        pricePerMwh: p.mwh > 0 ? Math.round((p.cost / p.mwh) * 100) / 100 : 0,
      }))
      .filter((p) => p.pricePerMwh > 0),
    [filtered],
  )
  if (data.length < 2) return null

  return (
    <div className="bg-white rounded-lg shadow p-5">
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h3 className="text-sm font-medium text-slate-700">Unit price (EUR / MWh)</h3>
        <PeriodPicker preset={preset} onPreset={setPreset}
          customFrom={customFrom} customTo={customTo} onCustomFrom={setCustomFrom} onCustomTo={setCustomTo} />
      </div>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={points} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis dataKey="period" tick={{ fontSize: 10, fill: '#64748b' }} angle={-30} textAnchor="end" height={50} />
          <YAxis tick={{ fontSize: 11, fill: '#8b5cf6' }} />
          <Tooltip contentStyle={tooltipStyle} />
          <Line type="monotone" dataKey="pricePerMwh" name="Price / MWh" stroke="#8b5cf6" strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Chart 4: Period comparison
// ---------------------------------------------------------------------------
function getYears(data: AggregatedPeriod[]): number[] {
  const s = new Set<number>()
  data.forEach((p) => s.add(p.year))
  return Array.from(s).sort()
}

const COMPARE_COLORS = ['#0ea5e9', '#f97316', '#8b5cf6', '#10b981', '#ef4444', '#6366f1']

interface ComparePoint {
  month: string
  [key: string]: string | number | undefined
}

function PeriodCompare({ data, metric }: { data: AggregatedPeriod[]; metric: 'mwh' | 'cost' | 'pricePerMwh' }) {
  const years = useMemo(() => getYears(data), [data])
  const [selectedYears, setSelectedYears] = useState<number[]>([])

  useEffect(() => {
    if (years.length > 0 && selectedYears.length === 0) {
      setSelectedYears(years.slice(-2))
    }
  }, [years, selectedYears.length])

  const toggleYear = (y: number) => {
    setSelectedYears((prev) =>
      prev.includes(y) ? prev.filter((x) => x !== y) : [...prev, y].sort(),
    )
  }

  const chartData = useMemo<ComparePoint[]>(() => {
    const costByYM: Record<string, Record<number, number>> = {}
    const mwhByYM: Record<string, Record<number, number>> = {}
    for (let m = 0; m < 12; m++) { costByYM[MONTHS[m]] = {}; mwhByYM[MONTHS[m]] = {} }

    data.forEach((p) => {
      if (!selectedYears.includes(p.year)) return
      const mo = MONTHS[p.month]
      costByYM[mo][p.year] = (costByYM[mo][p.year] ?? 0) + p.cost
      mwhByYM[mo][p.year] = Math.max(mwhByYM[mo][p.year] ?? 0, p.mwh)
    })

    return MONTHS.map((mo) => {
      const row: ComparePoint = { month: mo }
      selectedYears.forEach((y) => {
        let v: number | undefined
        if (metric === 'pricePerMwh') {
          const c = costByYM[mo]?.[y]
          const m = mwhByYM[mo]?.[y]
          v = c && m && m > 0 ? Math.round((c / m) * 100) / 100 : undefined
        } else {
          const raw = metric === 'mwh' ? mwhByYM[mo]?.[y] : costByYM[mo]?.[y]
          v = raw ? Math.round(raw * 100) / 100 : undefined
        }
        if (v) row[String(y)] = v
      })
      return row
    })
  }, [data, selectedYears, metric])

  const label = metric === 'mwh' ? 'Consumption (MWh)' : metric === 'cost' ? 'Cost (EUR)' : 'Price per MWh (EUR)'

  return (
    <div className="bg-white rounded-lg shadow p-5">
      <div className="flex items-center justify-between mb-3 flex-wrap gap-2">
        <h3 className="text-sm font-medium text-slate-700">{label} &mdash; period comparison</h3>
        <div className="flex gap-1.5 flex-wrap">
          {years.map((y) => (
            <button
              key={y}
              onClick={() => toggleYear(y)}
              className={`px-2.5 py-1 text-xs rounded border transition-colors ${
                selectedYears.includes(y)
                  ? 'bg-slate-700 text-white border-slate-700'
                  : 'bg-white text-slate-600 border-slate-300 hover:bg-slate-50'
              }`}
            >
              {y}
            </button>
          ))}
        </div>
      </div>

      {selectedYears.length === 0 ? (
        <p className="text-slate-400 text-sm py-8 text-center">Select at least one year to compare.</p>
      ) : (
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={chartData} margin={{ top: 5, right: 20, bottom: 5, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748b' }} />
            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
            <Tooltip contentStyle={tooltipStyle} />
            <Legend wrapperStyle={{ fontSize: 12 }} />
            {selectedYears.map((y, i) => (
              <Bar key={y} dataKey={String(y)} name={String(y)} fill={COMPARE_COLORS[i % COMPARE_COLORS.length]} radius={[3, 3, 0, 0]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------
export default function GasCharts() {
  const { aggregated, loading } = useGasInvoices()

  if (loading) return <p className="text-slate-500">Loading charts\u2026</p>
  if (aggregated.length < 2) {
    return (
      <div>
        <h2 className="text-2xl font-semibold text-slate-800 mb-4">Gas Charts</h2>
        <p className="text-slate-500">Not enough data to display charts. Fetch invoices first from the Gas page.</p>
      </div>
    )
  }

  return (
    <div>
      <h2 className="text-2xl font-semibold text-slate-800 mb-6">Gas Charts</h2>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mb-6">
        <ConsumptionChart data={aggregated} />
        <CostChart data={aggregated} />
      </div>

      <div className="mb-6">
        <UnitPriceChart data={aggregated} />
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mb-6">
        <PeriodCompare data={aggregated} metric="mwh" />
        <PeriodCompare data={aggregated} metric="cost" />
      </div>

      <div className="mb-6">
        <PeriodCompare data={aggregated} metric="pricePerMwh" />
      </div>
    </div>
  )
}
