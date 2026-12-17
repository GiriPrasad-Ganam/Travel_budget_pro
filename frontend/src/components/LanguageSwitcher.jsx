import React from 'react';
import { Form } from 'react-bootstrap';
import { Globe } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useTheme } from '../context/ThemeContext';

export default function LanguageSwitcher({ size = 'sm', className = '' }) {
  const { t } = useTranslation();
  const { language, updatePreferences } = useTheme();

  const handleChange = async (e) => {
    const nextLang = e.target.value;
    try {
      await updatePreferences({ language: nextLang });
    } catch {
      // Local language state + localStorage are still updated even if remote sync fails
    }
  };

  return (
    <div className={`d-inline-flex align-items-center gap-1 ${className}`}>
      <Globe size={15} className="text-muted flex-shrink-0" aria-hidden="true" />
      <Form.Select
        size={size}
        value={language}
        onChange={handleChange}
        aria-label={t('nav.language')}
        style={{ width: 'auto', minWidth: '125px' }}
      >
        <option value="en">{t('languages.en')}</option>
        <option value="te">{t('languages.te')}</option>
        <option value="hi">{t('languages.hi')}</option>
      </Form.Select>
    </div>
  );
}
