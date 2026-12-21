# Part of Odoo. See LICENSE file for full copyright and licensing details.
"""Firebase Cloud Messaging (HTTP v1) for the Android and iOS apps.

Firebase signs nothing for us: we sign a short JWT with the project's service account key,
trade it for an access token (valid one hour, cached), then post one message per device.
iOS goes through Firebase too, once the APNs key is uploaded in the Firebase console.
"""

import base64
import json
import logging
import threading
import time

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

_logger = logging.getLogger(__name__)

SCOPE = 'https://www.googleapis.com/auth/firebase.messaging'
DEFAULT_TOKEN_URI = 'https://oauth2.googleapis.com/token'
SEND_URL = 'https://fcm.googleapis.com/v1/projects/{project}/messages:send'
TIMEOUT = (5, 15)
# Error codes that mean the device's token is dead: the app was removed or the token rotated.
DEAD_TOKEN_CODES = {'UNREGISTERED', 'INVALID_ARGUMENT', 'SENDER_ID_MISMATCH'}

_token_cache = {}
_token_lock = threading.Lock()


class FcmError(Exception):
    def __init__(self, message, retry=False, dead_token=False):
        super().__init__(message)
        self.message = message
        self.retry = retry
        self.dead_token = dead_token


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=')


def parse_credentials(raw):
    """The service account key JSON, as downloaded from the Firebase console."""
    try:
        info = json.loads(raw or '')
    except ValueError as e:
        raise FcmError(f"The service account key isn't valid JSON: {e}") from e
    missing = [key for key in ('client_email', 'private_key') if not info.get(key)]
    if not isinstance(info, dict) or missing:
        raise FcmError("The service account key lacks %s." % ', '.join(missing or ['its fields']))
    return info


class FcmClient:

    def __init__(self, project_id, credentials):
        if not project_id:
            raise FcmError("No Firebase project ID.")
        self.project_id = project_id
        self.info = parse_credentials(credentials)

    def _signed_assertion(self):
        now = int(time.time())
        header = {'alg': 'RS256', 'typ': 'JWT'}
        claims = {
            'iss': self.info['client_email'],
            'scope': SCOPE,
            'aud': self.info.get('token_uri') or DEFAULT_TOKEN_URI,
            'iat': now,
            'exp': now + 3600,
        }
        signing_input = b'.'.join(_b64(json.dumps(part, separators=(',', ':')).encode()) for part in (header, claims))
        try:
            key = serialization.load_pem_private_key(self.info['private_key'].encode(), password=None)
        except (ValueError, TypeError) as e:
            raise FcmError(f"The service account's private key can't be read: {e}") from e
        signature = key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
        return (signing_input + b'.' + _b64(signature)).decode()

    def access_token(self, force=False):
        cache_key = (self.info['client_email'], self.info.get('private_key_id'))
        with _token_lock:
            cached = _token_cache.get(cache_key)
            if cached and not force and cached[1] > time.time() + 60:
                return cached[0]
        try:
            response = requests.post(
                self.info.get('token_uri') or DEFAULT_TOKEN_URI,
                data={
                    'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
                    'assertion': self._signed_assertion(),
                },
                timeout=TIMEOUT,
            )
        except requests.RequestException as e:
            raise FcmError(f"Google's sign-in service can't be reached: {e}", retry=True) from e
        if response.status_code != 200:
            raise FcmError(
                f"Google refused the service account (HTTP {response.status_code}): {response.text[:300]}",
                retry=response.status_code >= 500,
            )
        data = response.json()
        token = data['access_token']
        with _token_lock:
            _token_cache[cache_key] = (token, time.time() + int(data.get('expires_in', 3600)))
        return token

    def send(self, token, title, body, data=None, badge=None):
        """Push one notification to one device. Returns Firebase's message name."""
        message = {
            'token': token,
            'notification': {'title': title, 'body': body},
            'data': {str(k): str(v) for k, v in (data or {}).items() if v not in (None, False)},
            'android': {'priority': 'high', 'notification': {'sound': 'default'}},
            'apns': {'payload': {'aps': {'sound': 'default', **({'badge': badge} if badge is not None else {})}}},
        }
        for attempt in range(2):
            try:
                response = requests.post(
                    SEND_URL.format(project=self.project_id),
                    json={'message': message},
                    headers={'Authorization': f'Bearer {self.access_token(force=bool(attempt))}'},
                    timeout=TIMEOUT,
                )
            except requests.RequestException as e:
                raise FcmError(f"Firebase can't be reached: {e}", retry=True) from e
            if response.status_code == 401 and not attempt:
                continue  # the cached access token expired early: get a new one once
            break
        if response.status_code == 200:
            return response.json().get('name')
        try:
            error = response.json().get('error', {})
        except ValueError:
            error = {}
        codes = {error.get('status')} | {
            detail.get('errorCode') for detail in error.get('details', []) if isinstance(detail, dict)
        }
        message_text = error.get('message') or response.text[:300]
        if response.status_code == 404 or codes & DEAD_TOKEN_CODES:
            raise FcmError(f"The device is no longer registered: {message_text}", dead_token=True)
        raise FcmError(
            f"Firebase refused the notification (HTTP {response.status_code}): {message_text}",
            retry=response.status_code in (429, 500, 502, 503, 504),
        )
