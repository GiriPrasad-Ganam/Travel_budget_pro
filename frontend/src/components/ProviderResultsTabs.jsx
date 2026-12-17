import React, { useState } from 'react';
import { Alert, Badge, Button, Card, Col, Form, Row, Spinner, Tab, Tabs } from 'react-bootstrap';
import { ExternalLink, RefreshCw } from 'lucide-react';
import { extractErrorMessage, plannerApi } from '../services/api';

const STATUS_BADGE_MAP = {
  LIVE: { bg: 'success', text: 'LIVE' },
  TEST: { bg: 'info', text: 'TEST' },
  ESTIMATE: { bg: 'secondary', text: 'ESTIMATE' },
  LINK_ONLY: { bg: 'primary', text: 'LINK_ONLY' },
  UNAVAILABLE: { bg: 'danger', text: 'UNAVAILABLE' },
};

function StatusBadge({ status }) {
  const cfg = STATUS_BADGE_MAP[status] || STATUS_BADGE_MAP.ESTIMATE;
  return (
    <Badge bg={cfg.bg} text={cfg.bg === 'info' ? 'dark' : 'light'}>
      {cfg.text}
    </Badge>
  );
}

function ProviderSection({ section, onRetry }) {
  if (!section) return null;
  const results = section.results || [];

  return (
    <div>
      <Alert
        variant={
          section.status === 'UNAVAILABLE'
            ? 'danger'
            : section.status === 'LIVE'
              ? 'success'
              : 'light'
        }
        className="border py-2 px-3 small d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3"
      >
        <div>
          <StatusBadge status={section.status} />{' '}
          <strong className="ms-1">{section.provider}:</strong> {section.message}
        </div>
        <div className="d-flex gap-2">
          {section.status === 'UNAVAILABLE' && onRetry && (
            <Button size="sm" variant="outline-danger" onClick={onRetry}>
              <RefreshCw size={12} className="me-1" /> Retry
            </Button>
          )}
          {section.booking_url && (
            <Button
              as="a"
              href={section.booking_url}
              target="_blank"
              rel="noopener noreferrer"
              size="sm"
              variant="outline-primary"
              className="d-inline-flex align-items-center gap-1"
            >
              Search on Provider <ExternalLink size={12} />
            </Button>
          )}
        </div>
      </Alert>

      {results.length === 0 ? (
        <Alert variant="light" className="border small text-center py-4">
          No results returned by {section.provider}.
        </Alert>
      ) : (
        <Row className="g-3">
          {results.map((item, idx) => (
            <Col key={item.id || idx} md={6} xl={4}>
              <Card className="border h-100 p-3 d-flex flex-column">
                {item.image && (
                  <Card.Img
                    src={item.image}
                    alt={item.name}
                    className="rounded mb-2"
                    style={{ height: '130px', objectFit: 'cover' }}
                  />
                )}
                <div className="d-flex justify-content-between align-items-start gap-2 mb-1">
                  <h6 className="fw-semibold mb-0">{item.name}</h6>
                  <StatusBadge status={item.status || section.status} />
                </div>

                {item.location && (
                  <div className="small text-muted mb-1">{item.location}</div>
                )}
                {item.description && (
                  <p className="small text-secondary mb-2">{item.description}</p>
                )}

                <div className="mt-auto pt-2 border-top d-flex justify-content-between align-items-center gap-2">
                  <div>
                    <div className="fw-bold text-primary small">
                      {item.price !== null && item.price !== undefined
                        ? `${item.currency || section.currency} ${Number(item.price).toLocaleString()}`
                        : 'Price via provider'}
                    </div>
                    <div className="text-muted" style={{ fontSize: '0.72rem' }}>
                      Source: {item.provider || section.provider}
                    </div>
                  </div>
                  {item.booking_url && (
                    <Button
                      as="a"
                      href={item.booking_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      size="sm"
                      variant="outline-primary"
                      className="d-inline-flex align-items-center gap-1"
                    >
                      {item.status === 'LINK_ONLY' ? 'Search' : 'View / Book'} <ExternalLink size={12} />
                    </Button>
                  )}
                </div>
              </Card>
            </Col>
          ))}
        </Row>
      )}
    </div>
  );
}

export default function ProviderResultsTabs({ plan, onRetry }) {
  const providers = plan?.providers;
  const [fxAmount, setFxAmount] = useState(String(plan?.tripSummary?.totalBudget || 30000));
  const [fxBase, setFxBase] = useState(plan?.tripSummary?.currency || 'INR');
  const [fxTarget, setFxTarget] = useState(
    (plan?.tripSummary?.currency || 'INR') === 'INR' ? 'USD' : 'INR'
  );
  const [fxResult, setFxResult] = useState(providers?.currency || null);
  const [fxLoading, setFxLoading] = useState(false);
  const [fxError, setFxError] = useState('');

  if (!providers) return null;

  const handleConvert = async (e) => {
    e.preventDefault();
    setFxError('');
    setFxLoading(true);
    try {
      const res = await plannerApi.convertCurrency({
        amount: Number(fxAmount || 0),
        base: fxBase,
        target: fxTarget,
      });
      setFxResult(res);
    } catch (err) {
      setFxError(extractErrorMessage(err));
    } finally {
      setFxLoading(false);
    }
  };

  return (
    <Card className="card-modern p-3 p-md-4 mb-4">
      <h5 className="fw-bold mb-3">Multi-Provider Travel Explorer</h5>
      <Tabs defaultActiveKey="hotels" className="mb-3" mountOnEnter>
        <Tab eventKey="hotels" title="Hotels">
          <ProviderSection section={providers.hotels} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="flights" title="Flights">
          <ProviderSection section={providers.flights} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="activities" title="Activities">
          <ProviderSection section={providers.activities} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="attractions" title="Tourist Attractions">
          <ProviderSection section={providers.attractions} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="restaurants" title="Restaurants">
          <ProviderSection section={providers.restaurants} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="local_transport" title="Local Transport">
          <ProviderSection section={providers.local_transport} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="trains" title="Trains (IRCTC)">
          <ProviderSection section={providers.trains} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="buses" title="Buses (redBus)">
          <ProviderSection section={providers.buses} onRetry={onRetry} />
        </Tab>
        <Tab eventKey="currency" title="Currency Converter">
          <Card className="border p-3">
            <h6 className="fw-bold mb-2">Currency Converter (Frankfurter API)</h6>
            <p className="small text-muted mb-3">
              Reference ECB exchange rates only — not guaranteed bank or card rates.
            </p>
            <Form onSubmit={handleConvert}>
              <Row className="g-2 align-items-end mb-3">
                <Col sm={4}>
                  <Form.Label className="small">Amount</Form.Label>
                  <Form.Control
                    type="number"
                    min={0}
                    step="0.01"
                    value={fxAmount}
                    onChange={(e) => setFxAmount(e.target.value)}
                  />
                </Col>
                <Col sm={3}>
                  <Form.Label className="small">From</Form.Label>
                  <Form.Select value={fxBase} onChange={(e) => setFxBase(e.target.value)}>
                    {['INR', 'USD', 'EUR', 'GBP', 'JPY', 'AUD', 'CAD', 'SGD', 'CHF'].map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Form.Select>
                </Col>
                <Col sm={3}>
                  <Form.Label className="small">To</Form.Label>
                  <Form.Select value={fxTarget} onChange={(e) => setFxTarget(e.target.value)}>
                    {['USD', 'INR', 'EUR', 'GBP', 'JPY', 'AUD', 'CAD', 'SGD', 'CHF'].map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </Form.Select>
                </Col>
                <Col sm={2}>
                  <Button type="submit" className="btn-teal w-100" disabled={fxLoading}>
                    {fxLoading ? <Spinner size="sm" animation="border" /> : 'Convert'}
                  </Button>
                </Col>
              </Row>
            </Form>
            {fxError && <Alert variant="danger" className="small">{fxError}</Alert>}
            {fxResult && (
              <Alert variant={fxResult.status === 'UNAVAILABLE' ? 'warning' : 'info'} className="small mb-0">
                <StatusBadge status={fxResult.status} />{' '}
                {fxResult.results?.[0] ? (
                  <span className="ms-1">
                    <strong>
                      {fxResult.results[0].original_amount} {fxResult.results[0].base_currency} ={' '}
                      {fxResult.results[0].converted_amount} {fxResult.results[0].target_currency}
                    </strong>{' '}
                    (Rate: {fxResult.results[0].exchange_rate} • Updated: {fxResult.results[0].rate_date})
                  </span>
                ) : (
                  <span className="ms-1">{fxResult.message}</span>
                )}
              </Alert>
            )}
          </Card>
        </Tab>
        <Tab eventKey="summary" title="Budget Summary">
          <Card className="border p-3">
            <div className="d-flex justify-content-between align-items-center mb-2">
              <h6 className="fw-bold mb-0">Plan Budget Summary ({plan.userPlan} Plan)</h6>
              <Badge bg={plan.userPlan === 'Pro' ? 'warning' : 'secondary'} text={plan.userPlan === 'Pro' ? 'dark' : 'light'}>
                {plan.userPlan}
              </Badge>
            </div>
            <div className="small mb-2">
              Total Budget: <strong>{plan.tripSummary.currency} {Number(plan.tripSummary.totalBudget).toLocaleString()}</strong> •{' '}
              Planned Allocations: <strong>{plan.tripSummary.currency} {Number(plan.plannedTotal).toLocaleString()}</strong> •{' '}
              Buffer: <strong>{plan.tripSummary.currency} {Number(plan.remainingBudget).toLocaleString()}</strong>
            </div>
            {plan.optimizationTips?.length > 0 && (
              <Alert variant="warning" className="py-2 px-3 small mb-0">
                {plan.optimizationTips.map((tip, i) => (
                  <div key={i}>{tip}</div>
                ))}
              </Alert>
            )}
          </Card>
        </Tab>
      </Tabs>
    </Card>
  );
}
