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
  const cred = await createUserWithEmailAndPassword(firebaseAuth, email, password);
  if (displayName) {
    await updateProfile(cred.user, { displayName });
  }
  return cred.user;
}

export async function loginUser(email, password) {
  const firebaseAuth = ensureAuth();
  const cred = await signInWithEmailAndPassword(firebaseAuth, email, password);
  return cred.user;
}

export async function logoutUser() {
  if (!auth) return;
  await signOut(auth);
}

export async function resetPassword(email) {
  const firebaseAuth = ensureAuth();
  const actionCodeSettings = {
    url: `${window.location.origin}/reset-password`,
    handleCodeInApp: true,
  };
  try {
    await sendPasswordResetEmail(firebaseAuth, email, actionCodeSettings);
  } catch (err) {
    // Do not reveal whether an email address is registered
    if (err?.code === 'auth/user-not-found') {
      return;
    }
    if (err?.code === 'auth/unauthorized-continue-uri' || err?.code === 'auth/invalid-continue-uri') {
      await sendPasswordResetEmail(firebaseAuth, email);
      return;
    }
    throw err;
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
