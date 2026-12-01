"""PayHero M-Pesa collection helpers. Credentials stay on the server."""
import base64
import json
import os
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from django.core.exceptions import ImproperlyConfigured


BASE_URL = 'https://backend.payhero.co.ke/api/v2'


def _credentials():
    username = os.environ.get('PAYHERO_USERNAME', '').strip()
    password = os.environ.get('PAYHERO_PASSWORD', '').strip()
    channel_id = os.environ.get('PAYHERO_CHANNEL_ID', '').strip()
    if not all((username, password, channel_id)):
        raise ImproperlyConfigured('Configure PAYHERO_USERNAME, PAYHERO_PASSWORD, and PAYHERO_CHANNEL_ID.')
    try:
        channel_id = int(channel_id)
    except ValueError as exc:
        raise ImproperlyConfigured('PAYHERO_CHANNEL_ID must be an integer.') from exc
    token = base64.b64encode(f'{username}:{password}'.encode()).decode()
    return token, channel_id


def _request_json(url, method='GET', payload=None):
    token, _ = _credentials()
    data = json.dumps(payload).encode() if payload is not None else None
    request = Request(url, data=data, method=method, headers={
        'Authorization': f'Basic {token}',
        'Content-Type': 'application/json',
        'Accept': 'application/json',
    })
    try:
        with urlopen(request, timeout=25) as response:
            return json.loads(response.read().decode())
    except HTTPError as exc:
        # Keep provider diagnostics useful without logging the request (which
        # contains the payer's phone number) or credentials.
        try:
            error_body = json.loads(exc.read().decode('utf-8', errors='replace'))
        except (json.JSONDecodeError, UnicodeDecodeError):
            error_body = {}
        details = []
        for key in ('error', 'error_message', 'message', 'detail', 'error_code'):
            value = error_body.get(key)
            if isinstance(value, (str, int, float)) and str(value).strip():
                details.append(f'{key}: {str(value).strip()[:240]}')
        invalid_arguments = error_body.get('invalid_arguments')
        if isinstance(invalid_arguments, list):
            for item in invalid_arguments[:5]:
                if isinstance(item, dict):
                    field = str(item.get('field', 'request'))[:80]
                    message = str(item.get('message', item.get('tag', 'invalid')))[:160]
                    details.append(f'{field}: {message}')
        detail = '; '.join(details) or 'PayHero returned no readable error detail.'
        raise RuntimeError(f'PayHero returned HTTP {exc.code}: {detail}') from exc


def is_configured():
    return all(os.environ.get(key, '').strip() for key in (
        'PAYHERO_USERNAME', 'PAYHERO_PASSWORD', 'PAYHERO_CHANNEL_ID',
    ))


def initiate_stk_push(phone, external_reference, amount, callback_url, customer_name=''):
    _, channel_id = _credentials()
    # PayHero examples use the local Kenyan format (07XXXXXXXX).
    local_phone = f'0{phone[3:]}' if phone.startswith('254') else phone
    payload = {
        'amount': int(amount),
        'phone_number': local_phone,
        'channel_id': channel_id,
        'provider': 'm-pesa',
        'external_reference': external_reference,
        'customer_name': customer_name,
        'callback_url': callback_url,
    }
    result = _request_json(f'{BASE_URL}/payments', method='POST', payload=payload)
    if not result.get('success') or not result.get('reference') or not result.get('CheckoutRequestID'):
        raise RuntimeError('PayHero did not return a successful STK push reference.')
    return result


def get_transaction_status(reference):
    query = urlencode({'reference': reference})
    return _request_json(f'{BASE_URL}/transaction-status?{query}')
