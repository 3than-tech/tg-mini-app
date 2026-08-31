import json
import os
import signal
import sqlite3
import threading
import time
import traceback
import uuid
from logging.handlers import RotatingFileHandler
from typing import Dict, List, Optional

import logging
import requests

import config
from db import get_connection


def _setup_logging() -> logging.Logger:
    logger = logging.getLogger('worker')
    logger.setLevel(logging.INFO)

    file_handler = RotatingFileHandler(
        os.path.join(config.LOG_DIR, 'worker.log'),
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    console_handler = logging.StreamHandler()

    formatter = logging.Formatter(
        '%(asctime)s - %(threadName)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    return logger


logger = _setup_logging()

_shutdown_event = threading.Event()


def _handle_signal(signum, frame):
    logger.info("Получен сигнал остановки (%s) — останавливаем все потоки...", signum)
    _shutdown_event.set()


def run_forever(logger: logging.Logger, interval: float, work_fn, *,
                 name: str = 'worker', error_threshold: int = 10, max_backoff: int = 300):
    error_count = 0
    logger.info("[%s] запущен. Интервал: %s сек", name, interval)

    while not _shutdown_event.is_set():
        try:
            work_fn()
            error_count = 0
        except Exception as e:
            error_count += 1
            logger.error("[%s] ошибка в цикле (%s подряд): %s", name, error_count, e, exc_info=True)
            if error_count >= error_threshold:
                backoff = min(max_backoff, interval * error_count)
                logger.error("[%s] слишком много ошибок подряд — пауза %s сек", name, backoff)
                if _shutdown_event.wait(backoff):
                    break
                error_count = 0
                continue

        if _shutdown_event.wait(interval):
            break

    logger.info("[%s] остановлен", name)


PRODUCT_CATALOG = {
    "Парфюм prime aura": {"ONESIZE": "1953"},
    "Парфюм blue blood": {"ONESIZE": "1152"},
    "Бейсболка vensko cap": {"ONESIZE": "10"},
    "Ремень gangster belt": {"ONESIZE": "7"},
    "Картхолдер VENSKO": {"ONESIZE": "9"},
    "Baggy Pants (небесные)": {"S/M": "00447", "M/L": "00212", "L/XL": "00337", "XL/XXL": "00406"},
    "Baggy Pants Dark blue (синие)": {"XS/S": "00214", "M/L": "00182", "XL/XXL": "00333"},
    "Baggy Pants (черные)": {"S/M": "00344", "M/L": "00343", "L/XL": "00232", "XL/XXL": "00233"},
    "Джинсы Heavenly Jeans (небесный)": {"XS/S": "00355", "M/L": "00209", "XL/XXL": "00173"},
    "Джинсы Classik Jeans": {"XS/S": "00238", "M/L": "00345", "XL/XXL": "00311"},
    "Джинсы Millitary Pants": {"XS/S": "00298", "M/L": "00387", "XL/XXL": "00350"},
    "FROSTY jeans (blue)": {"S": "00390", "M": "00407", "L": "00378", "XL": "00247", "XXL": "00340"},
    "FROSTY jeans (khaki)": {"S": "00424", "M": "00381", "L": "00349", "XL": "00316", "XXL": "00258"},
    "Джинсы Premium Jeans (чёрные)": {"S": "00365", "M": "00376", "L": "00280", "XL": "00222", "XXL": "00239"},
    "Штаны Sweatpants (Серые)": {"XS/S": "00367", "M/L": "00313", "XL/XXL": "00293"},
    "Штаны Sweatpants (коричневые)": {"XS/S": "00484", "M/L": "00482", "XL/XXL": "00483"},
    "Штаны Sweatpants (синие)": {"XS/S": "00487", "M/L": "00485", "XL/XXL": "00486"},
    "Штаны Sweatpants (Ivory)": {"XS/S": "00472", "M/L": "00470", "XL/XXL": "00471"},
    "Штаны Sweatpants (Светло-серые)": {"XS/S": "00463", "M/L": "00461", "XL/XXL": "00462"},
    "Штаны Sweatpants (графит)": {"XS/S": "00323", "M/L": "00439", "XL/XXL": "00374"},
    "Штаны Sweatpants light (чёрные)": {"XS/S": "00425", "M/L": "00302", "XL/XXL": "00341"},
    "Штаны Sweatpants light (Серые)": {"XS/S": "00433", "M/L": "00265", "XL/XXL": "00249"},
    "Штаны Sweatpants (чёрные)": {"XS/S": "00371", "M/L": "00219", "XL/XXL": "00391"},
    "Штаны Cloud Pants (серый)": {"XS/S": "00193", "M/L": "00375", "XL/XXL": "00251"},
    "Штаны Cloud Pants (графит)": {"XS/S": "00324", "M/L": "00354", "XL/XXL": "00210"},
    "Штаны Cloud Pants (чёрный)": {"XS/S": "00261", "M/L": "00357", "XL/XXL": "00377"},
    "Штаны Sweatpants black loose (чёрные)": {"XS/S": "00368", "M/L": "00198", "XL/XXL": "00242"},
    "Штаны Sweatpants black loose флис (чёрные)": {"XS/S": "00454", "M/L": "00452", "XL/XXL": "00453"},
    "Штаны Sweatpants melange loose(светло-серые)": {"XS/S": "00271", "M/L": "00224", "XL/XXL": "00279"},
    "Штаны Sweatpants melange loose утепленные (светло-серые)": {"XS/S": "00457", "M/L": "00455", "XL/XXL": "00456"},
    "Штаны Sweatpants grey loose (серые)": {"XS/S": "00353", "M/L": "00436", "XL/XXL": "00414"},
    "Штаны Japanes Dragon Pants": {"XS/S": "00394", "M/L": "00395", "XL/XXL": "00396"},
    "Штаны Gorpcore pants": {"XS/S": "00204", "M/L": "00423", "XL/XXL": "00351"},
    "Брюки Vensko pants black": {"XS/S": "00370", "M/L": "00262", "XL/XXL": "00309"},
    "Шорты Millitary Shorts": {"XS/S": "00230", "M/L": "00299", "XL/XXL": "00411"},
    "Шорты Heavenly Shorts (голубые)": {"XS/S": "00180", "M/L": "00347", "XL/XXL": "00257"},
    "Шорты Shorts dark blue (синие)": {"XS/S": "00226", "M/L": "00294", "XL/XXL": "00326"},
    "Шорты Shorts (Чёрные)": {"XS/S": "00403", "M/L": "00259", "XL/XXL": "00432"},
    "Шорты business blue (голубой)": {"XS/S": "00237", "M/L": "00382", "XL/XXL": "00342"},
    "Шорты business white (белый)": {"XS/S": "00443", "M/L": "00254", "XL/XXL": "00264"},
    "Шорты sport grey shorts (тёмно-серые)": {"XS/S": "00184", "M/L": "00317", "XL/XXL": "00408"},
    "Шорты sport melange shorts": {"XS/S": "00398", "M/L": "00319", "XL/XXL": "00404"},
    "Шорты VNSK midnight black": {"XS/S": "00260", "M/L": "00278", "XL/XXL": "00235"},
    "Шорты VNSK midnight blue": {"XS/S": "00352", "M/L": "00277", "XL/XXL": "00363"},
    "Рубашка Cropped Shirt Молочная": {"S/M": "00199", "L/XL": "00440"},
    "Рубашка Cropped Shirt (Чёрная)": {"S/M": "00321", "L/XL": "00359"},
    "Рубашка Cropped Shirt (полоска)": {"XS/S": "00383", "M/L": "00205", "XL/XXL": "00207"},
    "Пиджак vensko jacket black": {"XS/S": "00329", "M/L": "00185", "XL/XXL": "00417"},
    "Худи Cropped hoodie (чёрный)": {"S/M": "00505", "M/L": "00183", "L/XL": "00301", "XL/XXL": "00315"},
    "Худи Cropped hoodie (серый)": {"XS/S": "00331", "M/L": "00330", "XL/XXL": "00310"},
    "Худи Cropped hoodie (молочный)": {"XS/S": "00379", "M/L": "00253", "XL/XXL": "00244"},
    "Худи Cropped hoodie (графит)": {"S/M": "00510", "M/L": "00420", "L/XL": "00385", "XL/XXL": "00431"},
    "Худи Cropped hoodie light (чёрный)": {"S/M": "00514", "M/L": "00435", "L/XL": "00211", "XL/XXL": "00401"},
    "Худи Cropped hoodie light (серый)": {"XS/S": "00289", "M/L": "00410", "XL/XXL": "00442"},
    "Худи Cropped hoodie melange light": {"XS/S": "00272", "M/L": "00372", "XL/XXL": "00527"},
    "Худи Cropped hoodie (синий)": {"XS/S": "00506", "M/L": "00384", "XL/XXL": "00176"},
    "Худи Cropped hoodie (коричневый)": {"S/M": "00507", "M/L": "00392", "L/XL": "00172", "XL/XXL": "00186"},
    "Худи Cropped Zip Hoodie (чёрный)": {"S/M": "00491", "L/XL": "00334", "XL/XXL": "00287"},
    "Худи Cropped Zip Hoodie (серый)": {"XS/S": "00175", "M/L": "00284", "XL/XXL": "00250"},
    "Худи Cropped Zip Hoodie (графит)": {"XS/S": "00509", "M/L": "00201", "XL/XXL": "00448"},
    "Худи Cropped Zip Hoodie light (чёрный)": {"XS/S": "00513", "M/L": "00174", "XL/XXL": "00171"},
    "Худи Cropped Zip Hoodie light (серый)": {"XS/S": "00175", "M/L": "00284", "XL/XXL": "00250"},
    "Худи Cropped Zip Hoodie melange": {"S/M": "00493", "M/L": "00478", "L/XL": "00476", "XL/XXL": "00477"},
    "Худи Zip Cropped hoodie (синий)": {"XS/S": "00320", "M/L": "00446", "XL/XXL": "00308"},
    "Худи Zip hoodie Ivory": {"XS/S": "00466", "M/L": "00464", "XL/XXL": "00465"},
    "Худи Zip hoodie Olive": {"XS/S": "00475", "M/L": "00473", "XL/XXL": "00474"},
    "Худи Zip hoodie Mist": {"XS/S": "00469", "M/L": "00467", "XL/XXL": "00468"},
    "Худи Zip Cropped hoodie (коричневый)": {"XS/S": "00190", "M/L": "00449", "XL/XXL": "00386"},
    "Kofta (серый)": {"XS/S": "00218", "M/L": "00246", "XL/XXL": "00203"},
    "Kofta (графит)": {"XS/S": "00282", "M/L": "00269", "XL/XXL": "00358"},
    "Худи ninja Zip Hoodie (чёрный) (длинная молния)": {"XS/S": "00202", "M/L": "00270", "XL/XXL": "00234"},
    "Худи ninja Hoodie (чёрный) (короткая молния)": {"XS/S": "00179", "M/L": "00268", "XL/XXL": "00225"},
    "Куртка Bandit jacket": {"S/M": "00362", "L/XL": "00335"},
    "Куртка Waterproof Jacket (серый)": {"S/M": "00416", "L/XL": "00195"},
    "Куртка Waterproof Jacket (черный)": {"S/M": "00245", "L/XL": "00189"},
    "Пуховик vnsk Puffer": {"XS/S": "00380", "M/L": "00215", "XL/XXL": "00450"},
    "Куртка Classic bomber": {"S/M": "00297", "L/XL": "00291"},
    "Куртка джинсовая Denim jacket": {"XS/S": "00178", "M/L": "00273", "XL/XXL": "00240"},
    "Куртка джинсовая Denim jacket (синяя)": {"XS/S": "00194", "M/L": "00441", "XL/XXL": "00191"},
    "Джемпер vnsk Sweater (стальной)": {"XS/S": "00393", "M/L": "00206", "XL/XXL": "00263"},
    "Джемпер vnsk Sweater (болотный)": {"XS/S": "00412", "M/L": "00255", "XL/XXL": "00216"},
    "Джемпер vnsk Sweater (чёрный)": {"XS/S": "00223", "M/L": "00327", "XL/XXL": "00286"},
    "Кардиган (серый)": {"S/M": "00356", "L/XL": "00314"},
    "Кардиган (чёрный)": {"S/M": "00305", "L/XL": "00322"},
    "Sweater sand regular fit": {"XS/S": "00415", "M/L": "00444", "XL/XXL": "00364"},
    "Майка rash guard (красный)": {"XS/S": "00437", "M/L": "00325", "XL/XXL": "00252"},
    "Майка rash guard (хаки)": {"XS/S": "00338", "M/L": "00213", "XL/XXL": "00217"},
    "Майка rash guard (белый)": {"XS/S": "00312", "M/L": "00418", "XL/XXL": "00274"},
    "Майка rash guard (чёрный)": {"XS/S": "00248", "M/L": "00428", "XL/XXL": "00170"},
    "Майка rash guard (бежевый)": {"XS/S": "00400", "M/L": "00181", "XL/XXL": "00328"},
    "Майка rash guard (серый)": {"XS/S": "00196", "M/L": "00227", "XL/XXL": "00241"},
    "Майка rash guard (синий)": {"XS/S": "00438", "M/L": "00348", "XL/XXL": "00445"},
    "Майка Skinform Melange": {"XS": "00288", "S": "00426", "M": "00413", "L": "00451"},
    "Майка tank top gray": {"XS/S": "00177", "M/L": "00361", "XL/XXL": "00422"},
    "Майка tank top melange": {"XS/S": "00402", "M/L": "00231", "XL/XXL": "00336"},
    "Майка tank top white rib (белый)": {"XS/S": "00236", "M/L": "00281", "XL/XXL": "00434"},
    "Майка tank top black rib (чёрный)": {"XS/S": "00275", "M/L": "00290", "XL/XXL": "00303"},
    "Футболка tshirt white (белый)": {"XS/S": "00208", "M/L": "00360", "XL/XXL": "00397"},
    "Футболка tshirt deep burgundy (бордовый)": {"XS/S": "00267", "M/L": "00409", "XL/XXL": "00283"},
    "Футболка tshirt black (чёрный)": {"XS/S": "00188", "M/L": "00266", "XL/XXL": "00373"},
    "Тестовый товар - тест": {"M/L": "00517"},
}

def _as_sample_products():
    return [{"name": name, "available_sizes": sizes} for name, sizes in PRODUCT_CATALOG.items()]


SAMPLE_PRODUCTS = _as_sample_products()


TOKEN = config.SECRETS['sklad']
STOCK_CHECK_INTERVAL = int(os.environ.get('STOCK_CHECK_INTERVAL', 60))

def restore_codes():
    conn = None
    try:
        conn = get_connection('products.db')
        c = conn.cursor()
        product_codes = {}
        for product in SAMPLE_PRODUCTS:
            product_codes[product["name"]] = product["available_sizes"]
        for product_name, codes in product_codes.items():
            sizes_json = json.dumps(codes, ensure_ascii=False)
            c.execute("UPDATE products SET available_sizes = ? WHERE name = ?", (sizes_json, product_name))
        conn.commit()
        return True
    except Exception as e:
        logger.error(f"Ошибка восстановления кодов товаров: {e}")
        return False
    finally:
        if conn:
            conn.close()

def get_stocks_from_moysklad(codes):
    headers = {'Authorization': f'Bearer {TOKEN}', 'Content-Type': 'application/json'}
    chunks = [codes[i:i+100] for i in range(0, len(codes), 100)]
    stocks = {}
    for chunk in chunks:
        try:
            code_filter = ';'.join([f'code={code}' for code in chunk])
            url = "https://api.moysklad.ru/api/remap/1.2/entity/assortment"
            params = {'filter': code_filter, 'expand': 'stock', 'limit': len(chunk)}
            response = requests.get(url, headers=headers, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            for item in data.get('rows', []):
                code = item.get('code')
                if code:
                    stock_info = item.get('stock', {})
                    quantity = 0
                    if isinstance(stock_info, dict):
                        if 'stock' in stock_info:
                            q = stock_info['stock']
                            if isinstance(q, (int, float)):
                                quantity = int(q)
                            elif isinstance(q, dict) and 'quantity' in q:
                                quantity = int(q['quantity'])
                        elif 'quantity' in stock_info:
                            q = stock_info['quantity']
                            if isinstance(q, (int, float)):
                                quantity = int(q)
                    elif isinstance(stock_info, (int, float)):
                        quantity = int(stock_info)
                    stocks[code] = max(0, quantity)
        except Exception as e:
            logger.warning(f"Не удалось получить остатки для части товаров (пропускаем чанк): {e}")
            continue
    return stocks

def update_database():
    conn = None
    try:
        all_codes = {}
        for product in SAMPLE_PRODUCTS:
            name = product["name"]
            sizes = product["available_sizes"]
            for size, code in sizes.items():
                code = str(code).strip()
                all_codes[code] = {"product": name, "size": size, "code": code}
        unique_codes = list(all_codes.keys())
        if not unique_codes:
            return False
        stocks = get_stocks_from_moysklad(unique_codes)
        conn = get_connection('products.db')
        c = conn.cursor()
        updated = 0
        for code, info in all_codes.items():
            if code in stocks:
                quantity = stocks[code]
                c.execute("SELECT available_sizes FROM products WHERE name = ?", (info['product'],))
                result = c.fetchone()
                if result:
                    try:
                        sizes = json.loads(result[0])
                        if info['size'] in sizes:
                            sizes[info['size']] = quantity
                            new_json = json.dumps(sizes, ensure_ascii=False)
                            c.execute("UPDATE products SET available_sizes = ? WHERE name = ?", (new_json, info['product']))
                            updated += 1
                    except (json.JSONDecodeError, TypeError) as e:
                        logger.warning(f"Пропускаю товар '{info['product']}' — некорректный JSON размеров: {e}")
                        continue
        conn.commit()
        return updated
    except Exception as e:
        logger.error(f"Ошибка обновления остатков: {e}")
        return False
    finally:
        if conn:
            conn.close()


def sync_once():
    updated = update_database()
    if updated is not False:
        logger.info(f"Остатки обновлены: {updated} размеров")
    else:
        logger.warning("Итерация синхронизации завершилась с ошибкой")


MOYSKLAD_TOKEN = config.SECRETS['sklad']
PRODUCT_CODES = PRODUCT_CATALOG
ORDERS_CHECK_INTERVAL = int(os.environ.get('ORDERS_CHECK_INTERVAL', 60))

class MoySkladAPI:

    def __init__(self, token: str):
        self.base_url = "https://api.moysklad.ru/api/remap/1.2"
        self.headers = {
            'Authorization': f'Bearer {token}',
            'Content-Type': 'application/json',
            'Accept-Encoding': 'gzip'
        }
        self.organization_href = None
        self.organization_name = None
        self.store_href = None
        self.sales_channel_href = None
        self._init_organization()
        self._init_store()
        self._init_sales_channel()

    def _init_organization(self):
        try:
            url = f"{self.base_url}/entity/organization"
            response = requests.get(url, headers=self.headers)
            response.raise_for_status()

            data = response.json()
            rows = data.get('rows', [])

            if rows:
                self.organization_href = rows[0]['meta']['href']
                self.organization_name = rows[0].get('name', 'Unknown')
                logger.info(f"Организация загружена: {self.organization_name}")
            else:
                logger.error("Не найдено ни одной организации в МойСклад")

        except requests.exceptions.HTTPError as e:
            if response.status_code == 401:
                logger.error("Ошибка авторизации: Неверный токен")
            else:
                logger.error(f"HTTP ошибка: {e}")
        except Exception as e:
            logger.error(f"Ошибка при получении информации об организации: {str(e)}")

    def _init_store(self):
        try:
            url = f"{self.base_url}/entity/store"
            params = {
                'filter': "name=Основной склад",
                'limit': 1
            }
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()

            data = response.json()
            rows = data.get('rows', [])

            if rows:
                self.store_href = rows[0]['meta']['href']
                logger.info(f"Склад загружен: {rows[0].get('name', 'Unknown')}")
            else:
                logger.warning("Склад 'Основной склад' не найден, ищем любой склад")
                response = requests.get(f"{self.base_url}/entity/store", headers=self.headers, params={'limit': 1})
                response.raise_for_status()
                data = response.json()
                rows = data.get('rows', [])
                if rows:
                    self.store_href = rows[0]['meta']['href']
                    logger.info(f"Используется склад: {rows[0].get('name', 'Unknown')}")
                else:
                    logger.error("Не найдено ни одного склада в МойСклад")

        except Exception as e:
            logger.error(f"Ошибка при получении информации о складе: {str(e)}")

    def _init_sales_channel(self):
        try:
            url = f"{self.base_url}/entity/saleschannel"
            params = {
                'filter': "name=мини-апп",
                'limit': 1
            }
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()

            data = response.json()
            rows = data.get('rows', [])

            if rows:
                self.sales_channel_href = rows[0]['meta']['href']
                logger.info(f"Канал продаж загружен: {rows[0].get('name', 'Unknown')}")
            else:
                create_data = {
                    "name": "мини-апп",
                    "description": "Заказы из Telegram Mini App"
                }
                create_response = requests.post(
                    f"{self.base_url}/entity/saleschannel",
                    headers=self.headers,
                    json=create_data
                )
                create_response.raise_for_status()
                new_channel = create_response.json()
                self.sales_channel_href = new_channel['meta']['href']
                logger.info(f"Создан новый канал продаж: мини-апп")

        except Exception as e:
            logger.error(f"Ошибка при получении/создании канала продаж: {str(e)}")

    def get_or_create_counterparty(self, full_name: str, email: str, phone: str) -> Optional[str]:
        try:
            url = f"{self.base_url}/entity/counterparty"

            params = {
                'filter': f"name={full_name}",
                'limit': 1
            }
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()

            data = response.json()
            rows = data.get('rows', [])

            if rows:
                counterparty_href = rows[0]['meta']['href']
                logger.info(f"Найден существующий контрагент: {full_name}")

                if email or phone:
                    update_data = {}
                    if email and email != rows[0].get('email'):
                        update_data['email'] = email
                    if phone and phone != rows[0].get('phone'):
                        update_data['phone'] = phone

                    if update_data:
                        update_response = requests.put(
                            counterparty_href,
                            headers=self.headers,
                            json=update_data
                        )
                        update_response.raise_for_status()
                        logger.info(f"Обновлены данные контрагента {full_name}")

                return counterparty_href
            else:
                create_data = {
                    "name": full_name,
                    "email": email,
                    "phone": phone,
                    "description": f"Покупатель из Telegram Mini App"
                }
                create_response = requests.post(
                    f"{self.base_url}/entity/counterparty",
                    headers=self.headers,
                    json=create_data
                )
                create_response.raise_for_status()
                new_counterparty = create_response.json()
                logger.info(f"Создан новый контрагент: {full_name}")
                return new_counterparty['meta']['href']

        except Exception as e:
            logger.error(f"Ошибка при получении/создании контрагента {full_name}: {str(e)}")
            return None

    def check_order_exists(self, order_id: int) -> bool:
        try:
            url = f"{self.base_url}/entity/customerorder"
            params = {
                'filter': f"name=Заказ покупателя #{order_id}",
                'limit': 1
            }
            response = requests.get(url, headers=self.headers, params=params)
            response.raise_for_status()

            data = response.json()
            rows = data.get('rows', [])

            return len(rows) > 0

        except Exception as e:
            logger.error(f"Ошибка при проверке существования заказа #{order_id}: {str(e)}")
            return False

    def get_variant_by_code(self, code: str) -> Optional[Dict]:
        try:
            url = f"{self.base_url}/entity/variant"
            params = {
                'filter': f"code={code}",
                'limit': 1
            }

            response = requests.get(
                url,
                headers=self.headers,
                params=params
            )
            response.raise_for_status()

            data = response.json()
            rows = data.get('rows', [])

            if rows:
                variant = rows[0]
                logger.info(f"Модификация найдена в МойСклад: {variant.get('name', 'Unknown')} (код: {code})")
                return variant
            else:
                logger.warning(f"Модификация с кодом {code} не найдена в МойСклад")
                return None

        except Exception as e:
            logger.error(f"Ошибка при поиске модификации по коду {code}: {str(e)}")
            return None

    def create_customer_order(self, order_data: Dict, variant_href: str, counterparty_href: str, quantity: int = 1) -> \
    Optional[Dict]:
        if not self.organization_href:
            logger.error("Не настроена организация для заказа")
            return None

        if not self.store_href:
            logger.error("Не настроен склад для заказа")
            return None

        if not self.sales_channel_href:
            logger.error("Не настроен канал продаж для заказа")
            return None

        if self.check_order_exists(order_data['id']):
            logger.warning(f"Заказ #{order_data['id']} уже существует в МойСклад, пропускаем")
            return {"id": "already_exists", "status": "exists"}

        try:
            url = f"{self.base_url}/entity/customerorder"

            unique_id = str(uuid.uuid4())[:8]
            order_name = f"Заказ покупателя #{order_data['id']} от {time.strftime('%Y%m%d')} {unique_id}"

            order_data_moysklad = {
                "name": order_name,
                "description": (
                    f"Заказ из Telegram Mini App\n"
                    f"Покупатель: {order_data['full_name']}\n"
                    f"Email: {order_data['email']}\n"
                    f"Телефон: {order_data['phone']}\n"
                    f"Товар: {order_data['product_name']}\n"
                    f"Размер: {order_data['size']}\n"
                    f"Telegram: {order_data.get('telegram_username', 'не указан')}"
                ),
                "deliveryPlannedMoment": time.strftime("%Y-%m-%d %H:%M:%S"),
                "shipmentAddress": order_data['pvz_address'],
                "shipmentAddressFull": {
                    "address": order_data['pvz_address']
                },
                "organization": {
                    "meta": {
                        "href": self.organization_href,
                        "type": "organization",
                        "mediaType": "application/json"
                    }
                },
                "agent": {
                    "meta": {
                        "href": counterparty_href,
                        "type": "counterparty",
                        "mediaType": "application/json"
                    }
                },
                "store": {
                    "meta": {
                        "href": self.store_href,
                        "type": "store",
                        "mediaType": "application/json"
                    }
                },
                "salesChannel": {
                    "meta": {
                        "href": self.sales_channel_href,
                        "type": "saleschannel",
                        "mediaType": "application/json"
                    }
                },
                "positions": [
                    {
                        "quantity": quantity,
                        "price": order_data.get('product_price', 0) * 100,
                        "discount": 0,
                        "vat": 0,
                        "assortment": {
                            "meta": {
                                "href": variant_href,
                                "type": "variant",
                                "mediaType": "application/json"
                            }
                        }
                    }
                ]
            }

            response = requests.post(
                url,
                headers=self.headers,
                json=order_data_moysklad
            )

            if response.status_code == 412:
                error_text = response.text
                logger.error(f"Ошибка 412. Детали: {error_text}")

                if "нарушено ограничение уникальности параметра 'name'" in error_text:
                    order_name = f"Заказ покупателя #{order_data['id']} от {time.strftime('%Y%m%d_%H%M%S')} {str(uuid.uuid4())[:8]}"
                    order_data_moysklad["name"] = order_name

                    response = requests.post(
                        url,
                        headers=self.headers,
                        json=order_data_moysklad
                    )
                    response.raise_for_status()
                else:
                    return None

            response.raise_for_status()

            result = response.json()
            logger.info(f"Создан заказ покупателя в МойСклад для заказа #{order_data['id']}, ID: {result.get('id')}")
            return result

        except requests.exceptions.HTTPError as e:
            if response.status_code == 401:
                logger.error("Ошибка авторизации при создании заказа")
            elif response.status_code == 400:
                logger.error(f"Ошибка в данных заказа: {response.text}")
            elif response.status_code == 412:
                logger.error(f"Ошибка предусловия: {response.text}")
            else:
                logger.error(f"HTTP ошибка при создании заказа: {e}")
            return None
        except Exception as e:
            logger.error(f"Ошибка при создании заказа для #{order_data['id']}: {str(e)}")
            logger.error(traceback.format_exc())
            return None

    def check_connection(self) -> bool:
        try:
            url = f"{self.base_url}/entity/organization"
            response = requests.get(url, headers=self.headers, params={'limit': 1})
            return response.status_code == 200
        except:
            return False


class OrderProcessor:

    def __init__(self, db_path: str, moysklad_api: MoySkladAPI):
        self.db_path = db_path
        self.moysklad_api = moysklad_api
        self.processed_orders = set()
        self.products_cache = {}
        self.product_codes = PRODUCT_CODES
        self.load_products_cache()
        logger.info(f"Загружено {len(self.product_codes)} товаров с кодами модификаций")

    def load_products_cache(self):
        try:
            if not os.path.exists('products.db'):
                return

            conn = get_connection('products.db')
            c = conn.cursor()
            c.execute("SELECT id, name, price FROM products")
            products = c.fetchall()
            conn.close()

            for product in products:
                self.products_cache[product[0]] = {
                    'id': product[0],
                    'name': product[1],
                    'price': product[2]
                }

            logger.info(f"Загружено {len(self.products_cache)} товаров в кэш")

        except Exception as e:
            logger.error(f"Ошибка при загрузке кэша товаров: {str(e)}")

    def check_database_exists(self) -> bool:
        return os.path.exists(self.db_path)

    def get_new_orders(self) -> List[Dict]:
        try:
            if not self.check_database_exists():
                logger.warning(f"База данных {self.db_path} не найдена")
                return []

            conn = get_connection(self.db_path)
            c = conn.cursor()

            c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='orders'")
            if not c.fetchone():
                conn.close()
                return []

            c.execute("PRAGMA table_info(orders)")
            columns_info = c.fetchall()
            column_names = [col[1] for col in columns_info]

            c.execute("SELECT * FROM orders WHERE status = 'new' ORDER BY created_at ASC")
            orders = c.fetchall()
            conn.close()

            formatted_orders = []
            for order in orders:
                order_dict = dict(zip(column_names, order))

                if order_dict['id'] in self.processed_orders:
                    continue

                product_id = order_dict.get('product_id')
                if product_id and product_id in self.products_cache:
                    order_dict['product_price'] = self.products_cache[product_id]['price']
                else:
                    order_dict['product_price'] = 0

                formatted_orders.append(order_dict)

            if formatted_orders:
                logger.info(f"Найдено {len(formatted_orders)} новых заказов для обработки")

            return formatted_orders

        except sqlite3.OperationalError as e:
            if "no such table" in str(e):
                logger.debug("Таблица orders еще не создана в базе данных")
            else:
                logger.error(f"Ошибка SQLite: {str(e)}")
            return []
        except Exception as e:
            logger.error(f"Ошибка при получении заказов: {str(e)}")
            return []

    def update_order_status(self, order_id: int, status: str):
        try:
            conn = get_connection(self.db_path)
            c = conn.cursor()
            c.execute(
                "UPDATE orders SET status = ? WHERE id = ?",
                (status, order_id)
            )
            conn.commit()
            conn.close()

            logger.info(f"Статус заказа #{order_id} обновлен на '{status}'")

        except Exception as e:
            logger.error(f"Ошибка при обновлении статуса заказа #{order_id}: {str(e)}")

    def get_code(self, product_name: str, size: str) -> Optional[str]:
        if product_name not in self.product_codes:
            logger.warning(f"Товар '{product_name}' не найден в списке кодов")
            return None

        product = self.product_codes[product_name]

        if size in product:
            return product[size]

        for s, code in product.items():
            if s.lower() == size.lower():
                return code
            if s.replace('/', '') == size.replace('/', ''):
                return code

        logger.warning(f"Размер '{size}' для товара '{product_name}' не найден в списке кодов")
        return None

    def process_single_order(self, order: Dict) -> bool:
        order_id = order['id']
        logger.info(f"Обработка заказа #{order_id}: {order['product_name']} ({order['size']})")

        try:
            if self.moysklad_api.check_order_exists(order_id):
                logger.warning(f"Заказ #{order_id} уже существует в МойСклад, пропускаем")
                self.update_order_status(order_id, 'already_exists')
                self.processed_orders.add(order_id)
                return True

            product_code = self.get_code(order['product_name'], order['size'])

            if not product_code:
                logger.error(f"Не найден код для товара {order['product_name']} ({order['size']})")
                self.update_order_status(order_id, 'failed_code_not_found')
                return False

            logger.info(f"Найден код модификации: {product_code}")

            variant = self.moysklad_api.get_variant_by_code(product_code)

            if not variant:
                logger.error(f"Модификация с кодом {product_code} не найдена в МойСклад")
                self.update_order_status(order_id, 'failed_product_not_found')
                return False

            counterparty_href = self.moysklad_api.get_or_create_counterparty(
                order['full_name'],
                order['email'],
                order['phone']
            )

            if not counterparty_href:
                logger.error(f"Не удалось создать/найти контрагента для заказа #{order_id}")
                self.update_order_status(order_id, 'failed_counterparty')
                return False

            customer_order = self.moysklad_api.create_customer_order(
                order,
                variant['meta']['href'],
                counterparty_href
            )

            if customer_order:
                if customer_order.get('id') == 'already_exists':
                    logger.info(f"Заказ #{order_id} уже существует в МойСклад")
                    self.update_order_status(order_id, 'already_exists')
                else:
                    logger.info(f"Заказ #{order_id} успешно создан в МойСклад. ID заказа: {customer_order.get('id')}")
                    self.update_order_status(order_id, 'synced_to_moysklad')

                self.processed_orders.add(order_id)
                return True
            else:
                logger.error(f"Не удалось создать заказ в МойСклад для заказа #{order_id}")
                self.update_order_status(order_id, 'failed_sync')
                return False

        except Exception as e:
            logger.error(f"Ошибка при обработке заказа #{order_id}: {str(e)}")
            logger.error(traceback.format_exc())
            self.update_order_status(order_id, 'failed_processing')
            return False

    def process_orders_once(self):
        orders = self.get_new_orders()

        if orders:
            logger.info(f"Обнаружено {len(orders)} новых заказов")
            for order in orders:
                self.process_single_order(order)
                time.sleep(1)

        if len(self.processed_orders) > 1000:
            self.processed_orders.clear()
            logger.info("Очищен кэш обработанных заказов")

    def process_orders_loop(self):
        logger.info("=" * 60)
        logger.info("ЗАПУСК ПОСТОЯННОГО МОНИТОРИНГА ЗАКАЗОВ")
        logger.info(f"Интервал проверки: {ORDERS_CHECK_INTERVAL} сек")
        logger.info(f"База данных: {self.db_path}")
        logger.info(f"Загружено товаров с кодами модификаций: {len(self.product_codes)}")
        logger.info("=" * 60)

        if not self.moysklad_api.check_connection():
            logger.error("Нет подключения к API МойСклад. Проверьте токен!")
            return

        if not self.moysklad_api.organization_href:
            logger.error("Не настроена организация в МойСклад!")
            return

        if not self.moysklad_api.store_href:
            logger.error("Не настроен склад в МойСклад!")
            return

        run_forever(logger, ORDERS_CHECK_INTERVAL, self.process_orders_once, name='order-monitor')


def main():
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info("=" * 60)
    logger.info("ЗАПУСК ЕДИНОГО ФОНОВОГО ПРОЦЕССА (склад + заказы)")
    logger.info("СДЭК сюда не входит — это разовая проверка, см. sdek.py")
    logger.info("Товаров в каталоге: %s", len(PRODUCT_CATALOG))
    logger.info("=" * 60)

    restore_codes()

    moysklad_api = MoySkladAPI(MOYSKLAD_TOKEN)
    order_processor = OrderProcessor('orders.db', moysklad_api)

    threads = [
        threading.Thread(target=lambda: run_forever(logger, STOCK_CHECK_INTERVAL, sync_once, name='stock-sync'),
                          name='stock-sync', daemon=True),
        threading.Thread(target=order_processor.process_orders_loop,
                          name='order-monitor', daemon=True),
    ]

    for t in threads:
        t.start()
        time.sleep(2)

    logger.info("Все контуры запущены: %s", ', '.join(t.name for t in threads))

    while not _shutdown_event.is_set():
        _shutdown_event.wait(1)

    logger.info("Ожидаем завершения потоков...")
    for t in threads:
        t.join(timeout=15)

    logger.info("Единый фоновый процесс остановлен")


if __name__ == "__main__":
    main()
