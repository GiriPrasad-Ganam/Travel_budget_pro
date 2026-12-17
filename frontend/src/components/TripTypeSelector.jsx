import React from 'react';
import { Badge, Col, Row } from 'react-bootstrap';
import { ArrowRight, Repeat } from 'lucide-react';
import { useTranslation } from 'react-i18next';

export default function TripTypeSelector({
  value = 'round_trip',
  onChange,
  origin = '',
  destination = '',
}) {
  const { t } = useTranslation();
  const o = (origin || '').trim() || t('tripType.originFallback');
  const d = (destination || '').trim() || t('tripType.destinationFallback');

  const options = [
    {
      key: 'round_trip',
      title: t('tripType.roundTrip'),
      route: `${o} → ${d} → ${o}`,
      icon: Repeat,
      badge: t('tripType.defaultBadge'),
    },
    {
      key: 'one_way',
      title: t('tripType.oneWay'),
      route: `${o} → ${d}`,
      icon: ArrowRight,
      badge: null,
    },
  ];

  return (
    <Row className="g-2" role="radiogroup" aria-label={t('tripType.label')}>
      {options.map(({ key, title, route, icon: Icon, badge }) => {
        const active = value === key;
        return (
          <Col sm={6} key={key}>
            <button
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => onChange(key)}
              className={`theme-swatch-btn flex-column align-items-start h-100 ${active ? 'active' : ''}`}
            >
              <div className="d-flex align-items-center justify-content-between w-100">
                <span className="d-inline-flex align-items-center gap-2 fw-semibold small">
                  <Icon size={16} className={active ? 'text-primary' : 'text-muted'} />
                  {title}
                </span>
                {badge && (
                  <Badge bg={active ? 'primary' : 'secondary'} style={{ fontSize: '0.68rem' }}>
                    {badge}
                  </Badge>
                )}
              </div>
              <div className="text-muted mt-1" style={{ fontSize: '0.78rem' }}>
                {route}
              </div>
            </button>
          </Col>
        );
      })}
    </Row>
  );
}
