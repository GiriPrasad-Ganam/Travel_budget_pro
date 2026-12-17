import React from 'react';
import { Badge, Button } from 'react-bootstrap';
import { LogOut, Menu } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import LanguageSwitcher from './LanguageSwitcher';

export default function Navbar({ onToggleSidebar }) {
  const { t } = useTranslation();
  const { user, profile, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const isPro = profile?.plan === 'Pro';

  return (
    <header className="topbar">
      <div className="d-flex align-items-center gap-3">
        <Button
          variant="outline-secondary"
          size="sm"
          className="d-lg-none"
          onClick={onToggleSidebar}
          aria-label={t('nav.toggleMenu')}
        >
          <Menu size={18} />
        </Button>
        <Link to="/" className="d-flex align-items-center gap-2 text-decoration-none text-reset">
          <img
            src="/logo.png"
            alt={t('app.name')}
            className="d-lg-none"
            style={{ width: '28px', height: '28px', borderRadius: '6px', objectFit: 'contain' }}
          />
          <span className="fw-semibold d-none d-sm-inline">
            {t('app.name')}
          </span>
        </Link>
      </div>

      <div className="d-flex flex-wrap align-items-center gap-2 gap-sm-3">
        <LanguageSwitcher size="sm" />
        <Link to="/profile" className="text-decoration-none">
          <Badge bg={isPro ? 'warning' : 'secondary'} text={isPro ? 'dark' : 'light'}>
            {isPro ? t('nav.proPlan') : t('nav.basicPlan')}
          </Badge>
        </Link>
        <span className="small text-muted d-none d-md-inline">
          {profile?.displayName || user?.email}
        </span>
        <Button variant="outline-danger" size="sm" onClick={handleLogout} className="d-flex align-items-center gap-1">
          <LogOut size={15} />
          <span className="d-none d-sm-inline">{t('nav.logout')}</span>
        </Button>
      </div>
    </header>
  );
}
