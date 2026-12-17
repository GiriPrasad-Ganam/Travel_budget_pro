import React, { useState } from 'react';
import { Alert, Button, Card, Col, Form, Row } from 'react-bootstrap';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import { useActiveTrip } from '../context/ActiveTripContext';
import { extractErrorMessage, tripsApi } from '../services/api';
import LocationAutocomplete from '../components/LocationAutocomplete';
import TripTypeSelector from '../components/TripTypeSelector';

export default function CreateTrip() {
  const { t } = useTranslation();
  const { profile } = useAuth();
  const { refreshTrips } = useActiveTrip();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    tripType: 'round_trip',
    tripName: '',
    origin: '',
    destination: '',
    startDate: '',
    endDate: '',
    travelers: 2,
    totalBudget: '',
    currency: profile?.preferredCurrency || 'INR',
    description: '',
  });
  const [originLocation, setOriginLocation] = useState(null);
  const [destinationLocation, setDestinationLocation] = useState(null);
  const [validationTouched, setValidationTouched] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const hasValidCoords = (loc) =>
    Boolean(loc && typeof loc.lat === 'number' && typeof loc.lon === 'number');

  const handleChange = (e) => {
    setForm((prev) => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const handleTripTypeChange = (nextType) => {
    setError('');
    setForm((prev) => ({
      ...prev,
      tripType: nextType,
      endDate: nextType === 'one_way' ? '' : prev.endDate,
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setValidationTouched(true);

    if (!hasValidCoords(originLocation)) {
      setError(t('createTrip.selectOriginError'));
      return;
    }
    if (!hasValidCoords(destinationLocation)) {
      setError(t('createTrip.selectDestinationError'));
      return;
    }
    const sameName =
      form.origin.trim().toLowerCase() === form.destination.trim().toLowerCase();
    const sameId =
      originLocation.locationId &&
      destinationLocation.locationId &&
      originLocation.locationId === destinationLocation.locationId;
    const sameCoords =
      Math.abs(originLocation.lat - destinationLocation.lat) < 1e-4 &&
      Math.abs(originLocation.lon - destinationLocation.lon) < 1e-4;
    if (sameName || sameId || sameCoords) {
      setError(t('createTrip.sameLocationError'));
      return;
    }

    if (form.tripType === 'round_trip') {
      if (!form.endDate) {
        setError(t('createTrip.returnRequiredError'));
        return;
      }
      if (form.endDate <= form.startDate) {
        setError(t('createTrip.returnAfterDepartureError'));
        return;
      }
    }
    if (Number(form.totalBudget) <= 0 || Number(form.travelers) <= 0) {
      setError(t('createTrip.positiveError'));
      return;
    }

    const buildDetails = (loc) => ({
      name: loc.name,
      city: loc.city || '',
      state: loc.state || '',
      country: loc.country || '',
      formattedAddress: loc.formattedAddress || loc.displayName || loc.name,
      lat: loc.lat,
      lon: loc.lon,
      provider: loc.provider || 'photon',
      locationId: loc.locationId || null,
    });

    setSubmitting(true);
    try {
      const created = await tripsApi.create({
        ...form,
        origin: originLocation.name || form.origin.trim(),
        destination: destinationLocation.name || form.destination.trim(),
        originLat: originLocation.lat,
        originLon: originLocation.lon,
        originDetails: buildDetails(originLocation),
        destinationLat: destinationLocation.lat,
        destinationLon: destinationLocation.lon,
        destinationDetails: buildDetails(destinationLocation),
        endDate: form.tripType === 'one_way' ? null : form.endDate,
        travelers: Number(form.travelers),
        totalBudget: Number(form.totalBudget),
      });
      await refreshTrips(created.id);
      navigate(`/trips/${created.id}`);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card className="card-modern p-4 mx-auto" style={{ maxWidth: '760px' }}>
      <h4 className="fw-bold mb-1">{t('createTrip.title')}</h4>
      <p className="text-muted small mb-4">{t('createTrip.subtitle')}</p>

      {error && <Alert variant="danger">{error}</Alert>}

      <Form onSubmit={handleSubmit}>
        <Row className="g-3">
          <Col md={12}>
            <TripTypeSelector
              value={form.tripType}
              onChange={handleTripTypeChange}
              origin={form.origin}
              destination={form.destination}
            />
          </Col>

          <Col md={12}>
            <Form.Group>
              <Form.Label>{t('createTrip.tripName')}</Form.Label>
              <Form.Control
                name="tripName"
                required
                value={form.tripName}
                onChange={handleChange}
                placeholder={t('createTrip.tripNamePlaceholder')}
              />
            </Form.Group>
          </Col>

          <Col md={6}>
            <Form.Group>
              <Form.Label>{t('createTrip.origin')}</Form.Label>
              <LocationAutocomplete
                id="create-trip-origin"
                name="origin"
                required
                value={form.origin}
                selectedLocation={originLocation}
                onSelectLocation={(loc) => {
                  setOriginLocation(loc);
                  if (loc) setError('');
                }}
                onChange={(val) => setForm((prev) => ({ ...prev, origin: val }))}
                placeholder={t('createTrip.originPlaceholder')}
                isInvalid={validationTouched && !hasValidCoords(originLocation)}
                showVerifiedBadge
              />
              {!hasValidCoords(originLocation) && (
                <Form.Text className="text-muted">
                  {t('locations.selectSuggestionHint')}
                </Form.Text>
              )}
            </Form.Group>
          </Col>

          <Col md={6}>
            <Form.Group>
              <Form.Label>{t('createTrip.destination')}</Form.Label>
              <LocationAutocomplete
                id="create-trip-destination"
                name="destination"
                required
                value={form.destination}
                selectedLocation={destinationLocation}
                onSelectLocation={(loc) => {
                  setDestinationLocation(loc);
                  if (loc) setError('');
                }}
                onChange={(val) => setForm((prev) => ({ ...prev, destination: val }))}
                placeholder={t('createTrip.destinationPlaceholder')}
                isInvalid={validationTouched && !hasValidCoords(destinationLocation)}
                showVerifiedBadge
              />
              {!hasValidCoords(destinationLocation) && (
                <Form.Text className="text-muted">
                  {t('locations.selectSuggestionHint')}
                </Form.Text>
              )}
            </Form.Group>
          </Col>

          <Col md={form.tripType === 'round_trip' ? 6 : 12}>
            <Form.Group>
              <Form.Label>{t('createTrip.departureDate')}</Form.Label>
              <Form.Control
                type="date"
                name="startDate"
                required
                value={form.startDate}
                onChange={handleChange}
              />
            </Form.Group>
          </Col>

          {form.tripType === 'round_trip' && (
            <Col md={6}>
              <Form.Group>
                <Form.Label>{t('createTrip.returnDate')}</Form.Label>
                <Form.Control
                  type="date"
                  name="endDate"
                  required
                  min={form.startDate || undefined}
                  value={form.endDate}
                  onChange={handleChange}
                />
              </Form.Group>
            </Col>
          )}

          <Col md={4}>
            <Form.Group>
              <Form.Label>{t('createTrip.travelers')}</Form.Label>
              <Form.Control
                type="number"
                min={1}
                name="travelers"
                required
                value={form.travelers}
                onChange={handleChange}
              />
            </Form.Group>
          </Col>

          <Col md={5}>
            <Form.Group>
              <Form.Label>{t('createTrip.totalBudget')}</Form.Label>
              <Form.Control
                type="number"
                min={1}
                step="0.01"
                name="totalBudget"
                required
                value={form.totalBudget}
                onChange={handleChange}
                placeholder={t('createTrip.totalBudgetPlaceholder')}
              />
            </Form.Group>
          </Col>

          <Col md={3}>
            <Form.Group>
              <Form.Label>{t('createTrip.currency')}</Form.Label>
              <Form.Select name="currency" value={form.currency} onChange={handleChange}>
                <option value="INR">INR (₹)</option>
                <option value="USD">USD ($)</option>
                <option value="EUR">EUR (€)</option>
                <option value="GBP">GBP (£)</option>
                <option value="JPY">JPY (¥)</option>
                <option value="AUD">AUD (A$)</option>
                <option value="CAD">CAD (C$)</option>
                <option value="SGD">SGD (S$)</option>
                <option value="AED">AED (د.إ)</option>
                <option value="CHF">CHF (Fr)</option>
              </Form.Select>
            </Form.Group>
          </Col>

          <Col md={12}>
            <Form.Group>
              <Form.Label>{t('createTrip.description')}</Form.Label>
              <Form.Control
                as="textarea"
                rows={3}
                name="description"
                value={form.description}
                onChange={handleChange}
                placeholder={t('createTrip.descriptionPlaceholder')}
              />
            </Form.Group>
          </Col>
        </Row>

        <div className="d-flex justify-content-end gap-2 mt-4">
          <Button variant="outline-secondary" onClick={() => navigate('/trips')}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" className="btn-teal" disabled={submitting}>
            {submitting ? t('common.saving') : t('createTrip.createBtn')}
          </Button>
        </div>
      </Form>
    </Card>
  );
}
