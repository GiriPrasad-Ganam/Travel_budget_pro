import React, { useEffect, useState } from 'react';
import {
  Alert,
  Badge,
  Button,
  Card,
  Col,
  Form,
  ListGroup,
  Modal,
  Row,
  Spinner,
} from 'react-bootstrap';
import {
  Archive,
  CheckCircle2,
  Edit2,
  History,
  Plus,
  RotateCcw,
  Trash2,
  UserPlus,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';
import Loading from '../components/Loading';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import { extractErrorMessage, groupsApi } from '../services/api';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

export default function GroupExpenses() {
  const { t } = useTranslation();
  const { profile } = useAuth();
  const { language } = useTheme();

  const [groups, setGroups] = useState([]);
  const [includeArchived, setIncludeArchived] = useState(false);
  const [selectedGroupId, setSelectedGroupId] = useState('');
  const [balances, setBalances] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadingBalances, setLoadingBalances] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  // Create group state
  const [newGroupName, setNewGroupName] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [newMembers, setNewMembers] = useState('Asha, Rahul, Vikram');
  const [creatingGroup, setCreatingGroup] = useState(false);

  // Add shared expense state
  const [expForm, setExpForm] = useState({
    title: '',
    amount: '',
    paidBy: '',
    splitType: 'equal',
    date: new Date().toISOString().slice(0, 10),
  });
  const [customShares, setCustomShares] = useState({});
  const [addingExpense, setAddingExpense] = useState(false);

  // Edit group modal state
  const [showEditGroupModal, setShowEditGroupModal] = useState(false);
  const [editGroupName, setEditGroupName] = useState('');
  const [editGroupDesc, setEditGroupDesc] = useState('');
  const [editMembers, setEditMembers] = useState([]);
  const [newMemberInput, setNewMemberInput] = useState('');
  const [transferTargets, setTransferTargets] = useState({});
  const [savingGroup, setSavingGroup] = useState(false);

  // Archive / Delete group modal state
  const [showArchiveModal, setShowArchiveModal] = useState(false);
  const [archivingGroup, setArchivingGroup] = useState(false);
  const [restoringGroup, setRestoringGroup] = useState(false);

  // Add / Edit settlement modal state
  const [showSettlementModal, setShowSettlementModal] = useState(false);
  const [editingSettlement, setEditingSettlement] = useState(null);
  const [settlementForm, setSettlementForm] = useState({
    fromMember: '',
    toMember: '',
    amount: '',
    notes: '',
    source: 'manual',
  });
  const [savingSettlement, setSavingSettlement] = useState(false);

  // Mark Settled confirmation modal
  const [settlingTarget, setSettlingTarget] = useState(null);
  const [markingSettled, setMarkingSettled] = useState(false);

  // Delete Pending Settlement confirmation modal
  const [deletingSettlementTarget, setDeletingSettlementTarget] = useState(null);
  const [deletingSettlement, setDeletingSettlement] = useState(false);

  const loadGroups = async (showArch = includeArchived, preferredId = null) => {
    setLoading(true);
    setError('');
    try {
      const list = await groupsApi.list({ includeArchived: showArch });
      setGroups(list);
      const targetId =
        preferredId && list.some((g) => g.id === preferredId)
          ? preferredId
          : selectedGroupId && list.some((g) => g.id === selectedGroupId)
            ? selectedGroupId
            : list[0]?.id || '';
      setSelectedGroupId(targetId);
      if (!targetId) setBalances(null);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  const loadBalances = async (gid) => {
    if (!gid) {
      setBalances(null);
      return;
    }
    setLoadingBalances(true);
    try {
      const res = await groupsApi.getBalances(gid);
      setBalances(res);
      const members = res.group?.members || [];
      if (members.length > 0) {
        setExpForm((prev) => ({
          ...prev,
          paidBy: members.includes(prev.paidBy) ? prev.paidBy : members[0],
        }));
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setLoadingBalances(false);
    }
  };

  useEffect(() => {
    loadGroups(includeArchived);
  }, [includeArchived]);

  useEffect(() => {
    if (selectedGroupId) loadBalances(selectedGroupId);
  }, [selectedGroupId]);

  const handleCreateGroup = async (e) => {
    e.preventDefault();
    if (creatingGroup) return;
    setError('');
    setSuccess('');
    setCreatingGroup(true);
    try {
      const members = newMembers.split(',').map((m) => m.trim()).filter(Boolean);
      const created = await groupsApi.create({
        groupName: newGroupName,
        description: newDescription,
        members,
        currency: profile?.preferredCurrency || 'INR',
      });
      setNewGroupName('');
      setNewDescription('');
      setGroups((prev) => [created, ...prev]);
      setSelectedGroupId(created.id);
      setSuccess(t('groupExpenses.groupCreatedMsg'));
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setCreatingGroup(false);
    }
  };

  const handleAddGroupExpense = async (e) => {
    e.preventDefault();
    if (!balances || addingExpense) return;
    setError('');
    setSuccess('');
    setAddingExpense(true);
    try {
      const members = balances.group.members || [];
      const payload = {
        title: expForm.title,
        amount: Number(expForm.amount),
        paidBy: expForm.paidBy,
        participants: members,
        splitType: expForm.splitType,
        date: expForm.date,
      };
      if (expForm.splitType !== 'equal') {
        const sharesPayload = {};
        members.forEach((m) => {
          sharesPayload[m] = Number(customShares[m] || 0);
        });
        payload.customShares = sharesPayload;
      }
      await groupsApi.addExpense(selectedGroupId, payload);
      setExpForm((prev) => ({ ...prev, title: '', amount: '' }));
      setCustomShares({});
      setSuccess(t('groupExpenses.expenseAddedMsg'));
      await loadBalances(selectedGroupId);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setAddingExpense(false);
    }
  };

  const openEditGroupModal = () => {
    if (!balances?.group) return;
    setEditGroupName(balances.group.groupName || '');
    setEditGroupDesc(balances.group.description || '');
    setEditMembers([...(balances.group.members || [])]);
    setNewMemberInput('');
    setTransferTargets({});
    setShowEditGroupModal(true);
  };

  const handleAddEditMember = () => {
    const cleaned = newMemberInput.trim();
    if (!cleaned || editMembers.includes(cleaned)) return;
    setEditMembers((prev) => [...prev, cleaned]);
    setNewMemberInput('');
  };

  const handleRemoveEditMember = (member) => {
    if (editMembers.length <= 2) {
      setError(t('groupExpenses.minTwoMembersWarn'));
      return;
    }
    setEditMembers((prev) => prev.filter((m) => m !== member));
  };

  const handleSaveGroupChanges = async (e) => {
    e.preventDefault();
    if (!balances?.group || savingGroup) return;
    setError('');
    setSuccess('');
    setSavingGroup(true);
    try {
      const updated = await groupsApi.update(balances.group.id, {
        groupName: editGroupName,
        description: editGroupDesc,
        members: editMembers,
        transferUnsettledTo: Object.keys(transferTargets).length > 0 ? transferTargets : undefined,
      });
      setGroups((prev) => prev.map((g) => (g.id === updated.id ? updated : g)));
      setShowEditGroupModal(false);
      setSuccess(t('groupExpenses.groupUpdatedMsg'));
      await loadBalances(updated.id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSavingGroup(false);
    }
  };

  const handleArchiveOrDeleteGroup = async () => {
    if (!balances?.group || archivingGroup) return;
    setError('');
    setSuccess('');
    setArchivingGroup(true);
    try {
      const res = await groupsApi.removeOrArchive(balances.group.id);
      setShowArchiveModal(false);
      if (res.archived) {
        setSuccess(t('groupExpenses.groupArchivedMsg'));
        await loadGroups(includeArchived, includeArchived ? balances.group.id : null);
        if (includeArchived) await loadBalances(balances.group.id);
      } else {
        setSuccess(t('groupExpenses.groupDeletedMsg'));
        await loadGroups(includeArchived, null);
      }
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setArchivingGroup(false);
    }
  };

  const handleRestoreGroup = async () => {
    if (!balances?.group || restoringGroup) return;
    setError('');
    setSuccess('');
    setRestoringGroup(true);
    try {
      await groupsApi.restore(balances.group.id);
      setSuccess(t('groupExpenses.groupRestoredMsg'));
      await loadGroups(includeArchived, balances.group.id);
      await loadBalances(balances.group.id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setRestoringGroup(false);
    }
  };

  const openAddSettlementModal = (prefill = null) => {
    const members = balances?.group?.members || [];
    setEditingSettlement(null);
    setSettlementForm({
      fromMember: prefill?.fromMember || members[0] || '',
      toMember: prefill?.toMember || members[1] || members[0] || '',
      amount: prefill?.amount ? String(prefill.amount) : '',
      notes: '',
      source: prefill ? 'suggested' : 'manual',
    });
    setShowSettlementModal(true);
  };

  const openEditSettlementModal = (item) => {
    setEditingSettlement(item);
    setSettlementForm({
      fromMember: item.fromMember,
      toMember: item.toMember,
      amount: String(item.amount),
      notes: item.notes || '',
      source: item.source || 'manual',
    });
    setShowSettlementModal(true);
  };

  const handleSaveSettlement = async (e) => {
    e.preventDefault();
    if (!balances?.group || savingSettlement) return;
    setError('');
    setSuccess('');

    if (settlementForm.fromMember === settlementForm.toMember) {
      setError(t('groupExpenses.invalidSettlementSameMember'));
      return;
    }
    const amt = Number(settlementForm.amount);
    if (Number.isNaN(amt) || amt <= 0) {
      setError(t('groupExpenses.invalidSettlementAmount'));
      return;
    }

    setSavingSettlement(true);
    try {
      if (editingSettlement) {
        await groupsApi.updateSettlement(balances.group.id, editingSettlement.id, {
          fromMember: settlementForm.fromMember,
          toMember: settlementForm.toMember,
          amount: amt,
          notes: settlementForm.notes,
        });
        setSuccess(t('groupExpenses.settlementUpdatedMsg'));
      } else {
        await groupsApi.createSettlement(balances.group.id, {
          fromMember: settlementForm.fromMember,
          toMember: settlementForm.toMember,
          amount: amt,
          notes: settlementForm.notes,
          source: settlementForm.source,
        });
        setSuccess(t('groupExpenses.settlementCreatedMsg'));
      }
      setShowSettlementModal(false);
      await loadBalances(balances.group.id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setSavingSettlement(false);
    }
  };

  const handleConfirmMarkSettled = async () => {
    if (!balances?.group || !settlingTarget || markingSettled) return;
    setError('');
    setSuccess('');
    setMarkingSettled(true);
    try {
      await groupsApi.markSettled(balances.group.id, settlingTarget.id);
      setSettlingTarget(null);
      setSuccess(t('groupExpenses.settlementMarkedMsg'));
      await loadBalances(balances.group.id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setMarkingSettled(false);
    }
  };

  const handleConfirmDeleteSettlement = async () => {
    if (!balances?.group || !deletingSettlementTarget || deletingSettlement) return;
    setError('');
    setSuccess('');
    setDeletingSettlement(true);
    try {
      await groupsApi.deleteSettlement(balances.group.id, deletingSettlementTarget.id);
      setDeletingSettlementTarget(null);
      setSuccess(t('groupExpenses.settlementDeletedMsg'));
      await loadBalances(balances.group.id);
    } catch (err) {
      setError(extractErrorMessage(err));
    } finally {
      setDeletingSettlement(false);
    }
  };

  if (loading) return <Loading text={t('groupExpenses.loadingText')} />;

  const activeGroup = balances?.group || null;
  const isArchived = activeGroup?.status === 'archived';
  const currency = activeGroup?.currency || 'INR';
  const recordedSettlements = balances?.recordedSettlements || [];
  const groupExpensesList = balances?.expenses || [];
  const auditLogs = balances?.auditLogs || [];
  const hasFinancialHistory = groupExpensesList.length > 0 || recordedSettlements.length > 0;

  const originalMembers = activeGroup?.members || [];
  const removedWithBalance = originalMembers.filter((m) => {
    if (editMembers.includes(m)) return false;
    const bal = Number(balances?.balances?.[m] || 0);
    return Math.abs(bal) > 0.01;
  });

  return (
    <div>
      <h4 className="fw-bold mb-1">{t('groupExpenses.title')}</h4>
      <p className="text-muted small mb-4">{t('groupExpenses.subtitle')}</p>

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

      <Row className="g-4">
        <Col lg={4}>
          <Card className="card-modern p-3 mb-3">
            <h6 className="fw-bold mb-2">{t('groupExpenses.createGroupTitle')}</h6>
            <Form onSubmit={handleCreateGroup}>
              <Form.Group className="mb-2">
                <Form.Label className="small">{t('groupExpenses.groupNameLabel')}</Form.Label>
                <Form.Control
                  required
                  value={newGroupName}
                  onChange={(e) => setNewGroupName(e.target.value)}
                  placeholder={t('groupExpenses.groupNamePlaceholder')}
                />
              </Form.Group>
              <Form.Group className="mb-2">
                <Form.Label className="small">{t('groupExpenses.descriptionLabel')}</Form.Label>
                <Form.Control
                  value={newDescription}
                  onChange={(e) => setNewDescription(e.target.value)}
                  placeholder={t('groupExpenses.descriptionPlaceholder')}
                />
              </Form.Group>
              <Form.Group className="mb-3">
                <Form.Label className="small">{t('groupExpenses.membersLabel')}</Form.Label>
                <Form.Control
                  required
                  value={newMembers}
                  onChange={(e) => setNewMembers(e.target.value)}
                />
              </Form.Group>
              <Button type="submit" className="btn-teal w-100" size="sm" disabled={creatingGroup}>
                {creatingGroup ? t('common.saving') : t('groupExpenses.createGroupBtn')}
              </Button>
            </Form>
          </Card>

          <Card className="card-modern p-3">
            <div className="d-flex justify-content-between align-items-center mb-2">
              <h6 className="fw-bold mb-0">{t('groupExpenses.yourGroupsTitle')}</h6>
            </div>
            <Form.Check
              type="switch"
              id="show-archived-groups"
              label={t('groupExpenses.showArchived')}
              checked={includeArchived}
              onChange={(e) => setIncludeArchived(e.target.checked)}
              className="small text-muted mb-2"
            />
            {groups.length === 0 ? (
              <p className="small text-muted mb-0">{t('groupExpenses.noGroups')}</p>
            ) : (
              <ListGroup variant="flush">
                {groups.map((g) => (
                  <ListGroup.Item
                    key={g.id}
                    action
                    active={g.id === selectedGroupId}
                    onClick={() => setSelectedGroupId(g.id)}
                  >
                    <div className="d-flex justify-content-between align-items-center gap-1">
                      <span className="fw-semibold">{g.groupName}</span>
                      {g.status === 'archived' && (
                        <Badge bg="secondary">{t('groupExpenses.archivedBadge')}</Badge>
                      )}
                    </div>
                    {g.description && (
                      <div className="small opacity-75 text-truncate">{g.description}</div>
                    )}
                    <small>{g.members.join(', ')}</small>
                  </ListGroup.Item>
                ))}
              </ListGroup>
            )}
          </Card>
        </Col>

        <Col lg={8}>
          {loadingBalances ? (
            <Loading text={t('groupExpenses.loadingText')} />
          ) : balances && activeGroup ? (
            <>
              {/* Group Details Header & Owner Controls */}
              <Card className="card-modern p-3 mb-3">
                <div className="d-flex flex-wrap justify-content-between align-items-start gap-2">
                  <div>
                    <div className="d-flex align-items-center gap-2">
                      <h5 className="fw-bold mb-0">{activeGroup.groupName}</h5>
                      {isArchived && (
                        <Badge bg="secondary">{t('groupExpenses.archivedBadge')}</Badge>
                      )}
                    </div>
                    {activeGroup.description && (
                      <p className="small text-muted mb-1 mt-1">{activeGroup.description}</p>
                    )}
                    <div className="d-flex flex-wrap gap-1 mt-2">
                      {activeGroup.members.map((m) => (
                        <Badge key={m} bg="light" text="dark" className="border fw-normal">
                          {m}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <div className="d-flex flex-wrap gap-2">
                    {isArchived ? (
                      <Button
                        size="sm"
                        variant="outline-success"
                        onClick={handleRestoreGroup}
                        disabled={restoringGroup}
                        className="d-flex align-items-center gap-1"
                      >
                        <RotateCcw size={14} /> {t('groupExpenses.restoreGroupBtn')}
                      </Button>
                    ) : (
                      <>
                        <Button
                          size="sm"
                          variant="outline-primary"
                          onClick={openEditGroupModal}
                          className="d-flex align-items-center gap-1"
                        >
                          <Edit2 size={14} /> {t('groupExpenses.editGroupBtn')}
                        </Button>
                        <Button
                          size="sm"
                          variant="outline-danger"
                          onClick={() => setShowArchiveModal(true)}
                          className="d-flex align-items-center gap-1"
                        >
                          <Archive size={14} /> {t('groupExpenses.deleteArchiveBtn')}
                        </Button>
                      </>
                    )}
                  </div>
                </div>
                {isArchived && (
                  <Alert variant="warning" className="py-2 px-3 small mt-3 mb-0">
                    {t('groupExpenses.archivedBanner')}
                  </Alert>
                )}
              </Card>

              {/* Add Shared Expense */}
              {!isArchived && (
                <Card className="card-modern p-3 mb-3">
                  <h6 className="fw-bold mb-3">
                    {t('groupExpenses.addSharedTitle')} — {activeGroup.groupName}
                  </h6>
                  <Form onSubmit={handleAddGroupExpense}>
                    <Row className="g-2 mb-2">
                      <Col md={4}>
                        <Form.Control
                          required
                          placeholder={t('groupExpenses.expenseTitlePlaceholder')}
                          value={expForm.title}
                          onChange={(e) => setExpForm({ ...expForm, title: e.target.value })}
                        />
                      </Col>
                      <Col md={2}>
                        <Form.Control
                          type="number"
                          min="0.01"
                          step="0.01"
                          required
                          placeholder={t('groupExpenses.amountPlaceholder')}
                          value={expForm.amount}
                          onChange={(e) => setExpForm({ ...expForm, amount: e.target.value })}
                        />
                      </Col>
                      <Col md={3}>
                        <Form.Select
                          value={expForm.paidBy}
                          onChange={(e) => setExpForm({ ...expForm, paidBy: e.target.value })}
                        >
                          {activeGroup.members.map((m) => (
                            <option key={m} value={m}>
                              {t('groupExpenses.paidByOption', { name: m })}
                            </option>
                          ))}
                        </Form.Select>
                      </Col>
                      <Col md={3}>
                        <Form.Select
                          aria-label={t('groupExpenses.splitTypeLabel')}
                          value={expForm.splitType}
                          onChange={(e) => setExpForm({ ...expForm, splitType: e.target.value })}
                        >
                          <option value="equal">{t('groupExpenses.splitTypes.equal')}</option>
                          <option value="custom">{t('groupExpenses.splitTypes.custom')}</option>
                          <option value="percentage">{t('groupExpenses.splitTypes.percentage')}</option>
                          <option value="shares">{t('groupExpenses.splitTypes.shares')}</option>
                        </Form.Select>
                      </Col>
                    </Row>

                    {expForm.splitType !== 'equal' && (
                      <div className="p-2 border rounded bg-light mb-2">
                        <div className="small text-muted mb-2">{t('groupExpenses.customSplitHint')}</div>
                        <Row className="g-2">
                          {activeGroup.members.map((m) => (
                            <Col key={m} xs={6} sm={4}>
                              <Form.Label className="small mb-0">{m}</Form.Label>
                              <Form.Control
                                size="sm"
                                type="number"
                                min="0"
                                step="0.01"
                                required
                                value={customShares[m] ?? ''}
                                onChange={(e) =>
                                  setCustomShares((prev) => ({ ...prev, [m]: e.target.value }))
                                }
                              />
                            </Col>
                          ))}
                        </Row>
                      </div>
                    )}

                    <div className="d-flex justify-content-end">
                      <Button type="submit" className="btn-teal" size="sm" disabled={addingExpense}>
                        {addingExpense ? t('common.saving') : t('common.add')}
                      </Button>
                    </div>
                  </Form>
                </Card>
              )}

              {/* Net Balances & Suggested Who Owes Whom */}
              <Row className="g-3 mb-3">
                <Col md={5}>
                  <Card className="card-modern p-3 h-100">
                    <div className="d-flex justify-content-between align-items-center mb-2">
                      <h6 className="fw-bold mb-0">{t('groupExpenses.netBalancesTitle')}</h6>
                      {balances.balanceCheck?.isZeroSum && (
                        <Badge bg="light" text="dark" className="border fw-normal" style={{ fontSize: '0.68rem' }}>
                          {t('groupExpenses.balanceZeroOk')}
                        </Badge>
                      )}
                    </div>
                    {Object.entries(balances.balances).map(([member, val]) => (
                      <div key={member} className="d-flex justify-content-between py-1 border-bottom small">
                        <span>{member}</span>
                        <Badge bg={val > 0 ? 'success' : val < 0 ? 'danger' : 'secondary'}>
                          {val > 0 ? `+${formatNumber(val, language)}` : formatNumber(val, language)}
                        </Badge>
                      </div>
                    ))}
                  </Card>
                </Col>

                <Col md={7}>
                  <Card className="card-modern p-3 h-100">
                    <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-1">
                      <h6 className="fw-bold mb-0">{t('groupExpenses.whoOwesWhomTitle')}</h6>
                      {!isArchived && (
                        <Button
                          size="sm"
                          variant="outline-primary"
                          onClick={() => openAddSettlementModal(null)}
                          className="py-0 px-2 d-flex align-items-center gap-1"
                        >
                          <Plus size={13} /> {t('groupExpenses.addSettlementBtn')}
                        </Button>
                      )}
                    </div>
                    <small className="text-muted d-block mb-2">{t('groupExpenses.suggestedSubtitle')}</small>

                    {balances.settlements.length === 0 ? (
                      <p className="small text-muted mb-0">{t('groupExpenses.allSettledUp')}</p>
                    ) : (
                      balances.settlements.map((s, idx) => (
                        <Alert
                          key={idx}
                          variant="light"
                          className="border py-2 px-3 small mb-2 d-flex flex-wrap justify-content-between align-items-center gap-2"
                        >
                          <div>
                            <strong>{s.fromMember}</strong> {t('groupExpenses.owesText')}{' '}
                            <strong>{s.toMember}</strong>{' '}
                            <Badge bg="primary">
                              {currency} {formatNumber(s.amount, language)}
                            </Badge>
                          </div>
                          {!isArchived && (
                            <Button
                              size="sm"
                              variant="outline-success"
                              className="py-0 px-2"
                              onClick={() => openAddSettlementModal(s)}
                            >
                              {t('groupExpenses.recordAsSettlement')}
                            </Button>
                          )}
                        </Alert>
                      ))
                    )}
                  </Card>
                </Col>
              </Row>

              {/* Recorded Settlements (Pending & Settled) */}
              <Card className="card-modern p-3 mb-3">
                <div className="d-flex flex-wrap justify-content-between align-items-center gap-2 mb-3">
                  <h6 className="fw-bold mb-0">{t('groupExpenses.recordedSettlementsTitle')}</h6>
                  {!isArchived && (
                    <Button
                      size="sm"
                      className="btn-teal d-flex align-items-center gap-1"
                      onClick={() => openAddSettlementModal(null)}
                    >
                      <Plus size={14} /> {t('groupExpenses.addSettlementBtn')}
                    </Button>
                  )}
                </div>

                {recordedSettlements.length === 0 ? (
                  <p className="small text-muted mb-0">{t('groupExpenses.noRecordedSettlements')}</p>
                ) : (
                  <div className="d-flex flex-column gap-2">
                    {recordedSettlements.map((item) => {
                      const settled = (item.status || '').toLowerCase() === 'settled';
                      return (
                        <Card key={item.id} className="border p-3">
                          <div className="d-flex flex-wrap justify-content-between align-items-start gap-2">
                            <div>
                              <div className="d-flex flex-wrap align-items-center gap-2 mb-1">
                                <span className="fw-semibold">
                                  {item.fromMember} → {item.toMember}
                                </span>
                                <Badge bg="primary">
                                  {currency} {formatNumber(item.amount, language)}
                                </Badge>
                                <Badge bg={settled ? 'success' : 'warning'} text={settled ? 'light' : 'dark'}>
                                  {settled
                                    ? t('groupExpenses.statusSettled')
                                    : t('groupExpenses.statusPending')}
                                </Badge>
                              </div>
                              <div className="small text-muted">
                                {t('groupExpenses.createdOn')}{' '}
                                {formatLocalizedDate(item.createdAt, language)}
                                {settled && item.settledAt && (
                                  <>
                                    {' '}• {t('groupExpenses.settledOn')}{' '}
                                    {formatLocalizedDate(item.settledAt, language)}
                                  </>
                                )}
                                {settled && item.settledByLabel && (
                                  <>
                                    {' '}• {t('groupExpenses.confirmedBy')} {item.settledByLabel}
                                  </>
                                )}
                              </div>
                              {item.notes && (
                                <div className="small text-secondary mt-1">
                                  <strong>{t('groupExpenses.notesPrefix')}</strong> {item.notes}
                                </div>
                              )}
                            </div>

                            {!settled && !isArchived && (
                              <div className="d-flex flex-wrap gap-1">
                                <Button
                                  size="sm"
                                  variant="outline-success"
                                  className="d-flex align-items-center gap-1"
                                  onClick={() => setSettlingTarget(item)}
                                >
                                  <CheckCircle2 size={13} /> {t('groupExpenses.markSettledBtn')}
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline-secondary"
                                  className="d-flex align-items-center gap-1"
                                  onClick={() => openEditSettlementModal(item)}
                                >
                                  <Edit2 size={13} /> {t('groupExpenses.editSettlementBtn')}
                                </Button>
                                <Button
                                  size="sm"
                                  variant="outline-danger"
                                  className="d-flex align-items-center gap-1"
                                  onClick={() => setDeletingSettlementTarget(item)}
                                >
                                  <Trash2 size={13} /> {t('groupExpenses.deleteSettlementBtn')}
                                </Button>
                              </div>
                            )}
                          </div>
                        </Card>
                      );
                    })}
                  </div>
                )}
              </Card>

              {/* Original Group Expenses & Audit History */}
              <Row className="g-3">
                <Col md={6}>
                  <Card className="card-modern p-3 h-100">
                    <h6 className="fw-bold mb-2">
                      {t('groupExpenses.expenseHistoryTitle', {
                        count: formatNumber(groupExpensesList.length, language),
                      })}
                    </h6>
                    {groupExpensesList.length === 0 ? (
                      <p className="small text-muted mb-0">{t('groupExpenses.noGroupExpenses')}</p>
                    ) : (
                      <div style={{ maxHeight: '260px', overflowY: 'auto' }}>
                        {groupExpensesList.map((exp) => (
                          <div key={exp.id} className="py-2 border-bottom small d-flex justify-content-between gap-2">
                            <div>
                              <div className="fw-semibold">{exp.title}</div>
                              <div className="text-muted">
                                {formatLocalizedDate(exp.date, language)} •{' '}
                                {t('groupExpenses.paidByOption', { name: exp.paidBy })} (
                                {t(`groupExpenses.splitTypes.${exp.splitType || 'equal'}`, {
                                  defaultValue: exp.splitType,
                                })}
                                )
                              </div>
                            </div>
                            <strong className="text-nowrap">
                              {currency} {formatNumber(exp.amount, language)}
                            </strong>
                          </div>
                        ))}
                      </div>
                    )}
                  </Card>
                </Col>

                <Col md={6}>
                  <Card className="card-modern p-3 h-100">
                    <h6 className="fw-bold mb-2 d-flex align-items-center gap-1">
                      <History size={16} />
                      {t('groupExpenses.auditHistoryTitle', {
                        count: formatNumber(auditLogs.length, language),
                      })}
                    </h6>
                    {auditLogs.length === 0 ? (
                      <p className="small text-muted mb-0">{t('groupExpenses.noAuditLogs')}</p>
                    ) : (
                      <div style={{ maxHeight: '260px', overflowY: 'auto' }}>
                        {auditLogs.map((log) => (
                          <div key={log.id} className="py-2 border-bottom small">
                            <div className="d-flex justify-content-between align-items-center">
                              <Badge bg="secondary">{log.action}</Badge>
                              <span className="text-muted" style={{ fontSize: '0.72rem' }}>
                                {formatLocalizedDate(log.timestamp, language)}
                              </span>
                            </div>
                            <div className="text-muted mt-1" style={{ fontSize: '0.78rem' }}>
                              {log.actorLabel}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </Card>
                </Col>
              </Row>
            </>
          ) : (
            <Alert variant="info">{t('groupExpenses.selectOrCreateGroup')}</Alert>
          )}
        </Col>
      </Row>

      {/* Edit Group Modal */}
      <Modal show={showEditGroupModal} onHide={() => setShowEditGroupModal(false)} centered size="lg">
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold">{t('groupExpenses.editGroupModalTitle')}</Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSaveGroupChanges}>
          <Modal.Body>
            <Row className="g-3 mb-3">
              <Col md={6}>
                <Form.Label className="small fw-semibold">{t('groupExpenses.groupNameLabel')}</Form.Label>
                <Form.Control
                  required
                  value={editGroupName}
                  onChange={(e) => setEditGroupName(e.target.value)}
                />
              </Col>
              <Col md={6}>
                <Form.Label className="small fw-semibold">{t('groupExpenses.descriptionLabel')}</Form.Label>
                <Form.Control
                  value={editGroupDesc}
                  onChange={(e) => setEditGroupDesc(e.target.value)}
                  placeholder={t('groupExpenses.descriptionPlaceholder')}
                />
              </Col>
            </Row>

            <Form.Label className="small fw-semibold">{t('groupExpenses.currentMembersLabel')}</Form.Label>
            <div className="d-flex flex-wrap gap-2 mb-3">
              {editMembers.map((m) => (
                <Badge
                  key={m}
                  bg="light"
                  text="dark"
                  className="border d-inline-flex align-items-center gap-2 py-1 px-2"
                >
                  <span>{m}</span>
                  <button
                    type="button"
                    className="btn btn-sm btn-link text-danger p-0 text-decoration-none"
                    onClick={() => handleRemoveEditMember(m)}
                  >
                    {t('groupExpenses.removeMemberBtn')}
                  </button>
                </Badge>
              ))}
            </div>

            <div className="d-flex gap-2 mb-3">
              <Form.Control
                size="sm"
                placeholder={t('groupExpenses.addMemberPlaceholder')}
                value={newMemberInput}
                onChange={(e) => setNewMemberInput(e.target.value)}
              />
              <Button
                type="button"
                size="sm"
                variant="outline-primary"
                onClick={handleAddEditMember}
                className="d-flex align-items-center gap-1 text-nowrap"
              >
                <UserPlus size={14} /> {t('groupExpenses.addMemberBtn')}
              </Button>
            </div>

            {removedWithBalance.map((rm) => {
              const bal = Number(balances?.balances?.[rm] || 0);
              return (
                <Alert key={rm} variant="warning" className="small py-2">
                  <div className="mb-1">
                    {t('groupExpenses.unresolvedTransferPrompt', {
                      member: rm,
                      balance: `${currency} ${formatNumber(bal, language)}`,
                    })}
                  </div>
                  <Form.Select
                    size="sm"
                    required
                    value={transferTargets[rm] || ''}
                    onChange={(e) =>
                      setTransferTargets((prev) => ({ ...prev, [rm]: e.target.value }))
                    }
                  >
                    <option value="">{t('groupExpenses.selectTransferTarget')}</option>
                    {editMembers.map((target) => (
                      <option key={target} value={target}>
                        {target}
                      </option>
                    ))}
                  </Form.Select>
                </Alert>
              );
            })}
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" size="sm" onClick={() => setShowEditGroupModal(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" className="btn-teal" size="sm" disabled={savingGroup}>
              {savingGroup ? (
                <>
                  <Spinner size="sm" animation="border" className="me-1" /> {t('common.saving')}
                </>
              ) : (
                t('groupExpenses.saveGroupBtn')
              )}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Archive or Delete Group Confirmation Modal */}
      <Modal show={showArchiveModal} onHide={() => setShowArchiveModal(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold">{t('groupExpenses.archiveModalTitle')}</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          <Alert variant={hasFinancialHistory ? 'warning' : 'danger'} className="small mb-0">
            {hasFinancialHistory
              ? t('groupExpenses.archiveExplainHasHistory')
              : t('groupExpenses.deleteExplainEmpty')}
          </Alert>
        </Modal.Body>
        <Modal.Footer>
          <Button variant="secondary" size="sm" onClick={() => setShowArchiveModal(false)}>
            {t('common.cancel')}
          </Button>
          <Button
            variant={hasFinancialHistory ? 'warning' : 'danger'}
            size="sm"
            disabled={archivingGroup}
            onClick={handleArchiveOrDeleteGroup}
          >
            {archivingGroup
              ? t('common.saving')
              : hasFinancialHistory
                ? t('groupExpenses.confirmArchiveBtn')
                : t('groupExpenses.confirmDeleteEmptyBtn')}
          </Button>
        </Modal.Footer>
      </Modal>

      {/* Add / Edit Settlement Modal */}
      <Modal show={showSettlementModal} onHide={() => setShowSettlementModal(false)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold">
            {editingSettlement
              ? t('groupExpenses.settlementModalEditTitle')
              : t('groupExpenses.settlementModalAddTitle')}
          </Modal.Title>
        </Modal.Header>
        <Form onSubmit={handleSaveSettlement}>
          <Modal.Body>
            <Form.Group className="mb-3">
              <Form.Label className="small">{t('groupExpenses.payerLabel')}</Form.Label>
              <Form.Select
                required
                value={settlementForm.fromMember}
                onChange={(e) =>
                  setSettlementForm({ ...settlementForm, fromMember: e.target.value })
                }
              >
                {(activeGroup?.members || []).map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </Form.Select>
            </Form.Group>

            <Form.Group className="mb-3">
              <Form.Label className="small">{t('groupExpenses.receiverLabel')}</Form.Label>
              <Form.Select
                required
                value={settlementForm.toMember}
                onChange={(e) =>
                  setSettlementForm({ ...settlementForm, toMember: e.target.value })
                }
              >
                {(activeGroup?.members || []).map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </Form.Select>
            </Form.Group>

            <Form.Group className="mb-3">
              <Form.Label className="small">
                {t('groupExpenses.settlementAmountLabel', { currency })}
              </Form.Label>
              <Form.Control
                type="number"
                min="0.01"
                step="0.01"
                required
                value={settlementForm.amount}
                onChange={(e) =>
                  setSettlementForm({ ...settlementForm, amount: e.target.value })
                }
              />
            </Form.Group>

            <Form.Group>
              <Form.Label className="small">{t('groupExpenses.settlementNotesLabel')}</Form.Label>
              <Form.Control
                as="textarea"
                rows={2}
                value={settlementForm.notes}
                onChange={(e) =>
                  setSettlementForm({ ...settlementForm, notes: e.target.value })
                }
                placeholder={t('groupExpenses.settlementNotesPlaceholder')}
              />
            </Form.Group>
          </Modal.Body>
          <Modal.Footer>
            <Button variant="secondary" size="sm" onClick={() => setShowSettlementModal(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" className="btn-teal" size="sm" disabled={savingSettlement}>
              {savingSettlement ? t('common.saving') : t('groupExpenses.saveSettlementBtn')}
            </Button>
          </Modal.Footer>
        </Form>
      </Modal>

      {/* Mark Settled Confirmation Modal */}
      <Modal show={Boolean(settlingTarget)} onHide={() => setSettlingTarget(null)} centered>
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold">{t('groupExpenses.markSettledModalTitle')}</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          {settlingTarget && (
            <>
              <p className="small mb-2">
                {t('groupExpenses.markSettledModalBody', {
                  from: settlingTarget.fromMember,
                  to: settlingTarget.toMember,
                  currency,
                  amount: formatNumber(settlingTarget.amount, language),
                })}
              </p>
              <Alert variant="info" className="small mb-0">
                {t('groupExpenses.markSettledDisclaimer')}
              </Alert>
            </>
          )}
        </Modal.Body>
        <Modal.Footer>
          <Button variant="secondary" size="sm" onClick={() => setSettlingTarget(null)}>
            {t('common.cancel')}
          </Button>
          <Button
            variant="success"
            size="sm"
            disabled={markingSettled}
            onClick={handleConfirmMarkSettled}
          >
            {markingSettled ? t('common.saving') : t('groupExpenses.confirmMarkSettledBtn')}
          </Button>
        </Modal.Footer>
      </Modal>

      {/* Delete Pending Settlement Confirmation Modal */}
      <Modal
        show={Boolean(deletingSettlementTarget)}
        onHide={() => setDeletingSettlementTarget(null)}
        centered
      >
        <Modal.Header closeButton>
          <Modal.Title className="h6 fw-bold text-danger">
            {t('groupExpenses.deleteSettlementModalTitle')}
          </Modal.Title>
        </Modal.Header>
        <Modal.Body>
          {deletingSettlementTarget && (
            <>
              <p className="small mb-2">
                {t('groupExpenses.deleteSettlementModalBody', {
                  from: deletingSettlementTarget.fromMember,
                  to: deletingSettlementTarget.toMember,
                  currency,
                  amount: formatNumber(deletingSettlementTarget.amount, language),
                })}
              </p>
              <Alert variant="warning" className="small mb-0">
                {t('groupExpenses.deleteSettlementPreservesNote')}
              </Alert>
            </>
          )}
        </Modal.Body>
        <Modal.Footer>
          <Button variant="secondary" size="sm" onClick={() => setDeletingSettlementTarget(null)}>
            {t('common.cancel')}
          </Button>
          <Button
            variant="danger"
            size="sm"
            disabled={deletingSettlement}
            onClick={handleConfirmDeleteSettlement}
          >
            {deletingSettlement ? t('common.saving') : t('groupExpenses.confirmDeleteSettlementBtn')}
          </Button>
        </Modal.Footer>
      </Modal>
    </div>
  );
}
