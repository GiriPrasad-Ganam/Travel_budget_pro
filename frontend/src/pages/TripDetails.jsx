import React, { useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Col, Form, Row } from 'react-bootstrap';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import BudgetCard from '../components/BudgetCard';
import ExpenseCard from '../components/ExpenseCard';
import Loading from '../components/Loading';
import MapPreview from '../components/MapPreview';
import TripTypeSelector from '../components/TripTypeSelector';
import { useActiveTrip } from '../context/ActiveTripContext';
import { useTheme } from '../context/ThemeContext';
import { budgetApi, expensesApi, extractErrorMessage, tripsApi } from '../services/api';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

export default function TripDetails() {
  const { t } = useTranslation();
  const { language } = useTheme();
  const { activeTripId, setActiveTripId, refreshTrips } = useActiveTrip();
  const { id } = useParams();
  const navigate = useNavigate();

  const [trip, setTrip] = useState(null);
  const [budgetSummary, setBudgetSummary] = useState(null);
  const [expenses, setExpenses] = useState([]);
  const [savedPlaces, setSavedPlaces] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [editing, setEditing] = useState(false);
  const [editError, setEditError] = useState('');
  const [editForm, setEditForm] = useState({});

  const loadData = async () => {
    setLoading(true);
    setError('');
    try {
      const [tr, b, e, sp] = await Promise.all([
        tripsApi.get(id),
        budgetApi.getTripBudget(id),
        expensesApi.list({ tripId: id }),
        tripsApi.listSavedPlaces(id),
      ]);
      setTrip(tr);
      setEditForm({
        ...tr,
        tripType: tr.tripType || (tr.endDate ? 'round_trip' : 'one_way'),
        endDate: tr.endDate || '',
      });
      setBudgetSummary(b);
      setExpenses(e);
      setSavedPlaces(sp || []);
      setActiveTripId(id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [id]);

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setEditError('');
    const editType = editForm.tripType || (editForm.endDate ? 'round_trip' : 'one_way');
    if (editType === 'round_trip') {
      if (!editForm.endDate) {
        setEditError(t('createTrip.returnRequiredError'));
        return;
      }
      if (editForm.endDate <= editForm.startDate) {
        setEditError(t('createTrip.returnAfterDepartureError'));
        return;
      }
    }
    if (Number(editForm.travelers) <= 0 || Number(editForm.totalBudget) <= 0) {
      setEditError(t('createTrip.positiveError'));
      return;
    }

    try {
      const updated = await tripsApi.update(id, {
        tripType: editType,
        tripName: editForm.tripName,
        origin: editForm.origin,
        destination: editForm.destination,
        startDate: editForm.startDate,
        endDate: editType === 'one_way' ? null : editForm.endDate,
        travelers: Number(editForm.travelers),
        totalBudget: Number(editForm.totalBudget),
        description: editForm.description,
      });
      setTrip(updated);
      setEditing(false);
      await refreshTrips(id);
      loadData();
    } catch (err) {
      setEditError(extractErrorMessage(err));
    }
  };

  if (loading) return <Loading text={t('tripDetails.loadingText')} />;
  if (error) return <Alert variant="danger">{error}</Alert>;
  if (!trip) return <Alert variant="warning">{t('tripDetails.notFound')}</Alert>;

  const isOneWay = trip.tripType === 'one_way' || (!trip.tripType && !trip.endDate);
  const editIsOneWay = (editForm.tripType || (editForm.endDate ? 'round_trip' : 'one_way')) === 'one_way';
  const outboundPlan = trip.selectedPlan?.outboundTransport || trip.selectedPlan?.transport;
  const returnPlan = !isOneWay ? trip.selectedPlan?.returnTransport : null;

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
          <div className="d-flex flex-wrap align-items-center gap-2">
            <h4 className="fw-bold mb-0">{trip.tripName}</h4>
            <Badge bg="secondary">
              {isOneWay ? t('tripDetails.oneWayLabel') : t('tripDetails.roundTripLabel')}
            </Badge>
            <Badge bg="primary">{t(`tripStatus.${trip.status}`, { defaultValue: trip.status })}</Badge>
            {activeTripId === trip.id && (
              <Badge bg="success">{t('trips.activeTripBadge')}</Badge>
            )}
          </div>
          <small className="text-muted">
            {isOneWay
              ? `${trip.origin} → ${trip.destination}`
              : `${trip.origin} → ${trip.destination} → ${trip.origin}`}{' '}
            | {formatLocalizedDate(trip.startDate, language)}
            {!isOneWay && trip.endDate && (
              <>
                {' '}
                {t('trips.toDateWord')} {formatLocalizedDate(trip.endDate, language)}
              </>
            )}{' '}
            | {formatNumber(trip.travelers, language)} {t('common.travelersSuffix')}
          </small>
        </div>
        <div className="d-flex flex-wrap gap-2">
          <Button
            variant="outline-secondary"
            size="sm"
            onClick={() => {
              setEditError('');
              setEditing(!editing);
            }}
          >
            {editing ? t('tripDetails.cancelEdit') : t('tripDetails.editTrip')}
          </Button>
          <Button as={Link} to={`/analytics?tripId=${id}`} variant="outline-primary" size="sm">
            {t('tripDetails.analyticsReport')}
          </Button>
          <Button variant="outline-danger" size="sm" onClick={() => navigate('/trips')}>
            {t('common.back')}
          </Button>
        </div>
      </div>

      {editing && (
        <Card className="card-modern p-3 mb-4">
          {editError && <Alert variant="danger" className="py-2">{editError}</Alert>}
          <Form onSubmit={handleSaveEdit}>
            <Row className="g-2">
              <Col md={12}>
                <TripTypeSelector
                  value={editForm.tripType || 'round_trip'}
                  onChange={(nextType) => {
                    setEditError('');
                    setEditForm((prev) => ({
                      ...prev,
                      tripType: nextType,
                      endDate: nextType === 'one_way' ? '' : prev.endDate,
                    }));
                  }}
                  origin={editForm.origin || ''}
                  destination={editForm.destination || ''}
                />
              </Col>
              <Col md={4}>
                <Form.Label className="small">{t('createTrip.tripName')}</Form.Label>
                <Form.Control
                  required
                  value={editForm.tripName || ''}
                  onChange={(e) => setEditForm({ ...editForm, tripName: e.target.value })}
                />
              </Col>
              <Col md={4}>
                <Form.Label className="small">{t('createTrip.origin')}</Form.Label>
                <Form.Control
                  required
                  value={editForm.origin || ''}
                  onChange={(e) => setEditForm({ ...editForm, origin: e.target.value })}
                />
              </Col>
              <Col md={4}>
                <Form.Label className="small">{t('createTrip.destination')}</Form.Label>
                <Form.Control
                  required
                  value={editForm.destination || ''}
                  onChange={(e) => setEditForm({ ...editForm, destination: e.target.value })}
                />
              </Col>
              <Col md={editIsOneWay ? 4 : 3}>
                <Form.Label className="small">{t('createTrip.departureDate')}</Form.Label>
                <Form.Control
                  type="date"
                  required
                  value={editForm.startDate || ''}
                  onChange={(e) => setEditForm({ ...editForm, startDate: e.target.value })}
                />
              </Col>
              {!editIsOneWay && (
                <Col md={3}>
                  <Form.Label className="small">{t('createTrip.returnDate')}</Form.Label>
                  <Form.Control
                    type="date"
                    required
                    min={editForm.startDate || undefined}
                    value={editForm.endDate || ''}
                    onChange={(e) => setEditForm({ ...editForm, endDate: e.target.value })}
                  />
                </Col>
              )}
              <Col md={editIsOneWay ? 4 : 3}>
                <Form.Label className="small">{t('createTrip.travelers')}</Form.Label>
                <Form.Control
                  type="number"
                  min={1}
                  required
                  value={editForm.travelers || ''}
                  onChange={(e) => setEditForm({ ...editForm, travelers: e.target.value })}
                />
              </Col>
              <Col md={editIsOneWay ? 4 : 3}>
                <Form.Label className="small">{t('createTrip.totalBudget')}</Form.Label>
                <Form.Control
                  type="number"
                  min={1}
                  step="0.01"
                  required
                  value={editForm.totalBudget || ''}
                  onChange={(e) => setEditForm({ ...editForm, totalBudget: e.target.value })}
                />
              </Col>
            </Row>
            <Button type="submit" size="sm" className="btn-teal mt-3">
              {t('common.saveChanges')}
            </Button>
          </Form>
        </Card>
      )}

      <Row className="g-4 mb-4">
        <Col lg={6}>
          <BudgetCard summary={budgetSummary} />
          {(outboundPlan || returnPlan) && (
            <Card className="card-modern p-3 mt-3">
              <div className="row g-2 small">
                {outboundPlan && (
                  <div className={returnPlan ? 'col-md-6' : 'col-12'}>
                    <div className="text-muted">{t('tripDetails.outboundTransportLabel')}</div>
                    <div className="fw-semibold">
                      {outboundPlan.mode || outboundPlan.title || outboundPlan.provider}
                      {outboundPlan.route ? ` (${outboundPlan.route})` : ''}
                    </div>
                    <div className="text-primary fw-bold">
                      {trip.currency} {formatNumber(outboundPlan.estimatedTotalCost || 0, language)}
                    </div>
                  </div>
                )}
                {returnPlan && (
                  <div className="col-md-6">
                    <div className="text-muted">{t('tripDetails.returnTransportLabel')}</div>
                    <div className="fw-semibold">
                      {returnPlan.mode || returnPlan.title || returnPlan.provider}
                      {returnPlan.route ? ` (${returnPlan.route})` : ''}
                    </div>
                    <div className="text-primary fw-bold">
                      {trip.currency} {formatNumber(returnPlan.estimatedTotalCost || 0, language)}
                    </div>
                  </div>
                )}
              </div>
            </Card>
          )}
          {budgetSummary && (
            <Card className="card-modern p-3 mt-3">
              <h6 className="fw-bold mb-2">{t('tripDetails.smartPredictor')}</h6>
              <div className="row g-2 small">
                <div className="col-6">
                  <span className="text-muted">{t('tripDetails.daysTravelled')}</span>{' '}
                  <strong>
                    {formatNumber(budgetSummary.daysTravelled, language)} /{' '}
                    {formatNumber(budgetSummary.totalDays, language)}
                  </strong>
                </div>
                <div className="col-6">
                  <span className="text-muted">{t('tripDetails.dailyAverage')}</span>{' '}
                  <strong>
                    {trip.currency} {formatNumber(budgetSummary.dailyAverage, language)}
                  </strong>
                </div>
                <div className="col-6">
                  <span className="text-muted">{t('tripDetails.predictedFinal')}</span>{' '}
                  <strong>
                    {budgetSummary.predictedFinalExpense !== null
                      ? `${trip.currency} ${formatNumber(budgetSummary.predictedFinalExpense, language)}`
                      : t('tripDetails.notStarted')}
                  </strong>
                </div>
                <div className="col-6">
                  <span className="text-muted">{t('tripDetails.expectedOverspend')}</span>{' '}
                  <strong className={budgetSummary.expectedOverspending > 0 ? 'text-danger' : 'text-success'}>
                    {trip.currency} {formatNumber(budgetSummary.expectedOverspending, language)}
                  </strong>
                </div>
              </div>
            </Card>
          )}
        </Col>

        <Col lg={6}>
          <Card className="card-modern p-3 h-100">
            <h6 className="fw-bold mb-2">{t('tripDetails.destinationMap')}</h6>
            <MapPreview destination={trip.destination} height="240px" />
          </Card>
        </Col>
      </Row>

      <Card className="card-modern p-3 mb-4">
        <div className="d-flex justify-content-between align-items-center mb-3">
          <h6 className="fw-bold mb-0">
            {t('tripDetails.tripExpenses')} ({formatNumber(expenses.length, language)})
          </h6>
          <Button as={Link} to="/expenses" size="sm" className="btn-teal">
            {t('tripDetails.addScanExpense')}
          </Button>
        </div>
        {expenses.length === 0 ? (
          <p className="text-muted small mb-0">{t('tripDetails.noExpenses')}</p>
        ) : (
          expenses.map((exp) => (
            <ExpenseCard key={exp.id} expense={exp} currency={trip.currency} />
          ))
        )}
      </Card>

      <Card className="card-modern p-3">
        <div className="d-flex justify-content-between align-items-center mb-3">
          <h6 className="fw-bold mb-0">
            {t('tripDetails.savedPlaces')} ({formatNumber(savedPlaces.length, language)})
          </h6>
          <Button as={Link} to="/planner" size="sm" variant="outline-primary">
            {t('tripDetails.exploreNearby')}
          </Button>
        </div>
        {savedPlaces.length === 0 ? (
          <p className="text-muted small mb-0">{t('tripDetails.noSavedPlaces')}</p>
        ) : (
          <Row className="g-2">
            {savedPlaces.map((sp) => (
              <Col key={sp.id} md={6}>
                <Card className="border p-2 px-3">
                  <div className="d-flex justify-content-between align-items-start gap-2">
                    <div>
                      <div className="fw-semibold small">{sp.placeName}</div>
                      <div className="small text-muted">
                        <Badge bg="light" text="dark" className="border me-1">
                          {t(`nearby.categories.${sp.category}`, { defaultValue: sp.category })}
                        </Badge>
                        {sp.address}
                      </div>
                      <div className="small text-secondary mt-1" style={{ fontSize: '0.75rem' }}>
                        {sp.estimatedPrice !== null && sp.estimatedPrice !== undefined && (
                          <span className="me-2">
                            {t('tripDetails.estPriceLabel')}:{' '}
                            <strong>{trip.currency} {formatNumber(sp.estimatedPrice, language)}</strong>
                          </span>
                        )}
                        {sp.savedDate && (
                          <span>
                            {t('tripDetails.savedOnLabel')}: {formatLocalizedDate(sp.savedDate, language)}
                          </span>
                        )}
                      </div>
                    </div>
                    <div className="d-flex gap-1">
                      <Button
                        as="a"
                        href={
                          sp.mapUrl ||
                          `https://www.google.com/maps/search/?api=1&query=${sp.lat},${sp.lon}`
                        }
                        target="_blank"
                        rel="noopener noreferrer"
                        size="sm"
                        variant="outline-primary"
                      >
                        {t('tripDetails.mapBtn')}
                      </Button>
                      <Button
                        size="sm"
                        variant="outline-danger"
                        onClick={async () => {
                          await tripsApi.removeSavedPlace(id, sp.id);
                          setSavedPlaces((prev) => prev.filter((item) => item.id !== sp.id));
                        }}
                      >
                        {t('common.remove')}
                      </Button>
                    </div>
                  </div>
                </Card>
              </Col>
            ))}
          </Row>
        )}
      </Card>
    </div>
  );
}
