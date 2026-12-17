"""Firebase Admin SDK initialization and Firestore client access."""

import json
import logging
import os
from functools import lru_cache
from typing import Optional

import firebase_admin
from dotenv import load_dotenv
from firebase_admin import auth, credentials, firestore

load_dotenv()

logger = logging.getLogger(__name__)

_firebase_app: Optional[firebase_admin.App] = None


def initialize_firebase() -> Optional[firebase_admin.App]:
    """Initialize Firebase Admin SDK once using environment configuration."""
    global _firebase_app

    if _firebase_app is not None:
        return _firebase_app

    if firebase_admin._apps:
        _firebase_app = firebase_admin.get_app()
        return _firebase_app

    creds_json = os.getenv("FIREBASE_CREDENTIALS_JSON", "").strip()
    creds_path = os.getenv("FIREBASE_CREDENTIALS_PATH", "").strip()
    project_id = os.getenv("FIREBASE_PROJECT_ID", "").strip() or None

    try:
        if creds_json:
            cert_dict = json.loads(creds_json)
            cred = credentials.Certificate(cert_dict)
            _firebase_app = firebase_admin.initialize_app(
                cred, {"projectId": project_id or cert_dict.get("project_id")}
            )
            logger.info("Firebase Admin initialized from FIREBASE_CREDENTIALS_JSON.")
            return _firebase_app

        if creds_path and os.path.exists(creds_path):
            cred = credentials.Certificate(creds_path)
            _firebase_app = firebase_admin.initialize_app(
                cred, {"projectId": project_id} if project_id else None
            )
            logger.info("Firebase Admin initialized from %s.", creds_path)
            return _firebase_app

        logger.warning(
            "Firebase credentials not found. Set FIREBASE_CREDENTIALS_PATH or "
            "FIREBASE_CREDENTIALS_JSON in backend/.env."
        )
        return None
    except Exception as exc:
        logger.error("Failed to initialize Firebase Admin SDK: %s", exc)
        return None


def is_firebase_configured() -> bool:
    """Return True if Firebase Admin SDK is initialized and ready."""
    return initialize_firebase() is not None


@lru_cache(maxsize=1)
def get_firestore_client():
    """Return the Cloud Firestore client, raising RuntimeError if unconfigured."""
    app = initialize_firebase()
    if app is None:
        raise RuntimeError(
            "Firebase Admin SDK is not configured. Provide a valid service account "
            "file via FIREBASE_CREDENTIALS_PATH or FIREBASE_CREDENTIALS_JSON."
        )
    return firestore.client(app=app)


def verify_firebase_token(id_token: str) -> dict:
    """Verify a Firebase Authentication ID token and return decoded claims."""
    app = initialize_firebase()
    if app is None:
        raise RuntimeError(
            "Firebase Admin SDK is not configured. Cannot verify authentication token."
        )
    return auth.verify_id_token(id_token, app=app)
