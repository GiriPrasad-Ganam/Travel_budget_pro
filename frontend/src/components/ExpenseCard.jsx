import React from 'react';
import { Badge, Button, Card } from 'react-bootstrap';
import { Edit2, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../context/ThemeContext';
import { formatLocalizedDate, formatNumber } from '../utils/formatters';

export default function ExpenseCard({ expense, currency = 'INR', onEdit, onDelete }) {
  const { t } = useTranslation();
  const { language } = useTheme();

  const catLabel = t(`categories.${expense.category}`, { defaultValue: expense.category });
  const payLabel = expense.paymentMethod
    ? t(`paymentMethods.${expense.paymentMethod}`, { defaultValue: expense.paymentMethod })
    : '';

  return (
    <Card className="card-modern mb-2">
      <Card.Body className="py-2 px-3 d-flex flex-wrap justify-content-between align-items-center gap-2">
        <div>
          <div className="fw-semibold">{expense.title}</div>
          <div className="small text-muted">
            <Badge bg="light" text="dark" className="border me-2">
              {catLabel}
            </Badge>
            <span>{formatLocalizedDate(expense.date, language)}</span>
            {payLabel ? ` • ${payLabel}` : ''}
            {expense.paidBy ? ` • ${t('expenses.paidByPrefix')} ${expense.paidBy}` : ''}
          </div>
        </div>
        <div className="d-flex align-items-center gap-2">
          <strong>
            {currency} {formatNumber(expense.amount || 0, language)}
          </strong>
          {onEdit && (
            <Button
              variant="outline-secondary"
              size="sm"
              onClick={() => onEdit(expense)}
              aria-label={t('common.edit')}
            >
              <Edit2 size={14} />
            </Button>
          )}
          {onDelete && (
            <Button
              variant="outline-danger"
              size="sm"
              onClick={() => onDelete(expense.id)}
              aria-label={t('common.delete')}
            >
              <Trash2 size={14} />
            </Button>
          )}
        </div>
      </Card.Body>
    </Card>
  );
}
