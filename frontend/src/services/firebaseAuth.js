import {
  EmailAuthProvider,
  confirmPasswordReset,
  createUserWithEmailAndPassword,
  deleteUser,
  onAuthStateChanged,
  reauthenticateWithCredential,
  sendPasswordResetEmail,
  signInWithEmailAndPassword,
  signOut,
  updatePassword,
  updateProfile,
  verifyPasswordResetCode,
} from 'firebase/auth';
import { auth, isFirebaseConfigured } from '../config/firebase';

function ensureAuth() {
  if (!isFirebaseConfigured || !auth) {
    throw new Error(
      'Firebase is not configured. Copy frontend/.env.example to frontend/.env and add your Firebase Web SDK keys.'
    );
  }
  return auth;
}

export async function registerUser(email, password, displayName) {
  const firebaseAuth = ensureAuth();
  const cleanEmail = String(email || '').trim();
  const cred = await createUserWithEmailAndPassword(firebaseAuth, cleanEmail, password);
  if (displayName && String(displayName).trim()) {
    await updateProfile(cred.user, { displayName: String(displayName).trim() });
  }
  return cred.user;
}

export async function loginUser(email, password) {
  const firebaseAuth = ensureAuth();
  const cleanEmail = String(email || '').trim();
  const cred = await signInWithEmailAndPassword(firebaseAuth, cleanEmail, password);
  return cred.user;
}

export async function logoutUser() {
  if (!auth) return;
  await signOut(auth);
}

export async function resetPassword(email) {
  const firebaseAuth = ensureAuth();
  const cleanEmail = String(email || '').trim();
  const actionCodeSettings = {
    url: `${window.location.origin}/reset-password`,
    handleCodeInApp: true,
  };
  try {
    await sendPasswordResetEmail(firebaseAuth, cleanEmail, actionCodeSettings);
  } catch (err) {
    // Do not reveal whether an email address is registered
    if (err?.code === 'auth/user-not-found') {
      return;
    }
    if (
      err?.code === 'auth/unauthorized-continue-uri' ||
      err?.code === 'auth/invalid-continue-uri' ||
      err?.code === 'auth/unauthorized-domain'
    ) {
      await sendPasswordResetEmail(firebaseAuth, cleanEmail);
      return;
    }
    throw err;
  }
}

export function getFirebaseAuthErrorMessage(err, t, fallbackKey = 'auth.signInFailed') {
  const code = err?.code || '';
  switch (code) {
    case 'auth/invalid-credential':
    case 'auth/wrong-password':
    case 'auth/user-not-found':
      return t('auth.invalidCredential');
    case 'auth/invalid-email':
      return t('auth.invalidEmail');
    case 'auth/user-disabled':
      return t('auth.userDisabled');
    case 'auth/too-many-requests':
      return t('auth.tooManyRequests');
    case 'auth/network-request-failed':
      return t('auth.networkError');
    case 'auth/email-already-in-use':
      return t('auth.emailInUse');
    case 'auth/weak-password':
      return t('auth.weakPassword');
    case 'auth/operation-not-allowed':
      return t('auth.emailSignInDisabled');
    case 'auth/unauthorized-domain':
      return t('auth.unauthorizedDomain');
    case 'auth/invalid-api-key':
      return t('auth.invalidApiKey');
    default:
      return err?.message || t(fallbackKey);
  }
}

export async function verifyResetCode(oobCode) {
  const firebaseAuth = ensureAuth();
  return verifyPasswordResetCode(firebaseAuth, oobCode);
}

export async function completePasswordReset(oobCode, newPassword) {
  const firebaseAuth = ensureAuth();
  await confirmPasswordReset(firebaseAuth, oobCode, newPassword);
}

export async function updateFirebaseDisplayName(displayName) {
  const user = getAuthenticatedUser();
  if (user && displayName) {
    await updateProfile(user, { displayName });
  }
}

export async function changeUserPassword(currentPassword, newPassword) {
  const user = getAuthenticatedUser();
  if (!user || !user.email) {
    throw new Error('No authenticated user found.');
  }
  const credential = EmailAuthProvider.credential(user.email, currentPassword);
  await reauthenticateWithCredential(user, credential);
  await updatePassword(user, newPassword);
}

export async function reauthenticateAndDeleteFirebaseUser(currentPassword) {
  const user = getAuthenticatedUser();
  if (!user || !user.email) {
    throw new Error('No authenticated user found.');
  }
  const credential = EmailAuthProvider.credential(user.email, currentPassword);
  await reauthenticateWithCredential(user, credential);
  return () => deleteUser(user);
}

export function getAuthenticatedUser() {
  return auth?.currentUser || null;
}

export async function getFirebaseIdToken(forceRefresh = false) {
  const user = getAuthenticatedUser();
  if (!user) return null;
  return user.getIdToken(forceRefresh);
}

export function subscribeToAuthChanges(callback) {
  if (!isFirebaseConfigured || !auth) {
    callback(null);
    return () => {};
  }
  return onAuthStateChanged(auth, callback);
}
