import React, { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Col, Form, Row, Spinner } from 'react-bootstrap';
import { RefreshCw, Sparkles, ExternalLink, MapPin } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import LocationAutocomplete from '../components/LocationAutocomplete';
import NearbyPlacesExplorer from '../components/NearbyPlacesExplorer';
import RecommendationCard from '../components/RecommendationCard';
import TripTypeSelector from '../components/TripTypeSelector';
import { useActiveTrip } from '../context/ActiveTripContext';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { extractErrorMessage, plannerApi } from '../services/api';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

export default function SmartPlanner() {
  const { t } = useTranslation();
  const { language } = useTheme();
  const { profile } = useAuth();
  const { activeTrip, refreshTrips } = useActiveTrip();
  const navigate = useNavigate();
  const lastSyncedTripIdRef = useRef('');
  const [form, setForm] = useState({
    tripType: activeTrip?.tripType || (activeTrip && !activeTrip.endDate ? 'one_way' : 'round_trip'),
    origin: activeTrip?.origin || 'Mumbai',
    destination: activeTrip?.destination || 'Goa',
    startDate: activeTrip?.startDate || '2026-12-15',
    endDate: activeTrip?.tripType === 'one_way' ? '' : (activeTrip?.endDate || '2026-12-19'),
    travelers: activeTrip?.travelers || 2,
    totalBudget: activeTrip?.totalBudget || 30000,
    currency: activeTrip?.currency || profile?.preferredCurrency || 'INR',
    travelType: 'leisure',
    hotelPreference: 'standard',
    foodPreference: 'any',
    includeFlights: false,
  });

  useEffect(() => {
    if (activeTrip && activeTrip.id !== lastSyncedTripIdRef.current) {
      lastSyncedTripIdRef.current = activeTrip.id;
      const syncedType = activeTrip.tripType || (activeTrip.endDate ? 'round_trip' : 'one_way');
      setForm((prev) => ({
        ...prev,
        tripType: syncedType,
        origin: activeTrip.origin || prev.origin,
        destination: activeTrip.destination || prev.destination,
        startDate: activeTrip.startDate || prev.startDate,
        endDate: syncedType === 'one_way' ? '' : (activeTrip.endDate || prev.endDate),
        travelers: activeTrip.travelers || prev.travelers,
        totalBudget: activeTrip.totalBudget || prev.totalBudget,
        currency: activeTrip.currency || prev.currency,
      }));
    }
  }, [activeTrip]);

  const [plan, setPlan] = useState(null);
  const [allocations, setAllocations] = useState({});
  const [recommendedAllocations, setRecommendedAllocations] = useState({});
  const [selectedHotel, setSelectedHotel] = useState(null);
  const [selectedOutboundTransport, setSelectedOutboundTransport] = useState(null);
  const [selectedReturnTransport, setSelectedReturnTransport] = useState(null);
  const [selectedRestaurants, setSelectedRestaurants] = useState([]);
  const [selectedActivities, setSelectedActivities] = useState([]);
  const [customExpenses, setCustomExpenses] = useState([]);
  const [customTitle, setCustomTitle] = useState('');
  const [customAmount, setCustomAmount] = useState('');

  const [recalc, setRecalc] = useState(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const toNumericAllocations = (allocMap) =>
    Object.fromEntries(
      Object.entries(allocMap || {}).map(([k, v]) => [k, Math.max(0, Number(v) || 0)])
    );

  const runRecalculate = async (
    hotel,
    outboundTr,
    returnTr,
    restaurants,
    activities,
    customList,
    allocs,
    tripTypeOverride = null
  ) => {
    const activeType = tripTypeOverride || plan?.tripSummary?.tripType || form.tripType;
    try {
      const res = await plannerApi.recalculate({
        tripType: activeType,
        totalBudget: Number(form.totalBudget),
        selectedHotelCost: hotel ? hotel.estimatedTotalCost : 0,
        selectedOutboundTransportCost: outboundTr ? outboundTr.estimatedTotalCost : 0,
        selectedReturnTransportCost: activeType === 'round_trip' && returnTr ? returnTr.estimatedTotalCost : 0,
        selectedRestaurantsCost: restaurants.reduce((s, r) => s + r.estimatedGroupMealCost, 0),
        selectedActivitiesCost: activities.reduce((s, a) => s + a.estimatedGroupCost, 0),
        customExpensesCost: customList.reduce((s, c) => s + Number(c.amount || 0), 0),
        categoryAllocations: toNumericAllocations(allocs),
      });
      setRecalc(res);
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const fetchSmartPlan = async (refreshLive = false, formOverride = null) => {
    if (loading) return;
    const activeForm = formOverride || form;
    setError('');
    if (
      activeForm.origin?.trim() &&
      activeForm.destination?.trim() &&
      activeForm.origin.trim().toLowerCase() === activeForm.destination.trim().toLowerCase()
    ) {
      setError(t('createTrip.sameLocationError'));
      return;
    }
    if (activeForm.tripType === 'round_trip') {
      if (!activeForm.endDate) {
        setError(t('planner.returnRequiredError'));
        return;
      }
      if (activeForm.endDate <= activeForm.startDate) {
        setError(t('planner.returnAfterDepartureError'));
        return;
      }
    }
    setLoading(true);
    try {
      const data = await plannerApi.generatePlan({
        ...activeForm,
        endDate: activeForm.tripType === 'one_way' ? null : activeForm.endDate,
        travelers: Number(activeForm.travelers),
        totalBudget: Number(activeForm.totalBudget),
        refreshLivePrices: refreshLive,
        language,
      });
      setPlan(data);
      const stringifiedAllocs = Object.fromEntries(
        Object.entries(data.allocations || {}).map(([k, v]) => [k, String(v)])
      );
      setAllocations(stringifiedAllocs);
      setRecommendedAllocations(stringifiedAllocs);
      const resultType = data.tripSummary?.tripType || activeForm.tripType;
      const h = data.defaultSelection.hotel;
      const outTr = data.defaultSelection.outboundTransport || data.defaultSelection.transport || null;
      const retTr = resultType === 'one_way' ? null : (data.defaultSelection.returnTransport || null);
      const r = data.defaultSelection.restaurants || [];
      const a = data.defaultSelection.activities || [];
      setSelectedHotel(h);
      setSelectedOutboundTransport(outTr);
      setSelectedReturnTransport(retTr);
      setSelectedRestaurants(r);
      setSelectedActivities(a);
      setCustomExpenses([]);
      await runRecalculate(h, outTr, retTr, r, a, [], data.allocations, resultType);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const handleTripTypeChange = (nextType) => {
    setError('');
    const nextForm = {
      ...form,
      tripType: nextType,
      endDate: nextType === 'one_way' ? '' : form.endDate,
    };
    setForm(nextForm);
    if (nextType === 'one_way') {
      setSelectedReturnTransport(null);
      if (plan) {
        setPlan((prev) =>
          prev
            ? {
                ...prev,
                tripSummary: { ...prev.tripSummary, tripType: 'one_way', endDate: null },
                recommendations: { ...prev.recommendations, returnTransport: [] },
              }
            : null
        );
        runRecalculate(
          selectedHotel,
          selectedOutboundTransport,
          null,
          selectedRestaurants,
          selectedActivities,
          customExpenses,
          allocations,
          'one_way'
        );
      }
    } else if (plan && nextForm.endDate && nextForm.endDate > nextForm.startDate) {
      fetchSmartPlan(false, nextForm);
    }
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    await fetchSmartPlan(false);
  };

  const toggleRestaurant = (rest) => {
    const exists = selectedRestaurants.some((r) => r.id === rest.id);
    const next = exists
      ? selectedRestaurants.filter((r) => r.id !== rest.id)
      : [...selectedRestaurants, rest];
    setSelectedRestaurants(next);
    runRecalculate(selectedHotel, selectedOutboundTransport, selectedReturnTransport, next, selectedActivities, customExpenses, allocations);
  };

  const toggleActivity = (act) => {
    const exists = selectedActivities.some((a) => a.id === act.id);
    const next = exists
      ? selectedActivities.filter((a) => a.id !== act.id)
      : [...selectedActivities, act];
    setSelectedActivities(next);
    runRecalculate(selectedHotel, selectedOutboundTransport, selectedReturnTransport, selectedRestaurants, next, customExpenses, allocations);
  };

  const handleAddCustom = () => {
    if (!customTitle.trim() || Number(customAmount) <= 0) return;
    const next = [...customExpenses, { title: customTitle.trim(), amount: Number(customAmount) }];
    setCustomExpenses(next);
    setCustomTitle('');
    setCustomAmount('');
    runRecalculate(selectedHotel, selectedOutboundTransport, selectedReturnTransport, selectedRestaurants, selectedActivities, next, allocations);
  };

  const handleSavePlan = async () => {
    setSaving(true);
    setError('');
    const isOneWayPlan = (plan?.tripSummary?.tripType || form.tripType) === 'one_way';
    try {
      const savedTrip = await plannerApi.savePlan({
        tripType: isOneWayPlan ? 'one_way' : 'round_trip',
        tripName: `${form.destination} Smart Trip`,
        origin: form.origin,
        destination: form.destination,
        startDate: form.startDate,
        endDate: isOneWayPlan ? null : form.endDate,
        travelers: Number(form.travelers),
        totalBudget: Number(form.totalBudget),
        currency: form.currency,
        categoryAllocations: toNumericAllocations(allocations),
        selectedHotel,
        selectedOutboundTransport,
        selectedReturnTransport: isOneWayPlan ? null : selectedReturnTransport,
        selectedRestaurants,
        selectedActivities,
        customExpenses,
      });
      await refreshTrips(savedTrip.id);
      navigate(`/trips/${savedTrip.id}`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <div className="mb-4">
        <h4 className="fw-bold mb-0">{t('planner.title')}</h4>
        <small className="text-muted">{t('planner.subtitle')}</small>
      </div>

      {error && <Alert variant="danger">{error}</Alert>}

      <Card className="card-modern p-4 mb-4">
        <Form onSubmit={handleGenerate}>
          <Row className="g-3">
            <Col xs={12}>
              <TripTypeSelector
                value={form.tripType}
                onChange={handleTripTypeChange}
                origin={form.origin}
                destination={form.destination}
              />
            </Col>
            <Col md={3}>
              <Form.Label className="small">{t('planner.originLabel')}</Form.Label>
              <LocationAutocomplete
                required
                value={form.origin}
                onChange={(val) => setForm((prev) => ({ ...prev, origin: val }))}
                placeholder={t('planner.originPlaceholder')}
              />
            </Col>
            <Col md={3}>
              <Form.Label className="small">{t('planner.destinationLabel')}</Form.Label>
              <LocationAutocomplete
                required
                value={form.destination}
                onChange={(val) => setForm((prev) => ({ ...prev, destination: val }))}
                placeholder={t('planner.destinationPlaceholder')}
              />
            </Col>
            <Col md={form.tripType === 'round_trip' ? 3 : 6}>
              <Form.Label className="small">{t('planner.departureDateLabel')}</Form.Label>
              <Form.Control type="date" required value={form.startDate} onChange={(e) => setForm({ ...form, startDate: e.target.value })} />
            </Col>
            {form.tripType === 'round_trip' && (
              <Col md={3}>
                <Form.Label className="small">{t('planner.returnDateLabel')}</Form.Label>
                <Form.Control
                  type="date"
                  required
                  min={form.startDate || undefined}
                  value={form.endDate}
                  onChange={(e) => setForm({ ...form, endDate: e.target.value })}
                />
              </Col>
            )}
            <Col md={2}>
              <Form.Label className="small">{t('planner.travelersLabel')}</Form.Label>
              <Form.Control type="number" min={1} required value={form.travelers} onChange={(e) => setForm({ ...form, travelers: e.target.value })} />
            </Col>
            <Col md={3}>
              <Form.Label className="small">
                {t('planner.totalBudgetLabel', { currency: form.currency })}
              </Form.Label>
              <Form.Control type="number" min={1} required value={form.totalBudget} onChange={(e) => setForm({ ...form, totalBudget: e.target.value })} />
            </Col>
            <Col md={2}>
              <Form.Label className="small">{t('planner.travelTypeLabel')}</Form.Label>
              <Form.Select
                value={form.travelType}
                onChange={(e) => {
                  const nextForm = { ...form, travelType: e.target.value };
                  setForm(nextForm);
                  if (plan) fetchSmartPlan(false, nextForm);
                }}
              >
                <option value="leisure">{t('planner.travelTypes.leisure')}</option>
                <option value="adventure">{t('planner.travelTypes.adventure')}</option>
                <option value="family">{t('planner.travelTypes.family')}</option>
                <option value="business">{t('planner.travelTypes.business')}</option>
              </Form.Select>
            </Col>
            <Col md={2}>
              <Form.Label className="small">{t('planner.hotelTierLabel')}</Form.Label>
              <Form.Select
                value={form.hotelPreference}
                onChange={(e) => {
                  const nextForm = { ...form, hotelPreference: e.target.value };
                  setForm(nextForm);
                  if (plan) fetchSmartPlan(false, nextForm);
                }}
              >
                <option value="budget">{t('planner.hotelTiers.budget')}</option>
                <option value="standard">{t('planner.hotelTiers.standard')}</option>
                <option value="premium">{t('planner.hotelTiers.premium')}</option>
              </Form.Select>
            </Col>
            <Col md={3} className="d-flex align-items-end">
              <Button type="submit" className="btn-teal w-100" disabled={loading}>
                {loading ? t('planner.generatingBtn') : t('planner.generateBtn')}
              </Button>
            </Col>
            <Col xs={12}>
              <Form.Check
                type="checkbox"
                id="include-flights-check"
                label={t('planner.includeFlightsLabel')}
                checked={form.includeFlights}
                onChange={(e) => setForm({ ...form, includeFlights: e.target.checked })}
                className="small text-muted"
              />
            </Col>
          </Row>
        </Form>
      </Card>

      <NearbyPlacesExplorer destination={form.destination} />

      {loading && (
        <Card className="card-modern p-4 text-center mb-4">
          <Spinner animation="border" variant="primary" className="mx-auto mb-2" />
          <div className="fw-semibold">{t('planner.loadingTitle')}</div>
          <small className="text-muted">{t('planner.loadingSubtitle')}</small>
        </Card>
      )}

      {!loading && !plan && (
        <Alert variant="light" className="border text-center py-4 mb-4 small text-muted">
          {t('planner.emptyPrompt')}
        </Alert>
      )}

      {plan && (
        <>
          <Alert
            variant={plan.geminiStatus === 'LIVE_GEMINI' ? 'success' : 'info'}
            className="small d-flex flex-wrap justify-content-between align-items-center gap-2"
          >
            <div>
              <div className="d-flex flex-wrap align-items-center gap-2 mb-1">
                <Sparkles size={15} />
                <strong>
                  {plan.geminiStatus === 'LIVE_GEMINI'
                    ? t('planner.geminiLiveTitle', { model: plan.geminiModel })
                    : t('planner.fallbackModeTitle')}
                </strong>
                {plan.googleSearchGrounded && <Badge bg="primary">{t('planner.searchGrounded')}</Badge>}
                {plan.googleMapsGrounded && <Badge bg="primary">{t('planner.mapsGrounded')}</Badge>}
              </div>
              <div>{plan.disclaimer}</div>
            </div>
            <Button
              size="sm"
              variant="outline-dark"
              onClick={() => fetchSmartPlan(true)}
              disabled={loading}
              className="d-flex align-items-center gap-1"
            >
              <RefreshCw size={13} />
              {loading ? t('planner.regeneratingBtn') : t('planner.regenerateBtn')}
            </Button>
          </Alert>

          {plan.groundingSources?.length > 0 && (
            <Card className="card-modern p-3 mb-4">
              <h6 className="fw-bold mb-2">{t('planner.groundingSourcesTitle')}</h6>
              <div className="d-flex flex-wrap gap-2">
                {plan.groundingSources.map((src, idx) => (
                  <a
                    key={idx}
                    href={src.uri}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="btn btn-sm btn-outline-primary"
                  >
                    {src.title} ({src.sourceType})
                  </a>
                ))}
              </div>
            </Card>
          )}

          {plan.optimizationTips?.length > 0 && (
            <Card className="card-modern p-3 mb-4 border-warning">
              <h6 className="fw-bold mb-2">{t('planner.optimizationTipsTitle')}</h6>
              <ul className="small mb-0 ps-3">
                {plan.optimizationTips.map((tip, idx) => (
                  <li key={idx}>{tip}</li>
                ))}
              </ul>
              {plan.alternativeItineraryNote && (
                <div className="small text-muted mt-2">
                  <strong>{t('planner.alternativeOptionLabel')}</strong> {plan.alternativeItineraryNote}
                </div>
              )}
            </Card>
          )}

          {plan.budgetWarnings?.map((bw, idx) => (
            <Alert key={`bw-${idx}`} variant="danger" className="py-2 px-3 small">
              <strong>{t('planner.budgetAlertLabel')}</strong> {bw}
            </Alert>
          ))}

          {plan.localTransportEstimate && (
            <Card className="card-modern p-3 mb-4">
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-2">
                <div>
                  <h6 className="fw-bold mb-1">{t('planner.localTransportTitle')}</h6>
                  <div className="small text-muted">
                    {plan.localTransportEstimate.assumptions}
                    {plan.localTransportEstimate.intercityDistanceKm
                      ? ` • ${t('planner.intercityDistanceNote', {
                          km: formatNumber(plan.localTransportEstimate.intercityDistanceKm, language),
                        })}`
                      : ''}
                  </div>
                </div>
                <div className="text-end">
                  <Badge bg="secondary" className="mb-1">{t('planner.estimatedPriceBadge')}</Badge>
                  <div className="fw-bold text-primary">
                    {form.currency} {formatNumber(plan.localTransportEstimate.estimatedLocalCost, language)}
                  </div>
                </div>
              </div>
            </Card>
          )}

          {recalc && (
            <Card className="card-modern p-3 mb-4 border-primary">
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-3">
                <div>
                  <span className="text-muted small d-block">{t('planner.dynamicPlanCost')}</span>
                  <h5 className="fw-bold mb-0">
                    {form.currency} {formatNumber(recalc.totalSelectedCost, language)} /{' '}
                    {formatNumber(recalc.totalBudget, language)}
                  </h5>
                </div>
                <div>
                  <span className="text-muted small d-block">{t('planner.remainingBudget')}</span>
                  <h5 className={`fw-bold mb-0 ${recalc.remainingBudget < 0 ? 'text-danger' : 'text-success'}`}>
                    {form.currency} {formatNumber(recalc.remainingBudget, language)}
                  </h5>
                </div>
                <Button className="btn-teal" onClick={handleSavePlan} disabled={saving}>
                  {saving ? t('planner.savingPlanBtn') : t('planner.savePlanBtn')}
                </Button>
              </div>
              {recalc.warnings?.map((w, idx) => (
                <Alert key={idx} variant="warning" className="py-1 px-2 small mt-2 mb-0">
                  {w}
                </Alert>
              ))}
            </Card>
          )}

          <Card className="card-modern p-3 mb-4">
            <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
              <h6 className="fw-bold mb-0">{t('planner.editableAllocationsTitle')}</h6>
              <Button
                type="button"
                size="sm"
                variant="outline-secondary"
                onClick={() => {
                  setAllocations(recommendedAllocations);
                  runRecalculate(
                    selectedHotel,
                    selectedOutboundTransport,
                    selectedReturnTransport,
                    selectedRestaurants,
                    selectedActivities,
                    customExpenses,
                    recommendedAllocations
                  );
                }}
              >
                {t('planner.resetAllocationsBtn')}
              </Button>
            </div>

            <Row className="g-2 mb-3">
              {Object.entries(allocations).map(([cat, val]) => (
                <Col key={cat} sm={6} md={3}>
                  <Form.Label className="small text-muted mb-1">
                    {t(`categories.${cat}`, { defaultValue: cat })}
                  </Form.Label>
                  <Form.Control
                    type="number"
                    min={0}
                    step="1"
                    size="sm"
                    value={val}
                    onChange={(e) => {
                      const raw = e.target.value;
                      if (raw !== '' && Number(raw) < 0) return;
                      const next = { ...allocations, [cat]: raw };
                      setAllocations(next);
                      runRecalculate(
                        selectedHotel,
                        selectedOutboundTransport,
                        selectedReturnTransport,
                        selectedRestaurants,
                        selectedActivities,
                        customExpenses,
                        next
                      );
                    }}
                  />
                </Col>
              ))}
            </Row>

            {(() => {
              const totalAlloc = Object.values(allocations).reduce(
                (sum, v) => sum + (Number(v) || 0),
                0
              );
              const budgetNum = Number(form.totalBudget) || 0;
              const remAlloc = budgetNum - totalAlloc;
              return (
                <div className="pt-2 border-top">
                  <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 small">
                    <span>
                      {t('planner.totalAllocationLabel')}{' '}
                      <strong>
                        {form.currency} {formatNumber(totalAlloc, language)}
                      </strong>
                    </span>
                    <span className={remAlloc < 0 ? 'text-danger fw-bold' : 'text-success fw-bold'}>
                      {t('planner.remainingBudget')}: {form.currency} {formatNumber(remAlloc, language)}
                    </span>
                  </div>
                  {remAlloc < 0 && (
                    <Alert variant="warning" className="py-2 px-3 small mt-2 mb-0">
                      {t('planner.allocExceedWarning', {
                        allocated: `${form.currency} ${formatNumber(totalAlloc, language)}`,
                        budget: `${form.currency} ${formatNumber(budgetNum, language)}`,
                        excess: `${form.currency} ${formatNumber(Math.abs(remAlloc), language)}`,
                      })}
                    </Alert>
                  )}
                </div>
              );
            })()}
          </Card>

          <h5 className="fw-bold mb-3">
            {t('planner.hotelsTitle', { count: formatNumber(plan.recommendations.hotels.length, language) })}
          </h5>
          <Row className="g-3 mb-4">
            {plan.recommendations.hotels.map((h) => {
              const origNote =
                h.originalAmount &&
                h.originalCurrency &&
                h.originalCurrency !== form.currency
                  ? t('planner.originalNote', {
                      currency: h.originalCurrency,
                      amount: formatNumber(h.originalAmount, language),
                    })
                  : null;
              const perNight = h.approxPricePerNight
                ? t('planner.perNightNote', {
                    currency: form.currency,
                    amount: formatNumber(h.approxPricePerNight, language),
                  })
                : null;
              const mapHref =
                h.googleMapsUrl ||
                `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${h.name}, ${h.location || form.destination}`)}`;
              return (
                <Col key={h.id} md={6} xl={3}>
                  <RecommendationCard
                    title={h.name}
                    subtitle={h.location}
                    image={h.image}
                    badges={[
                      ...(h.tier && h.tier !== 'live' ? [h.tier] : []),
                      t('planner.nightsSuffix', { count: formatNumber(h.nights, language) }),
                      ...(h.facilities || []).slice(0, 2),
                    ]}
                    priceType={h.priceType || (h.isSampleEstimate ? 'estimated' : 'live')}
                    priceStatus={h.priceStatus}
                    description={h.whyRecommended}
                    provider={h.provider}
                    availabilityStatus={h.availabilityStatus}
                    mapUrl={mapHref}
                    mapButtonLabel={t('planner.viewGoogleMaps')}
                    bookingUrl={h.bookingUrl}
                    bookingButtonLabel={t('planner.hotelWebsite')}
                    lastChecked={h.lastChecked}
                    perUnitNote={perNight}
                    originalPriceNote={origNote}
                    priceLabel={
                      h.priceType === 'unavailable'
                        ? t('planner.priceUnavailable')
                        : `${form.currency} ${formatNumber(h.estimatedTotalCost, language)}`
                    }
                    selected={selectedHotel?.id === h.id}
                    locked={h.lockedForBasic}
                    onSelect={() => {
                      setSelectedHotel(h);
                      runRecalculate(h, selectedOutboundTransport, selectedReturnTransport, selectedRestaurants, selectedActivities, customExpenses, allocations);
                    }}
                  />
                </Col>
              );
            })}
          </Row>

          <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
            <div>
              <h5 className="fw-bold mb-0">{t('planner.transportTitle')}</h5>
              <small className="text-muted">
                {t('planner.transportNote')} •{' '}
                <strong>{t('planner.journeyRouteLabel')}:</strong>{' '}
                {plan.tripSummary?.tripType === 'one_way'
                  ? `${plan.tripSummary?.origin || form.origin} → ${plan.tripSummary?.destination || form.destination}`
                  : `${plan.tripSummary?.origin || form.origin} → ${plan.tripSummary?.destination || form.destination} → ${plan.tripSummary?.origin || form.origin}`}
              </small>
            </div>
          </div>

          <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2 mt-2">
            <h6 className="fw-semibold mb-0 text-primary">
              {t('planner.outboundTitle', {
                origin: plan.tripSummary?.origin || form.origin,
                destination: plan.tripSummary?.destination || form.destination,
              })}
            </h6>
            {plan.transportSearchLinks && (
              <div className="d-flex flex-wrap gap-2">
                <Button
                  as="a"
                  href={plan.transportSearchLinks.Flight}
                  target="_blank"
                  rel="noopener noreferrer"
                  size="sm"
                  variant="outline-primary"
                  className="d-inline-flex align-items-center gap-1"
                >
                  {t('planner.searchFlights')} <ExternalLink size={12} />
                </Button>
                <Button
                  as="a"
                  href={plan.transportSearchLinks.Train}
                  target="_blank"
                  rel="noopener noreferrer"
                  size="sm"
                  variant="outline-primary"
                  className="d-inline-flex align-items-center gap-1"
                >
                  {t('planner.searchTrains')} <ExternalLink size={12} />
                </Button>
                <Button
                  as="a"
                  href={plan.transportSearchLinks.Bus}
                  target="_blank"
                  rel="noopener noreferrer"
                  size="sm"
                  variant="outline-primary"
                  className="d-inline-flex align-items-center gap-1"
                >
                  {t('planner.searchBuses')} <ExternalLink size={12} />
                </Button>
              </div>
            )}
          </div>
          <Row className="g-3 mb-4">
            {(plan.recommendations.outboundTransport || plan.recommendations.transport || []).map((tr) => {
              const origNote =
                tr.originalAmount &&
                tr.originalCurrency &&
                tr.originalCurrency !== form.currency
                  ? t('planner.originalNote', {
                      currency: tr.originalCurrency,
                      amount: formatNumber(tr.originalAmount, language),
                    })
                  : null;
              return (
                <Col key={tr.id} md={4}>
                  <RecommendationCard
                    title={`${tr.mode}: ${tr.provider}`}
                    subtitle={`${tr.route} • ${tr.duration}`}
                    description={tr.description}
                    badges={[t('planner.travelersBadge', { count: formatNumber(tr.travelers, language) })]}
                    priceType={tr.priceType || (tr.isSampleEstimate ? 'estimated' : 'live')}
                    priceStatus={tr.priceStatus}
                    provider={tr.provider}
                    availabilityStatus={tr.availabilityStatus}
                    bookingUrl={tr.bookingUrl}
                    bookingButtonLabel={tr.searchButtonLabel || t('planner.searchTransport')}
                    lastChecked={tr.lastChecked}
                    originalPriceNote={origNote}
                    priceLabel={`${form.currency} ${formatNumber(tr.estimatedTotalCost, language)}`}
                    selected={selectedOutboundTransport?.id === tr.id}
                    onSelect={() => {
                      setSelectedOutboundTransport(tr);
                      runRecalculate(selectedHotel, tr, selectedReturnTransport, selectedRestaurants, selectedActivities, customExpenses, allocations);
                    }}
                  />
                </Col>
              );
            })}
          </Row>

          {plan.tripSummary?.tripType === 'one_way' ? (
            <Alert variant="secondary" className="py-2 px-3 small mb-4">
              {t('planner.oneWayNoReturnNote')}
            </Alert>
          ) : (
            <>
              <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-2">
                <h6 className="fw-semibold mb-0 text-primary">
                  {t('planner.returnTitle', {
                    origin: plan.tripSummary?.origin || form.origin,
                    destination: plan.tripSummary?.destination || form.destination,
                  })}
                </h6>
                {plan.returnTransportSearchLinks && (
                  <div className="d-flex flex-wrap gap-2">
                    <Button
                      as="a"
                      href={plan.returnTransportSearchLinks.Flight}
                      target="_blank"
                      rel="noopener noreferrer"
                      size="sm"
                      variant="outline-primary"
                      className="d-inline-flex align-items-center gap-1"
                    >
                      {t('planner.searchFlights')} <ExternalLink size={12} />
                    </Button>
                    <Button
                      as="a"
                      href={plan.returnTransportSearchLinks.Train}
                      target="_blank"
                      rel="noopener noreferrer"
                      size="sm"
                      variant="outline-primary"
                      className="d-inline-flex align-items-center gap-1"
                    >
                      {t('planner.searchTrains')} <ExternalLink size={12} />
                    </Button>
                    <Button
                      as="a"
                      href={plan.returnTransportSearchLinks.Bus}
                      target="_blank"
                      rel="noopener noreferrer"
                      size="sm"
                      variant="outline-primary"
                      className="d-inline-flex align-items-center gap-1"
                    >
                      {t('planner.searchBuses')} <ExternalLink size={12} />
                    </Button>
                  </div>
                )}
              </div>
              <Row className="g-3 mb-4">
                {(plan.recommendations.returnTransport || []).map((tr) => {
                  const origNote =
                    tr.originalAmount &&
                    tr.originalCurrency &&
                    tr.originalCurrency !== form.currency
                      ? t('planner.originalNote', {
                          currency: tr.originalCurrency,
                          amount: formatNumber(tr.originalAmount, language),
                        })
                      : null;
                  return (
                    <Col key={tr.id} md={4}>
                      <RecommendationCard
                        title={`${tr.mode}: ${tr.provider}`}
                        subtitle={`${tr.route} • ${tr.duration}`}
                        description={tr.description}
                        badges={[t('planner.travelersBadge', { count: formatNumber(tr.travelers, language) })]}
                        priceType={tr.priceType || (tr.isSampleEstimate ? 'estimated' : 'live')}
                        priceStatus={tr.priceStatus}
                        provider={tr.provider}
                        availabilityStatus={tr.availabilityStatus}
                        bookingUrl={tr.bookingUrl}
                        bookingButtonLabel={tr.searchButtonLabel || t('planner.searchTransport')}
                        lastChecked={tr.lastChecked}
                        originalPriceNote={origNote}
                        priceLabel={`${form.currency} ${formatNumber(tr.estimatedTotalCost, language)}`}
                        selected={selectedReturnTransport?.id === tr.id}
                        onSelect={() => {
                          setSelectedReturnTransport(tr);
                          runRecalculate(selectedHotel, selectedOutboundTransport, tr, selectedRestaurants, selectedActivities, customExpenses, allocations);
                        }}
                      />
                    </Col>
                  );
                })}
              </Row>
            </>
          )}

          <h5 className="fw-bold mb-3">
            {t('planner.restaurantsTitle', {
              count: formatNumber(plan.recommendations.restaurants.length, language),
            })}
          </h5>
          <Row className="g-3 mb-4">
            {plan.recommendations.restaurants.map((r) => {
              const isSelected = selectedRestaurants.some((sr) => sr.id === r.id);
              const perPerson = r.approxCostPerPerson
                ? t('planner.perPersonNote', {
                    currency: form.currency,
                    amount: formatNumber(r.approxCostPerPerson, language),
                  })
                : null;
              const restMapHref =
                r.googleMapsUrl ||
                `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${r.name}, ${r.location || form.destination}`)}`;
              return (
                <Col key={r.id} md={6} xl={3}>
                  <RecommendationCard
                    title={r.name}
                    subtitle={`${r.cuisine} • ${r.location}`}
                    image={r.image}
                    priceType={r.priceType || 'estimated'}
                    priceStatus={r.priceStatus}
                    description={
                      r.recommendedDishes?.length
                        ? `${r.whyRecommended ? r.whyRecommended + ' • ' : ''}${t('planner.dishesPrefix')} ${r.recommendedDishes.join(', ')}`
                        : r.whyRecommended
                    }
                    provider={r.provider || 'Estimated Dining'}
                    mapUrl={restMapHref}
                    mapButtonLabel={t('planner.viewRestaurantMap')}
                    bookingUrl={r.mapUrl}
                    bookingButtonLabel={t('planner.websiteBtn')}
                    lastChecked={r.lastChecked}
                    perUnitNote={perPerson}
                    priceLabel={`${form.currency} ${formatNumber(r.estimatedGroupMealCost, language)}`}
                    selected={isSelected}
                    locked={r.lockedForBasic}
                    selectLabel={t('common.add')}
                    selectedLabel={t('planner.addedRemoveBtn')}
                    onSelect={() => toggleRestaurant(r)}
                  />
                </Col>
              );
            })}
          </Row>

          <h5 className="fw-bold mb-3">
            {t('planner.activitiesTitle', {
              count: formatNumber(plan.recommendations.activities.length, language),
            })}
          </h5>
          <Row className="g-3 mb-4">
            {plan.recommendations.activities.map((a) => {
              const isSelected = selectedActivities.some((sa) => sa.id === a.id);
              const origNote =
                a.originalAmount &&
                a.originalCurrency &&
                a.originalCurrency !== form.currency
                  ? t('planner.originalNote', {
                      currency: a.originalCurrency,
                      amount: formatNumber(a.originalAmount, language),
                    })
                  : null;
              const perPerson = a.approxCostPerPerson
                ? t('planner.perPersonNote', {
                    currency: form.currency,
                    amount: formatNumber(a.approxCostPerPerson, language),
                  })
                : null;
              const actMapHref =
                a.googleMapsUrl ||
                `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${a.name}, ${a.location || form.destination}`)}`;
              return (
                <Col key={a.id} md={6} xl={3}>
                  <RecommendationCard
                    title={a.name}
                    subtitle={`${a.location || form.destination}${a.duration ? ` • ${a.duration}` : ''}`}
                    description={a.description}
                    badges={[a.category]}
                    image={a.image}
                    priceType={a.priceType || (a.isSampleEstimate ? 'estimated' : 'live')}
                    priceStatus={a.priceStatus}
                    provider={a.provider}
                    availabilityStatus={a.availabilityStatus}
                    mapUrl={actMapHref}
                    mapButtonLabel={t('planner.viewGoogleMaps')}
                    bookingUrl={a.bookingUrl}
                    lastChecked={a.lastChecked}
                    perUnitNote={perPerson}
                    originalPriceNote={origNote}
                    priceLabel={
                      a.priceType === 'unavailable'
                        ? t('planner.priceUnavailable')
                        : `${form.currency} ${formatNumber(a.estimatedGroupCost, language)}`
                    }
                    selected={isSelected}
                    selectLabel={t('common.add')}
                    selectedLabel={t('planner.addedRemoveBtn')}
                    onSelect={() => toggleActivity(a)}
                  />
                </Col>
              );
            })}
          </Row>

          <Card className="card-modern p-3 mb-4">
            <h6 className="fw-bold mb-2">{t('planner.customExpenseTitle')}</h6>
            <Row className="g-2">
              <Col md={6}>
                <Form.Control
                  placeholder={t('planner.customExpensePlaceholder')}
                  value={customTitle}
                  onChange={(e) => setCustomTitle(e.target.value)}
                />
              </Col>
              <Col md={3}>
                <Form.Control
                  type="number"
                  placeholder={t('planner.customAmountPlaceholder')}
                  value={customAmount}
                  onChange={(e) => setCustomAmount(e.target.value)}
                />
              </Col>
              <Col md={3}>
                <Button variant="outline-primary" className="w-100" onClick={handleAddCustom}>
                  {t('planner.addCustomBtn')}
                </Button>
              </Col>
            </Row>
            {customExpenses.length > 0 && (
              <div className="mt-2 d-flex flex-wrap gap-2">
                {customExpenses.map((c, idx) => (
                  <Badge key={idx} bg="secondary">
                    {c.title}: {form.currency} {formatNumber(c.amount, language)}
                  </Badge>
                ))}
              </div>
            )}
          </Card>

          {plan.attractions?.length > 0 && (
            <>
              <h5 className="fw-bold mb-3">{t('planner.attractionsTitle')}</h5>
              <Row className="g-3 mb-4">
                {plan.attractions.map((att, idx) => (
                  <Col key={idx} md={6} xl={4}>
                    <Card className="card-modern p-3 h-100">
                      <div className="d-flex justify-content-between align-items-start gap-2 mb-1">
                        <h6 className="fw-semibold mb-0">{att.name}</h6>
                        <Badge bg={att.priceStatus === 'VERIFIED SOURCE' ? 'success' : 'secondary'}>
                          {t(`planner.priceStatus.${att.priceStatus || 'AI ESTIMATE'}`, {
                            defaultValue: att.priceStatus || 'AI ESTIMATE',
                          })}
                        </Badge>
                      </div>
                      <small className="text-muted mb-2">{att.location}</small>
                      <p className="small text-secondary mb-2">{att.description}</p>
                      <div className="small text-muted mt-auto d-flex justify-content-between align-items-center pt-2 border-top">
                        <div>
                          {att.estimatedDuration && (
                            <span>
                              {t('planner.durationLabel')} {att.estimatedDuration}
                            </span>
                          )}
                          {att.entryFee && (
                            <span>
                              {' '}
                              • {t('planner.entryLabel')} {att.entryFee}
                            </span>
                          )}
                        </div>
                        <Button
                          as="a"
                          href={
                            att.googleMapsUrl ||
                            `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${att.name}, ${att.location || form.destination}`)}`
                          }
                          target="_blank"
                          rel="noopener noreferrer"
                          size="sm"
                          variant="outline-success"
                          className="d-inline-flex align-items-center gap-1"
                        >
                          <MapPin size={12} /> {t('planner.viewGoogleMaps')}
                        </Button>
                      </div>
                    </Card>
                  </Col>
                ))}
              </Row>
            </>
          )}

          {plan.itinerary?.length > 0 && (
            <Card className="card-modern p-4 mb-4">
              <h5 className="fw-bold mb-3">{t('planner.itineraryTitle')}</h5>
              <Row className="g-3">
                {plan.itinerary.map((day) => (
                  <Col key={day.dayNumber} md={6}>
                    <Card className="border p-3 h-100">
                      <div className="d-flex justify-content-between align-items-center mb-2">
                        <h6 className="fw-bold mb-0">
                          {t('planner.dayLabel', { day: formatNumber(day.dayNumber, language) })}{' '}
                          {day.date ? `(${formatLocalizedDate(day.date, language)})` : ''}
                        </h6>
                        <Badge bg="secondary">
                          {t('planner.estimatedPrefix')} {form.currency}{' '}
                          {formatNumber(day.estimatedDailyExpense || 0, language)}
                        </Badge>
                      </div>
                      <div className="small mb-1">
                        <strong>{t('planner.morningLabel')}</strong> {day.morning}
                      </div>
                      <div className="small mb-1">
                        <strong>{t('planner.afternoonLabel')}</strong> {day.afternoon}
                      </div>
                      <div className="small mb-1">
                        <strong>{t('planner.eveningLabel')}</strong> {day.evening}
                      </div>
                      {day.recommendedRestaurants?.length > 0 && (
                        <div className="small text-muted mt-1">
                          <strong>{t('planner.diningLabel')}</strong> {day.recommendedRestaurants.join(', ')}
                        </div>
                      )}
                      {day.suggestedTransport && (
                        <div className="small text-muted">
                          <strong>{t('planner.transportLabel')}</strong> {day.suggestedTransport}
                        </div>
                      )}
                    </Card>
                  </Col>
                ))}
              </Row>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
