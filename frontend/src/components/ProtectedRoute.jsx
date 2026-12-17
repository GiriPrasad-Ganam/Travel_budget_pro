import React from 'react';
import { Navigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import Loading from './Loading';

export default function ProtectedRoute({ children }) {
  const { t } = useTranslation();
  const { user, loading } = useAuth();

  if (loading) {
    return <Loading text={t('auth.verifyingSession')} />;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  return children;
}
