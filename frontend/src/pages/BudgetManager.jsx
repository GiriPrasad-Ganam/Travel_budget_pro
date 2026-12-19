import React, { useCallback, useEffect, useState } from 'react';
import { Alert, Button, Card, Col, Form, Row, Spinner } from 'react-bootstrap';
import { useTranslation } from 'react-i18next';
import BudgetCard from '../components/BudgetCard';
import Loading from '../components/Loading';
import SmartPredictorCard from '../components/SmartPredictorCard';
import { useActiveTrip } from '../context/ActiveTripContext';
import { useTheme } from '../context/ThemeContext';
import { budgetApi, extractErrorMessage, tripsApi } from '../services/api';
import { formatNumber } from '../utils/formatters';

const STANDARD_CATEGORIES = [
  'Accommodation',
  'Transportation',
  'Food',
  'Activities',
  'Shopping',
  'Local transport',
  'Emergency reserve',
];

function normalizeAllocationStrings(rawMap = {}) {
  const result = {};
  STANDARD_CATEGORIES.forEach((cat) => {
    const val = rawMap[cat];
    result[cat] = val !== undefined && val !== null ? String(val) : '0';
  });
  Object.entries(rawMap).forEach(([cat, val]) => {
    if (!(cat in result)) {
      result[cat] = val !== undefined && val !== null ? String(val) : '0';
    }
  });
  return result;
}

