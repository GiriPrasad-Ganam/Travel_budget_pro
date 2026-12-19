import React from 'react';
import { Alert, Badge, Card } from 'react-bootstrap';
import { AlertTriangle, Info } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../context/ThemeContext';
import { formatNumber } from '../utils/formatters';

const STATUS_BADGE_MAP = {
  'On Track': 'success',
  'Approaching Budget Limit': 'warning',
  'Expected Overspending': 'danger',
  'Trip Not Started': 'info',
  'Insufficient Expense Data': 'secondary',
};

export default function SmartPredictorCard({ summary, className = 'h-100' }) {
  const { t } = useTranslation();
  const { language } = useTheme();
  if (!summary) return null;

  const statusKey = summary.predictionStatus || (
    summary.predictedFinalExpense === null
      ? 'Trip Not Started'
      : summary.expectedOverspending > 0
        ? 'Expected Overspending'
        : 'On Track'
  );
  const badgeBg = STATUS_BADGE_MAP[statusKey] || 'secondary';
  const badgeText = badgeBg === 'warning' || badgeBg === 'info' ? 'dark' : undefined;

  return (
    <Card className={`card-modern p-3 ${className}`}>
      <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
        <h6 className="fw-bold mb-0">{t('budgetManager.predictorTitle')}</h6>
        <Badge bg={badgeBg} text={badgeText}>
          {t(`predictionStatus.${statusKey}`, { defaultValue: statusKey })}
        </Badge>
      </div>
      <p className="small text-muted mb-2">{summary.forecastMethod}</p>

      <div className="row g-2 small">
        <div className="col-6">
          <span className="text-muted">{t('budgetManager.avgDailySpend')}</span>{' '}
          <strong>
            {summary.currency} {formatNumber(summary.dailyAverage, language)}
          </strong>
        </div>
        <div className="col-6">
          <span className="text-muted">{t('budgetManager.daysTravelled')}</span>{' '}
          <strong>
            {formatNumber(summary.daysTravelled, language)} /{' '}
            {formatNumber(summary.totalDays, language)}
          </strong>
        </div>
        <div className="col-6">
          <span className="text-muted">{t('budgetManager.predictedFinal')}</span>{' '}
          <strong>
            {summary.predictedFinalExpense !== null && summary.predictedFinalExpense !== undefined
              ? `${summary.currency} ${formatNumber(summary.predictedFinalExpense, language)}`
              : t('common.notAvailable')}
          </strong>
        </div>
        <div className="col-6">
          <span className="text-muted">{t('budgetManager.expectedOverspend')}</span>{' '}
          <strong className={summary.expectedOverspending > 0 ? 'text-danger' : 'text-success'}>
            {summary.currency} {formatNumber(summary.expectedOverspending, language)}
          </strong>
        </div>
      </div>

      {summary.dataWarning && (
        <Alert
          variant={summary.invalidExpenseDatesCount > 0 || summary.tripPhase === 'invalid_dates' ? 'warning' : 'info'}
          className="py-2 px-3 small mt-3 mb-0 d-flex align-items-start gap-2"
        >
          {summary.invalidExpenseDatesCount > 0 || summary.tripPhase === 'invalid_dates' ? (
            <AlertTriangle size={15} className="flex-shrink-0 mt-1" />
          ) : (
            <Info size={15} className="flex-shrink-0 mt-1" />
          )}
          <span>{summary.dataWarning}</span>
        </Alert>
      )}
    </Card>
  );
}
