import React, { useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Col, ProgressBar, Row } from 'react-bootstrap';
import { ArcElement, Chart as ChartJS, Legend, Tooltip } from 'chart.js';
import { Doughnut } from 'react-chartjs-2';
import { Bell, Compass, Map, PlusCircle, Receipt, Wallet } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import Loading from '../components/Loading';
import { analyticsApi, extractErrorMessage } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

ChartJS.register(ArcElement, Tooltip, Legend);

export default function Dashboard() {
  const { t } = useTranslation();
  const { profile } = useAuth();
  const { palette, isDark, language } = useTheme();
  const currency = profile?.preferredCurrency || 'INR';
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await analyticsApi.getDashboardSummary();
        if (active) setSummary(data);
      } catch (err) {
        if (active) setError(extractErrorMessage(err));
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  if (loading) return <Loading text={t('dashboard.loadingText')} />;

  if (error) {
    return (
      <Alert variant="danger">
        <strong>{t('dashboard.loadError')}</strong> {error}
      </Alert>
    );
  }

  if (!summary || summary.totalTrips === 0) {
    return (
      <Card className="card-modern p-5 text-center">
        <Compass size={48} className="text-primary mx-auto mb-3" />
        <h4 className="fw-bold">{t('dashboard.welcomeTitle')}</h4>
        <p className="text-muted mx-auto" style={{ maxWidth: '500px' }}>
          {t('dashboard.welcomeDesc')}
        </p>
        <div className="d-flex flex-wrap justify-content-center gap-2 mt-2">
          <Button as={Link} to="/planner" className="btn-teal">
            {t('dashboard.openPlannerBtn')}
          </Button>
          <Button as={Link} to="/trips/new" variant="outline-primary">
            {t('dashboard.createManualBtn')}
          </Button>
        </div>
      </Card>
    );
  }

  const chartData = {
    labels: summary.categoryBreakdown.map((c) =>
      t(`categories.${c.category}`, { defaultValue: c.category })
    ),
    datasets: [
      {
        data: summary.categoryBreakdown.map((c) => c.amount),
        backgroundColor: palette.chartColors,
        borderColor: isDark ? '#111827' : '#ffffff',
        borderWidth: 2,
      },
    ],
  };

  const chartOptions = {
    plugins: {
      legend: {
        labels: {
          color: isDark ? '#e2e8f0' : '#334155',
        },
      },
    },
  };

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
          <h4 className="fw-bold mb-0">{t('dashboard.title')}</h4>
          <small className="text-muted">{t('dashboard.subtitle')}</small>
        </div>
        <div className="d-flex gap-2">
          <Button as={Link} to="/planner" variant="outline-primary" size="sm" className="d-flex align-items-center gap-1">
            <Compass size={15} /> {t('dashboard.smartPlannerBtn')}
          </Button>
          <Button as={Link} to="/trips/new" className="btn-teal btn-sm d-flex align-items-center gap-1">
            <PlusCircle size={15} /> {t('dashboard.newTripBtn')}
          </Button>
        </div>
      </div>

      <Row className="g-3 mb-4">
        <Col sm={6} xl={3}>
          <Card className="card-modern p-3">
            <div className="d-flex justify-content-between align-items-center">
              <div>
                <small className="text-muted">{t('dashboard.totalTrips')}</small>
                <h3 className="fw-bold mb-0">{formatNumber(summary.totalTrips, language)}</h3>
              </div>
              <div className="kpi-icon bg-primary bg-opacity-10 text-primary">
                <Map size={22} />
              </div>
            </div>
          </Card>
        </Col>
        <Col sm={6} xl={3}>
          <Card className="card-modern p-3">
            <div className="d-flex justify-content-between align-items-center">
              <div>
                <small className="text-muted">{t('dashboard.totalPlannedBudget')}</small>
                <h4 className="fw-bold mb-0">
                  {currency} {formatNumber(summary.totalPlannedBudget, language)}
                </h4>
              </div>
              <div className="kpi-icon bg-info bg-opacity-10 text-info">
                <Wallet size={22} />
              </div>
            </div>
          </Card>
        </Col>
        <Col sm={6} xl={3}>
          <Card className="card-modern p-3">
            <div className="d-flex justify-content-between align-items-center">
              <div>
                <small className="text-muted">{t('dashboard.totalSpent')}</small>
                <h4 className="fw-bold mb-0 text-danger">
                  {currency} {formatNumber(summary.totalAmountSpent, language)}
                </h4>
              </div>
              <div className="kpi-icon bg-danger bg-opacity-10 text-danger">
                <Receipt size={22} />
              </div>
            </div>
          </Card>
        </Col>
        <Col sm={6} xl={3}>
          <Card className="card-modern p-3">
            <div className="d-flex justify-content-between align-items-center">
              <div>
                <small className="text-muted">{t('dashboard.remainingBudget')}</small>
                <h4 className={`fw-bold mb-0 ${summary.remainingBudget < 0 ? 'text-danger' : 'text-success'}`}>
                  {currency} {formatNumber(summary.remainingBudget, language)}
                </h4>
              </div>
              <div className="kpi-icon bg-success bg-opacity-10 text-success">
                <Wallet size={22} />
              </div>
            </div>
          </Card>
        </Col>
      </Row>

      <Card className="card-modern p-3 mb-4">
        <div className="d-flex justify-content-between mb-2">
          <span className="fw-semibold">{t('dashboard.overallUtilization')}</span>
          <span className="fw-semibold">{formatNumber(summary.budgetUtilizationPercentage, language)}%</span>
        </div>
        <ProgressBar
          now={Math.min(100, summary.budgetUtilizationPercentage)}
          variant={summary.budgetUtilizationPercentage > 90 ? 'danger' : summary.budgetUtilizationPercentage > 75 ? 'warning' : 'success'}
        />
      </Card>

      <Row className="g-4">
        <Col lg={5}>
          <Card className="card-modern p-3 h-100">
            <h6 className="fw-bold mb-3">{t('dashboard.categoryBreakdown')}</h6>
            {summary.categoryBreakdown.length === 0 ? (
              <p className="text-muted small my-auto text-center">{t('dashboard.noExpensesYet')}</p>
            ) : (
              <div style={{ maxWidth: '300px', margin: '0 auto' }}>
                <Doughnut data={chartData} options={chartOptions} />
              </div>
            )}
          </Card>
        </Col>

        <Col lg={7}>
          <Card className="card-modern p-3 mb-4">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <h6 className="fw-bold mb-0">{t('dashboard.upcomingTripsTitle')}</h6>
              <Link to="/trips" className="small text-decoration-none">{t('common.viewAll')}</Link>
            </div>
            {summary.upcomingTrips.length === 0 ? (
              <p className="text-muted small mb-0">{t('dashboard.noUpcomingTrips')}</p>
            ) : (
              summary.upcomingTrips.map((tr) => {
                const isOneWay = tr.tripType === 'one_way' || (!tr.tripType && !tr.endDate);
                return (
                  <div key={tr.id} className="d-flex justify-content-between align-items-center py-2 border-bottom">
                    <div>
                      <div className="d-flex align-items-center gap-2">
                        <Link to={`/trips/${tr.id}`} className="fw-semibold text-decoration-none">
                          {tr.tripName}
                        </Link>
                        <Badge bg="secondary" className="small">
                          {isOneWay ? t('tripDetails.oneWayLabel') : t('tripDetails.roundTripLabel')}
                        </Badge>
                      </div>
                      <div className="small text-muted">
                        {isOneWay
                          ? `${tr.origin} → ${tr.destination}`
                          : `${tr.origin} → ${tr.destination} → ${tr.origin}`}{' '}
                        ({formatLocalizedDate(tr.startDate, language)}
                        {!isOneWay && tr.endDate ? ` – ${formatLocalizedDate(tr.endDate, language)}` : ''})
                      </div>
                    </div>
                    <Badge bg="info">
                      {t(`tripStatus.${tr.status}`, { defaultValue: tr.status })}
                    </Badge>
                  </div>
                );
              })
            )}
          </Card>

          <Card className="card-modern p-3">
            <div className="d-flex justify-content-between align-items-center mb-3">
              <h6 className="fw-bold mb-0 d-flex align-items-center gap-2">
                <Bell size={16} /> {t('dashboard.recentAlertsTitle')}
              </h6>
            </div>
            {summary.recentNotifications.length === 0 ? (
              <p className="text-muted small mb-0">{t('dashboard.noAlertsTriggered')}</p>
            ) : (
              summary.recentNotifications.map((n) => (
                <Alert key={n.id} variant={n.level || 'info'} className="py-2 px-3 small mb-2">
                  <strong>{n.title}:</strong> {n.message}
                </Alert>
              ))
            )}
          </Card>
        </Col>
      </Row>
    </div>
  );
}
