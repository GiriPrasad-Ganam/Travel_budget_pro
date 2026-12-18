import React, { useState } from 'react';
import { Alert, Button, Card, Container, Form, Modal } from 'react-bootstrap';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import LanguageSwitcher from '../components/LanguageSwitcher';
import { useAuth } from '../context/AuthContext';
import { getFirebaseAuthErrorMessage } from '../services/firebaseAuth';

export default function Login() {
  const { t } = useTranslation();
  const { login, resetPassword, isFirebaseConfigured } = useAuth();
  const navigate = useNavigate();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const [showReset, setShowReset] = useState(false);
  const [resetEmail, setResetEmail] = useState('');
  const [resetMessage, setResetMessage] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await login(email.trim(), password);
      navigate('/');
    } catch (err) {
      setError(getFirebaseAuthErrorMessage(err, t, 'auth.signInFailed'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = async (e) => {
    e.preventDefault();
    setResetMessage('');
    try {
      await resetPassword(resetEmail.trim());
      setResetMessage(t('auth.resetSentInfo'));
    } catch (err) {
      if (err?.code === 'auth/invalid-email') {
        setResetMessage(t('auth.invalidEmail'));
      } else {
        setResetMessage(t('auth.resetFailed'));
      }
    }
  };

  return (
    <Container className="d-flex flex-column align-items-center justify-content-center min-vh-100 py-4">
      <div className="mb-3 d-flex justify-content-end w-100" style={{ maxWidth: '430px' }}>
        <LanguageSwitcher size="sm" />
      </div>
      <Card className="card-modern p-4" style={{ maxWidth: '430px', width: '100%' }}>
        <div className="text-center mb-4">
          <img
            src="/logo.png"
            alt={t('app.name')}
            className="mb-2"
            style={{ width: '56px', height: '56px', borderRadius: '12px', objectFit: 'contain' }}
          />
          <h3 className="fw-bold text-primary">{t('app.name')}</h3>
          <p className="text-muted small mb-0">{t('app.tagline')}</p>
        </div>

        {!isFirebaseConfigured && (
          <Alert variant="warning" className="small">
            {t('auth.firebaseNotConfigured')}
          </Alert>
        )}

        {error && <Alert variant="danger" className="small">{error}</Alert>}

        <Form onSubmit={handleSubmit}>
          <Form.Group className="mb-3">
            <Form.Label>{t('auth.emailLabel')}</Form.Label>
            <Form.Control
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder={t('auth.emailPlaceholder')}
            />
          </Form.Group>

          <Form.Group className="mb-3">
            <Form.Label>{t('auth.passwordLabel')}</Form.Label>
            <Form.Control
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t('auth.passwordPlaceholder')}
            />
          </Form.Group>

          <div className="d-flex justify-content-end mb-3">
            <Button
              variant="link"
              size="sm"
              className="p-0"
              onClick={() => {
                setResetMessage('');
                if (!resetEmail && email.trim()) {
                  setResetEmail(email.trim());
                }
                setShowReset(true);
              }}
            >
              {t('auth.forgotPassword')}
            </Button>
          </div>

          <Button type="submit" className="btn-teal w-100 mb-3" disabled={submitting}>
            {submitting ? t('auth.signingIn') : t('auth.signIn')}
          </Button>
        </Form>

        <div className="text-center small text-muted">
          {t('auth.noAccount')} <Link to="/register">{t('auth.createOne')}</Link>
        </div>
      </Card>

      <Modal show={showReset} onHide={() => setShowReset(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6">{t('auth.resetModalTitle')}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleReset}>
          <Modal.Body>
            {resetMessage && <Alert variant="info" className="small">{resetMessage}</Alert>}
            <Form.Group>
              <Form.Label>{t('auth.registeredEmail')}</Form.Label>
              <Form.Control
                type="email"
                required
                value={resetEmail}
                onChange={(e) => setResetEmail(e.target.value)}
                placeholder={t('auth.emailPlaceholder')}
              />
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" size="sm" onClick={() => setShowReset(false)}>
              {t('common.close')}
            </Button>
            <Button type="submit" variant="primary" size="sm">
              {t('auth.sendResetLink')}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </Container>
  );
}
