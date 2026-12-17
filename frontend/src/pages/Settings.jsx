import React, { useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Col, Form, Row, Spinner } from 'react-bootstrap';
import {
  Bell,
  Check,
  Coins,
  Info,
  Monitor,
  Moon,
  Palette,
  RefreshCw,
  Server,
  ShieldAlert,
  Sun,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../context/AuthContext';
import { ACCENT_PALETTES, useTheme } from '../context/ThemeContext';
import { authApi, extractErrorMessage } from '../services/api';
import { formatNumber } from '../utils/formatters';

const CURRENCIES = [
  { code: 'INR', label: 'INR (₹) — Indian Rupee', symbol: '₹' },
  { code: 'USD', label: 'USD ($) — US Dollar', symbol: '$' },
  { code: 'EUR', label: 'EUR (€) — Euro', symbol: '€' },
  { code: 'GBP', label: 'GBP (£) — British Pound', symbol: '£' },
  { code: 'JPY', label: 'JPY (¥) — Japanese Yen', symbol: '¥' },
  { code: 'AUD', label: 'AUD (A$) — Australian Dollar', symbol: 'A$' },
  { code: 'CAD', label: 'CAD (C$) — Canadian Dollar', symbol: 'C$' },
  { code: 'SGD', label: 'SGD (S$) — Singapore Dollar', symbol: 'S$' },
  { code: 'AED', label: 'AED (د.إ) — UAE Dirham', symbol: 'AED ' },
  { code: 'CHF', label: 'CHF (Fr) — Swiss Franc', symbol: 'CHF ' },
];

const DEFAULT_THRESHOLDS = {
  warning_50: 50,
  warning_75: 75,
  critical_90: 90,
  exceeded_100: 100,
};

const DEFAULT_NOTIFICATIONS = {
  budgetInfo: true,
  budgetWarning: true,
  criticalOverspending: true,
  tripReminders: true,
};

const MODE_CARDS = [
  { key: 'light', icon: Sun },
  { key: 'dark', icon: Moon },
  { key: 'system', icon: Monitor },
];

export default function Settings() {
  const { t } = useTranslation();
  const { profile, refreshProfile } = useAuth();
  const { appearanceMode, accentColor, language, updatePreferences } = useTheme();

  // Appearance & Language state
  const [savingAppearance, setSavingAppearance] = useState(false);

  // Currency Settings
  const [preferredCurrency, setPreferredCurrency] = useState('INR');
  const [savingCurrency, setSavingCurrency] = useState(false);

  // Notification Settings
  const [notifications, setNotifications] = useState(DEFAULT_NOTIFICATIONS);
  const [savingNotifications, setSavingNotifications] = useState(false);

  // Budget Alert Thresholds
  const [thresholds, setThresholds] = useState(DEFAULT_THRESHOLDS);
  const [savingAlerts, setSavingAlerts] = useState(false);

  // System Health Status (under About Application -> System Information)
  const [health, setHealth] = useState(null);
  const [checkingHealth, setCheckingHealth] = useState(false);

  // Feedback
  const [feedback, setFeedback] = useState({ type: '', text: '' });

  const loadHealth = async () => {
    setCheckingHealth(true);
    try {
      const res = await authApi.checkHealth();
      setHealth(res);
    } catch {
      setHealth({ status: 'unreachable', firebaseConfigured: false });
    } finally {
      setCheckingHealth(false);
    }
  };

  useEffect(() => {
    if (profile) {
      setPreferredCurrency(profile.preferredCurrency || 'INR');
      setThresholds({
        ...DEFAULT_THRESHOLDS,
        ...(profile.alertThresholds || {}),
      });
      setNotifications({
        ...DEFAULT_NOTIFICATIONS,
        ...(profile.notificationPreferences || {}),
      });
    }
  }, [profile]);

  useEffect(() => {
    loadHealth();
  }, []);

  const showSuccess = (text) => setFeedback({ type: 'success', text });
  const showError = (text) => setFeedback({ type: 'danger', text });

  const handleSaveAppearance = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    setSavingAppearance(true);
    try {
      await updatePreferences(
        { appearanceMode, accentColor, language },
        { syncRemote: true }
      );
      showSuccess(t('settings.appearanceSavedSuccess'));
    } catch (err) {
      showError(extractErrorMessage(err));
    } finally {
      setSavingAppearance(false);
    }
  };

  const handleSaveCurrency = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    setSavingCurrency(true);
    try {
      await authApi.updateProfile({ preferredCurrency });
      await refreshProfile();
      showSuccess(t('settings.currencySavedSuccess', { currency: preferredCurrency }));
    } catch (err) {
      showError(extractErrorMessage(err));
    } finally {
      setSavingCurrency(false);
    }
  };

  const handleSaveNotifications = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });
    setSavingNotifications(true);
    try {
      await authApi.updateNotificationSettings(notifications);
      await refreshProfile();
      showSuccess(t('settings.notifSavedSuccess'));
    } catch (err) {
      showError(extractErrorMessage(err));
    } finally {
      setSavingNotifications(false);
    }
  };

  const handleSaveAlerts = async (e) => {
    e.preventDefault();
    setFeedback({ type: '', text: '' });

    const w50 = Number(thresholds.warning_50);
    const w75 = Number(thresholds.warning_75);
    const c90 = Number(thresholds.critical_90);
    const e100 = Number(thresholds.exceeded_100);

    if ([w50, w75, c90, e100].some((n) => Number.isNaN(n))) {
      showError(t('settings.invalidThresholdNumError'));
      return;
    }
    if (w50 < 1 || w50 > 100 || w75 < 1 || w75 > 100 || c90 < 1 || c90 > 100 || e100 < 1 || e100 > 200) {
      showError(t('settings.invalidThresholdRangeError'));
      return;
    }
    if (!(w50 < w75 && w75 < c90 && c90 < e100)) {
      showError(t('settings.invalidThresholdOrderError'));
      return;
    }

    setSavingAlerts(true);
    try {
      await authApi.updateAlertSettings({
        warning_50: w50,
        warning_75: w75,
        critical_90: c90,
        exceeded_100: e100,
        preferredCurrency,
      });
      await refreshProfile();
      showSuccess(t('settings.alertsSavedSuccess'));
    } catch (err) {
      showError(extractErrorMessage(err));
    } finally {
      setSavingAlerts(false);
    }
  };

  const currencySymbol =
    CURRENCIES.find((c) => c.code === preferredCurrency)?.symbol || `${preferredCurrency} `;
  const sampleBudget = 30000;
  const formatSample = (pct) =>
    `${currencySymbol}${formatNumber(Math.round((sampleBudget * Number(pct || 0)) / 100), language)}`;

  const backendConnected = health?.status === 'ok';
  const firebaseReady = backendConnected && Boolean(health?.firebaseConfigured);

  return (
    <div>
      <div className="mb-4">
        <h4 className="fw-bold mb-1">{t('settings.title')}</h4>
        <p className="text-muted small mb-0">{t('settings.subtitle')}</p>
      </div>

      {feedback.text && (
        <Alert
          variant={feedback.type}
          dismissible
          onClose={() => setFeedback({ type: '', text: '' })}
          className="mb-4"
        >
          {feedback.text}
        </Alert>
      )}

      <Row className="g-4">
        {/* Appearance & Language */}
        <Col lg={12}>
          <Card className="card-modern p-4">
            <div className="d-flex align-items-center gap-2 mb-1">
              <Palette size={20} className="text-primary" />
              <h6 className="fw-bold mb-0">{t('settings.appearanceLanguageTitle')}</h6>
            </div>
            <p className="text-muted small mb-4">{t('settings.appearanceLanguageDesc')}</p>

            <Form onSubmit={handleSaveAppearance}>
              <Row className="g-4 mb-4">
                {/* Appearance Mode */}
                <Col lg={6}>
                  <Form.Label className="small fw-semibold d-block mb-2">
                    {t('settings.appearanceModeLabel')}
                  </Form.Label>
                  <Row className="g-2">
                    {MODE_CARDS.map(({ key, icon: Icon }) => {
                      const active = appearanceMode === key;
                      return (
                        <Col sm={4} key={key}>
                          <button
                            type="button"
                            onClick={() => updatePreferences({ appearanceMode: key }, { syncRemote: false })}
                            className={`theme-swatch-btn flex-column align-items-start h-100 ${active ? 'active' : ''}`}
                          >
                            <div className="d-flex align-items-center justify-content-between w-100">
                              <Icon size={18} className={active ? 'text-primary' : 'text-muted'} />
                              {active && <Check size={15} className="text-primary" />}
                            </div>
                            <div className="fw-semibold small mt-1">{t(`settings.modes.${key}`)}</div>
                            <div className="text-muted" style={{ fontSize: '0.73rem', lineHeight: 1.35 }}>
                              {t(`settings.modeHints.${key}`)}
                            </div>
                          </button>
                        </Col>
                      );
                    })}
                  </Row>
                </Col>

                {/* Language Selector */}
                <Col lg={6}>
                  <Form.Group className="mb-3">
                    <Form.Label className="small fw-semibold">
                      {t('settings.languageLabel')}
                    </Form.Label>
                    <Form.Select
                      value={language}
                      onChange={(e) =>
                        updatePreferences({ language: e.target.value }, { syncRemote: false })
                      }
                    >
                      <option value="en">{t('languages.en')}</option>
                      <option value="te">{t('languages.te')}</option>
                      <option value="hi">{t('languages.hi')}</option>
                    </Form.Select>
                  </Form.Group>

                  {/* Live Theme Preview Box */}
                  <div className="p-3 rounded border bg-light">
                    <div className="d-flex flex-wrap justify-content-between align-items-center gap-2">
                      <div>
                        <div className="fw-semibold small">{t('settings.previewTitle')}</div>
                        <div className="text-muted" style={{ fontSize: '0.76rem' }}>
                          {t('settings.previewSubtitle')}
                        </div>
                      </div>
                      <div className="d-flex align-items-center gap-2">
                        <Button type="button" size="sm" className="btn-teal">
                          {t('settings.previewPrimaryBtn')}
                        </Button>
                        <Button type="button" size="sm" variant="outline-primary">
                          {t('settings.previewOutlineBtn')}
                        </Button>
                      </div>
                    </div>
                  </div>
                </Col>

                {/* Accent Colors */}
                <Col xs={12}>
                  <Form.Label className="small fw-semibold d-block mb-2">
                    {t('settings.accentColorLabel')}
                  </Form.Label>
                  <Row className="g-2">
                    {Object.values(ACCENT_PALETTES).map((pal) => {
                      const active = accentColor === pal.key;
                      return (
                        <Col key={pal.key} xs={6} sm={4} md={2}>
                          <button
                            type="button"
                            onClick={() => updatePreferences({ accentColor: pal.key }, { syncRemote: false })}
                            className={`theme-swatch-btn ${active ? 'active' : ''}`}
                          >
                            <span
                              className="theme-swatch-dot"
                              style={{ backgroundColor: pal.primary }}
                            />
                            <span className="small fw-medium text-truncate">
                              {t(`settings.colors.${pal.key}`)}
                            </span>
                          </button>
                        </Col>
                      );
                    })}
                  </Row>
                </Col>
              </Row>

              <Button type="submit" className="btn-teal" size="sm" disabled={savingAppearance}>
                {savingAppearance ? (
                  <>
                    <Spinner size="sm" animation="border" className="me-1" /> {t('common.saving')}
                  </>
                ) : (
                  t('settings.saveAppearanceBtn')
                )}
              </Button>
            </Form>
          </Card>
        </Col>

        {/* Currency Settings */}
        <Col lg={12}>
          <Card className="card-modern p-4">
            <div className="d-flex align-items-center gap-2 mb-3">
              <Coins size={20} className="text-primary" />
              <h6 className="fw-bold mb-0">{t('settings.currencyTitle')}</h6>
            </div>
            <Form onSubmit={handleSaveCurrency}>
              <Form.Group className="mb-3">
                <Form.Label className="small fw-semibold">{t('settings.preferredCurrencyLabel')}</Form.Label>
                <Form.Select
                  value={preferredCurrency}
                  onChange={(e) => setPreferredCurrency(e.target.value)}
                >
                  {CURRENCIES.map((c) => (
                    <option key={c.code} value={c.code}>
                      {c.label}
                    </option>
                  ))}
                </Form.Select>
                <Form.Text className="text-muted d-block mt-2">
                  {t('settings.currencyHelper')}
                </Form.Text>
              </Form.Group>

              <Button type="submit" className="btn-teal" size="sm" disabled={savingCurrency}>
                {savingCurrency ? (
                  <>
                    <Spinner size="sm" animation="border" className="me-1" /> {t('common.saving')}
                  </>
                ) : (
                  t('settings.saveCurrencyBtn')
                )}
              </Button>
            </Form>
          </Card>
        </Col>

        {/* Notification Settings */}
        <Col lg={6}>
          <Card className="card-modern p-4 h-100">
            <div className="d-flex align-items-center gap-2 mb-3">
              <Bell size={20} className="text-primary" />
              <h6 className="fw-bold mb-0">{t('settings.notificationsTitle')}</h6>
            </div>
            <Form onSubmit={handleSaveNotifications}>
              <Form.Check
                type="switch"
                id="notif-budget-info"
                label={t('settings.notifBudgetInfo')}
                checked={notifications.budgetInfo}
                onChange={(e) =>
                  setNotifications({ ...notifications, budgetInfo: e.target.checked })
                }
                className="mb-1"
              />
              <small className="text-muted d-block mb-3">
                {t('settings.notifBudgetInfoDesc')}
              </small>

              <Form.Check
                type="switch"
                id="notif-budget-warning"
                label={t('settings.notifBudgetWarning')}
                checked={notifications.budgetWarning}
                onChange={(e) =>
                  setNotifications({ ...notifications, budgetWarning: e.target.checked })
                }
                className="mb-1"
              />
              <small className="text-muted d-block mb-3">
                {t('settings.notifBudgetWarningDesc')}
              </small>

              <Form.Check
                type="switch"
                id="notif-critical"
                label={t('settings.notifCritical')}
                checked={notifications.criticalOverspending}
                onChange={(e) =>
                  setNotifications({ ...notifications, criticalOverspending: e.target.checked })
                }
                className="mb-1"
              />
              <small className="text-muted d-block mb-3">
                {t('settings.notifCriticalDesc')}
              </small>

              <Form.Check
                type="switch"
                id="notif-trip-reminders"
                label={t('settings.notifTripReminders')}
                checked={notifications.tripReminders}
                onChange={(e) =>
                  setNotifications({ ...notifications, tripReminders: e.target.checked })
                }
                className="mb-1"
              />
              <small className="text-muted d-block mb-3">
                {t('settings.notifTripRemindersDesc')}
              </small>

              <Button type="submit" className="btn-teal" size="sm" disabled={savingNotifications}>
                {savingNotifications ? (
                  <>
                    <Spinner size="sm" animation="border" className="me-1" /> {t('common.saving')}
                  </>
                ) : (
                  t('settings.saveNotifBtn')
                )}
              </Button>
            </Form>
          </Card>
        </Col>

        {/* Budget Alert Preferences */}
        <Col lg={6}>
          <Card className="card-modern p-4 h-100">
            <div className="d-flex align-items-center gap-2 mb-3">
              <ShieldAlert size={20} className="text-primary" />
              <h6 className="fw-bold mb-0">{t('settings.alertsTitle')}</h6>
            </div>
            <Form onSubmit={handleSaveAlerts}>
              <Row className="g-3">
                <Col sm={6}>
                  <Form.Label className="small fw-semibold">{t('settings.infoThresholdLabel')}</Form.Label>
                  <Form.Control
                    type="number"
                    min={1}
                    max={100}
                    required
                    value={thresholds.warning_50}
                    onChange={(e) => setThresholds({ ...thresholds, warning_50: e.target.value })}
                  />
                  <Form.Text className="text-muted">
                    {t('settings.infoThresholdHelp', { pct: thresholds.warning_50 })}
                  </Form.Text>
                </Col>

                <Col sm={6}>
                  <Form.Label className="small fw-semibold">{t('settings.warningThresholdLabel')}</Form.Label>
                  <Form.Control
                    type="number"
                    min={1}
                    max={100}
                    required
                    value={thresholds.warning_75}
                    onChange={(e) => setThresholds({ ...thresholds, warning_75: e.target.value })}
                  />
                  <Form.Text className="text-muted">
                    {t('settings.warningThresholdHelp', { pct: thresholds.warning_75 })}
                  </Form.Text>
                </Col>

                <Col sm={6}>
                  <Form.Label className="small fw-semibold">{t('settings.criticalThresholdLabel')}</Form.Label>
                  <Form.Control
                    type="number"
                    min={1}
                    max={100}
                    required
                    value={thresholds.critical_90}
                    onChange={(e) => setThresholds({ ...thresholds, critical_90: e.target.value })}
                  />
                  <Form.Text className="text-muted">
                    {t('settings.criticalThresholdHelp', { pct: thresholds.critical_90 })}
                  </Form.Text>
                </Col>

                <Col sm={6}>
                  <Form.Label className="small fw-semibold">{t('settings.exceededThresholdLabel')}</Form.Label>
                  <Form.Control
                    type="number"
                    min={1}
                    max={200}
                    required
                    value={thresholds.exceeded_100}
                    onChange={(e) => setThresholds({ ...thresholds, exceeded_100: e.target.value })}
                  />
                  <Form.Text className="text-muted">
                    {t('settings.exceededThresholdHelp', { pct: thresholds.exceeded_100 })}
                  </Form.Text>
                </Col>
              </Row>

              <Alert variant="light" className="border small mt-3 mb-3">
                <strong>
                  {t('settings.thresholdExampleTitle', {
                    amount: `${currencySymbol}${formatNumber(sampleBudget, language)}`,
                  })}
                </strong>{' '}
                {t('settings.thresholdExampleBody', {
                  v50: formatSample(thresholds.warning_50),
                  v75: formatSample(thresholds.warning_75),
                  v90: formatSample(thresholds.critical_90),
                  v100: formatSample(thresholds.exceeded_100),
                })}
              </Alert>

              <Button type="submit" className="btn-teal" size="sm" disabled={savingAlerts}>
                {savingAlerts ? (
                  <>
                    <Spinner size="sm" animation="border" className="me-1" /> {t('common.saving')}
                  </>
                ) : (
                  t('settings.saveAlertsBtn')
                )}
              </Button>
            </Form>
          </Card>
        </Col>

        {/* About Application & System Information */}
        <Col xs={12}>
          <Card className="card-modern p-4">
            <Row className="g-4">
              <Col lg={7}>
                <div className="d-flex align-items-center gap-2 mb-2">
                  <img
                    src="/logo.png"
                    alt={t('app.name')}
                    style={{ width: '28px', height: '28px', borderRadius: '6px', objectFit: 'contain' }}
                  />
                  <h6 className="fw-bold mb-0">{t('settings.aboutTitle')}</h6>
                </div>
                <p className="mb-2 small">
                  <strong>{t('app.name')}</strong> <Badge bg="secondary">v1.0.0</Badge> — {t('settings.aboutDesc')}
                </p>
                <div className="d-flex flex-wrap gap-1 mb-3">
                  {['React', 'FastAPI', 'Python', 'Firebase Authentication', 'Cloud Firestore'].map((tech) => (
                    <Badge key={tech} bg="light" text="dark" className="border fw-normal">
                      {tech}
                    </Badge>
                  ))}
                </div>
                <div className="small text-muted">
                  <strong>{t('settings.helpSupportTitle')}</strong> {t('settings.helpSupportBody')}
                </div>
              </Col>

              <Col lg={5}>
                <div className="p-3 rounded bg-light border h-100">
                  <div className="d-flex justify-content-between align-items-center mb-2">
                    <span className="fw-bold small d-flex align-items-center gap-1">
                      <Server size={15} /> {t('settings.systemInfoTitle')}
                    </span>
                    <Button
                      variant="outline-secondary"
                      size="sm"
                      onClick={loadHealth}
                      disabled={checkingHealth}
                      className="py-0 px-2 d-flex align-items-center gap-1"
                    >
                      <RefreshCw size={12} />
                      {checkingHealth ? t('common.checking') : t('common.refresh')}
                    </Button>
                  </div>

                  <div className="d-flex justify-content-between py-2 border-bottom small">
                    <span>{t('settings.backendLabel')}</span>
                    <Badge bg={backendConnected ? 'success' : 'danger'}>
                      {backendConnected ? t('settings.connected') : t('settings.unreachable')}
                    </Badge>
                  </div>
                  <div className="d-flex justify-content-between py-2 small">
                    <span>{t('settings.firebaseLabel')}</span>
                    <Badge
                      bg={firebaseReady ? 'success' : 'warning'}
                      text={firebaseReady ? 'light' : 'dark'}
                    >
                      {firebaseReady ? t('settings.configured') : t('settings.notConfigured')}
                    </Badge>
                  </div>
                </div>
              </Col>
            </Row>
          </Card>
        </Col>
      </Row>
    </div>
  );
}
