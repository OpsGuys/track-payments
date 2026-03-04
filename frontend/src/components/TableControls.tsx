interface PaginationProps {
  skip: number
  limit: number
  total: number
  onPage: (skip: number) => void
}

export function Pagination({ skip, limit, total, onPage }: PaginationProps) {
  const page = Math.floor(skip / limit) + 1
  const totalPages = Math.max(1, Math.ceil(total / limit))

  return (
    <div className="flex items-center justify-between px-3 py-2 border-t border-slate-200 text-sm text-slate-600">
      <span>
        Showing {total === 0 ? 0 : skip + 1}\u2013{Math.min(skip + limit, total)} of {total}
      </span>
      <div className="flex items-center gap-1">
        <button
          onClick={() => onPage(0)}
          disabled={page <= 1}
          className="px-2 py-1 rounded hover:bg-slate-100 disabled:opacity-30 disabled:cursor-default"
          title="First page"
        >
          &laquo;
        </button>
        <button
          onClick={() => onPage(Math.max(0, skip - limit))}
          disabled={page <= 1}
          className="px-2 py-1 rounded hover:bg-slate-100 disabled:opacity-30 disabled:cursor-default"
        >
          &lsaquo;
        </button>
        <span className="px-3 py-1 text-slate-700 font-medium">
          {page} / {totalPages}
        </span>
        <button
          onClick={() => onPage(skip + limit)}
          disabled={page >= totalPages}
          className="px-2 py-1 rounded hover:bg-slate-100 disabled:opacity-30 disabled:cursor-default"
        >
          &rsaquo;
        </button>
        <button
          onClick={() => onPage((totalPages - 1) * limit)}
          disabled={page >= totalPages}
          className="px-2 py-1 rounded hover:bg-slate-100 disabled:opacity-30 disabled:cursor-default"
          title="Last page"
        >
          &raquo;
        </button>
      </div>
    </div>
  )
}

interface DateRangeProps {
  from: string
  to: string
  onChange: (from: string, to: string) => void
}

export function DateRange({ from, to, onChange }: DateRangeProps) {
  return (
    <div className="flex items-center gap-2 text-sm">
      <label className="text-slate-600">From</label>
      <input
        type="date"
        value={from}
        onChange={(e) => onChange(e.target.value, to)}
        className="border border-slate-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
      />
      <label className="text-slate-600">To</label>
      <input
        type="date"
        value={to}
        onChange={(e) => onChange(from, e.target.value)}
        className="border border-slate-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
      />
      {(from || to) && (
        <button
          onClick={() => onChange('', '')}
          className="text-slate-400 hover:text-slate-600 px-1"
          title="Clear dates"
        >
          &times;
        </button>
      )}
    </div>
  )
}

interface PageSizeProps {
  value: number
  onChange: (size: number) => void
}

export function PageSize({ value, onChange }: PageSizeProps) {
  return (
    <select
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
      className="border border-slate-300 rounded px-2 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-slate-400"
    >
      {[10, 25, 50, 100].map((n) => (
        <option key={n} value={n}>{n} per page</option>
      ))}
    </select>
  )
}
