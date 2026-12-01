"""PayHero M-Pesa collection helpers. Credentials stay on the server."""
import base64
import json
import os
from urllib.parse import urlencode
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
    with urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode())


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