export default function BudgetManager() {
  const { t } = useTranslation();
  const { language } = useTheme();
  const { activeTripId, setActiveTripId } = useActiveTrip();
  const [trips, setTrips] = useState([]);
  const [selectedTripId, setSelectedTripId] = useState('');
  const [summary, setSummary] = useState(null);
  const [allocations, setAllocations] = useState({});
  const [loading, setLoading] = useState(true);
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [error, setError] = useState('');
  const [savedMsg, setSavedMsg] = useState('');

  const loadBudgetSummary = useCallback(async (tripId, preserveSummary = false) => {
    if (!tripId) return;
    setError('');
    if (!preserveSummary) {
      setLoadingSummary(true);
    }
    try {
      const data = await budgetApi.getTripBudget(tripId);
      setSummary(data);
      setAllocations(normalizeAllocationStrings(data.categoryAllocations || {}));
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoadingSummary(false);
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const list = await tripsApi.list();
        setTrips(list);
        if (list.length > 0) {
          const preferred =
            activeTripId && list.some((tr) => tr.id === activeTripId)
              ? activeTripId
              : list[0].id;
          setSelectedTripId(preferred);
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
    setSummary(null);
    loadBudgetSummary(selectedTripId, false);
  }, [selectedTripId, loadBudgetSummary]);

  useEffect(() => {
    if (!selectedTripId) return;
    const handleExpenseChange = (evt) => {
      const changedTripId = evt?.detail?.tripId;
      if (!changedTripId || changedTripId === selectedTripId) {
        loadBudgetSummary(selectedTripId, true);
      }
    };
    const handleWindowFocus = () => {
      loadBudgetSummary(selectedTripId, true);
    };
    window.addEventListener('travelbudget:expenses-updated', handleExpenseChange);
    window.addEventListener('focus', handleWindowFocus);
    return () => {
      window.removeEventListener('travelbudget:expenses-updated', handleExpenseChange);
      window.removeEventListener('focus', handleWindowFocus);
    };
  }, [selectedTripId, loadBudgetSummary]);

  const handleSaveAllocations = async (e) => {
    e.preventDefault();
    setSavedMsg('');
    setError('');

    const numericAllocations = {};
    for (const [cat, raw] of Object.entries(allocations)) {
      const num = Number(raw === '' ? 0 : raw);
      if (Number.isNaN(num) || num < 0) {
        setError(
          t('budgetManager.invalidAllocationError', {
            category: t(`categories.${cat}`, { defaultValue: cat }),
          })
        );
        return;
      }
      numericAllocations[cat] = num;
    }

    setSaving(true);
    try {
      await budgetApi.updateAllocations(selectedTripId, numericAllocations);
      setSavedMsg(t('budgetManager.savedSuccess'));
      const refreshed = await budgetApi.getTripBudget(selectedTripId);
      setSummary(refreshed);
      setAllocations(normalizeAllocationStrings(refreshed.categoryAllocations || {}));
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  const handleResetAllocations = async () => {
    if (!selectedTripId) return;
    setSavedMsg('');
    setError('');
    setResetting(true);
    try {
      const res = await budgetApi.resetAllocations(selectedTripId);
      setAllocations(normalizeAllocationStrings(res.categoryAllocations || {}));
      const refreshed = await budgetApi.getTripBudget(selectedTripId);
      setSummary(refreshed);
      setSavedMsg(t('budgetManager.resetSuccess'));
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setResetting(false);
    }
  };

  if (loading) return <Loading text={t('budgetManager.loadingText')} />;

  const totalAllocation = Object.values(allocations).reduce(
    (sum, v) => sum + (Number(v) || 0),
    0
  );
  const totalBudget = Number(summary?.totalBudget || 0);
  const remainingUnallocated = totalBudget - totalAllocation;

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
          <h4 className="fw-bold mb-0">{t('budgetManager.title')}</h4>
          <small className="text-muted">{t('budgetManager.subtitle')}</small>
        </div>
        <Form.Select
          style={{ maxWidth: '280px' }}
          value={selectedTripId}
          onChange={(e) => {
            const nextId = e.target.value;
            setSelectedTripId(nextId);
            setActiveTripId(nextId);
          }}
        >
          {trips.map((tr) => (
            <option key={tr.id} value={tr.id}>{tr.tripName}</option>
          ))}
        </Form.Select>
      </div>

      {error && <Alert variant="danger" dismissible onClose={() => setError('')}>{error}</Alert>}
      {savedMsg && <Alert variant="success" dismissible onClose={() => setSavedMsg('')}>{savedMsg}</Alert>}

      {loadingSummary && !summary ? (
        <Loading text={t('budgetManager.loadingText')} />
      ) : !summary ? (
        <Alert variant="info">{t('budgetManager.createTripFirst')}</Alert>
      ) : (
        <>
          <Row className="g-4 mb-4">
            <Col lg={6}>
              <BudgetCard summary={summary} />
            </Col>
            <Col lg={6}>
              <SmartPredictorCard summary={summary} />
            </Col>
          </Row>

          {summary.alerts?.length > 0 && (
            <Card className="card-modern p-3 mb-4">
              <h6 className="fw-bold mb-2">{t('budgetManager.activeAlertsTitle')}</h6>
              {summary.alerts.map((a, i) => (
                <Alert key={i} variant={a.level || 'warning'} className="py-2 px-3 small mb-2">
                  <strong>{a.title}:</strong> {a.message}
                </Alert>
              ))}
            </Card>
          )}

          <Card className="card-modern p-4">
            <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
              <h6 className="fw-bold mb-0">{t('budgetManager.editableAllocationsTitle')}</h6>
              <Button
                type="button"
                variant="outline-secondary"
                size="sm"
                onClick={handleResetAllocations}
                disabled={resetting || saving}
              >
                {resetting ? t('budgetManager.resetting') : t('budgetManager.resetRecommended')}
              </Button>
            </div>

            <Form onSubmit={handleSaveAllocations}>
              <Row className="g-3 mb-3">
                {Object.entries(allocations).map(([cat, val]) => (
                  <Col key={cat} sm={6} md={3}>
                    <Form.Label className="small text-muted mb-1">
                      {t(`categories.${cat}`, { defaultValue: cat })}
                    </Form.Label>
                    <Form.Control
                      type="number"
                      min={0}
                      step="1"
                      value={val}
                      onChange={(e) => {
                        const raw = e.target.value;
                        if (raw !== '' && Number(raw) < 0) return;
                        setAllocations((prev) => ({ ...prev, [cat]: raw }));
                      }}
                    />
                  </Col>
                ))}
              </Row>

              <div className="pt-3 border-top mb-3">
                <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 small">
                  <span>
                    {t('budgetManager.totalAllocation')}{' '}
                    <strong>
                      {summary.currency} {formatNumber(totalAllocation, language)}
                    </strong>{' '}
                    / {summary.currency} {formatNumber(totalBudget, language)}
                  </span>
                  <span className={remainingUnallocated < 0 ? 'text-danger fw-bold' : 'text-success fw-bold'}>
                    {t('budgetManager.remainingBudget')} {summary.currency}{' '}
                    {formatNumber(remainingUnallocated, language)}
                  </span>
                </div>

                {remainingUnallocated < 0 && (
                  <Alert variant="warning" className="py-2 px-3 small mt-2 mb-0">
                    {t('budgetManager.exceedWarning', {
                      allocated: `${summary.currency} ${formatNumber(totalAllocation, language)}`,
                      budget: `${summary.currency} ${formatNumber(totalBudget, language)}`,
                      excess: `${summary.currency} ${formatNumber(Math.abs(remainingUnallocated), language)}`,
                    })}
                  </Alert>
                )}
              </div>

              <Button type="submit" className="btn-teal" size="sm" disabled={saving || resetting}>
                {saving ? (
                  <>
                    <Spinner size="sm" animation="border" className="me-1" /> {t('common.saving')}
                  </>
                ) : (
                  t('budgetManager.saveAllocations')
                )}
              </Button>
            </Form>
          </Card>
        </>
      )}
    </div>
  );
}
