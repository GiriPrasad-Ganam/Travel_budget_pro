# TravelBudget Pro

**Tagline:** Plan Your Trips. Control Your Expenses. Travel Within Your Budget.

TravelBudget Pro is a full-stack Smart Travel Planning and Expense Management Platform built with **React.js + Vite**, **Python FastAPI + Uvicorn**, **Firebase Authentication**, and **Cloud Firestore**.

---

## 1. Required Software

- **Node.js** (v18+ recommended) and **npm**
- **Python** (3.11+ recommended) and **pip**
- **Firebase Account** ([Firebase Console](https://console.firebase.google.com/))
- **Tesseract OCR** (optional, required only for image receipt scanning via `pytesseract`)

---

## 2. Firebase Project Setup

1. Open [Firebase Console](https://console.firebase.google.com/) and create (or select) a project.
2. **Enable Firebase Authentication**:
   - Go to **Authentication -> Sign-in method**.
   - Enable **Email/Password**.
3. **Enable Cloud Firestore**:
   - Go to **Firestore Database -> Create database**.
   - Start in **Production mode** or **Test mode** (recommended: restrict read/write to `request.auth != null && request.auth.uid == resource.data.userId`).
4. **Get Frontend Web SDK Keys**:
   - Go to **Project Settings -> General -> Your apps -> Add app (Web `</>`)**.
   - Copy `apiKey`, `authDomain`, `projectId`, `storageBucket`, `messagingSenderId`, and `appId`.
5. **Get Backend Service Account Key**:
   - Go to **Project Settings -> Service accounts -> Generate new private key**.
   - Save the downloaded JSON file as `backend/serviceAccountKey.json` (never commit this file to Git).

---

## 3. Environment Variable Configuration

### Backend (`backend/.env`)
Copy `backend/.env.example` to `backend/.env`:
```env
FIREBASE_PROJECT_ID=your-firebase-project-id
FIREBASE_CREDENTIALS_PATH=serviceAccountKey.json
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

### Frontend (`frontend/.env`)
Copy `frontend/.env.example` to `frontend/.env`:
```env
VITE_FIREBASE_API_KEY=your-api-key
VITE_FIREBASE_AUTH_DOMAIN=your-project-id.firebaseapp.com
VITE_FIREBASE_PROJECT_ID=your-project-id
VITE_FIREBASE_STORAGE_BUCKET=your-project-id.appspot.com
VITE_FIREBASE_MESSAGING_SENDER_ID=your-sender-id
VITE_FIREBASE_APP_ID=your-app-id
VITE_API_BASE_URL=http://127.0.0.1:8000
```

---

## 4. Backend Installation & Execution (FastAPI + Uvicorn)

### Windows PowerShell
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

### Windows CMD
```cmd
cd backend
python -m venv venv
venv\Scripts\activate.bat
pip install -r requirements.txt
uvicorn app.main:app --reload
```

- **Backend URL:** `http://127.0.0.1:8000`
- **Interactive Swagger Docs:** `http://127.0.0.1:8000/docs`

---

## 5. Frontend Installation & Execution (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

- **Frontend URL:** `http://localhost:5173`

---

## 6. Testing Backend & APIs

Run the Pytest suite from `backend/`:
```powershell
cd backend
.\venv\Scripts\pytest -v
```

You can also test live endpoints via `http://127.0.0.1:8000/docs` or `GET http://127.0.0.1:8000/health`.

---

## 7. Troubleshooting Common Errors

- **503 Service Unavailable (`Firebase Admin SDK is not configured`)**: Ensure `backend/serviceAccountKey.json` exists and `FIREBASE_CREDENTIALS_PATH` in `backend/.env` points to it.
- **401 Unauthorized**: Sign in on the frontend so Axios attaches a valid Firebase ID token in the `Authorization: Bearer <token>` header.
- **CORS Error**: Verify `ALLOWED_ORIGINS` in `backend/.env` includes `http://localhost:5173`.
- **TesseractNotFoundError**: Install Tesseract OCR for Windows and set `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe` in `backend/.env`.
