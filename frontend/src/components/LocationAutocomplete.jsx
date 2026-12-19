import React, { useEffect, useRef, useState } from 'react';
import { Form, ListGroup, Spinner } from 'react-bootstrap';
import { AlertCircle, CheckCircle2, MapPin } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { extractErrorMessage, locationsApi } from '../services/api';

const SEARCH_CACHE = new Map();
const CACHE_TTL_MS = 10 * 60 * 1000;
const MAX_CACHE_ENTRIES = 60;
const DEBOUNCE_MS = 400;

function getCachedResults(queryKey) {
  const entry = SEARCH_CACHE.get(queryKey);
  if (!entry) return null;
  if (Date.now() > entry.expiresAt) {
    SEARCH_CACHE.delete(queryKey);
    return null;
  }
  return entry.results;
}

function setCachedResults(queryKey, results) {
  if (SEARCH_CACHE.size >= MAX_CACHE_ENTRIES) {
    const firstKey = SEARCH_CACHE.keys().next().value;
    if (firstKey !== undefined) SEARCH_CACHE.delete(firstKey);
  }
  SEARCH_CACHE.set(queryKey, { results, expiresAt: Date.now() + CACHE_TTL_MS });
}

export default function LocationAutocomplete({
  id,
  name,
  value = '',
  onChange,
  selectedLocation = null,
  onSelectLocation,
  placeholder = '',
  required = false,
  limit = 7,
  isInvalid = false,
  showVerifiedBadge = false,
}) {
  const { t } = useTranslation();
  const [suggestions, setSuggestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [activeIndex, setActiveIndex] = useState(-1);
  const [searchedQuery, setSearchedQuery] = useState('');

  const timerRef = useRef(null);
  const abortRef = useRef(null);
  const requestSeqRef = useRef(0);
  const wrapperRef = useRef(null);
  const itemRefs = useRef([]);

  useEffect(() => {
    const handleOutside = (e) => {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target)) {
        setOpen(false);
        setActiveIndex(-1);
      }
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('touchstart', handleOutside);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('touchstart', handleOutside);
    };
  }, []);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
      if (abortRef.current) abortRef.current.abort();
    };
  }, []);

  useEffect(() => {
    if (activeIndex >= 0 && itemRefs.current[activeIndex]) {
      itemRefs.current[activeIndex].scrollIntoView({ block: 'nearest' });
    }
  }, [activeIndex]);

  const handleSelect = (item) => {
    onChange(item.name);
    if (onSelectLocation) {
      onSelectLocation(item);
    }
    setSuggestions([]);
    setOpen(false);
    setActiveIndex(-1);
    setError('');
    setLoading(false);
  };

  const handleInputChange = (e) => {
    const val = e.target.value;
    onChange(val);
    if (onSelectLocation && selectedLocation) {
      onSelectLocation(null);
    }

    if (timerRef.current) clearTimeout(timerRef.current);
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }

    setError('');
    setActiveIndex(-1);

    const trimmed = val.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      setLoading(false);
      setOpen(false);
      setSearchedQuery('');
      return;
    }

    const cacheKey = `${trimmed.toLowerCase()}:${limit}`;
    const cached = getCachedResults(cacheKey);
    if (cached !== null) {
      setSuggestions(cached);
      setSearchedQuery(trimmed);
      setLoading(false);
      setOpen(true);
      return;
    }

    setLoading(true);
    setOpen(true);

    timerRef.current = setTimeout(async () => {
      const seq = ++requestSeqRef.current;
      const controller = new AbortController();
      abortRef.current = controller;
      try {
        const res = await locationsApi.search(trimmed, limit, controller.signal);
        if (controller.signal.aborted || seq !== requestSeqRef.current) return;
        const list = Array.isArray(res?.results) ? res.results : [];
        setCachedResults(cacheKey, list);
        setSuggestions(list);
        setSearchedQuery(trimmed);
        setOpen(true);
        setActiveIndex(-1);
      } catch (err) {
        if (
          err?.name === 'CanceledError' ||
          err?.code === 'ERR_CANCELED' ||
          controller.signal.aborted ||
          seq !== requestSeqRef.current
        ) {
          return;
        }
        setSuggestions([]);
        setError(extractErrorMessage(err) || t('locations.searchError'));
        setOpen(true);
      } finally {
        if (!controller.signal.aborted && seq === requestSeqRef.current) {
          setLoading(false);
        }
      }
    }, DEBOUNCE_MS);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Escape') {
      setOpen(false);
      setActiveIndex(-1);
      return;
    }

    if (e.key === 'ArrowDown') {
      if (suggestions.length === 0) return;
      e.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(0);
      } else {
        setActiveIndex((prev) => (prev + 1) % suggestions.length);
      }
      return;
    }

    if (e.key === 'ArrowUp') {
      if (suggestions.length === 0) return;
      e.preventDefault();
      if (!open) {
        setOpen(true);
        setActiveIndex(suggestions.length - 1);
      } else {
        setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
      }
      return;
    }

    if (e.key === 'Enter' && open && activeIndex >= 0 && suggestions[activeIndex]) {
      e.preventDefault();
      handleSelect(suggestions[activeIndex]);
    }
  };

  const isSelectedValid =
    selectedLocation &&
    selectedLocation.lat !== undefined &&
    selectedLocation.lat !== null &&
    selectedLocation.lon !== undefined &&
    selectedLocation.lon !== null;

  return (
    <div ref={wrapperRef} className="position-relative">
      <Form.Control
        id={id}
        name={name}
        required={required}
        value={value}
        onChange={handleInputChange}
        onKeyDown={handleKeyDown}
        onFocus={() => {
          if (suggestions.length > 0 || loading || error || searchedQuery.length >= 2) {
            setOpen(true);
          }
        }}
        placeholder={placeholder}
        autoComplete="off"
        isInvalid={isInvalid}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
      />

      {showVerifiedBadge && isSelectedValid && (
        <div className="small text-success mt-1 d-flex align-items-center gap-1">
          <CheckCircle2 size={13} className="flex-shrink-0" />
          <span className="text-truncate">
            {selectedLocation.formattedAddress || selectedLocation.name}
          </span>
        </div>
      )}

      {open && (
        <ListGroup
          role="listbox"
          className="position-absolute top-100 start-0 w-100 mt-1 shadow-lg"
          style={{ zIndex: 1080, maxHeight: '280px', overflowY: 'auto' }}
        >
          {loading && (
            <ListGroup.Item className="py-2 px-3 small text-muted d-flex align-items-center gap-2">
              <Spinner size="sm" animation="border" />
              <span>{t('locations.searching')}</span>
            </ListGroup.Item>
          )}

          {!loading && error && (
            <ListGroup.Item className="py-2 px-3 small text-danger d-flex align-items-center gap-2">
              <AlertCircle size={14} className="flex-shrink-0" />
              <span>{error}</span>
            </ListGroup.Item>
          )}

          {!loading && !error && suggestions.length === 0 && searchedQuery.length >= 2 && (
            <ListGroup.Item className="py-2 px-3 small text-muted">
              {t('locations.noResults')}
            </ListGroup.Item>
          )}

          {!loading &&
            !error &&
            suggestions.map((item, idx) => {
              const isActive = idx === activeIndex;
              const subParts = [item.city, item.state, item.country].filter(
                (p) => p && p.toLowerCase() !== (item.name || '').toLowerCase()
              );
              const subText = subParts.join(', ') || item.formattedAddress || item.displayName;
              return (
                <ListGroup.Item
                  key={`${item.locationId || item.name}-${idx}`}
                  ref={(el) => {
                    itemRefs.current[idx] = el;
                  }}
                  role="option"
                  aria-selected={isActive}
                  action
                  active={isActive}
                  type="button"
                  className="py-2 px-3 small d-flex align-items-start gap-2"
                  onMouseDown={(e) => {
                    e.preventDefault();
                    handleSelect(item);
                  }}
                >
                  <MapPin
                    size={16}
                    className={`flex-shrink-0 mt-1 ${isActive ? 'text-white' : 'text-primary'}`}
                  />
                  <div className="flex-grow-1 min-w-0">
                    <div className="d-flex align-items-center justify-content-between gap-2">
                      <span className="fw-semibold text-truncate">{item.name}</span>
                      {item.placeType && (
                        <span
                          className={`badge ${
                            isActive ? 'bg-light text-dark' : 'bg-light text-secondary border'
                          } text-capitalize`}
                          style={{ fontSize: '0.68rem' }}
                        >
                          {item.placeType}
                        </span>
                      )}
                    </div>
                    {subText && (
                      <div
                        className={`text-truncate ${isActive ? 'text-white-50' : 'text-muted'}`}
                        style={{ fontSize: '0.76rem' }}
                      >
                        {subText}
                      </div>
                    )}
                  </div>
                </ListGroup.Item>
              );
            })}
        </ListGroup>
      )}
    </div>
  );
}
