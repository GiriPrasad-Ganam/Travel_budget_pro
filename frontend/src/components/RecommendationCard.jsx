import React from 'react';
import { Badge, Button, Card } from 'react-bootstrap';
import { ExternalLink, MapPin } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../context/ThemeContext';
import { formatLocalizedTime } from '../utils/formatters';

const PRICE_TYPE_BADGE = {
  live: { bg: 'success', textKey: 'LIVE API' },
  verified: { bg: 'success', textKey: 'VERIFIED SOURCE' },
  estimated: { bg: 'secondary', textKey: 'AI ESTIMATE' },
  unavailable: { bg: 'warning', textKey: 'NOT AVAILABLE' },
};

const STATUS_BADGE_OVERRIDES = {
  'AI ESTIMATE': { bg: 'secondary', textKey: 'AI ESTIMATE' },
  'VERIFIED SOURCE': { bg: 'success', textKey: 'VERIFIED SOURCE' },
  'LIVE API': { bg: 'success', textKey: 'LIVE API' },
  'NOT AVAILABLE': { bg: 'warning', textKey: 'NOT AVAILABLE' },
};

export default function RecommendationCard({
  title,
  subtitle,
  description,
  priceLabel,
  perUnitNote,
  originalPriceNote,
  image,
  badges = [],
  priceType = 'estimated',
  priceStatus,
  provider,
  availabilityStatus,
  mapUrl,
  mapButtonLabel,
  bookingUrl,
  bookingButtonLabel,
  lastChecked,
  selected = false,
  locked = false,
  onSelect,
  selectLabel,
  selectedLabel,
}) {
  const { t } = useTranslation();
  const { language } = useTheme();

  const badgeInfo =
    (priceStatus && STATUS_BADGE_OVERRIDES[priceStatus]) ||
    PRICE_TYPE_BADGE[priceType] ||
    PRICE_TYPE_BADGE.estimated;
  const formattedTime = lastChecked ? formatLocalizedTime(lastChecked, language) : null;

  return (
    <Card className={`card-modern h-100 ${selected ? 'border-primary border-2' : ''}`}>
      {image && (
        <Card.Img
          variant="top"
          src={image}
          alt={title}
          style={{ height: '140px', objectFit: 'cover' }}
        />
      )}
      <Card.Body className="d-flex flex-column">
        <div className="d-flex justify-content-between align-items-start gap-2 mb-1">
          <h6 className="fw-semibold mb-0">{title}</h6>
          <Badge bg={badgeInfo.bg} text={badgeInfo.bg === 'warning' ? 'dark' : 'light'}>
            {t(`planner.priceStatus.${badgeInfo.textKey}`, { defaultValue: badgeInfo.textKey })}
          </Badge>
        </div>

        {subtitle && <small className="text-muted mb-1">{subtitle}</small>}
        {description && <p className="small text-secondary mb-2">{description}</p>}

        <div className="d-flex flex-wrap gap-1 mb-2">
          {provider && (
            <Badge bg="light" text="dark" className="border fw-normal">
              {provider}
            </Badge>
          )}
          {availabilityStatus && availabilityStatus !== badgeInfo.textKey && (
            <Badge
              bg={availabilityStatus === 'Available' ? 'info' : 'light'}
              text="dark"
              className="border fw-normal"
            >
              {availabilityStatus}
            </Badge>
          )}
          {badges.map((b, idx) => (
            <Badge key={`${b}-${idx}`} bg="secondary" className="fw-normal">
              {b}
            </Badge>
          ))}
        </div>

        <div className="mt-auto pt-2 border-top">
          <div className="d-flex justify-content-between align-items-center mb-2">
            <div>
              <strong className={priceType === 'unavailable' ? 'text-muted' : 'text-primary'}>
                {priceLabel}
              </strong>
              {perUnitNote && (
                <div className="small text-muted" style={{ fontSize: '0.75rem' }}>
                  {perUnitNote}
                </div>
              )}
              {originalPriceNote && (
                <div className="small text-muted" style={{ fontSize: '0.75rem' }}>
                  {originalPriceNote}
                </div>
              )}
            </div>

            {locked ? (
              <Badge bg="warning" text="dark">
                {t('nav.proPlan')}
              </Badge>
            ) : (
              onSelect && (
                <Button
                  size="sm"
                  variant={selected ? 'primary' : 'outline-primary'}
                  disabled={priceType === 'unavailable'}
                  onClick={onSelect}
                >
                  {priceType === 'unavailable'
                    ? t('common.unavailable')
                    : selected
                      ? selectedLabel || t('common.selected')
                      : selectLabel || t('common.select')}
                </Button>
              )
            )}
          </div>

          {(mapUrl || bookingUrl) && (
            <div className="d-flex flex-wrap gap-1 mb-1">
              {mapUrl && (
                <Button
                  as="a"
                  href={mapUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  size="sm"
                  variant="outline-success"
                  className="d-inline-flex align-items-center gap-1 flex-grow-1 justify-content-center"
                >
                  <MapPin size={12} /> {mapButtonLabel || t('planner.viewGoogleMaps')}
                </Button>
              )}
              {bookingUrl && (
                <Button
                  as="a"
                  href={bookingUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  size="sm"
                  variant="outline-dark"
                  className="d-inline-flex align-items-center gap-1 flex-grow-1 justify-content-center"
                >
                  {bookingButtonLabel || t('planner.providerLink')} <ExternalLink size={12} />
                </Button>
              )}
            </div>
          )}

          {formattedTime && (
            <div className="text-muted" style={{ fontSize: '0.72rem' }}>
              {t('planner.checkedPrefix')} {formattedTime}
            </div>
          )}
        </div>
      </Card.Body>
    </Card>
  );
}
