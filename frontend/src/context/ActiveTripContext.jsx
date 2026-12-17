import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { useAuth } from './AuthContext';
import { tripsApi } from '../services/api';

const ActiveTripContext = createContext(null);

function storageKeyFor(uid) {
  return uid ? `tb_active_trip_${uid}` : null;
}

function pickDefaultTrip(list = []) {
  if (!list.length) return null;
  const ongoing = list.find((tr) => tr.status === 'Ongoing');
  if (ongoing) return ongoing;
  const upcoming = list.find((tr) => tr.status === 'Upcoming');
  if (upcoming) return upcoming;
  return list[0];
}

export function ActiveTripProvider({ children }) {
  const { user } = useAuth();
  const [trips, setTrips] = useState([]);
  const [activeTripId, setActiveTripIdState] = useState('');
  const [loadingTrips, setLoadingTrips] = useState(false);

  const setActiveTripId = useCallback(
    (tripId) => {
      const next = tripId || '';
      setActiveTripIdState(next);
      const key = storageKeyFor(user?.uid);
      if (key) {
        try {
          if (next) localStorage.setItem(key, next);
          else localStorage.removeItem(key);
        } catch {
          // ignore storage errors
        }
      }
    },
    [user?.uid]
  );

  const refreshTrips = useCallback(
    async (preferredTripId = null) => {
      if (!user) {
        setTrips([]);
        setActiveTripIdState('');
        return [];
      }
      setLoadingTrips(true);
      try {
        const list = await tripsApi.list();
        setTrips(list);

        const key = storageKeyFor(user.uid);
        let storedId = '';
        if (key) {
          try {
            storedId = localStorage.getItem(key) || '';
          } catch {
            storedId = '';
          }
        }

        const chosen =
          (preferredTripId && list.find((tr) => tr.id === preferredTripId)) ||
          (storedId && list.find((tr) => tr.id === storedId)) ||
          pickDefaultTrip(list);

        const nextId = chosen?.id || '';
        setActiveTripIdState(nextId);
        if (key) {
          try {
            if (nextId) localStorage.setItem(key, nextId);
            else localStorage.removeItem(key);
          } catch {
            // ignore
          }
        }
        return list;
      } catch {
        return [];
      } finally {
        setLoadingTrips(false);
      }
    },
    [user?.uid]
  );

  useEffect(() => {
    if (!user) {
      setTrips([]);
      setActiveTripIdState('');
      return;
    }
    refreshTrips();
  }, [user?.uid, refreshTrips]);

  const activeTrip = useMemo(
    () => trips.find((tr) => tr.id === activeTripId) || null,
    [trips, activeTripId]
  );

  const value = useMemo(
    () => ({
      trips,
      activeTrip,
      activeTripId,
      loadingTrips,
      setActiveTripId,
      refreshTrips,
    }),
    [trips, activeTrip, activeTripId, loadingTrips, setActiveTripId, refreshTrips]
  );

  return <ActiveTripContext.Provider value={value}>{children}</ActiveTripContext.Provider>;
}

export function useActiveTrip() {
  const ctx = useContext(ActiveTripContext);
  if (!ctx) throw new Error('useActiveTrip must be used within ActiveTripProvider');
  return ctx;
}
