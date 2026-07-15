import { NavLink } from 'react-router-dom'

const links = [
  { to: '/',            label: 'Overview'   },
  { to: '/servers',     label: 'Servers'    },
  { to: '/gateway',     label: 'Gateway'    },
  { to: '/users',       label: 'Users'      },
  { to: '/developers',  label: 'Developers' },
  { to: '/anomalies',   label: 'Anomalies'  },
  { to: '/config',      label: 'Config'     },
]

export default function NavBar({ criticalCount }) {
  return (
    <nav className="fixed top-0 left-0 h-screen w-48 bg-gray-800 border-r border-gray-700 flex flex-col">
      <div className="px-5 py-5 border-b border-gray-700">
        <span className="text-blue-400 font-bold text-lg tracking-wide">SimWatch</span>
      </div>
      <ul className="flex-1 py-4 space-y-1">
        {links.map(({ to, label }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === '/'}
              className={({ isActive }) =>
                `flex items-center gap-2 px-5 py-2.5 text-sm rounded-r-md transition-colors ` +
                (isActive
                  ? 'bg-blue-600 text-white font-medium'
                  : 'text-gray-400 hover:text-white hover:bg-gray-700')
              }
            >
              {label}
              {label === 'Anomalies' && criticalCount > 0 && (
                <span className="ml-auto bg-red-600 text-white text-xs font-bold px-1.5 py-0.5 rounded-full">
                  {criticalCount}
                </span>
              )}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="px-5 py-4 text-xs text-gray-600 border-t border-gray-700">
        auto-refresh 5s
      </div>
    </nav>
  )
}
