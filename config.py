import os
import sys
import logging

logger = logging.getLogger(__name__)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _require(name: str, default=None, required=True):
    value = os.environ.get(name, default)
    if required and (value is None or value == ''):
        logger.error(
            "Отсутствует обязательная переменная окружения '%s'. "
            "Проверьте файл .env (см. .env.example).", name
        )
        sys.stderr.write(
            f"[config] ОШИБКА: не задана переменная окружения {name}. "
            f"Создайте .env на основе .env.example.\n"
        )
    return value


SECRETS = {
    'paykeeper': _require('PAYKEEPER_SECRET'),
    'paykeeper_login': _require('PAYKEEPER_LOGIN'),
    'paykeeper_password': _require('PAYKEEPER_PASSWORD'),
    'cdek': _require('CDEK_CLIENT_SECRET'),
    'sklad': _require('SKLAD_API_KEY'),
}

PAYKEEPER_SERVER = os.environ.get('PAYKEEPER_SERVER', '')

CDEK_CLIENT_ID = _require('CDEK_CLIENT_ID')
CDEK_CLIENT_SECRET = SECRETS['cdek']
CDEK_SHIPMENT_POINT = os.environ.get('CDEK_SHIPMENT_POINT', 'BRE4')
CDEK_TARIFF_CODE = int(os.environ.get('CDEK_TARIFF_CODE', '483'))

CDEK_SENDER_NAME = os.environ.get('CDEK_SENDER_NAME', '')
CDEK_SENDER_TIN = os.environ.get('CDEK_SENDER_TIN', '')
CDEK_SENDER_COMPANY = os.environ.get('CDEK_SENDER_COMPANY', '')
CDEK_SENDER_PHONE = os.environ.get('CDEK_SENDER_PHONE', '')

TELEGRAM_BOT_TOKEN = _require('TELEGRAM_BOT_TOKEN')
CRYPTO_PAY_TOKEN = _require('CRYPTO_PAY_TOKEN', default='', required=False)
GET_ID_BOT_TOKEN = os.environ.get('GET_ID_BOT_TOKEN', TELEGRAM_BOT_TOKEN)

_admin_ids_raw = os.environ.get('ADMIN_TELEGRAM_IDS', '')
ADMIN_IDS = [int(x) for x in _admin_ids_raw.split(',') if x.strip().isdigit()]

FLASK_SECRET_KEY = _require('FLASK_SECRET_KEY', default=None, required=True)

DATA_DIR = os.environ.get('DATA_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'))
os.makedirs(DATA_DIR, exist_ok=True)

DB_FILES = {
    'users': os.path.join(DATA_DIR, 'users.db'),
    'transactions': os.path.join(DATA_DIR, 'transactions.db'),
    'paykeeper': os.path.join(DATA_DIR, 'paykeeper.db'),
    'products': os.path.join(DATA_DIR, 'products.db'),
    'orders': os.path.join(DATA_DIR, 'orders.db'),
    'win_codes': os.path.join(DATA_DIR, 'win_codes.db'),
    'admin': os.path.join(DATA_DIR, 'admin.db'),
}

LOG_DIR = os.environ.get('LOG_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs'))
os.makedirs(LOG_DIR, exist_ok=True)
