import React, { useState } from 'react';
import { Alert, Button, Card, Container, Form } from 'react-bootstrap';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import LanguageSwitcher from '../components/LanguageSwitcher';
import { useAuth } from '../context/AuthContext';
import { getFirebaseAuthErrorMessage } from '../services/firebaseAuth';

export default function Register() {
  const { t } = useTranslation();
  const { register, isFirebaseConfigured } = useAuth();
  const navigate = useNavigate();

  const [displayName, setDisplayName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (password.length < 6) {
      setError(t('auth.passwordMinLength'));
      return;
    }
    if (password !== confirmPassword) {
      setError(t('auth.passwordsMismatch'));
      return;
    }

    setSubmitting(true);
    try {
      await register(email.trim(), password, displayName.trim());
      navigate('/');
    } catch (err) {
      setError(getFirebaseAuthErrorMessage(err, t, 'auth.registerFailed'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Container className="d-flex flex-column align-items-center justify-content-center min-vh-100 py-4">
      <div className="mb-3 d-flex justify-content-end w-100" style={{ maxWidth: '450px' }}>
        <LanguageSwitcher size="sm" />
      </div>
      <Card className="card-modern p-4" style={{ maxWidth: '450px', width: '100%' }}>
        <div className="text-center mb-4">
          <img
            src="/logo.png"
            alt={t('app.name')}
            className="mb-2"
            style={{ width: '56px', height: '56px', borderRadius: '12px', objectFit: 'contain' }}
          />
          <h3 className="fw-bold text-primary">{t('auth.createAccount')}</h3>
          <p className="text-muted small mb-0">{t('auth.createSubtitle')}</p>
        </div>

        {!isFirebaseConfigured && (
          <Alert variant="warning" className="small">
            {t('auth.firebaseNotConfigured')}
          </Alert>
        )}

        {error && <Alert variant="danger" className="small">{error}</Alert>}

        <Form onSubmit={handleSubmit}>
          <Form.Group className="mb-3">
            <Form.Label>{t('auth.fullNameLabel')}</Form.Label>
            <Form.Control
              type="text"
              required
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder={t('auth.fullNamePlaceholder')}
            />
          </Form.Group>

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
              placeholder={t('auth.passwordMinPlaceholder')}
            />
          </Form.Group>

          <Form.Group className="mb-3">
            <Form.Label>{t('auth.confirmPasswordLabel')}</Form.Label>
            <Form.Control
              type="password"
              required
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder={t('auth.confirmPasswordPlaceholder')}
            />
          </Form.Group>

          <Button type="submit" className="btn-teal w-100 mb-3" disabled={submitting}>
            {submitting ? t('auth.creatingAccount') : t('auth.registerBtn')}
          </Button>
        </Form>

        <div className="text-center small text-muted">
          {t('auth.alreadyRegistered')} <Link to="/login">{t('auth.signIn')}</Link>
        </div>
      </Card>
    </Container>
  );
}
