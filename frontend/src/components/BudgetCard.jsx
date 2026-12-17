import React from 'react';
import { Card, ProgressBar } from 'react-bootstrap';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../context/ThemeContext';
import { formatNumber } from '../utils/formatters';

export default function BudgetCard({ summary }) {
  const { t } = useTranslation();
  const { language } = useTheme();
  if (!summary) return null;

  const pct = Math.min(100, Number(summary.utilizationPercentage || 0));
  const variant =
    summary.utilizationPercentage > 100
      ? 'danger'
      : summary.utilizationPercentage >= 75
        ? 'warning'
        : 'success';

  return (
    <Card className="card-modern">
      <Card.Body>
        <div className="d-flex justify-content-between align-items-center mb-2">
          <h6 className="fw-semibold mb-0">{t('budgetCard.title')}</h6>
          <span className={`badge bg-${variant}`}>{summary.budgetStatus}</span>
        </div>
        <ProgressBar
          now={pct}
          variant={variant}
          label={`${formatNumber(summary.utilizationPercentage, language)}%`}
          className="mb-3"
          style={{ height: '20px' }}
        />
        <div className="row text-center g-2">
          <div className="col-4">
            <small className="text-muted d-block">{t('budgetCard.planned')}</small>
            <strong>
              {summary.currency} {formatNumber(summary.totalBudget, language)}
            </strong>
          </div>
          <div className="col-4">
            <small className="text-muted d-block">{t('budgetCard.spent')}</small>
            <strong className="text-danger">
              {summary.currency} {formatNumber(summary.totalExpenses, language)}
            </strong>
          </div>
          <div className="col-4">
            <small className="text-muted d-block">{t('budgetCard.remaining')}</small>
            <strong className={summary.remainingBudget < 0 ? 'text-danger' : 'text-success'}>
              {summary.currency} {formatNumber(summary.remainingBudget, language)}
            </strong>
          </div>
        </div>
      </Card.Body>
    </Card>
  );
}
