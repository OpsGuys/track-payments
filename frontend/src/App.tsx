import { Link, Route, Routes, useLocation } from 'react-router-dom'
import Electricity from './pages/Electricity'
import Gas from './pages/Gas'
import GasCharts from './pages/GasCharts'
import Leases from './pages/Leases'
import Settings from './pages/Settings'

function NavLink({ to, children, indent }: { to: string; children: React.ReactNode; indent?: boolean }) {
  const loc = useLocation()
  const active = loc.pathname === to
  return (
    <Link
      to={to}
      className={`rounded px-3 py-2 text-sm transition-colors ${indent ? 'ml-4 text-slate-400' : ''} ${
        active
          ? 'bg-slate-700 text-white'
          : indent
            ? 'hover:bg-slate-700/50 hover:text-slate-200'
            : 'hover:bg-slate-700 text-slate-200'
      }`}
    >
      {children}
    </Link>
  )
}

function Nav() {
  return (
    <nav className="flex flex-col w-52 min-h-screen bg-slate-800 text-slate-200 p-4 gap-1">
      <h1 className="text-xl font-semibold text-white mb-4">Track Payments</h1>
      <NavLink to="/electricity">Electricity</NavLink>
      <NavLink to="/gas">Gas</NavLink>
      <NavLink to="/gas/charts" indent>Charts</NavLink>
      <NavLink to="/leases">Leases</NavLink>
      <div className="flex-1" />
      <NavLink to="/settings">Settings</NavLink>
    </nav>
  )
}

export default function App() {
  return (
    <div className="flex min-h-screen bg-slate-100">
      <Nav />
      <main className="flex-1 p-6 overflow-auto">
        <Routes>
          <Route path="/" element={<div className="text-slate-600">Choose a section from the sidebar.</div>} />
          <Route path="/electricity" element={<Electricity />} />
          <Route path="/gas" element={<Gas />} />
          <Route path="/gas/charts" element={<GasCharts />} />
          <Route path="/leases" element={<Leases />} />
          <Route path="/settings" element={<Settings />} />
        </Routes>
      </main>
    </div>
  )
}
