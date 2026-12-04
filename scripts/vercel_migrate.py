"""Run migrations against Neon's direct URL during Vercel builds."""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


database_url = os.environ.get('DATABASE_URL_UNPOOLED') or os.environ.get('DATABASE_URL')
if not database_url:
    raise RuntimeError('Set DATABASE_URL_UNPOOLED or DATABASE_URL in the Vercel environment.')

os.environ['DATABASE_URL'] = database_url
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'core.settings')

from django.core.management import execute_from_command_line
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.db import connections
from django.db.utils import OperationalError

max_attempts = 4
for attempt in range(1, max_attempts + 1):
    try:
        execute_from_command_line(['manage.py', 'migrate', '--noinput'])
        break
    except OperationalError:
        connections.close_all()
        if attempt == max_attempts:
            raise
        delay = 2 ** attempt
        print(
            f'Database connection dropped during migrations; retrying '
            f'in {delay} seconds (attempt {attempt}/{max_attempts}).',
            flush=True,
        )
        time.sleep(delay)


def create_bootstrap_admin():
    username = os.environ.get('BOOTSTRAP_ADMIN_USERNAME', '').strip()
    email = os.environ.get('BOOTSTRAP_ADMIN_EMAIL', '').strip()
    password = os.environ.get('BOOTSTRAP_ADMIN_PASSWORD', '')
    values = (username, email, password)
    if not any(values):
        return
    if not all(values):
        raise RuntimeError(
            'Set BOOTSTRAP_ADMIN_USERNAME, BOOTSTRAP_ADMIN_EMAIL, and '
            'BOOTSTRAP_ADMIN_PASSWORD together, or remove all three.'
        )

    User = get_user_model()
    existing = User.objects.filter(username=username).first()
    if existing:
        if not (existing.is_staff and existing.is_superuser):
            raise RuntimeError(
                'The bootstrap admin username already belongs to a non-admin account. '
                'Choose a different BOOTSTRAP_ADMIN_USERNAME.'
            )
        print('Bootstrap admin already exists; leaving its account unchanged.', flush=True)
        return

    user = User(username=username, email=email, is_staff=True, is_superuser=True, is_active=True)
    validate_password(password, user)
    user.set_password(password)
    user.save()
    print('Created the initial Django superuser from bootstrap environment variables.', flush=True)


create_bootstrap_admin()
