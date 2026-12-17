import React, { useEffect, useState } from 'react';
import { Alert, Button, Card, Container, Form, Spinner } from 'react-bootstrap';
import { Link, useSearchParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import LanguageSwitcher from '../components/LanguageSwitcher';
import { completePasswordReset, verifyResetCode } from '../services/firebaseAuth';

export default function ResetPassword() {
  const { t } = useTranslation();
  const [searchParams] = useSearchParams();
  const oobCode = searchParams.get('oobCode') || '';

  const [verifying, setVerifying] = useState(true);
  const [codeValid, setCodeValid] = useState(false);
  const [error, setError] = useState('');

  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [completed, setCompleted] = useState(false);

  useEffect(() => {
    let active = true;
    if (!oobCode) {
      setVerifying(false);
      setCodeValid(false);
      setError(t('auth.missingResetLink'));
      return () => {
        active = false;
      };
    }

    (async () => {
      try {
        await verifyResetCode(oobCode);
        if (active) {
          setCodeValid(true);
        }
      } catch (err) {
        if (active) {
          setCodeValid(false);
          if (err?.code === 'auth/expired-action-code') {
            setError(t('auth.expiredResetLink'));
          } else {
            setError(t('auth.invalidResetLink'));
          }
        }
      } finally {
        if (active) setVerifying(false);
      }
    })();

    return () => {
      active = false;
    };
  }, [oobCode, t]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (newPassword.length < 6) {
      setError(t('auth.passwordMinLength'));
      return;
    }
    if (newPassword !== confirmPassword) {
      setError(t('auth.passwordsMismatch'));
      return;
    }

    setSubmitting(true);
    try {
      await completePasswordReset(oobCode, newPassword);
      setCompleted(true);
    } catch (err) {
      if (err?.code === 'auth/expired-action-code') {
        setError(t('auth.expiredResetLink'));
      } else if (err?.code === 'auth/weak-password') {
        setError(t('auth.weakPassword'));
      } else {
        setError(t('auth.resetCompletionFailed'));
      }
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
          <h3 className="fw-bold text-primary">{t('app.name')}</h3>
          <p className="text-muted small mb-0">{t('auth.resetLinkSubtitle')}</p>
        </div>

        {verifying ? (
          <div className="text-center py-4">
            <Spinner animation="border" variant="primary" className="mb-2" />
            <div className="small text-muted">{t('auth.verifyingResetLink')}</div>
          </div>
        ) : completed ? (
          <>
            <Alert variant="success" className="small">
              {t('auth.passwordResetSuccess')}
            </Alert>
            <Button as={Link} to="/login" className="btn-teal w-100">
              {t('auth.goToSignIn')}
            </Button>
          </>
        ) : !codeValid ? (
          <>
            <Alert variant="danger" className="small">
              {error}
            </Alert>
            <Button as={Link} to="/login" variant="outline-primary" className="w-100">
              {t('auth.backToSignIn')}
            </Button>
          </>
        ) : (
          <Form onSubmit={handleSubmit}>
            {error && <Alert variant="danger" className="small">{error}</Alert>}

            <Form.Group className="mb-3">
              <Form.Label className="small fw-semibold">{t('auth.newPasswordLabel')}</Form.Label>
              <Form.Control
                type="password"
                required
                minLength={6}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder={t('auth.passwordMinPlaceholder')}
              />
            </Form.Group>

            <Form.Group className="mb-4">
              <Form.Label className="small fw-semibold">{t('auth.confirmNewPasswordLabel')}</Form.Label>
              <Form.Control
                type="password"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder={t('auth.newPasswordConfirmPlaceholder')}
              />
            </Form.Group>

            <Button type="submit" className="btn-teal w-100 mb-3" disabled={submitting}>
              {submitting ? t('auth.resettingPassword') : t('auth.confirmPasswordReset')}
            </Button>

            <div className="text-center small">
              <Link to="/login">{t('auth.backToSignIn')}</Link>
            </div>
          </Form>
        )}
      </Card>
    </Container>
  );
}
