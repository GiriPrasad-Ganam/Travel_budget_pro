import React from 'react';
import { Badge, Button, Card } from 'react-bootstrap';
import { Calendar, Check, MapPin, Trash2, Users } from 'lucide-react';
import { Link } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../context/ThemeContext';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

const STATUS_BADGE = {
  Upcoming: 'info',
  Ongoing: 'success',
  Completed: 'secondary',
};

export default function TripCard({ trip, isActive = false, onSetActive, onDelete }) {
  const { t } = useTranslation();
  const { language } = useTheme();
  const isOneWay = trip.tripType === 'one_way' || (!trip.tripType && !trip.endDate);

  return (
    <Card className={`card-modern h-100 ${isActive ? 'border-primary border-2' : ''}`}>
      <Card.Body className="d-flex flex-column">
        <div className="d-flex justify-content-between align-items-start mb-2 gap-2">
          <div className="d-flex flex-wrap align-items-center gap-1">
            <h5 className="card-title fw-semibold mb-0">{trip.tripName}</h5>
            {isActive && (
              <Badge bg="primary">{t('trips.activeTripBadge')}</Badge>
            )}
            <Badge bg={isOneWay ? 'secondary' : 'outline-primary'} className={!isOneWay ? 'border text-body' : ''}>
              {isOneWay ? t('tripDetails.oneWayLabel') : t('tripDetails.roundTripLabel')}
            </Badge>
          </div>
          <Badge bg={STATUS_BADGE[trip.status] || 'primary'}>
            {t(`tripStatus.${trip.status}`, { defaultValue: trip.status })}
          </Badge>
        </div>

        <div className="text-muted small mb-2 d-flex align-items-center gap-1">
          <MapPin size={14} className="flex-shrink-0" />
          <span>
            {isOneWay
              ? `${trip.origin} → ${trip.destination}`
              : `${trip.origin} → ${trip.destination} → ${trip.origin}`}
          </span>
        </div>

        <div className="text-muted small mb-2 d-flex align-items-center gap-1">
          <Calendar size={14} className="flex-shrink-0" />
          <span>
            {formatLocalizedDate(trip.startDate, language)}
            {!isOneWay && trip.endDate && (
              <>
                {' '}
                {t('trips.toDateWord')} {formatLocalizedDate(trip.endDate, language)}
              </>
            )}
          </span>
        </div>

        <div className="text-muted small mb-3 d-flex align-items-center gap-1">
          <Users size={14} className="flex-shrink-0" />
          <span>
            {formatNumber(trip.travelers, language)} {t('common.travelersSuffix')}
          </span>
        </div>

        <div className="mt-auto pt-2 border-top d-flex flex-wrap justify-content-between align-items-center gap-2">
          <div>
            <small className="text-muted d-block">{t('trips.totalBudget')}</small>
            <strong className="text-success">
              {trip.currency} {formatNumber(trip.totalBudget || 0, language)}
            </strong>
          </div>
          <div className="d-flex flex-wrap gap-1">
            {onSetActive && !isActive && (
              <Button
                variant="outline-success"
                size="sm"
                onClick={() => onSetActive(trip.id)}
                className="d-inline-flex align-items-center gap-1"
              >
                <Check size={13} /> {t('trips.setActiveBtn')}
              </Button>
            )}
            <Button as={Link} to={`/trips/${trip.id}`} variant="outline-primary" size="sm">
              {t('common.details')}
            </Button>
            {onDelete && (
              <Button
                variant="outline-danger"
                size="sm"
                onClick={() => onDelete(trip.id)}
                title={t('trips.deleteTooltip')}
                aria-label={t('trips.deleteTooltip')}
              >
                <Trash2 size={14} />
              </Button>
            )}
          </div>
        </div>
      </Card.Body>
    </Card>
  );
}
