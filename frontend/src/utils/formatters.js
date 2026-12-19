export function getLocaleFromLanguage(lang) {
  if (lang === 'te') return 'te-IN';
  if (lang === 'hi') return 'hi-IN';
  return 'en-US';
}

export function formatNumber(value, lang = 'en', options = {}) {
  const num = Number(value);
  if (Number.isNaN(num)) return String(value ?? '');
  try {
    return new Intl.NumberFormat(getLocaleFromLanguage(lang), options).format(num);
  } catch {
    return num.toLocaleString();
  }
}

export function formatCurrencyValue(amount, currency = 'INR', lang = 'en') {
  const num = Number(amount || 0);
  return `${currency} ${formatNumber(num, lang)}`;
}

export function formatLocalizedDate(dateInput, lang = 'en', options = { year: 'numeric', month: 'short', day: 'numeric' }) {
  if (!dateInput) return '';
  try {
    let dateObj;
    if (typeof dateInput === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateInput.trim())) {
      const [y, m, d] = dateInput.trim().split('-').map(Number);
      dateObj = new Date(y, m - 1, d);
    } else {
      dateObj = new Date(dateInput);
    }
    if (Number.isNaN(dateObj.getTime())) return String(dateInput);
    return new Intl.DateTimeFormat(getLocaleFromLanguage(lang), options).format(dateObj);
  } catch {
    return String(dateInput);
  }
}

export function formatLocalizedTime(dateInput, lang = 'en') {
  if (!dateInput) return '';
  try {
    const d = new Date(dateInput);
    if (Number.isNaN(d.getTime())) return '';
    return new Intl.DateTimeFormat(getLocaleFromLanguage(lang), {
      hour: '2-digit',
      minute: '2-digit',
    }).format(d);
  } catch {
    return '';
  }
}

export function getLocalIsoDate(dateObj = new Date()) {
  const year = dateObj.getFullYear();
  const month = String(dateObj.getMonth() + 1).padStart(2, '0');
  const day = String(dateObj.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}
