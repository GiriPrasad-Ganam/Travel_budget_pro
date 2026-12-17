import React, { useEffect, useState } from 'react';
import { Alert, Button, Card, Col, Form, Row } from 'react-bootstrap';
import {
  ArcElement,
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LinearScale,
  Tooltip,
} from 'chart.js';
import { Bar, Doughnut, Pie } from 'react-chartjs-2';
import { jsPDF } from 'jspdf';
import { Download } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import Loading from '../components/Loading';
import { useTheme } from '../context/ThemeContext';
import { analyticsApi, extractErrorMessage, tripsApi } from '../services/api';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

ChartJS.register(ArcElement, BarElement, CategoryScale, LinearScale, Tooltip, Legend);

export default function Analytics() {
  const { t } = useTranslation();
  const { palette, isDark, language } = useTheme();
  const [searchParams] = useSearchParams();
  const [trips, setTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState(searchParams.get('tripId') || '');
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    (async () => {
      try {
        const list = await tripsApi.list();
        setTrips(list);
        if (!selectedTripId && list.length > 0) {
          setSelectedTripId(list[0].id);
        }
      } catch (err) {
        setError(extractErrorMessage(err));
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (!selectedTripId) return;
    (async () => {
      try {
        const data = await analyticsApi.getTripAnalytics(selectedTripId);
        setReport(data);
      } catch (err) {
        setError(extractErrorMessage(err));
      }
    })();
  }, [selectedTripId]);

  const exportPdf = () => {
    if (!report) return;
    const doc = new jsPDF();
    doc.setFontSize(18);
    doc.text(t('analytics.pdfTitle'), 14, 20);
    doc.setFontSize(12);
    doc.text(`${t('analytics.pdfTrip')}: ${report.tripName}`, 14, 32);
    doc.text(`${t('analytics.pdfPlanned')}: ${report.currency} ${report.totalBudget}`, 14, 42);
    doc.text(`${t('analytics.pdfActual')}: ${report.currency} ${report.totalExpenses}`, 14, 50);
    doc.text(`${t('analytics.pdfRemaining')}: ${report.currency} ${report.remainingBudget}`, 14, 58);
    doc.text(`${t('analytics.pdfDailyAvg')}: ${report.currency} ${report.dailyAverage}`, 14, 66);
    doc.text(
      `${t('analytics.pdfTopCategory')}: ${report.highestSpendingCategory ? `${report.highestSpendingCategory.category} (${report.currency} ${report.highestSpendingCategory.amount})` : 'N/A'}`,
      14,
      74
    );
    doc.save(`${report.tripName.replace(/\s+/g, '_')}_Report.pdf`);
  };

  if (loading) return <Loading text={t('analytics.loadingText')} />;

  const textColor = isDark ? '#e2e8f0' : '#334155';
  const gridColor = isDark ? 'rgba(148, 163, 184, 0.18)' : 'rgba(15, 23, 42, 0.08)';
  const pieOptions = {
    plugins: {
      legend: { labels: { color: textColor } },
    },
  };
  const barOptions = {
    plugins: {
      legend: { labels: { color: textColor } },
    },
    scales: {
      x: { ticks: { color: textColor }, grid: { color: gridColor } },
      y: { ticks: { color: textColor }, grid: { color: gridColor } },
    },
  };

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
          <h4 className="fw-bold mb-0">{t('analytics.title')}</h4>
          <small className="text-muted">{t('analytics.subtitle')}</small>
        </div>
        <div className="d-flex gap-2">
          <Form.Select
            style={{ maxWidth: '250px' }}
            value={selectedTripId}
            onChange={(e) => setSelectedTripId(e.target.value)}
          >
            {trips.map((tr) => (
              <option key={tr.id} value={tr.id}>{tr.tripName}</option>
            ))}
          </Form.Select>
          {report && (
            <Button className="btn-teal d-flex align-items-center gap-1" size="sm" onClick={exportPdf}>
              <Download size={15} /> {t('analytics.exportPdf')}
            </Button>
          )}
        </div>
      </div>

      {error && <Alert variant="danger">{error}</Alert>}

      {!report ? (
        <Alert variant="info">{t('analytics.selectOrCreate')}</Alert>
      ) : (
        <>
          <Row className="g-3 mb-4">
            <Col sm={6} md={3}>
              <Card className="card-modern p-3">
                <small className="text-muted">{t('analytics.plannedBudget')}</small>
                <h5 className="fw-bold mb-0">
                  {report.currency} {formatNumber(report.totalBudget, language)}
                </h5>
              </Card>
            </Col>
            <Col sm={6} md={3}>
              <Card className="card-modern p-3">
                <small className="text-muted">{t('analytics.actualExpenses')}</small>
                <h5 className="fw-bold text-danger mb-0">
                  {report.currency} {formatNumber(report.totalExpenses, language)}
                </h5>
              </Card>
            </Col>
            <Col sm={6} md={3}>
              <Card className="card-modern p-3">
                <small className="text-muted">{t('analytics.remainingBalance')}</small>
                <h5 className="fw-bold text-success mb-0">
                  {report.currency} {formatNumber(report.remainingBudget, language)}
                </h5>
              </Card>
            </Col>
            <Col sm={6} md={3}>
              <Card className="card-modern p-3">
                <small className="text-muted">{t('analytics.topCategory')}</small>
                <h5 className="fw-bold mb-0">
                  {report.highestSpendingCategory
                    ? t(`categories.${report.highestSpendingCategory.category}`, {
                        defaultValue: report.highestSpendingCategory.category,
                      })
                    : t('analytics.none')}
                </h5>
              </Card>
            </Col>
          </Row>

          <Row className="g-4">
            <Col md={6}>
              <Card className="card-modern p-3 h-100">
                <h6 className="fw-bold mb-3">{t('analytics.pieTitle')}</h6>
                <div style={{ maxWidth: '300px', margin: '0 auto' }}>
                  <Pie
                    options={pieOptions}
                    data={{
                      labels: report.categoryBreakdown.map((c) =>
                        t(`categories.${c.category}`, { defaultValue: c.category })
                      ),
                      datasets: [
                        {
                          data: report.categoryBreakdown.map((c) => c.amount),
                          backgroundColor: palette.chartColors,
                          borderColor: isDark ? '#111827' : '#ffffff',
                          borderWidth: 2,
                        },
                      ],
                    }}
                  />
                </div>
              </Card>
            </Col>

            <Col md={6}>
              <Card className="card-modern p-3 h-100">
                <h6 className="fw-bold mb-3">{t('analytics.dailyBarTitle')}</h6>
                <Bar
                  options={barOptions}
                  data={{
                    labels: report.dailyExpenses.map((d) => formatLocalizedDate(d.date, language)),
                    datasets: [
                      {
                        label: t('analytics.dailySpendLabel', { currency: report.currency }),
                        data: report.dailyExpenses.map((d) => d.amount),
                        backgroundColor: palette.primary,
                      },
                    ],
                  }}
                />
              </Card>
            </Col>

            <Col md={6}>
              <Card className="card-modern p-3 h-100">
                <h6 className="fw-bold mb-3">{t('analytics.plannedVsActualTitle')}</h6>
                <Bar
                  options={barOptions}
                  data={{
                    labels: report.plannedVsActual.map((p) =>
                      t(`categories.${p.category}`, { defaultValue: p.category })
                    ),
                    datasets: [
                      {
                        label: t('analytics.plannedLabel'),
                        data: report.plannedVsActual.map((p) => p.planned),
                        backgroundColor: isDark ? '#64748b' : '#94a3b8',
                      },
                      {
                        label: t('analytics.actualLabel'),
                        data: report.plannedVsActual.map((p) => p.actual),
                        backgroundColor: palette.primary,
                      },
                    ],
                  }}
                />
              </Card>
            </Col>

            <Col md={6}>
              <Card className="card-modern p-3 h-100">
                <h6 className="fw-bold mb-3">{t('analytics.utilizationTitle')}</h6>
                <div style={{ maxWidth: '280px', margin: '0 auto' }}>
                  <Doughnut
                    options={pieOptions}
                    data={{
                      labels: [t('analytics.spentLabel'), t('analytics.remainingLabel')],
                      datasets: [
                        {
                          data: [report.totalExpenses, Math.max(0, report.remainingBudget)],
                          backgroundColor: ['#ef4444', palette.accent || '#10b981'],
                          borderColor: isDark ? '#111827' : '#ffffff',
                          borderWidth: 2,
                        },
                      ],
                    }}
                  />
                </div>
              </Card>
            </Col>
          </Row>
        </>
      )}
    </div>
  );
}
