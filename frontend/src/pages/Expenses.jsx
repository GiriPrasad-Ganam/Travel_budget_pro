import React, { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Button, Card, Col, Form, Row, Spinner, Table } from 'react-bootstrap';
import { AlertTriangle, FileText, Plus, ScanLine, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import ExpenseCard from '../components/ExpenseCard';
import Loading from '../components/Loading';
import { useAuth } from '../context/AuthContext';
import { budgetApi, expensesApi, extractErrorMessage, receiptsApi, tripsApi } from '../services/api';

const CATEGORIES = [
  'Accommodation',
  'Transportation',
  'Food',
  'Shopping',
  'Activities',
  'Local transport',
  'Other',
];

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const ALLOWED_EXTS = ['.jpg', '.jpeg', '.png', '.pdf'];

export default function Expenses() {
  const { t } = useTranslation();
  const { profile } = useAuth();
  const preferredCurrency = profile?.preferredCurrency || 'INR';
  const fileInputRef = useRef(null);

  const [trips, setTrips] = useState([]);
  const [expenses, setExpenses] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const [filterTrip, setFilterTrip] = useState('');
  const [filterCat, setFilterCat] = useState('All');
  const [search, setSearch] = useState('');

  // Manual expense form
  const [form, setForm] = useState({
    tripId: '',
    title: '',
    amount: '',
    category: 'Food',
    date: new Date().toISOString().slice(0, 10),
    paymentMethod: 'Card',
    paidBy: 'Self',
    description: '',
  });
  const [editingId, setEditingId] = useState(null);

  // Gemini Vision receipt confirmation state
  const [scanning, setScanning] = useState(false);
  const [savingConfirmed, setSavingConfirmed] = useState(false);
  const [previewUrl, setPreviewUrl] = useState('');
  const [previewType, setPreviewType] = useState(''); // 'image' | 'pdf'
  const [receiptDraft, setReceiptDraft] = useState(null);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const loadAll = async () => {
    setLoading(true);
    setError('');
    try {
      const [tList, eList] = await Promise.all([
        tripsApi.list(),
        expensesApi.list({
          tripId: filterTrip || undefined,
          category: filterCat !== 'All' ? filterCat : undefined,
          search: search || undefined,
        }),
      ]);
      setTrips(tList);
      setExpenses(eList);
      if (tList.length && !form.tripId) {
        setForm((prev) => ({ ...prev, tripId: tList[0].id }));
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [filterTrip, filterCat]);

  const clearReceiptConfirmation = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setPreviewUrl('');
    setPreviewType('');
    setReceiptDraft(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleManualSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      if (editingId) {
        await expensesApi.update(editingId, {
          title: form.title,
          amount: Number(form.amount),
          category: form.category,
          date: form.date,
          paymentMethod: form.paymentMethod,
          paidBy: form.paidBy,
          description: form.description,
        });
        setSuccess(t('expenses.updatedSuccess'));
        setEditingId(null);
      } else {
        await expensesApi.create({
          ...form,
          amount: Number(form.amount),
        });
        setSuccess(t('expenses.addedSuccess'));
      }
      setForm((prev) => ({ ...prev, title: '', amount: '', description: '' }));
      const affectedTripId = form.tripId;
      if (affectedTripId) {
        budgetApi.predict(affectedTripId).catch(() => {});
        window.dispatchEvent(new CustomEvent('travelbudget:expenses-updated', { detail: { tripId: affectedTripId } }));
      }
      loadAll();
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const handleScanReceipt = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setError('');
    setSuccess('');
    const lowerName = file.name.toLowerCase();
    const ext = lowerName.slice(lowerName.lastIndexOf('.'));
    if (!ALLOWED_EXTS.includes(ext)) {
      setError(t('expenses.unsupportedFile'));
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setError(t('expenses.fileTooLarge'));
      if (fileInputRef.current) fileInputRef.current.value = '';
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const objUrl = URL.createObjectURL(file);
    setPreviewUrl(objUrl);
    setPreviewType(ext === '.pdf' ? 'pdf' : 'image');

    setScanning(true);
    setReceiptDraft(null);
    try {
      const data = await receiptsApi.scan(file);
      const items = (data.items || []).map((it) => ({
        name: it.name || '',
        quantity: it.quantity !== null && it.quantity !== undefined ? String(it.quantity) : '1',
        price: it.price !== null && it.price !== undefined ? String(it.price) : '',
      }));

      const autoDescParts = [];
      if (data.receiptNumber) autoDescParts.push(`${t('receiptReview.receiptNumberPrefix')}${data.receiptNumber}`);
      if (items.length > 0) {
        autoDescParts.push(
          `${t('receiptReview.itemsPrefix')} ${items.map((x) => x.name).filter(Boolean).slice(0, 4).join(', ')}`
        );
      }

      setReceiptDraft({
        tripId: form.tripId || trips[0]?.id || '',
        merchantName: data.merchantName || '',
        receiptNumber: data.receiptNumber || '',
        receiptDate: data.receiptDate || new Date().toISOString().slice(0, 10),
        receiptTime: data.receiptTime || '',
        items,
        subtotal: data.subtotal !== null && data.subtotal !== undefined ? String(data.subtotal) : '',
        tax: data.tax !== null && data.tax !== undefined ? String(data.tax) : '',
        discount: data.discount !== null && data.discount !== undefined ? String(data.discount) : '',
        totalAmount: data.totalAmount !== null && data.totalAmount !== undefined ? String(data.totalAmount) : '',
        currency: data.currency || preferredCurrency,
        category: CATEGORIES.includes(data.suggestedCategory) ? data.suggestedCategory : 'Other',
        paymentMethod: data.paymentMethod || 'Card',
        description: autoDescParts.join(' • '),
        uncertainFields: data.uncertainFields || [],
        consistencyWarnings: data.consistencyWarnings || [],
        extractionMethod: data.extractionMethod || t('receiptReview.badgeFallback'),
        aiDisclaimer: data.aiDisclaimer || '',
      });
    } catch (err) {
      clearReceiptConfirmation();
      setError(`${extractErrorMessage(err)} ${t('expenses.manualFallbackSuffix')}`);
    } finally {
      setScanning(false);
    }
  };

  const computeClientConsistencyWarning = () => {
    if (!receiptDraft) return null;
    const totalNum = Number(receiptDraft.totalAmount);
    if (!receiptDraft.totalAmount || Number.isNaN(totalNum) || totalNum <= 0) {
      return t('receiptReview.missingTotalWarning');
    }
    const subNum = receiptDraft.subtotal !== '' ? Number(receiptDraft.subtotal) : null;
    const taxNum = receiptDraft.tax !== '' ? Number(receiptDraft.tax) : 0;
    const discNum = receiptDraft.discount !== '' ? Number(receiptDraft.discount) : 0;
    if (subNum !== null && !Number.isNaN(subNum)) {
      const expected = Number((subNum + taxNum - discNum).toFixed(2));
      if (Math.abs(expected - totalNum) > 1.0) {
        return t('receiptReview.mathMismatchWarning', {
          subtotal: subNum,
          tax: taxNum,
          discount: discNum,
          expected,
          total: totalNum,
        });
      }
    }
    return null;
  };

  const handleConfirmAndSave = async (e) => {
    e.preventDefault();
    if (!receiptDraft) return;
    setError('');
    setSuccess('');

    const totalNum = Number(receiptDraft.totalAmount);
    if (!receiptDraft.tripId) {
      setError(t('receiptReview.selectTripError'));
      return;
    }
    if (!receiptDraft.merchantName.trim()) {
      setError(t('receiptReview.merchantEmptyError'));
      return;
    }
    if (Number.isNaN(totalNum) || totalNum <= 0) {
      setError(t('receiptReview.totalPositiveError'));
      return;
    }

    setSavingConfirmed(true);
    try {
      await expensesApi.create({
        tripId: receiptDraft.tripId,
        title: receiptDraft.merchantName.trim(),
        amount: totalNum,
        category: receiptDraft.category,
        date: receiptDraft.receiptDate,
        paymentMethod: receiptDraft.paymentMethod || 'Card',
        paidBy: 'Self',
        description: receiptDraft.description.trim(),
      });
      clearReceiptConfirmation();
      setSuccess(t('receiptReview.savedSuccess'));
      if (receiptDraft.tripId) {
        budgetApi.predict(receiptDraft.tripId).catch(() => {});
        window.dispatchEvent(new CustomEvent('travelbudget:expenses-updated', { detail: { tripId: receiptDraft.tripId } }));
      }
      loadAll();
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSavingConfirmed(false);
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm(t('expenses.confirmDelete'))) return;
    const targetExp = expenses.find((x) => x.id === id);
    try {
      await expensesApi.remove(id);
      setExpenses((prev) => prev.filter((x) => x.id !== id));
      if (targetExp?.tripId) {
        budgetApi.predict(targetExp.tripId).catch(() => {});
        window.dispatchEvent(new CustomEvent('travelbudget:expenses-updated', { detail: { tripId: targetExp.tripId } }));
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    }
  };

  const clientWarning = computeClientConsistencyWarning();

  return (
    <div>
      <h4 className="fw-bold mb-1">{t('expenses.title')}</h4>
      <p className="text-muted small mb-4">{t('expenses.subtitle')}</p>

      {error && (
        <Alert variant="danger" dismissible onClose={() => setError('')}>
          {error}
        </Alert>
      )}
      {success && (
        <Alert variant="success" dismissible onClose={() => setSuccess('')}>
          {success}
        </Alert>
      )}

      {/* Receipt Confirmation Screen */}
      {receiptDraft && (
        <Card className="card-modern p-4 mb-4 border-primary border-2">
          <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
            <div>
              <h5 className="fw-bold mb-0">{t('receiptReview.title')}</h5>
              <small className="text-muted">{receiptDraft.aiDisclaimer}</small>
            </div>
            <Badge bg="primary">{receiptDraft.extractionMethod}</Badge>
          </div>

          {receiptDraft.uncertainFields?.length > 0 && (
            <Alert variant="warning" className="py-2 px-3 small">
              <AlertTriangle size={14} className="me-1" />
              <strong>{t('receiptReview.uncertainFieldsLabel')}</strong>{' '}
              {receiptDraft.uncertainFields.join(', ')}. {t('receiptReview.uncertainFieldsHint')}
            </Alert>
          )}

          {receiptDraft.consistencyWarnings?.map((w, idx) => (
            <Alert key={idx} variant="warning" className="py-2 px-3 small">
              <AlertTriangle size={14} className="me-1" /> {w}
            </Alert>
          ))}

          {clientWarning && (
            <Alert variant="danger" className="py-2 px-3 small">
              <AlertTriangle size={14} className="me-1" /> {clientWarning}
            </Alert>
          )}

          <Row className="g-4">
            <Col lg={4}>
              <div className="border rounded p-2 bg-light text-center h-100 d-flex flex-column justify-content-center">
                <div className="small fw-semibold text-muted mb-2">{t('receiptReview.previewTitle')}</div>
                {previewType === 'image' && previewUrl ? (
                  <img
                    src={previewUrl}
                    alt={t('receiptReview.previewTitle')}
                    className="img-fluid rounded"
                    style={{ maxHeight: '420px', objectFit: 'contain' }}
                  />
                ) : previewType === 'pdf' && previewUrl ? (
                  <iframe
                    src={previewUrl}
                    title={t('receiptReview.previewTitle')}
                    style={{ width: '100%', height: '380px', border: 'none' }}
                  />
                ) : (
                  <div className="py-5 text-muted small">
                    <FileText size={32} className="mb-2" />
                    <div>{t('receiptReview.previewUnavailable')}</div>
                  </div>
                )}
              </div>
            </Col>

            <Col lg={8}>
              <Form onSubmit={handleConfirmAndSave}>
                <Row className="g-2 mb-3">
                  <Col md={6}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.tripLabel')}</Form.Label>
                    <Form.Select
                      required
                      value={receiptDraft.tripId}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, tripId: e.target.value })
                      }
                    >
                      <option value="">{t('receiptReview.selectTrip')}</option>
                      {trips.map((tr) => (
                        <option key={tr.id} value={tr.id}>
                          {tr.tripName} ({tr.destination})
                        </option>
                      ))}
                    </Form.Select>
                  </Col>

                  <Col md={6}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.merchantLabel')}</Form.Label>
                    <Form.Control
                      required
                      value={receiptDraft.merchantName}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, merchantName: e.target.value })
                      }
                      placeholder={t('receiptReview.merchantPlaceholder')}
                    />
                  </Col>

                  <Col md={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.receiptDateLabel')}</Form.Label>
                    <Form.Control
                      type="date"
                      required
                      value={receiptDraft.receiptDate}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, receiptDate: e.target.value })
                      }
                    />
                  </Col>

                  <Col md={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.receiptTimeLabel')}</Form.Label>
                    <Form.Control
                      value={receiptDraft.receiptTime}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, receiptTime: e.target.value })
                      }
                      placeholder={t('receiptReview.receiptTimePlaceholder')}
                    />
                  </Col>

                  <Col md={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.categoryLabel')}</Form.Label>
                    <Form.Select
                      value={receiptDraft.category}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, category: e.target.value })
                      }
                    >
                      {CATEGORIES.map((c) => (
                        <option key={c} value={c}>{t(`categories.${c}`, { defaultValue: c })}</option>
                      ))}
                    </Form.Select>
                  </Col>

                  <Col md={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.paymentMethodLabel')}</Form.Label>
                    <Form.Control
                      value={receiptDraft.paymentMethod}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, paymentMethod: e.target.value })
                      }
                      placeholder={t('receiptReview.paymentMethodPlaceholder')}
                    />
                  </Col>
                </Row>

                <div className="mb-3">
                  <div className="d-flex justify-content-between align-items-center mb-1">
                    <span className="small fw-semibold">{t('receiptReview.lineItemsTitle')}</span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline-secondary"
                      onClick={() =>
                        setReceiptDraft({
                          ...receiptDraft,
                          items: [...receiptDraft.items, { name: '', quantity: '1', price: '' }],
                        })
                      }
                      className="py-0 px-2 d-inline-flex align-items-center gap-1"
                    >
                      <Plus size={12} /> {t('receiptReview.addItemBtn')}
                    </Button>
                  </div>
                  {receiptDraft.items.length === 0 ? (
                    <div className="small text-muted border rounded p-2">
                      {t('receiptReview.noLineItems')}
                    </div>
                  ) : (
                    <Table size="sm" bordered responsive className="mb-0 small">
                      <thead>
                        <tr>
                          <th>{t('receiptReview.itemNameCol')}</th>
                          <th style={{ width: '90px' }}>{t('receiptReview.qtyCol')}</th>
                          <th style={{ width: '120px' }}>{t('receiptReview.priceCol')}</th>
                          <th style={{ width: '48px' }}></th>
                        </tr>
                      </thead>
                      <tbody>
                        {receiptDraft.items.map((item, idx) => (
                          <tr key={idx}>
                            <td>
                              <Form.Control
                                size="sm"
                                value={item.name}
                                onChange={(e) => {
                                  const next = [...receiptDraft.items];
                                  next[idx] = { ...next[idx], name: e.target.value };
                                  setReceiptDraft({ ...receiptDraft, items: next });
                                }}
                              />
                            </td>
                            <td>
                              <Form.Control
                                size="sm"
                                type="number"
                                min="0"
                                step="0.01"
                                value={item.quantity}
                                onChange={(e) => {
                                  const next = [...receiptDraft.items];
                                  next[idx] = { ...next[idx], quantity: e.target.value };
                                  setReceiptDraft({ ...receiptDraft, items: next });
                                }}
                              />
                            </td>
                            <td>
                              <Form.Control
                                size="sm"
                                type="number"
                                min="0"
                                step="0.01"
                                value={item.price}
                                onChange={(e) => {
                                  const next = [...receiptDraft.items];
                                  next[idx] = { ...next[idx], price: e.target.value };
                                  setReceiptDraft({ ...receiptDraft, items: next });
                                }}
                              />
                            </td>
                            <td className="text-center">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline-danger"
                                className="py-0 px-1"
                                aria-label={t('common.remove')}
                                onClick={() => {
                                  const next = receiptDraft.items.filter((_, i) => i !== idx);
                                  setReceiptDraft({ ...receiptDraft, items: next });
                                }}
                              >
                                <Trash2 size={12} />
                              </Button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                </div>

                <Row className="g-2 mb-3">
                  <Col sm={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.subtotalLabel')}</Form.Label>
                    <Form.Control
                      type="number"
                      step="0.01"
                      min="0"
                      value={receiptDraft.subtotal}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, subtotal: e.target.value })
                      }
                    />
                  </Col>
                  <Col sm={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.taxLabel')}</Form.Label>
                    <Form.Control
                      type="number"
                      step="0.01"
                      min="0"
                      value={receiptDraft.tax}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, tax: e.target.value })
                      }
                    />
                  </Col>
                  <Col sm={3}>
                    <Form.Label className="small fw-semibold">{t('receiptReview.discountLabel')}</Form.Label>
                    <Form.Control
                      type="number"
                      step="0.01"
                      min="0"
                      value={receiptDraft.discount}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, discount: e.target.value })
                      }
                    />
                  </Col>
                  <Col sm={3}>
                    <Form.Label className="small fw-semibold">
                      {t('receiptReview.totalLabel', { currency: receiptDraft.currency })}
                    </Form.Label>
                    <Form.Control
                      type="number"
                      step="0.01"
                      min="0.01"
                      required
                      value={receiptDraft.totalAmount}
                      onChange={(e) =>
                        setReceiptDraft({ ...receiptDraft, totalAmount: e.target.value })
                      }
                    />
                  </Col>
                </Row>

                <Form.Group className="mb-3">
                  <Form.Label className="small fw-semibold">{t('receiptReview.notesLabel')}</Form.Label>
                  <Form.Control
                    as="textarea"
                    rows={2}
                    value={receiptDraft.description}
                    onChange={(e) =>
                      setReceiptDraft({ ...receiptDraft, description: e.target.value })
                    }
                    placeholder={t('receiptReview.notesPlaceholder')}
                  />
                </Form.Group>

                <div className="d-flex flex-wrap gap-2">
                  <Button type="submit" className="btn-teal" disabled={savingConfirmed}>
                    {savingConfirmed ? t('common.saving') : t('receiptReview.confirmSaveBtn')}
                  </Button>
                  <Button
                    type="button"
                    variant="outline-secondary"
                    onClick={clearReceiptConfirmation}
                    disabled={savingConfirmed}
                  >
                    {t('common.cancel')}
                  </Button>
                </div>
              </Form>
            </Col>
          </Row>
        </Card>
      )}

      <Row className="g-4">
        <Col lg={5}>
          <Card className="card-modern p-3 mb-3">
            <h6 className="fw-bold mb-2 d-flex align-items-center gap-2">
              <ScanLine size={18} /> {t('expenses.scannerTitle')}
            </h6>
            <p className="small text-muted mb-2">{t('expenses.scannerDesc')}</p>
            <Form.Control
              ref={fileInputRef}
              type="file"
              accept=".jpg,.jpeg,.png,.pdf"
              onChange={handleScanReceipt}
              disabled={scanning}
            />
            {scanning && (
              <div className="text-primary small mt-2 d-flex align-items-center gap-2">
                <Spinner size="sm" animation="border" /> {t('expenses.scanningText')}
              </div>
            )}
          </Card>

          <Card className="card-modern p-3">
            <h6 className="fw-bold mb-3">
              {editingId ? t('expenses.editTitle') : t('expenses.manualTitle')}
            </h6>
            <Form onSubmit={handleManualSubmit}>
              <Form.Group className="mb-2">
                <Form.Label className="small">{t('expenses.tripLabel')}</Form.Label>
                <Form.Select
                  required
                  value={form.tripId}
                  onChange={(e) => setForm({ ...form, tripId: e.target.value })}
                  disabled={Boolean(editingId)}
                >
                  <option value="">{t('expenses.selectTrip')}</option>
                  {trips.map((tr) => (
                    <option key={tr.id} value={tr.id}>
                      {tr.tripName} ({tr.destination})
                    </option>
                  ))}
                </Form.Select>
              </Form.Group>

              <Form.Group className="mb-2">
                <Form.Label className="small">{t('expenses.merchantLabel')}</Form.Label>
                <Form.Control
                  required
                  value={form.title}
                  onChange={(e) => setForm({ ...form, title: e.target.value })}
                  placeholder={t('expenses.merchantPlaceholder')}
                />
              </Form.Group>

              <Row className="g-2 mb-2">
                <Col>
                  <Form.Label className="small">{t('expenses.amountLabel')}</Form.Label>
                  <Form.Control
                    type="number"
                    step="0.01"
                    min="0.01"
                    required
                    value={form.amount}
                    onChange={(e) => setForm({ ...form, amount: e.target.value })}
                  />
                </Col>
                <Col>
                  <Form.Label className="small">{t('expenses.dateLabel')}</Form.Label>
                  <Form.Control
                    type="date"
                    required
                    value={form.date}
                    onChange={(e) => setForm({ ...form, date: e.target.value })}
                  />
                </Col>
              </Row>

              <Row className="g-2 mb-2">
                <Col>
                  <Form.Label className="small">{t('expenses.categoryLabel')}</Form.Label>
                  <Form.Select
                    value={form.category}
                    onChange={(e) => setForm({ ...form, category: e.target.value })}
                  >
                    {CATEGORIES.map((c) => (
                      <option key={c} value={c}>{t(`categories.${c}`, { defaultValue: c })}</option>
                    ))}
                  </Form.Select>
                </Col>
                <Col>
                  <Form.Label className="small">{t('expenses.paymentMethodLabel')}</Form.Label>
                  <Form.Select
                    value={form.paymentMethod}
                    onChange={(e) => setForm({ ...form, paymentMethod: e.target.value })}
                  >
                    <option value="Card">{t('paymentMethods.Card')}</option>
                    <option value="UPI">{t('paymentMethods.UPI')}</option>
                    <option value="Cash">{t('paymentMethods.Cash')}</option>
                  </Form.Select>
                </Col>
              </Row>

              <Form.Group className="mb-3">
                <Form.Label className="small">{t('expenses.descriptionLabel')}</Form.Label>
                <Form.Control
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  placeholder={t('expenses.descriptionPlaceholder')}
                />
              </Form.Group>

              <div className="d-flex gap-2">
                <Button type="submit" className="btn-teal flex-grow-1" disabled={!form.tripId}>
                  {editingId ? t('common.saveChanges') : t('expenses.addExpenseBtn')}
                </Button>
                {editingId && (
                  <Button variant="outline-secondary" onClick={() => setEditingId(null)}>
                    {t('common.cancel')}
                  </Button>
                )}
              </div>
            </Form>
          </Card>
        </Col>

        <Col lg={7}>
          <Card className="card-modern p-3 mb-3">
            <Row className="g-2">
              <Col md={4}>
                <Form.Select value={filterTrip} onChange={(e) => setFilterTrip(e.target.value)}>
                  <option value="">{t('expenses.allTrips')}</option>
                  {trips.map((tr) => (
                    <option key={tr.id} value={tr.id}>{tr.tripName}</option>
                  ))}
                </Form.Select>
              </Col>
              <Col md={4}>
                <Form.Select value={filterCat} onChange={(e) => setFilterCat(e.target.value)}>
                  <option value="All">{t('categories.All')}</option>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>{t(`categories.${c}`, { defaultValue: c })}</option>
                  ))}
                </Form.Select>
              </Col>
              <Col md={4}>
                <Form.Control
                  placeholder={t('expenses.searchPlaceholder')}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && loadAll()}
                />
              </Col>
            </Row>
          </Card>

          {loading ? (
            <Loading text={t('expenses.loadingText')} />
          ) : expenses.length === 0 ? (
            <Alert variant="info">{t('expenses.noExpensesMatch')}</Alert>
          ) : (
            expenses.map((exp) => {
              const tripCurrency =
                trips.find((tr) => tr.id === exp.tripId)?.currency || preferredCurrency;
              return (
                <ExpenseCard
                  key={exp.id}
                  expense={exp}
                  currency={tripCurrency}
                  onEdit={(item) => {
                    setEditingId(item.id);
                    setForm({
                      tripId: item.tripId,
                      title: item.title,
                      amount: String(item.amount),
                      category: item.category,
                      date: item.date,
                      paymentMethod: item.paymentMethod || 'Card',
                      paidBy: item.paidBy || 'Self',
                      description: item.description || '',
                    });
                  }}
                  onDelete={handleDelete}
                />
              );
            })
          )}
        </Col>
      </Row>
    </div>
  );
}
