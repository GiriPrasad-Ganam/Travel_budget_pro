import React, { useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Col, Form, Modal, Row, Spinner } from 'react-bootstrap';
import {
  Calendar,
  Check,
  CheckCircle2,
  Edit2,
  KeyRound,
  LogOut,
  Shield,
  Trash2,
  User,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { authApi, extractErrorMessage } from '../services/api';
import {
  changeUserPassword,
  reauthenticateAndDeleteFirebaseUser,
  resetPassword,
  updateFirebaseDisplayName,
} from '../services/firebaseAuth';
import { formatLocalizedDate } from '../utils/formatters';

export default function Profile() {
  const { t } = useTranslation();
  const { language } = useTheme();
  const { user, profile, refreshProfile, logout } = useAuth();
  const navigate = useNavigate();

  const currentPlan = profile?.plan || 'Basic';
  const [updatingPlan, setUpdatingPlan] = useState(false);

  // Account Information edit state
  const [editingName, setEditingName] = useState(false);
  const [displayName, setDisplayName] = useState('');
  const [savingName, setSavingName] = useState(false);

  // Change Password modal
  const [showPasswordModal, setShowPasswordModal] = useState(false);
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [changingPassword, setChangingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState('');

  // Forgot Password modal
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [forgotEmail, setForgotEmail] = useState('');
  const [sendingForgot, setSendingForgot] = useState(false);
  const [forgotFeedback, setForgotFeedback] = useState({ type: '', text: '' });

  // Delete Account modal
  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [deletePassword, setDeletePassword] = useState('');
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [deleteError, setDeleteError] = useState('');

  // Page feedback
  const [msg, setMsg] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    setDisplayName(profile?.displayName || user?.displayName || '');
  }, [profile, user]);

  const rawCreationDate = user?.metadata?.creationTime || profile?.createdAt;
  const formattedCreationDate = rawCreationDate
    ? formatLocalizedDate(rawCreationDate, language)
    : t('common.notAvailable');

  const handleSaveName = async (e) => {
    e.preventDefault();
    setMsg('');
    setError('');
    if (!displayName.trim()) {
      setError(t('profile.nameEmptyError'));
      return;
    }
    setSavingName(true);
    try {
      await authApi.updateProfile({ displayName: displayName.trim() });
      await updateFirebaseDisplayName(displayName.trim());
      await refreshProfile();
      setEditingName(false);
      setMsg(t('profile.nameUpdatedSuccess'));
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSavingName(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPasswordError('');
    if (newPassword.length < 6) {
      setPasswordError(t('profile.passwordMinError'));
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPasswordError(t('profile.passwordMismatchError'));
      return;
    }
    setChangingPassword(true);
    try {
      await changeUserPassword(currentPassword, newPassword);
      setShowPasswordModal(false);
      setCurrentPassword('');
      setNewPassword('');
      setConfirmNewPassword('');
      setMsg(t('profile.passwordUpdatedSuccess'));
    } catch (err) {
      if (err?.code === 'auth/wrong-password' || err?.code === 'auth/invalid-credential') {
        setPasswordError(t('profile.wrongCurrentPasswordError'));
      } else if (err?.code === 'auth/weak-password') {
        setPasswordError(t('profile.weakPasswordError'));
      } else {
        setPasswordError(t('profile.passwordUpdateFailed'));
      }
    } finally {
      setChangingPassword(false);
    }
  };

  const handleForgotPasswordSubmit = async (e) => {
    e.preventDefault();
    setForgotFeedback({ type: '', text: '' });
    setSendingForgot(true);
    try {
      await resetPassword(forgotEmail.trim());
      setForgotFeedback({
        type: 'success',
        text: t('auth.resetSentInfo'),
      });
    } catch (err) {
      if (err?.code === 'auth/invalid-email') {
        setForgotFeedback({ type: 'danger', text: t('auth.invalidEmail') });
      } else {
        setForgotFeedback({
          type: 'danger',
          text: t('auth.resetFailed'),
        });
      }
    } finally {
      setSendingForgot(false);
    }
  };

  const switchPlan = async (plan) => {
    setUpdatingPlan(true);
    setMsg('');
    setError('');
    try {
      await authApi.updateProfile({ plan });
      await refreshProfile();
      setMsg(t('profile.switchedTierSuccess', { plan: plan === 'Pro' ? t('nav.proPlan') : t('nav.basicPlan') }));
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setUpdatingPlan(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const handleDeleteAccount = async (e) => {
    e.preventDefault();
    setDeleteError('');
    setDeletingAccount(true);
    try {
      const deleteFirebaseUserFn = await reauthenticateAndDeleteFirebaseUser(deletePassword);
      await authApi.deleteAccount();
      await deleteFirebaseUserFn();
      navigate('/login');
    } catch (err) {
      setDeleteError(extractErrorMessage(err));
    } finally {
      setDeletingAccount(false);
    }
  };

  return (
    <div>
      <div className="mb-4">
        <h4 className="fw-bold mb-1">{t('profile.title')}</h4>
        <p className="text-muted small mb-0">{t('profile.subtitle')}</p>
      </div>

      {msg && (
        <Alert variant="success" dismissible onClose={() => setMsg('')}>
          {msg}
        </Alert>
      )}
      {error && (
        <Alert variant="danger" dismissible onClose={() => setError('')}>
          {error}
        </Alert>
      )}

      {/* Account Information */}
      <Card className="card-modern p-4 mb-4">
        <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
          <div className="d-flex align-items-center gap-2">
            <User size={20} className="text-primary" />
            <h5 className="fw-bold mb-0">{t('profile.accountInfoTitle')}</h5>
          </div>
          <div className="d-flex align-items-center gap-2">
            <Badge bg="success" className="d-flex align-items-center gap-1">
              <CheckCircle2 size={13} /> {t('profile.statusActive')}
            </Badge>
            <Badge
              bg={currentPlan === 'Pro' ? 'warning' : 'secondary'}
              text={currentPlan === 'Pro' ? 'dark' : 'light'}
            >
              {currentPlan === 'Pro' ? t('nav.proPlan') : t('nav.basicPlan')}
            </Badge>
          </div>
        </div>

        <Row className="g-3">
          <Col md={6}>
            <div className="small text-muted mb-1">{t('profile.fullNameLabel')}</div>
            {editingName ? (
              <Form onSubmit={handleSaveName} className="d-flex gap-2">
                <Form.Control
                  size="sm"
                  value={displayName}
                  onChange={(e) => setDisplayName(e.target.value)}
                  required
                />
                <Button type="submit" size="sm" className="btn-teal" disabled={savingName}>
                  {savingName ? <Spinner size="sm" animation="border" /> : t('common.save')}
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline-secondary"
                  onClick={() => {
                    setEditingName(false);
                    setDisplayName(profile?.displayName || user?.displayName || '');
                  }}
                >
                  {t('common.cancel')}
                </Button>
              </Form>
            ) : (
              <div className="d-flex align-items-center gap-2">
                <span className="fw-semibold">{profile?.displayName || user?.displayName || 'Traveler'}</span>
                <Button
                  variant="outline-secondary"
                  size="sm"
                  className="py-0 px-2 d-flex align-items-center gap-1"
                  onClick={() => setEditingName(true)}
                >
                  <Edit2 size={12} /> {t('common.edit')}
                </Button>
              </div>
            )}
          </Col>

          <Col md={6}>
            <div className="small text-muted mb-1">{t('profile.emailReadOnly')}</div>
            <div className="fw-semibold">{profile?.email || user?.email || '—'}</div>
          </Col>

          <Col md={6}>
            <div className="small text-muted mb-1 d-flex align-items-center gap-1">
              <Calendar size={13} /> {t('profile.accountCreated')}
            </div>
            <div className="fw-semibold">{formattedCreationDate}</div>
          </Col>

          <Col md={6} className="d-flex align-items-end">
            <Button
              variant="outline-primary"
              size="sm"
              className="d-flex align-items-center gap-1"
              onClick={() => {
                setPasswordError('');
                setShowPasswordModal(true);
              }}
            >
              <KeyRound size={14} /> {t('profile.changePasswordBtn')}
            </Button>
          </Col>
        </Row>
      </Card>

      {/* Subscription Plans */}
      <h5 className="fw-bold mb-3">{t('profile.subscriptionPlansTitle')}</h5>
      <Row className="g-4 mb-4">
        <Col md={6}>
          <Card className={`card-modern p-4 h-100 ${currentPlan === 'Basic' ? 'border-primary border-2' : ''}`}>
            <h5 className="fw-bold">{t('profile.basicTitle')}</h5>
            <p className="text-muted small">{t('profile.basicDesc')}</p>
            <ul className="list-unstyled small mb-4">
              <li><Check size={14} className="text-success me-1" /> {t('profile.basicFeature1')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.basicFeature2')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.basicFeature3')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.basicFeature4')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.basicFeature5')}</li>
            </ul>
            <Button
              variant={currentPlan === 'Basic' ? 'primary' : 'outline-primary'}
              disabled={currentPlan === 'Basic' || updatingPlan}
              onClick={() => switchPlan('Basic')}
            >
              {currentPlan === 'Basic' ? t('profile.currentPlanBtn') : t('profile.switchToBasicBtn')}
            </Button>
          </Card>
        </Col>

        <Col md={6}>
          <Card className={`card-modern p-4 h-100 ${currentPlan === 'Pro' ? 'border-warning border-2' : ''}`}>
            <h5 className="fw-bold">{t('profile.proTitle')}</h5>
            <p className="text-muted small">{t('profile.proDesc')}</p>
            <ul className="list-unstyled small mb-4">
              <li><Check size={14} className="text-success me-1" /> {t('profile.proFeature1')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.proFeature2')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.proFeature3')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.proFeature4')}</li>
              <li><Check size={14} className="text-success me-1" /> {t('profile.proFeature5')}</li>
            </ul>
            <Button
              variant={currentPlan === 'Pro' ? 'warning' : 'outline-warning'}
              disabled={currentPlan === 'Pro' || updatingPlan}
              onClick={() => switchPlan('Pro')}
            >
              {currentPlan === 'Pro' ? t('profile.currentPlanBtn') : t('profile.activateProBtn')}
            </Button>
          </Card>
        </Col>
      </Row>

      {/* Account Management */}
      <Card className="card-modern p-4">
        <div className="d-flex align-items-center gap-2 mb-3">
          <Shield size={20} className="text-primary" />
          <h5 className="fw-bold mb-0">{t('profile.accountMgmtTitle')}</h5>
        </div>
        <p className="text-muted small mb-3">{t('profile.accountMgmtDesc')}</p>
        <div className="d-flex flex-wrap gap-2">
          <Button
            variant="outline-secondary"
            size="sm"
            onClick={handleLogout}
            className="d-flex align-items-center gap-1"
          >
            <LogOut size={14} /> {t('nav.logout')}
          </Button>
          <Button
            variant="outline-danger"
            size="sm"
            onClick={() => {
              setDeleteError('');
              setDeletePassword('');
              setShowDeleteModal(true);
            }}
            className="d-flex align-items-center gap-1"
          >
            <Trash2 size={14} /> {t('profile.deleteAccountBtn')}
          </Button>
        </div>
      </Card>

      {/* Change Password Modal */}
      <Modal show={showPasswordModal} onHide={() => setShowPasswordModal(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold">{t('profile.changePasswordModalTitle')}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleChangePassword}>
          <Modal.Body>
            {passwordError && <Alert variant="danger" className="small">{passwordError}</Alert>}
            <Form.Group className="mb-3">
              <Form.Label className="small">{t('profile.currentPasswordLabel')}</Form.Label>
              <Form.Control
                type="password"
                required
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
              />
            </Form.Group>
            <Form.Group className="mb-3">
              <Form.Label className="small">{t('profile.newPasswordLabel')}</Form.Label>
              <Form.Control
                type="password"
                required
                minLength={6}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder={t('auth.passwordMinPlaceholder')}
              />
            </Form.Group>
            <Form.Group className="mb-2">
              <Form.Label className="small">{t('profile.confirmNewPasswordLabel')}</Form.Label>
              <Form.Control
                type="password"
                required
                value={confirmNewPassword}
                onChange={(e) => setConfirmNewPassword(e.target.value)}
              />
            </Form.Group>
            <div className="d-flex justify-content-end">
              <Button
                type="button"
                variant="link"
                size="sm"
                className="p-0"
                onClick={() => {
                  setShowPasswordModal(false);
                  setForgotEmail(user?.email || '');
                  setForgotFeedback({ type: '', text: '' });
                  setShowForgotModal(true);
                }}
              >
                {t('profile.forgotPasswordLink')}
              </Button>
            </div>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" size="sm" onClick={() => setShowPasswordModal(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" className="btn-teal" size="sm" disabled={changingPassword}>
              {changingPassword ? t('profile.updatingBtn') : t('profile.updatePasswordBtn')}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Forgot Password Modal */}
      <Modal show={showForgotModal} onHide={() => setShowForgotModal(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold">{t('profile.forgotModalTitle')}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleForgotPasswordSubmit}>
          <Modal.Body>
            <p className="small text-muted">{t('profile.forgotModalDesc')}</p>
            {forgotFeedback.text && (
              <Alert variant={forgotFeedback.type} className="small">
                {forgotFeedback.text}
              </Alert>
            )}
            <Form.Group>
              <Form.Label className="small">{t('auth.registeredEmail')}</Form.Label>
              <Form.Control
                type="email"
                required
                value={forgotEmail}
                onChange={(e) => setForgotEmail(e.target.value)}
                placeholder={t('auth.emailPlaceholder')}
              />
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" size="sm" onClick={() => setShowForgotModal(false)}>
              {t('common.close')}
            </Button>
            <Button type="submit" className="btn-teal" size="sm" disabled={sendingForgot}>
              {sendingForgot ? t('auth.sendingReset') : t('auth.sendResetLink')}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Delete Account Confirmation Modal */}
      <Modal show={showDeleteModal} onHide={() => setShowDeleteModal(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold text-danger">{t('profile.deleteModalTitle')}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleDeleteAccount}>
          <Modal.Body>
            <Alert variant="warning" className="small">{t('profile.deleteModalWarn')}</Alert>
            {deleteError && <Alert variant="danger" className="small">{deleteError}</Alert>}
            <Form.Group>
              <Form.Label className="small">{t('profile.deleteConfirmPasswordLabel')}</Form.Label>
              <Form.Control
                type="password"
                required
                value={deletePassword}
                onChange={(e) => setDeletePassword(e.target.value)}
                placeholder={t('profile.currentPasswordLabel')}
              />
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" size="sm" onClick={() => setShowDeleteModal(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" variant="danger" size="sm" disabled={deletingAccount}>
              {deletingAccount ? t('profile.deletingBtn') : t('profile.confirmDeleteBtn')}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>
    </div>
  );
}
