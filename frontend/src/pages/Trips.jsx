import React, { useEffect, useState } from 'react';
import { Alert, Button, Col, Form, InputGroup, Row } from 'react-bootstrap';
import { PlusCircle, Search } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import Loading from '../components/Loading';
import TripCard from '../components/TripCard';
import { useActiveTrip } from '../context/ActiveTripContext';
import { extractErrorMessage, tripsApi } from '../services/api';

export default function Trips() {
  const { t } = useTranslation();
  const { activeTripId, setActiveTripId, refreshTrips } = useActiveTrip();
  const [trips, setTrips] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');

  const fetchTrips = async () => {
    setLoading(true);
    setError('');
    try {
      const data = await tripsApi.list({ status: statusFilter, search: search || undefined });
      setTrips(data);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTrips();
  }, [statusFilter]);

  const handleDelete = async (id) => {
    if (!window.confirm(t('trips.deleteConfirm'))) return;
    try {
      await tripsApi.remove(id);
      setTrips((prev) => prev.filter((tr) => tr.id !== id));
      await refreshTrips();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  return (
    <div>
      <div className="d-flex flex-wrap justify-content-between align-items-center mb-4 gap-2">
        <div>
          <h4 className="fw-bold mb-0">{t('trips.title')}</h4>
          <small className="text-muted">{t('trips.subtitle')}</small>
        </div>
        <Button as={Link} to="/trips/new" className="btn-teal d-flex align-items-center gap-1">
          <PlusCircle size={16} /> {t('trips.createTrip')}
        </Button>
      </div>

      <Row className="g-2 mb-4">
        <Col md={6}>
          <InputGroup>
            <Form.Control
              placeholder={t('trips.searchPlaceholder')}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && fetchTrips()}
            />
            <Button variant="outline-secondary" onClick={fetchTrips} aria-label={t('common.search')}>
              <Search size={16} />
            </Button>
          </InputGroup>
        </Col>
        <Col md={3}>
          <Form.Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="All">{t('tripStatus.All')}</option>
            <option value="Upcoming">{t('tripStatus.Upcoming')}</option>
            <option value="Ongoing">{t('tripStatus.Ongoing')}</option>
            <option value="Completed">{t('tripStatus.Completed')}</option>
          </Form.Select>
        </Col>
      </Row>

      {error && <Alert variant="danger">{error}</Alert>}

      {loading ? (
        <Loading text={t('trips.loadingText')} />
      ) : trips.length === 0 ? (
        <Alert variant="info">{t('trips.noTripsFound')}</Alert>
      ) : (
        <Row className="g-3">
          {trips.map((trip) => (
            <Col key={trip.id} md={6} xl={4}>
              <TripCard
                trip={trip}
                isActive={trip.id === activeTripId}
                onSetActive={(tripId) => setActiveTripId(tripId)}
                onDelete={handleDelete}
              />
            </Col>
          ))}
        </Row>
      )}
    </div>
  );
}
