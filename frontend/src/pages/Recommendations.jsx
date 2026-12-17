import React, { useEffect, useState } from 'react';
import { Alert, Button, Col, Form, Row } from 'react-bootstrap';
import { useTranslation } from 'react-i18next';
import Loading from '../components/Loading';
import RecommendationCard from '../components/RecommendationCard';
import { useTheme } from '../context/ThemeContext';
import { extractErrorMessage, plannerApi } from '../services/api';
import { formatNumber } from '../utils/formatters';

export default function Recommendations() {
  const { t } = useTranslation();
  const { language } = useTheme();
  const [destination, setDestination] = useState('Goa');
  const [budget, setBudget] = useState(30000);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const loadRecs = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await plannerApi.getRecommendations({ destination, budget });
      setData(res);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRecs();
  }, []);

  return (
    <div>
      <h4 className="fw-bold mb-1">{t('recommendations.title')}</h4>
      <p className="text-muted small mb-3">{t('recommendations.subtitle')}</p>

      <Row className="g-2 mb-4">
        <Col md={4}>
          <Form.Control
            value={destination}
            onChange={(e) => setDestination(e.target.value)}
            placeholder={t('recommendations.destinationPlaceholder')}
          />
        </Col>
        <Col md={3}>
          <Form.Control
            type="number"
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
            placeholder={t('recommendations.budgetPlaceholder')}
          />
        </Col>
        <Col md={2}>
          <Button className="btn-teal w-100" onClick={loadRecs}>
            {t('common.filter')}
          </Button>
        </Col>
      </Row>

      {error && <Alert variant="danger">{error}</Alert>}
      {loading && <Loading text={t('recommendations.loadingText')} />}

      {data && (
        <>
          <Alert variant="info" className="small">{data.disclaimer}</Alert>
          <Row className="g-3">
            {data.recommendations.hotels.map((h) => (
              <Col key={h.id} md={6} xl={3}>
                <RecommendationCard
                  title={h.name}
                  subtitle={h.location}
                  image={h.image}
                  badges={[h.tier, ...h.facilities.slice(0, 2)]}
                  priceLabel={`${data.tripSummary.currency} ${formatNumber(h.estimatedTotalCost, language)}`}
                  locked={h.lockedForBasic}
                />
              </Col>
            ))}
          </Row>
        </>
      )}
    </div>
  );
}
