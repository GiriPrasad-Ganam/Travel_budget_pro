import React, { createContext, useContext, useEffect, useState } from 'react';
import { isFirebaseConfigured } from '../config/firebase';
import {
  loginUser,
  logoutUser,
  registerUser,
  resetPassword,
  subscribeToAuthChanges,
} from '../services/firebaseAuth';
import { authApi } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = async (firebaseUser) => {
    if (!firebaseUser) {
      setProfile(null);
      return;
    }
    try {
      const data = await authApi.getMe();
      setProfile(data);
    } catch {
      setProfile({
        uid: firebaseUser.uid,
        email: firebaseUser.email,
        displayName: firebaseUser.displayName || 'Traveler',
        plan: 'Basic',
        preferredCurrency: 'INR',
      });
    }
  };

  useEffect(() => {
    const unsub = subscribeToAuthChanges(async (firebaseUser) => {
      setUser(firebaseUser);
      await loadProfile(firebaseUser);
      setLoading(false);
    });
    return () => unsub();
  }, []);

  const value = {
    user,
    profile,
    loading,
    isFirebaseConfigured,
    refreshProfile: () => loadProfile(user),
    login: loginUser,
    register: registerUser,
    logout: logoutUser,
    resetPassword,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
