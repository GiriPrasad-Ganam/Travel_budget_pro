import React from 'react';
import { NavLink } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  BarChart3,
  Compass,
  LayoutDashboard,
  Map,
  PlusCircle,
  Receipt,
  Settings,
  User,
  Users,
  Wallet,
  X,
} from 'lucide-react';

const NAV_ITEMS = [
  { to: '/', labelKey: 'nav.dashboard', icon: LayoutDashboard },
  { to: '/trips', labelKey: 'nav.myTrips', icon: Map },
  { to: '/trips/new', labelKey: 'nav.createTrip', icon: PlusCircle },
  { to: '/planner', labelKey: 'nav.smartPlanner', icon: Compass },
  { to: '/expenses', labelKey: 'nav.expenses', icon: Receipt },
  { to: '/groups', labelKey: 'nav.groupExpenses', icon: Users },
  { to: '/budget', labelKey: 'nav.budgetManager', icon: Wallet },
  { to: '/analytics', labelKey: 'nav.analytics', icon: BarChart3 },
  { to: '/profile', labelKey: 'nav.profile', icon: User },
  { to: '/settings', labelKey: 'nav.settings', icon: Settings },
];

export default function Sidebar({ open, onClose }) {
  const { t } = useTranslation();

  return (
    <>
      {open && <div className="sidebar-backdrop d-lg-none" onClick={onClose} />}
      <aside className={`sidebar p-3 ${open ? 'open' : ''}`}>
        <div className="d-flex align-items-center justify-content-between mb-4 px-2">
          <div className="d-flex align-items-center gap-2">
            <img
              src="/logo.png"
              alt={t('app.name')}
              style={{ width: '36px', height: '36px', borderRadius: '8px', objectFit: 'contain' }}
            />
            <div>
              <div className="fw-bold fs-6 text-white lh-sm">{t('app.name')}</div>
              <small className="text-secondary" style={{ fontSize: '0.75rem' }}>{t('app.shortTagline')}</small>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm btn-outline-light d-lg-none"
            onClick={onClose}
            aria-label={t('nav.closeNav')}
          >
            <X size={16} />
          </button>
        </div>

        <nav className="nav flex-column flex-grow-1">
          {NAV_ITEMS.map(({ to, labelKey, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={onClose}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Icon size={18} className="flex-shrink-0" />
              <span>{t(labelKey)}</span>
            </NavLink>
          ))}
        </nav>

        <div className="mt-auto pt-3 border-top border-secondary border-opacity-25 px-2">
          <small className="text-secondary d-block">
            {t('app.tagline')}
          </small>
        </div>
      </aside>
    </>
  );
}
