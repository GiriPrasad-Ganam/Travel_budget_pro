import React from 'react';
import { Spinner } from 'react-bootstrap';
import { useTranslation } from 'react-i18next';

export default function Loading({ text }) {
  const { t } = useTranslation();
  return (
    <div className="d-flex flex-column align-items-center justify-content-center py-5 text-muted">
      <Spinner animation="border" variant="primary" className="mb-2" />
      <small>{text || t('app.loading')}</small>
    </div>
  );
}
