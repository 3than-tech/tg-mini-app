import json
import random
import string
import traceback
from datetime import date, datetime
from flask import Flask, request, jsonify, render_template_string
import sqlite3
import time
import hashlib
import logging
from logging.handlers import RotatingFileHandler
from config import SECRETS as secretss
import config
from db import get_connection
import os
import urllib3
import json
import requests
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
from datetime import datetime, timedelta
from requests.auth import HTTPBasicAuth


app = Flask(__name__)
app.secret_key = config.FLASK_SECRET_KEY

PAYKEEPER_SERVER = "https://vnskwear.server.paykeeper.ru"
PAYKEEPER_SECRET = secretss['paykeeper']
PAYKEEPER_LOG_FILE = 'paykeeper_log.txt'
PAYKEEPER_USERNAME = secretss['paykeeper_login']
PAYKEEPER_PASSWORD = secretss['paykeeper_password']

def setup_logging():
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    file_handler = RotatingFileHandler('log.txt', maxBytes=10 * 1024 * 1024, backupCount=5)
    file_handler.setLevel(logging.INFO)
    formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)
    return logger


logger = setup_logging()


def log_paykeeper_response(action, request_data, response_data, status_code=None):
    try:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        log_file = 'paykeeper_api_log.txt'

        with open(log_file, 'a', encoding='utf-8') as f:
            f.write(f"\n{'=' * 60}\n")
            f.write(f"TIMESTAMP: {timestamp}\n")
            f.write(f"ACTION: {action}\n")
            f.write(f"STATUS CODE: {status_code}\n")
            f.write(f"\nREQUEST PARAMS:\n{json.dumps(request_data, indent=2, ensure_ascii=False)}\n")
            f.write(f"\nRESPONSE:\n{json.dumps(response_data, indent=2, ensure_ascii=False)}\n")
            f.write(f"{'=' * 60}\n")
    except Exception as e:
        logger.error(f"Logging error: {e}")
def log_paykeeper_check(action, invoice_id, request_data, response_data, status_code=None):
    try:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        with open(PAYKEEPER_LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(f"\n{'='*60}\n")
            f.write(f"TIMESTAMP: {timestamp}\n")
            f.write(f"ACTION: {action}\n")
            f.write(f"INVOICE: {invoice_id}\n")
            if status_code:
                f.write(f"STATUS CODE: {status_code}\n")
            f.write(f"\nREQUEST:\n{json.dumps(request_data, indent=2, ensure_ascii=False)}\n")
            f.write(f"\nRESPONSE:\n{json.dumps(response_data, indent=2, ensure_ascii=False)}\n")
            f.write(f"{'='*60}\n")
    except Exception as e:
        print(f"Log error: {e}")

def log_paykeeper_response(action, request_data, response_data, status_code=None):
    try:
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        with open(PAYKEEPER_LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(f"\n{'=' * 50}\n")
            f.write(f"TIMESTAMP: {timestamp}\n")
            f.write(f"ACTION: {action}\n")
            f.write(f"STATUS CODE: {status_code}\n")
            f.write(f"\nREQUEST DATA:\n{json.dumps(request_data, indent=2, ensure_ascii=False)}\n")
            f.write(f"\nRESPONSE DATA:\n{json.dumps(response_data, indent=2, ensure_ascii=False)}\n")
            f.write(f"{'=' * 50}\n")

    except Exception as e:
        print(f"Ошибка записи в лог: {e}")

class Database:
    def __init__(self):
        self.init_db()

    def init_db(self):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS users
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER UNIQUE,
                         username TEXT,
                         first_name TEXT,
                         last_name TEXT,
                         email TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            c.execute('''CREATE TABLE IF NOT EXISTS user_balances
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER UNIQUE,
                         balance INTEGER DEFAULT 0,
                         updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            conn.commit()
            conn.close()
            conn = get_connection('transactions.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS transactions
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER,
                         amount INTEGER,
                         type TEXT,
                         description TEXT,
                         status TEXT DEFAULT 'completed',
                         invoice_id TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            conn.commit()
            conn.close()
            conn = get_connection('paykeeper.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS paykeeper_transactions
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER,
                         email TEXT,
                         amount INTEGER,
                         invoice_id TEXT UNIQUE,
                         paykeeper_id TEXT,
                         status TEXT DEFAULT 'pending',
                         payment_url TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         completed_at TIMESTAMP)''')
            conn.commit()
            conn.close()
            conn = get_connection('products.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS products
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         name TEXT UNIQUE,
                         sizes TEXT,
                         price INTEGER,
                         image_url TEXT,
                         description TEXT,
                         available_sizes TEXT,
                         images TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            try:
                c.execute("ALTER TABLE products ADD COLUMN images TEXT DEFAULT '[]'")
            except:
                pass
            conn.commit()
            conn.close()
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS orders
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER,
                         product_id INTEGER,
                         product_name TEXT,
                         product_type TEXT,
                         full_name TEXT,
                         email TEXT,
                         phone TEXT,
                         pvz_address TEXT,
                         telegram_username TEXT,
                         size TEXT,
                         win_code TEXT,
                         payment_method TEXT,
                         status TEXT DEFAULT 'new',
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            conn.commit()
            conn.close()
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS win_codes
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         code TEXT UNIQUE,
                         user_id INTEGER,
                         product_name TEXT,
                         product_price INTEGER,
                         status TEXT DEFAULT 'active',
                         used_in_order INTEGER DEFAULT 0,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         used_at TIMESTAMP)''')
            conn.commit()
            conn.close()
            conn = get_connection('admin.db')
            c = conn.cursor()
            c.execute('''CREATE TABLE IF NOT EXISTS admins
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER UNIQUE,
                         username TEXT,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            c.execute('''CREATE TABLE IF NOT EXISTS wheel_profit
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         current_profit INTEGER DEFAULT 0,
                         daily_profit INTEGER DEFAULT 0,
                         total_profit INTEGER DEFAULT 0,
                         last_reset_date DATE,
                         updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            c.execute('''CREATE TABLE IF NOT EXISTS user_wheel_stats
                        (id INTEGER PRIMARY KEY AUTOINCREMENT,
                         user_id INTEGER UNIQUE,
                         total_spent INTEGER DEFAULT 0,
                         total_won INTEGER DEFAULT 0,
                         created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                         updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
            admins = [
                (1488076193, 'admin'),
                (1078203548, 'admin2'),
                (6553608287, 'admin3')
            ]
            for user_id, username in admins:
                c.execute("INSERT OR IGNORE INTO admins (user_id, username) VALUES (?, ?)", (user_id, username))
            c.execute(
                "INSERT OR IGNORE INTO wheel_profit (id, current_profit, daily_profit, total_profit) VALUES (1, 0, 0, 0)")
            conn.commit()
            conn.close()
            logger.info("Базы данных инициализированы успешно")
        except Exception as e:
            logger.error(f"Ошибка инициализации БД: {str(e)}")
            logger.error(traceback.format_exc())

    def register_user(self, user_id, username, first_name, last_name, email=None):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            user = c.fetchone()
            if user:
                if email and email != user[5]:
                    c.execute("UPDATE users SET email = ? WHERE user_id = ?", (email, user_id))
            else:
                c.execute('''INSERT INTO users
                            (user_id, username, first_name, last_name, email)
                            VALUES (?, ?, ?, ?, ?)''',
                          (user_id, username, first_name, last_name, email))
            c.execute('''INSERT OR IGNORE INTO user_balances
                        (user_id, balance)
                        VALUES (?, 0)''',
                      (user_id,))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка регистрации пользователя {user_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def get_user_email(self, user_id):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute("SELECT email FROM users WHERE user_id = ?", (user_id,))
            result = c.fetchone()
            return result[0] if result else None
        except Exception as e:
            logger.error(f"Ошибка получения email пользователя {user_id}: {str(e)}")
            return None
        finally:
            conn.close()

    def update_user_email(self, user_id, email):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute("UPDATE users SET email = ? WHERE user_id = ?", (email, user_id))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка обновления email пользователя {user_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def get_or_create_user(self, user_id, username, first_name, last_name, email=None):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
            user = c.fetchone()
            if user:
                if email and not user[5]:
                    c.execute("UPDATE users SET email = ? WHERE user_id = ?", (email, user_id))
                if username or first_name or last_name:
                    c.execute('''UPDATE users SET
                                username = COALESCE(?, username),
                                first_name = COALESCE(?, first_name),
                                last_name = COALESCE(?, last_name)
                                WHERE user_id = ?''',
                              (username or user[2], first_name or user[3], last_name or user[4], user_id))
            else:
                c.execute('''INSERT INTO users
                            (user_id, username, first_name, last_name, email)
                            VALUES (?, ?, ?, ?, ?)''',
                          (user_id, username, first_name, last_name, email))
                c.execute('''INSERT OR IGNORE INTO user_balances
                            (user_id, balance)
                            VALUES (?, 0)''',
                          (user_id,))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка get_or_create_user {user_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def get_user_balance(self, user_id):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute("SELECT balance FROM user_balances WHERE user_id = ?", (user_id,))
            result = c.fetchone()
            if result:
                return result[0]
            else:
                c.execute('''INSERT OR IGNORE INTO user_balances
                            (user_id, balance)
                            VALUES (?, 0)''',
                          (user_id,))
                conn.commit()
                return 0
        except Exception as e:
            logger.error(f"Ошибка получения баланса пользователя {user_id}: {str(e)}")
            return 0
        finally:
            conn.close()

    def update_user_balance(self, user_id, amount):
        try:
            conn = get_connection('users.db')
            c = conn.cursor()
            c.execute("SELECT balance FROM user_balances WHERE user_id = ?", (user_id,))
            result = c.fetchone()
            if result:
                c.execute(
                    "UPDATE user_balances SET balance = balance + ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                    (amount, user_id))
            else:
                c.execute("INSERT INTO user_balances (user_id, balance) VALUES (?, ?)", (user_id, amount))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка обновления баланса пользователя {user_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def check_user_balance(self, user_id, required_amount):
        balance = self.get_user_balance(user_id)
        return balance >= required_amount

    def add_transaction(self, user_id, amount, transaction_type, description="", status="completed", invoice_id=None):
        try:
            conn = get_connection('transactions.db')
            c = conn.cursor()
            c.execute('''INSERT INTO transactions
                        (user_id, amount, type, description, status, invoice_id)
                        VALUES (?, ?, ?, ?, ?, ?)''',
                      (user_id, amount, transaction_type, description, status, invoice_id))
            transaction_id = c.lastrowid
            conn.commit()
            return transaction_id
        except Exception as e:
            logger.error(f"Ошибка добавления транзакции для пользователя {user_id}: {str(e)}")
            return None
        finally:
            conn.close()

    def create_paykeeper_transaction(self, user_id, email, amount):
        try:
            conn = get_connection('paykeeper.db')
            c = conn.cursor()
            invoice_id = f"inv_{user_id}_{int(time.time())}_{random.randint(1000, 9999)}"
            payment_url = f"{PAYKEEPER_SERVER}/create/"
            c.execute('''INSERT INTO paykeeper_transactions
                        (user_id, email, amount, invoice_id, status, payment_url)
                        VALUES (?, ?, ?, ?, 'pending', ?)''',
                      (user_id, email, amount, invoice_id, payment_url))
            conn.commit()
            return {
                'invoice_id': invoice_id,
                'payment_url': payment_url
            }
        except Exception as e:
            logger.error(f"Ошибка создания транзакции PayKeeper для пользователя {user_id}: {str(e)}")
            return None
        finally:
            conn.close()

    def update_paykeeper_transaction(self, invoice_id, paykeeper_id=None, payment_url=None, status=None):
        try:
            conn = get_connection('paykeeper.db')
            c = conn.cursor()
            updates = []
            params = []
            if paykeeper_id:
                updates.append("paykeeper_id = ?")
                params.append(paykeeper_id)
            if payment_url:
                updates.append("payment_url = ?")
                params.append(payment_url)
            if status:
                updates.append("status = ?")
                params.append(status)
                if status == 'completed':
                    updates.append("completed_at = CURRENT_TIMESTAMP")
            if updates:
                query = f"UPDATE paykeeper_transactions SET {', '.join(updates)} WHERE invoice_id = ?"
                params.append(invoice_id)
                c.execute(query, tuple(params))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка обновления транзакции PayKeeper {invoice_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def get_paykeeper_transaction(self, invoice_id):
        try:
            conn = get_connection('paykeeper.db')
            c = conn.cursor()
            c.execute("SELECT * FROM paykeeper_transactions WHERE invoice_id = ?", (invoice_id,))
            transaction = c.fetchone()
            if transaction:
                return {
                    'id': transaction[0],
                    'user_id': transaction[1],
                    'email': transaction[2],
                    'amount': transaction[3],
                    'invoice_id': transaction[4],
                    'paykeeper_id': transaction[5],
                    'status': transaction[6],
                    'payment_url': transaction[7],
                    'created_at': transaction[8],
                    'completed_at': transaction[9]
                }
            return None
        except Exception as e:
            logger.error(f"Ошибка получения транзакции PayKeeper {invoice_id}: {str(e)}")
            return None
        finally:
            conn.close()

    def mark_paykeeper_as_completed(self, invoice_id, paykeeper_id):
        try:
            transaction = self.get_paykeeper_transaction(invoice_id)
            if not transaction:
                logger.error(f"Транзакция {invoice_id} не найдена")
                return False
            user_id = transaction['user_id']
            amount = transaction['amount']
            success = self.update_paykeeper_transaction(invoice_id, paykeeper_id=paykeeper_id, status='completed')
            if not success:
                logger.error(f"Не удалось обновить статус транзакции PayKeeper {invoice_id}")
                return False
            success = self.update_user_balance(user_id, amount)
            if not success:
                logger.error(f"Не удалось обновить баланс пользователя {user_id}")
                return False
            transaction_id = self.add_transaction(
                user_id,
                amount,
                'deposit',
                f'Пополнение через PayKeeper (чек: {invoice_id}, PayKeeper ID: {paykeeper_id})',
                'completed',
                invoice_id
            )
            return True
        except Exception as e:
            logger.error(f"Ошибка завершения транзакции PayKeeper {invoice_id}: {str(e)}")
            logger.error(traceback.format_exc())
            return False

    def create_paykeeper_payment(self, user_id, email, amount):
        try:
            self.get_or_create_user(user_id, None, None, None, email)
            invoice = self.create_paykeeper_transaction(user_id, email, amount)
            if not invoice:
                return None
            order_id = invoice['invoice_id']
            service_name = f"Пополнение баланса на {amount}₽"
            client_email = email
            clientid = f"user_{user_id}"
            sign_string = f"{order_id};{amount};{PAYKEEPER_SECRET}"
            signature = hashlib.md5(sign_string.encode()).hexdigest()
            payment_url = invoice['payment_url']
            form_data = {
                'sum': str(amount),
                'orderid': order_id,
                'service_name': service_name,
                'client_email': client_email,
                'clientid': clientid,
                'sign': signature
            }
            return {
                'invoice_id': order_id,
                'payment_url': payment_url,
                'form_data': form_data
            }
        except Exception as e:
            logger.error(f"Ошибка создания платежа PayKeeper: {str(e)}")
            logger.error(traceback.format_exc())
            return None

    def add_product(self, name, sizes, price, image_url, description, available_sizes=None, images=None):
        try:
            conn = get_connection('products.db')
            c = conn.cursor()
            if available_sizes:
                available_sizes_json = json.dumps(available_sizes)
            else:
                size_list = [s.strip() for s in sizes.split(',')] if sizes else []
                available_sizes = {size: 10 for size in size_list}
                available_sizes_json = json.dumps(available_sizes)
            images_json = json.dumps(images if images else [])
            c.execute(
                "INSERT OR REPLACE INTO products (name, sizes, price, image_url, description, available_sizes, images) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (name, sizes, price, image_url, description, available_sizes_json, images_json))
            conn.commit()
        except Exception as e:
            logger.error(f"Ошибка добавления товара {name}: {str(e)}")
        finally:
            conn.close()

    def get_products(self):
        try:
            conn = get_connection('products.db')
            c = conn.cursor()
            c.execute("SELECT * FROM products ORDER BY name")
            products = c.fetchall()
            formatted_products = []
            for product in products:
                available_sizes = json.loads(product[6]) if product[6] else {}
                images = []
                if len(product) > 8 and product[7]:
                    try:
                        images = json.loads(product[7])
                    except:
                        images = []
                formatted_products.append({
                    'id': product[0],
                    'name': product[1],
                    'sizes': product[2],
                    'price': product[3],
                    'image_url': product[4],
                    'description': product[5],
                    'available_sizes': available_sizes,
                    'images': images
                })
            return formatted_products
        except Exception as e:
            logger.error(f"Ошибка получения товаров: {str(e)}")
            return []
        finally:
            conn.close()

    def get_product_by_id(self, product_id):
        try:
            conn = get_connection('products.db')
            c = conn.cursor()
            c.execute("SELECT * FROM products WHERE id = ?", (product_id,))
            product = c.fetchone()
            return product
        except Exception as e:
            logger.error(f"Ошибка получения товара по ID {product_id}: {str(e)}")
            return None
        finally:
            conn.close()

    def get_product_by_name(self, product_name):
        try:
            conn = get_connection('products.db')
            c = conn.cursor()
            c.execute("SELECT * FROM products WHERE name = ?", (product_name,))
            product = c.fetchone()
            return product
        except Exception as e:
            logger.error(f"Ошибка получения товара по имени {product_name}: {str(e)}")
            return None
        finally:
            conn.close()

    def update_product_sizes(self, product_id, available_sizes):
        try:
            conn = get_connection('products.db')
            c = conn.cursor()
            available_sizes_json = json.dumps(available_sizes)
            c.execute("UPDATE products SET available_sizes = ? WHERE id = ?", (available_sizes_json, product_id))
            conn.commit()
        except Exception as e:
            logger.error(f"Ошибка обновления размеров товара {product_id}: {str(e)}")
        finally:
            conn.close()

    def update_product_images(self, product_id, images):
        try:
            conn = get_connection('products.db')
            c = conn.cursor()
            images_json = json.dumps(images)
            c.execute("UPDATE products SET images = ? WHERE id = ?", (images_json, product_id))
            conn.commit()
        except Exception as e:
            logger.error(f"Ошибка обновления изображений товара {product_id}: {str(e)}")
        finally:
            conn.close()

    def reduce_size_quantity(self, product_id, size, quantity=1):
        try:
            product = self.get_product_by_id(product_id)
            if not product:
                return False
            available_sizes = json.loads(product[6] if product[6] else '{}')
            if size in available_sizes and available_sizes[size] >= quantity:
                available_sizes[size] -= quantity
                self.update_product_sizes(product_id, available_sizes)
                return True
            return False
        except Exception as e:
            logger.error(f"Ошибка уменьшения количества размера {size} товара {product_id}: {str(e)}")
            return False

    def check_size_availability(self, product_id, size):
        try:
            product = self.get_product_by_id(product_id)
            if not product:
                return False
            available_sizes = json.loads(product[6] if product[6] else '{}')
            return size in available_sizes and available_sizes[size] > 0
        except Exception as e:
            logger.error(f"Ошибка проверки доступности размера {size} товара {product_id}: {str(e)}")
            return False

    def create_order(self, user_id, product_id, product_name, product_type, full_name, email, phone, pvz_address,
                     telegram_username, size, win_code=None, payment_method='balance'):
        try:
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute('''INSERT INTO orders
                        (user_id, product_id, product_name, product_type, full_name, email, phone, pvz_address, telegram_username, size, win_code, payment_method)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                      (user_id, product_id, product_name, product_type, full_name, email, phone, pvz_address,
                       telegram_username, size, win_code, payment_method))
            order_id = c.lastrowid
            conn.commit()
            if win_code:
                self.mark_win_code_as_used(win_code, order_id)
            return order_id
        except Exception as e:
            logger.error(f"Ошибка создания заказа: {str(e)}")
            return None
        finally:
            conn.close()

    def generate_win_code(self, user_id, product_name, product_price):
        try:
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            while True:
                code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=12))
                c.execute("SELECT * FROM win_codes WHERE code = ?", (code,))
                if not c.fetchone():
                    break
            c.execute('''INSERT INTO win_codes
                        (code, user_id, product_name, product_price)
                        VALUES (?, ?, ?, ?)''',
                      (code, user_id, product_name, product_price))
            conn.commit()
            return code
        except Exception as e:
            logger.error(f"Ошибка генерации win-кода: {str(e)}")
            return None
        finally:
            conn.close()

    def check_win_code(self, code, user_id=None):
        try:
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            if user_id:
                c.execute(
                    "SELECT * FROM win_codes WHERE code = ? AND status = 'active' AND (user_id = ? OR user_id IS NULL)",
                    (code, user_id))
            else:
                c.execute("SELECT * FROM win_codes WHERE code = ? AND status = 'active'", (code,))
            win_code = c.fetchone()
            if not win_code:
                return None
            return {
                'id': win_code[0],
                'code': win_code[1],
                'user_id': win_code[2],
                'product_name': win_code[3],
                'product_price': win_code[4],
                'status': win_code[5],
                'used_in_order': win_code[6],
                'created_at': win_code[7],
                'used_at': win_code[8]
            }
        except Exception as e:
            logger.error(f"Ошибка проверки win-кода {code}: {str(e)}")
            return None
        finally:
            conn.close()

    def check_win_code_without_use(self, code, user_id=None):
        return self.check_win_code(code, user_id)

    def use_win_code(self, code, order_id=None):
        try:
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            conn.execute("BEGIN EXCLUSIVE TRANSACTION")
            c.execute("SELECT * FROM win_codes WHERE code = ? AND status = 'active'", (code,))
            win_code = c.fetchone()
            if not win_code:
                conn.rollback()
                return False
            if order_id:
                c.execute(
                    "UPDATE win_codes SET status = 'used', used_in_order = ?, used_at = CURRENT_TIMESTAMP WHERE code = ?",
                    (order_id, code))
            else:
                c.execute("UPDATE win_codes SET status = 'used', used_at = CURRENT_TIMESTAMP WHERE code = ?", (code,))
            conn.commit()
            return True
        except Exception as e:
            conn.rollback()
            logger.error(f"Ошибка использования win-кода {code}: {str(e)}")
            return False
        finally:
            conn.close()

    def mark_win_code_as_used(self, code, order_id):
        return self.use_win_code(code, order_id)

    def get_win_codes(self, limit=100, offset=0, user_id=None, status=None):
        try:
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            query = "SELECT * FROM win_codes WHERE 1=1"
            params = []
            if user_id:
                query += " AND user_id = ?"
                params.append(user_id)
            if status:
                query += " AND status = ?"
                params.append(status)
            query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
            params.extend([limit, offset])
            c.execute(query, tuple(params))
            win_codes = c.fetchall()
            formatted_codes = []
            for code in win_codes:
                formatted_codes.append({
                    'id': code[0],
                    'code': code[1],
                    'user_id': code[2],
                    'product_name': code[3],
                    'product_price': code[4],
                    'status': code[5],
                    'used_in_order': code[6],
                    'created_at': code[7],
                    'used_at': code[8]
                })
            return formatted_codes
        except Exception as e:
            logger.error(f"Ошибка получения win-кодов: {str(e)}")
            return []
        finally:
            conn.close()

    def delete_win_code(self, code_id):
        try:
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            c.execute("DELETE FROM win_codes WHERE id = ?", (code_id,))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка удаления win-кода {code_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def get_win_code_stats(self):
        try:
            conn = get_connection('win_codes.db')
            c = conn.cursor()
            c.execute("SELECT COUNT(*) FROM win_codes")
            total = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM win_codes WHERE status = 'active'")
            active = c.fetchone()[0]
            c.execute("SELECT COUNT(*) FROM win_codes WHERE status = 'used'")
            used = c.fetchone()[0]
            c.execute("SELECT SUM(product_price) FROM win_codes WHERE status = 'used'")
            total_value = c.fetchone()[0] or 0
            return {
                'total': total,
                'active': active,
                'used': used,
                'total_value': total_value
            }
        except Exception as e:
            logger.error(f"Ошибка получения статистики win-кодов: {str(e)}")
            return {'total': 0, 'active': 0, 'used': 0, 'total_value': 0}
        finally:
            conn.close()

    def get_wheel_profit(self):
        try:
            conn = get_connection('admin.db')
            c = conn.cursor()
            c.execute("SELECT * FROM wheel_profit WHERE id = 1")
            profit = c.fetchone()
            if profit:
                return {
                    'current_profit': profit[1],
                    'daily_profit': profit[2],
                    'total_profit': profit[3],
                    'last_reset_date': profit[4]
                }
            return {'current_profit': 0, 'daily_profit': 0, 'total_profit': 0, 'last_reset_date': None}
        except Exception as e:
            logger.error(f"Ошибка получения прибыли рулетки: {str(e)}")
            return {'current_profit': 0, 'daily_profit': 0, 'total_profit': 0, 'last_reset_date': None}
        finally:
            conn.close()

    def update_wheel_profit(self, add_profit=0, is_daily_reset=False, extra_daily_profit=0):
        try:
            conn = get_connection('admin.db')
            c = conn.cursor()
            profit = self.get_wheel_profit()
            today = date.today()
            if profit['last_reset_date']:
                last_reset = datetime.strptime(profit['last_reset_date'], '%Y-%m-%d').date()
                if last_reset != today:
                    profit['daily_profit'] = 0
                    profit['last_reset_date'] = today
            else:
                profit['last_reset_date'] = today
            if is_daily_reset:
                daily_increment = profit['current_profit'] + extra_daily_profit
                profit['daily_profit'] += daily_increment
                profit['current_profit'] = 0
            else:
                profit['current_profit'] += add_profit
                profit['total_profit'] += add_profit
            c.execute('''INSERT OR REPLACE INTO wheel_profit
                        (id, current_profit, daily_profit, total_profit, last_reset_date, updated_at)
                        VALUES (1, ?, ?, ?, ?, CURRENT_TIMESTAMP)''',
                      (profit['current_profit'], profit['daily_profit'], profit['total_profit'],
                       profit['last_reset_date']))
            conn.commit()
            return profit
        except Exception as e:
            logger.error(f"Ошибка обновления прибыли рулетки: {str(e)}")
            return profit
        finally:
            conn.close()

    def get_user_wheel_stats(self, user_id):
        try:
            conn = get_connection('admin.db')
            c = conn.cursor()
            c.execute("SELECT * FROM user_wheel_stats WHERE user_id = ?", (user_id,))
            stats = c.fetchone()
            if stats:
                return {
                    'user_id': stats[1],
                    'total_spent': stats[2],
                    'total_won': stats[3]
                }
            return {'user_id': user_id, 'total_spent': 0, 'total_won': 0}
        except Exception as e:
            logger.error(f"Ошибка получения статистики рулетки пользователя {user_id}: {str(e)}")
            return {'user_id': user_id, 'total_spent': 0, 'total_won': 0}
        finally:
            conn.close()

    def update_user_wheel_stats(self, user_id, add_spent=0, add_won=0):
        try:
            conn = get_connection('admin.db')
            c = conn.cursor()
            stats = self.get_user_wheel_stats(user_id)
            stats['total_spent'] += add_spent
            stats['total_won'] += add_won
            c.execute('''INSERT OR REPLACE INTO user_wheel_stats
                        (user_id, total_spent, total_won, updated_at)
                        VALUES (?, ?, ?, CURRENT_TIMESTAMP)''',
                      (user_id, stats['total_spent'], stats['total_won']))
            conn.commit()
            return stats
        except Exception as e:
            logger.error(f"Ошибка обновления статистики рулетки пользователя {user_id}: {str(e)}")
            return stats
        finally:
            conn.close()

    def get_all_orders(self, limit=100, offset=0):
        try:
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ? OFFSET ?", (limit, offset))
            orders = c.fetchall()
            formatted_orders = []
            for order in orders:
                formatted_orders.append({
                    'id': order[0],
                    'user_id': order[1],
                    'product_id': order[2],
                    'product_name': order[3],
                    'product_type': order[4],
                    'full_name': order[5],
                    'email': order[6],
                    'phone': order[7],
                    'pvz_address': order[8],
                    'telegram_username': order[9],
                    'size': order[10],
                    'win_code': order[11],
                    'payment_method': order[12],
                    'status': order[13],
                    'created_at': order[14]
                })
            return formatted_orders
        except Exception as e:
            logger.error(f"Ошибка получения заказов: {str(e)}")
            return []
        finally:
            conn.close()

    def get_order_by_id(self, order_id):
        try:
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
            order = c.fetchone()
            if order:
                return {
                    'id': order[0],
                    'user_id': order[1],
                    'product_id': order[2],
                    'product_name': order[3],
                    'product_type': order[4],
                    'full_name': order[5],
                    'email': order[6],
                    'phone': order[7],
                    'pvz_address': order[8],
                    'telegram_username': order[9],
                    'size': order[10],
                    'win_code': order[11],
                    'payment_method': order[12],
                    'status': order[13],
                    'created_at': order[14]
                }
            return None
        except Exception as e:
            logger.error(f"Ошибка получения заказа {order_id}: {str(e)}")
            return None
        finally:
            conn.close()

    def get_orders_by_user_id(self, user_id, limit=100, offset=0):
        try:
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute("SELECT * FROM orders WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                      (user_id, limit, offset))
            orders = c.fetchall()
            formatted_orders = []
            for order in orders:
                formatted_orders.append({
                    'id': order[0],
                    'user_id': order[1],
                    'product_id': order[2],
                    'product_name': order[3],
                    'product_type': order[4],
                    'full_name': order[5],
                    'email': order[6],
                    'phone': order[7],
                    'pvz_address': order[8],
                    'telegram_username': order[9],
                    'size': order[10],
                    'win_code': order[11],
                    'payment_method': order[12],
                    'status': order[13],
                    'created_at': order[14]
                })
            return formatted_orders
        except Exception as e:
            logger.error(f"Ошибка получения заказов пользователя {user_id}: {str(e)}")
            return []
        finally:
            conn.close()

    def update_order_status(self, order_id, status):
        try:
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка обновления статуса заказа {order_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def delete_order(self, order_id):
        try:
            conn = get_connection('orders.db')
            c = conn.cursor()
            c.execute("DELETE FROM orders WHERE id = ?", (order_id,))
            conn.commit()
            return True
        except Exception as e:
            logger.error(f"Ошибка удаления заказа {order_id}: {str(e)}")
            return False
        finally:
            conn.close()

    def get_pending_paykeeper_transactions(self, user_id):
        try:
            conn = get_connection('paykeeper.db')
            c = conn.cursor()
            c.execute(
                "SELECT id, user_id, email, amount, invoice_id, paykeeper_id, status, payment_url, created_at FROM paykeeper_transactions WHERE user_id = ? AND status = 'pending' ORDER BY created_at DESC",
                (user_id,))
            rows = c.fetchall()
            conn.close()
            res = []
            for r in rows:
                res.append({
                    'id': r[0],
                    'user_id': r[1],
                    'email': r[2],
                    'amount': r[3],
                    'invoice_id': r[4],
                    'paykeeper_id': r[5],
                    'status': r[6],
                    'payment_url': r[7],
                    'created_at': r[8]
                })
            return res
        except Exception as e:
            logger.error(f"Ошибка получения отложенных транзакций PayKeeper для пользователя {user_id}: {str(e)}")
            return []


db = Database()

PVZ_SDEK_LIST = [
    "RBC2 - Россия - Рубцовск, ПВЗ СДЭК: 658201, Россия, Алтайский край, Рубцовск, ул. Октябрьская, 104",
    "ABI1 - Россия - Абинск, ПВЗ СДЭК: 353320, Россия, Краснодарский край, Абинск, ул. Советов, 2",
    "ABI2 - Россия - Абинск, ПВЗ СДЭК: 353320, Россия, Краснодарский край, Абинск, пр-т. Комсомольский, 110А/3",
    "ABK1 - Россия - Абакан, ПВЗ СДЭК: 655001, Россия, Республика Хакасия, Абакан, ул. Чертыгашева, 126, 13",
    "ABK2 - Россия - Абакан, ПВЗ СДЭК: 655016, Россия, Республика Хакасия, Абакан, ул. Кирова, 251В",
    "ABK7 - Россия - Абакан, ПВЗ СДЭК: 655004, Россия, Республика Хакасия, Абакан, ул. Кирова, 179, оф. 196н",
    "ABK9 - Россия - Абакан, ПВЗ СДЭК: 655017, Россия, Республика Хакасия, Абакан, ул. Дружбы народов, 2А стр. 1, 7Н",
    "ACH1 - Россия - Ачхой-Мартан, ПВЗ СДЭК: 366612, Россия, Чеченская Республика, Ачхой-Мартан, ул. Кадырова, 44",
    "ACHN4 - Россия - Ачинск, ПВЗ СДЭК: 662152, Россия, Красноярский край, Ачинск, ул. Профсоюзная, 7",
    "ACHN5 - Россия - Ачинск, ПВЗ СДЭК: 662150, Россия, Красноярский край, Ачинск, 7 Микрорайон, 6",
    "ACHN6 - Россия - Ачинск, ПВЗ СДЭК: 662153, Россия, Красноярский край, Ачинск, УЛ. КАЛИНИНА, 6, 32",
    "ADY1 - Россия - Новая Адыгея, ПВЗ СДЭК: 385121, Россия, Адыгея, Новая Адыгея, ул. Урюковая, 12",
    "ADY3 - Россия - Адыгейск, ПВЗ СДЭК: 385200, Россия, Адыгея, Адыгейск, Чайковского, 4а/4",
    "ADY4 - Россия - Новая Адыгея, ПВЗ СДЭК: 385121, Россия, Адыгея, Новая Адыгея, ул. Бжегокайская, 31/9, корп. 1, пом. 2",
    "AGR1 - Россия - Агрыз, ПВЗ СДЭК: 422230, Россия, Татарстан, Агрыз, ул. Карла Маркса, 16",
    "AKHT1 - Россия - Приморско-Ахтарск, ПВЗ СДЭК: 353862, Россия, Краснодарский край, Приморско-Ахтарск, ул. Фестивальная, 57 Б",
    "AKHT3 - Россия - Ахтубинск, ПВЗ СДЭК: 416506, Россия, Астраханская область, Ахтубинск, ул. Циолковского, 1а",
    "AKHT4 - Россия - Ахтубинск, ПВЗ СДЭК: 416500, Россия, Астраханская область, Ахтубинск, ул. Волгоградская, 97",
    "AKHT5 - Россия - Ахтырский, ПВЗ СДЭК: 353300, Россия, Краснодарский край, Ахтырский, ул. Советская, 1",
    "AKS1 - Россия - Аксай, ПВЗ СДЭК: 346720, Россия, Ростовская область, Аксай, ул. Садовая, 31 ",
    "AKS2 - Россия - Аксай, ПВЗ СДЭК: 346720, Россия, Ростовская область, Аксай, проспект Ленина, 12",
    "ALA1 - Россия - Алапаевск, ПВЗ СДЭК: 624600, Россия, Свердловская область, Алапаевск, ул. 3-го Интернационала, 22",
    "ALA2 - Россия - Алатырь, ПВЗ СДЭК: 429820, Россия, Чувашская Республика - Чувашия, Алатырь, ул. Гагарина, 2А",
    "ALD1 - Россия - Алдан, ПВЗ СДЭК: 678900, Россия, Республика Саха (Якутия), Алдан, ул. Октябрьская, 25",
    "ALSH1 - Россия - Алушта, ПВЗ СДЭК: 298510, Россия, Республика Крым, Алушта, ул. Таврическая, 4а",
    "ALSH3 - Россия - Алушта, ПВЗ СДЭК: 298517, Россия, Республика Крым, Алушта, ул. Ялтинская, 1",
    "ALT1 - Россия - Альметьевск, ПВЗ СДЭК: 423450, Россия, Татарстан, Альметьевск, ул. Чехова, 19",
    "ALT2 - Россия - Альметьевск, ПВЗ СДЭК: 423457, Россия, Татарстан, Альметьевск, ул. Мира, 2",
    "ALT3 - Россия - Альметьевск, ПВЗ СДЭК: 423450, Россия, Татарстан, Альметьевск, ул. Ленина, 140, пом. 1",
    "ALT4 - Россия - Альметьевск, ПВЗ СДЭК: 423462, Россия, Татарстан, Альметьевск, ул. Советская, 184А, №16",
    "ALT5 - Россия - Алтайское, ПВЗ СДЭК: 659651, Россия, Алтайский край, Алтайское, ул. Советская, 148",
    "ALV2 - Россия - Алексеевка, Алексеевский г/о, ПВЗ СДЭК: 309850, Россия, Белгородская область, Алексеевка, Алексеевский г/о, ул. Победы, 191",
    "ALV3 - Россия - Александров, Владимирская область, ПВЗ СДЭК: 601650, Россия, Владимирская область, Александров, Владимирская область, ул. Институтская, 10",
    "ALV5 - Россия - Александров, Владимирская область, ПВЗ СДЭК: 601655, Россия, Владимирская область, Александров, Владимирская область, ул. Терешковой, 6",
    "AMU2 - Россия - Амурск, ПВЗ СДЭК: 682640, Россия, Хабаровский край, Амурск, Пр-т Строителей, 38",
    "ANP1 - Россия - Анапа, ПВЗ СДЭК: 353440, Россия, Краснодарский край, Анапа, ул. Крымская, 218, 19",
    "ANP2 - Россия - Анапа, ПВЗ СДЭК: 353451, Россия, Краснодарский край, Анапа, ул. Гребенская, 111",
    "ANP4 - Россия - Анапа, ПВЗ СДЭК: 353454, Россия, Краснодарский край, Анапа, ул. Ленина, 195",
    "ANP5 - Россия - Анапа, ПВЗ СДЭК: 353440, Россия, Краснодарский край, Анапа, ул. Крылова, 23/1",
    "ANP8 - Россия - Анапа, ПВЗ СДЭК: 353445, Россия, Краснодарский край, Анапа, Анапское шоссе, 30, пом. 5",
    "ANP10 - Россия - Анапа, ПВЗ СДЭК: 353440, Россия, Краснодарский край, Анапа, ул.Терская, 76а",
    "ANP13 - Россия - Анапа, ПВЗ СДЭК: 353454, Россия, Краснодарский край, Анапа, ул. Объездная, 9",
    "ANZH2 - Россия - Анжеро-Судженск, ПВЗ СДЭК: 652470, Россия, Кемеровская область - Кузбасс, Анжеро-Судженск, ул. Желябова, 3",
    "APR1 - Россия - Апрелевка, ПВЗ СДЭК: 143360, Россия, Московская область, Апрелевка, ул. Парковая, 3",
    "APR2 - Россия - Апрелевка, ПВЗ СДЭК: 143360, Россия, Московская область, Апрелевка, ул. Дубки, 11",
    "APSH1 - Россия - Апшеронск, ПВЗ СДЭК: 352690, Россия, Краснодарский край, Апшеронск, ул. Партизанская, 73Е",
    "APSH2 - Россия - Апшеронск, ПВЗ СДЭК: 352690, Россия, Краснодарский край, Апшеронск, ул. Ленина, 71",
    "APT3 - Россия - Апатиты, ПВЗ СДЭК: 184209, Россия, Мурманская область, Апатиты, ул. Космонавтов, 3",
    "ARG1 - Россия - Аргун, ПВЗ СДЭК: 366281, Россия, Чеченская Республика, Аргун, ул. Кадырова, 87А",
    "ARKH2 - Россия - Архангельск, ПВЗ СДЭК: 163051, Россия, Архангельская область, Архангельск, ул. Гагарина, 42,",
    "ARKH3 - Россия - Архангельск, ПВЗ СДЭК: 163002, Россия, Архангельская область, Архангельск, Ленинградский проспект, 40 стр.3",
    "ARKH6 - Россия - Архангельск, ПВЗ СДЭК: 163000, Россия, Архангельская область, Архангельск, пр-т. Троицкий, 20",
    "ARKH9 - Россия - Архангельск, ПВЗ СДЭК: 163051, Россия, Архангельская область, Архангельск, Ул. Воскресенская, 114",
    "ARKH10 - Россия - Архангельск, ПВЗ СДЭК: 163020, Россия, Архангельская область, Архангельск, ул. Терехина, 5",
    "ARKH52 - Россия - Архипо-Осиповка, ПВЗ СДЭК: 353485, Россия, Краснодарский край, Архипо-Осиповка, ул. Ленина, 70А",
    "ARM6 - Россия - Армавир, ПВЗ СДЭК: 352902, Россия, Краснодарский край, Армавир, ул. Желябова, 2",
    "ARM7 - Россия - Армавир, ПВЗ СДЭК: 352932, Россия, Краснодарский край, Армавир, ул. Советской Армии, 97, 27",
    "ARM9 - Россия - Армавир, ПВЗ СДЭК: 352900, Россия, Краснодарский край, Армавир, ул. Ефремова, 31/33",
    "ARM10 - Россия - Армянск, ПВЗ СДЭК: 296012, Россия, Республика Крым, Армянск, мкр. им. Генерала Васильева, 23",
    "ARM12 - Россия - Армавир, ПВЗ СДЭК: 352900, Россия, Краснодарский край, Армавир, ул. Мира, 48",
    "ARM13 - Россия - Армавир, ПВЗ СДЭК: 352924, Россия, Краснодарский край, Армавир, ул. Советской Армии, 32",
    "ARS2 - Россия - Арзамас, ПВЗ СДЭК: 607220, Россия, Нижегородская область, Арзамас, ул. Кольцова, 4",
    "ARS4 - Россия - Арзамас, ПВЗ СДЭК: 607230, Россия, Нижегородская область, Арзамас, ул. Парковая, 1Г",
    "ARS5 - Россия - Арск, ПВЗ СДЭК: 422000, Россия, Татарстан, Арск, ул. Банковская, 1",
    "ARS7 - Россия - Арзамас, ПВЗ СДЭК: 607220, Россия, Нижегородская область, Арзамас, ул. Володарского, 83/2",
    "ART2 - Россия - Арти, ПВЗ СДЭК: 623340, Россия, Свердловская область, Арти, ул. Ленина, 57",
    "ARV1 - Россия - Арсеньев, ПВЗ СДЭК: 692331, Россия, Приморский край, Арсеньев, ул. Ломоносова, 17",
    "ARX4 - Россия - Архангельск, ПВЗ СДЭК: 163001, Россия, Архангельская область, Архангельск, наб. Северной двины, 24",
    "ASB2 - Россия - Асбест, Асбестовский г/о, ПВЗ СДЭК: 624269, Россия, Свердловская область, Асбест, Асбестовский г/о, ул. Ленинградская, 41",
    "ASHA2 - Россия - Аша, Ашинский район, ПВЗ СДЭК: 456010, Россия, Челябинская область, Аша, Ашинский район, ул. Ленина, 30",
    "ASI2 - Россия - Асино, ПВЗ СДЭК: 636840, Россия, Томская область, Асино, ул. Ленина, 33, 10",
    "AST9 - Россия - Астрахань, ПВЗ СДЭК: 414056, Россия, Астраханская область, Астрахань, ул. Бертюльская, 7",
    "AST13 - Россия - Астрахань, ПВЗ СДЭК: 414000, Россия, Астраханская область, Астрахань, ул. Куликова, 46",
    "AST14 - Россия - Астрахань, ПВЗ СДЭК: 414052, Россия, Астраханская область, Астрахань, ул. Яблочкова, 42",
    "AST21 - Россия - Астрахань, ПВЗ СДЭК: 414024, Россия, Астраханская область, Астрахань, ул. Боевая, 10/20",
    "AST24 - Россия - Астрахань, ПВЗ СДЭК: 414000, Россия, Астраханская область, Астрахань, Ул.Адмиралтейская, 35",
    "AST27 - Россия - Астрахань, ПВЗ СДЭК: 414004, Россия, Астраханская область, Астрахань, ул. Софьи Перовской, 79",
    "AST29 - Россия - Астрахань, ПВЗ СДЭК: 414032, Россия, Астраханская область, Астрахань, ул. Бабаевского, 1 к 1",
    "AST40 - Россия - Астрахань, ПВЗ СДЭК: 414056, Россия, Астраханская область, Астрахань, ул. Савушкина, 12А",
    "AST43 - Россия - Астрахань, ПВЗ СДЭК: 414011, Россия, Астраханская область, Астрахань, ул. Дзержинского, 2",
    "AST45 - Россия - Астрахань, ПВЗ СДЭК: 414024, Россия, Астраханская область, Астрахань, ул. Кирова, 84",
    "AST117 - Россия - Астрахань, ПВЗ СДЭК: 414051, Россия, Астраханская область, Астрахань, ул. Адмирала Нахимова, 95А",
    "ATK1 - Россия - Аткарск, ПВЗ СДЭК: 412420, Россия, Саратовская область, Аткарск, ул. Ленина, 75А",
    "ATM11 - Россия - Артем, ПВЗ СДЭК: 692760, Россия, Приморский край, Артем, ул. Октябрьская, 5",
    "AVA2 - Россия - Рославль, Рославльский район, ПВЗ СДЭК: 216500, Россия, Смоленская область, Рославль, Рославльский район, ул. Советская, 74",
    "AVI1 - Россия - Авило-Успенка, ПВЗ СДЭК: 346960, Россия, Ростовская область, Авило-Успенка, ул. Кооперативная, 47А",
    "AZK1 - Россия - Азнакаево, ПВЗ СДЭК: 423330, Россия, Татарстан, Азнакаево, ул. Ленина, 16",
    "AZV1 - Россия - Азов, ПВЗ СДЭК: 346782, Россия, Ростовская область, Азов, ул. Измайлова, 55",
    "BAB1 - Россия - Бабаюрт, ПВЗ СДЭК: 368060, Россия, Дагестан, Бабаюрт, ул. Шпигуна, 67с",
    "BAG1 - Россия - Багаевская, ПВЗ СДЭК: 346611, Россия, Ростовская область, Багаевская, ул. Московская, 30",
    "BAK2 - Россия - Баксан, ПВЗ СДЭК: 361534, Россия, Кабардино-Балкария, Баксан, пр-т. Ленина, 76а",
    "BAL1 - Россия - Балабаново, Боровский район, ПВЗ СДЭК: 249000, Россия, Калужская область, Балабаново, Боровский район, ул.Боровская, 62",
    "BAL2 - Россия - посёлок Балезино, Балезинский район, ПВЗ СДЭК: 427550, Россия, Удмуртия, посёлок Балезино, Балезинский район, ул. Советская, 12",
    "BAL4 - Россия - Балтийск, ПВЗ СДЭК: 238520, Россия, Калининградская область, Балтийск, пр-т. Ленина, 24/1",
    "BAR6 - Россия - Барыш, ПВЗ СДЭК: 433750, Россия, Ульяновская область, Барыш, ул. Тростинского, 11А",
    "BAY1 - Россия - Байконур, ПВЗ СДЭК: 468320, Россия, Байконур, Байконур, ул. Мира, 11Б",
    "BDB4 - Россия - Бодайбо, ПВЗ СДЭК: 666901, Россия, Иркутская область, Бодайбо, ул.Мира, 7",
    "BER1 - Россия - Березовский, Берёзовский г/о, ПВЗ СДЭК: 623701, Россия, Свердловская область, Березовский, Берёзовский г/о, ул. Восточная, 11",
    "BER2 - Россия - Березовский, Берёзовский г/о, ПВЗ СДЭК: 623702, Россия, Свердловская область, Березовский, Берёзовский г/о, ул. Гагарина, 21",
    "BER8 - Россия - Березовский, Берёзовский г/о, ПВЗ СДЭК: 623704, Россия, Свердловская область, Березовский, Берёзовский г/о, ул. Чапаева, 39/39",
    "BEZ1 - Россия - Бежецк, ПВЗ СДЭК: 171988, Россия, Тверская область, Бежецк, ул. Красноармейская, 4А",
    "BIK1 - Россия - Бирск, ПВЗ СДЭК: 452450, Россия, Республика Башкортостан, Бирск, Октябрьская площадь, 3",
    "BIK2 - Россия - Бикин, ПВЗ СДЭК: 682971, Россия, Хабаровский край, Бикин, ул. Лазо, 144, 10",
    "BIS1 - Россия - Бисерово, Богородский городской округ, ПВЗ СДЭК: 142451, Россия, Московская область, Бисерово, Богородский городской округ, мкр. Новое Бисерово-2, 10",
    "BKHS1 - Россия - Бахчисарай, Бахчисарайский район, ПВЗ СДЭК: 298400, Россия, Республика Крым, Бахчисарай, Бахчисарайский район, ул. Фрунзе, 28",
    "BKM3 - Россия - Большой Камень, г/о Большой Камень, ПВЗ СДЭК: 692804, Россия, Приморский край, Большой Камень, г/о Большой Камень, ул. Карла Маркса, 10а",
    "BKR1 - Россия - Белая Калитва, ПВЗ СДЭК: 347045, Россия, Ростовская область, Белая Калитва, ул. Вокзальная, 378А",
    "BKR2 - Россия - Белогорск, Крым, ПВЗ СДЭК: 297600, Россия, Республика Крым, Белогорск, Крым, ул. Чобан-Заде, ,2а",
    "BLA2 - Россия - Благодарный, ПВЗ СДЭК: 356420, Россия, Ставропольский край, Благодарный, пер. Фрунзе, 4а",
    "BLD6 - Россия - Белгород, ПВЗ СДЭК: 308009, Россия, Белгородская область, Белгород, ул. Михайловское шоссе, 31В",
    "BLD8 - Россия - Белгород, ПВЗ СДЭК: 308033, Россия, Белгородская область, Белгород, ул. Губкина, 38а",
    "BLD9 - Россия - Белгород, ПВЗ СДЭК: 308000, Россия, Белгородская область, Белгород, пр-т Богдана Хмельницкого, 102",
    "BLD12 - Россия - Белгород, ПВЗ СДЭК: 308000, Россия, Белгородская область, Белгород, пр-т Славы, 21А",
    "BLD13 - Россия - Белгород, ПВЗ СДЭК: 308024, Россия, Белгородская область, Белгород, ул. 5 августа, 1А",
    "BLD15 - Россия - Белгород, ПВЗ СДЭК: 308002, Россия, Белгородская область, Белгород, пр-т Богдана Хмельницкого, 60А",
    "BLD16 - Россия - Белгород, ПВЗ СДЭК: 308036, Россия, Белгородская область, Белгород, ул. Есенина, 8",
    "BLD42 - Россия - Белгород, ПВЗ СДЭК: 308015, Россия, Белгородская область, Белгород, ул. Гостенская, 16",
    "BLD49 - Россия - Белгород, ПВЗ СДЭК: 308009, Россия, Белгородская область, Белгород, ул. Харьковская, 34, корп.1",
    "BLG2 - Россия - Благовещенск, ПВЗ СДЭК: 675016, Россия, Амурская область, Благовещенск, ул. Тенистая, 101а",
    "BLG5 - Россия - Благовещенск, ПВЗ СДЭК: 675000, Россия, Амурская область, Благовещенск, ул. Кузнечная, 63",
    "BLG6 - Россия - Благовещенск, ПВЗ СДЭК: 675011, Россия, Амурская область, Благовещенск, ул. Калинина, 29/1",
    "BLG9 - Россия - Благовещенск, Башкортостан, ПВЗ СДЭК: 453430, Россия, Республика Башкортостан, Благовещенск, Башкортостан, ул. Демьяна Бедного, 85Б",
    "BLG11 - Россия - Благовещенск, ПВЗ СДЭК: 675000, Россия, Амурская область, Благовещенск, ул. Октябрьская, 162",
    "BLG13 - Россия - Благовещенка, Благовещенский район, ПВЗ СДЭК: 658670, Россия, Алтайский край, Благовещенка, Благовещенский район, ул. Кучеровых, 44",
    "BLG14 - Россия - Благовещенск, ПВЗ СДЭК: 675027, Россия, Амурская область, Благовещенск, ул. Игнатьевское шоссе, 10/6",
    "BLG20 - Россия - Благовещенск, ПВЗ СДЭК: 675000, Россия, Амурская область, Благовещенск, ул. Театральная, 295/2",
    "BLG25 - Россия - Благовещенск, ПВЗ СДЭК: 675002, Россия, Амурская область, Благовещенск, ул. Чайковского, 27",
    "BLK5 - Россия - Балаково, ПВЗ СДЭК: 413859, Россия, Саратовская область, Балаково, Саратовское шоссе, 52/5",
    "BLK6 - Россия - Белогорск, ПВЗ СДЭК: 676850, Россия, Амурская область, Белогорск, ул. Ленина, 50",
    "BLK7 - Россия - Балаково, ПВЗ СДЭК: 413863, Россия, Саратовская область, Балаково, ул. Степная, 23/2",
    "BLK9 - Россия - Балаково, ПВЗ СДЭК: 413865, Россия, Саратовская область, Балаково, ул. Ленина, 117",
    "BLK10 - Россия - Балаково, ПВЗ СДЭК: 413860, Россия, Саратовская область, Балаково, пр-т Героев, 2Б",
    "BLKH1 - Россия - Белокуриха, ПВЗ СДЭК: 659900, Россия, Алтайский край, Белокуриха, ул. Советская, 5А",
    "BLKH3 - Россия - Белокуриха, ПВЗ СДЭК: 659900, Россия, Алтайский край, Белокуриха, ул. Славского, 43/1",
    "BLO2 - Россия - Белово, Беловский г/о, ПВЗ СДЭК: 652612, Россия, Кемеровская область - Кузбасс, Белово, Беловский г/о, пер. Почтовый, 47",
    "BLO3 - Россия - Белово, Беловский г/о, ПВЗ СДЭК: 652600, Россия, Кемеровская область - Кузбасс, Белово, Беловский г/о, Пер. Цинкзаводской, 19",
    "BLR2 - Россия - Белоярский, ХМАО, ПВЗ СДЭК: 628163, Россия, Ханты-Мансийский автономный округ - Югра, Белоярский, ХМАО, ул. Лысюка, 10А",
    "BLS2 - Россия - Белореченск, ПВЗ СДЭК: 352632, Россия, Краснодарский край, Белореченск, ул. Гоголя, 27",
    "BLS3 - Россия - Белореченск, ПВЗ СДЭК: 352634, Россия, Краснодарский край, Белореченск, ул. Первомайская, 146А/1",
    "BLSH3 - Россия - Балашиха, ПВЗ СДЭК: 143900, Россия, Московская область, Балашиха, пр-т Ленина, 8",
    "BLSH4 - Россия - Балашиха, ПВЗ СДЭК: 143905, Россия, Московская область, Балашиха, ул. Объединения, 9/28",
    "BLSH6 - Россия - Балашиха, ПВЗ СДЭК: 143902, Россия, Московская область, Балашиха, ул. Советская, 56",
    "BLSH10 - Россия - Балашиха, ПВЗ СДЭК: 143907, Россия, Московская область, Балашиха, пр-т. Ленина, 32Б",
    "BLSH14 - Россия - Балашиха, ПВЗ СДЭК: 143903, Россия, Московская область, Балашиха, ТЦ М7, Шоссе энтузиастов владение, 1А, лит. 6В, 1 этаж, пом. 11",
    "BLSH18 - Россия - Балашиха, ПВЗ СДЭК: 143903, Россия, Московская область, Балашиха, ЗАВОДСКОЙ ПРОЕЗД, 4",
    "BLSH28 - Россия - Балашиха, ПВЗ СДЭК: 143900, Россия, Московская область, Балашиха, ул.Твардовского, 38",
    "BLSH29 - Россия - Балашиха, ПВЗ СДЭК: 143913, Россия, Московская область, Балашиха, ул. Кожедуба, 4",
    "BLSH31 - Россия - Балашиха, ПВЗ СДЭК: 143909, Россия, Московская область, Балашиха, ул. Лукино, 57А",
    "BLSH32 - Россия - Балашиха, ПВЗ СДЭК: 143916, Россия, Московская область, Балашиха, ул. Нарвский просек, 25",
    "BLSH61 - Россия - Балашиха, ПВЗ СДЭК: 143906, Россия, Московская область, Балашиха, ул. Кольцевая, 14",
    "BLSH62 - Россия - Балашиха, ПВЗ СДЭК: 143912, Россия, Московская область, Балашиха, ул. Евстафьева, 1/9",
    "BLTS1 - Россия - Белорецк, ПВЗ СДЭК: 453500, Россия, Республика Башкортостан, Белорецк, ул. Ленина, 38",
    "BLX1 - Россия - Балахна, Нижегородская область, ПВЗ СДЭК: 606400, Россия, Нижегородская область, Балахна, Нижегородская область, ул. Энгельса, 54, П2",
    "BLZ1 - Россия - Белоозерский, ПВЗ СДЭК: 140250, Россия, Московская область, Белоозерский, ул. Молодёжная, 1 лит. З",
    "BOB5 - Россия - Боброво, Ленинский г/о, ПВЗ СДЭК: 142718, Россия, Московская область, Боброво, Ленинский г/о, ул. Лесная, 18",
    "BOB7 - Россия - Бобров, Бобровский район, ПВЗ СДЭК: 397700, Россия, Воронежская область, Бобров, Бобровский район, ул. Авдеева, 21",
    "BOD2 - Россия - Богданович, ПВЗ СДЭК: 623530, Россия, Свердловская область, Богданович, ул. Мира, 11А, 6",
    "BOG1 - Россия - Богородск, ПВЗ СДЭК: 607602, Россия, Нижегородская область, Богородск, ул. Фрунзе, 7а",
    "BOG3 - Россия - Богородицк, ПВЗ СДЭК: 301835, Россия, Тульская область, Богородицк, ул. Карла Маркса, 48",
    "BOG4 - Россия - Богучар, ПВЗ СДЭК: 396790, Россия, Воронежская область, Богучар, ул. 25 лет Октября, 16",
    "BOG5 - Россия - Богатые Сабы, Сабинский район, ПВЗ СДЭК: 422060, Россия, Татарстан, Богатые Сабы, Сабинский район, ул. Строителей, 7",
    "BOL1 - Россия - Бологое, Тверская область, ПВЗ СДЭК: 171080, Россия, Тверская область, Бологое, Тверская область, пер.Свободы, 8",
    "BOL2 - Россия - Большеустьикинское, ПВЗ СДЭК: 452550, Россия, Республика Башкортостан, Большеустьикинское, ул. Мира, 18/1",
    "BOL3 - Россия - Большая Глушица, ПВЗ СДЭК: 446180, Россия, Самарская область, Большая Глушица, ул. Кировская, 17Б",
    "BON2 - Россия - Бор, городской округ Бор , ПВЗ СДЭК: 606440, Россия, Нижегородская область, Бор, городской округ Бор , ул. Максима Горького, 62/7",
    "BON3 - Россия - Бор, городской округ Бор , ПВЗ СДЭК: 606443, Россия, Нижегородская область, Бор, городской округ Бор , ул. Маяковского, 1А",
    "BOR8 - Россия - Борзя, Забайкальский край, ПВЗ СДЭК: 674600, Россия, Забайкальский край, Борзя, Забайкальский край, ул. Чайковского, 6",
    "BRB1 - Россия - Барабинск, ПВЗ СДЭК: 632334, Россия, Новосибирская область, Барабинск, ул. Карла Маркса, 94",
    "BRD1 - Россия - Бердск, ПВЗ СДЭК: 633010, Россия, Новосибирская область, Бердск, УЛ. ВОКЗАЛЬНАЯ, 26, 32",
    "BRD2 - Россия - Бердск, ПВЗ СДЭК: 633010, Россия, Новосибирская область, Бердск, ул. К. Маркса, 15",
    "BRD3 - Россия - Бердск, ПВЗ СДЭК: 633009, Россия, Новосибирская область, Бердск, ул. Красная Сибирь, 115",
    "BRG1 - Россия - Борисоглебск, ПВЗ СДЭК: 397160, Россия, Воронежская область, Борисоглебск, ул. Юбилейная, 96",
    "BRK5 - Россия - Брянск, ПВЗ СДЭК: 241035, Россия, Брянская область, Брянск, ул. Бурова, 14",
    "BRK6 - Россия - Брянск, ПВЗ СДЭК: 241035, Россия, Брянская область, Брянск, ул. 3 Интернационала, 4",
    "BRK7 - Россия - Братск, ПВЗ СДЭК: 665717, Россия, Иркутская область, Братск, ул. Южная, 14 стр. 10",
    "BRK8 - Россия - Брянск, ПВЗ СДЭК: 241007, Россия, Брянская область, Брянск, ул. Бежицкая, д. 7, оф. 5",
    "BRK9 - Россия - Брянск, ПВЗ СДЭК: 241019, Россия, Брянская область, Брянск, ул. Пересвета, 2А",
    "BRK11 - Россия - Брянск, ПВЗ СДЭК: 241037, Россия, Брянская область, Брянск, ул. Авиационная, 34",
    "BRK16 - Россия - Брянск, ПВЗ СДЭК: 241020, Россия, Брянская область, Брянск, пр-т Московский, 82",
    "BRK18 - Россия - Боровск, ПВЗ СДЭК: 249010, Россия, Калужская область, Боровск, ул. П.Шувалова, 10",
    "BRK25 - Россия - Брянск, ПВЗ СДЭК: 241028, Россия, Брянская область, Брянск, ул. Станке Димитрова, 51А",
    "BRK27 - Россия - Брянск, ПВЗ СДЭК: 241047, Россия, Брянская область, Брянск, ул. Красный Маяк, 98А",
    "BRK28 - Россия - Братск, ПВЗ СДЭК: 665709, Россия, Иркутская область, Братск, ул. Погодаева, 7",
    "BRN2 - Россия - Барнаул, ПВЗ СДЭК: 656039, Россия, Алтайский край, Барнаул, ул. Малахова, 83",
    "BRN5 - Россия - Барнаул, ПВЗ СДЭК: 656031, Россия, Алтайский край, Барнаул, пр-т Строителей, 34",
    "BRN6 - Россия - Барнаул, ПВЗ СДЭК: 656037, Россия, Алтайский край, Барнаул, пр-т Ленина, 150",
    "BRN8 - Россия - Барнаул, ПВЗ СДЭК: 656043, Россия, Алтайский край, Барнаул, пр-т Красноармейский, 15",
    "BRN9 - Россия - Барнаул, ПВЗ СДЭК: 656002, Россия, Алтайский край, Барнаул, ул. Советская, 10",
    "BRN10 - Россия - Барнаул, ПВЗ СДЭК: 656065, Россия, Алтайский край, Барнаул, ул. Попова, 114",
    "BRN11 - Россия - Барнаул, ПВЗ СДЭК: 656060, Россия, Алтайский край, Барнаул, ул. Юрина, 305",
    "BRN12 - Россия - Барнаул, ПВЗ СДЭК: 656906, Россия, Алтайский край, Барнаул, проспект Дзержинского, п. Южный, 3",
    "BRN13 - Россия - Барнаул, ПВЗ СДЭК: 656922, Россия, Алтайский край, Барнаул, ул. Новосибирская, 1а",
    "BRN14 - Россия - Барнаул, ПВЗ СДЭК: 656006, Россия, Алтайский край, Барнаул, ул. Балтийская, 13",
    "BRN15 - Россия - Барнаул, ПВЗ СДЭК: 656006, Россия, Алтайский край, Барнаул, ул. Шумакова, 61",
    "BRN16 - Россия - Барнаул, ПВЗ СДЭК: 656067, Россия, Алтайский край, Барнаул, ул. Балтийская, 103",
    "BRN18 - Россия - Барнаул, ПВЗ СДЭК: 656067, Россия, Алтайский край, Барнаул, пр-т Ленина, 112",
    "BRN19 - Россия - Барнаул, ПВЗ СДЭК: 656049, Россия, Алтайский край, Барнаул, пр-т Ленина, 47",
    "BRN20 - Россия - Барнаул, ПВЗ СДЭК: 656066, Россия, Алтайский край, Барнаул, ул. Малахова, 122",
    "BRN21 - Россия - Барнаул, ПВЗ СДЭК: 656056, Россия, Алтайский край, Барнаул, пр-т . Комсомольский, 44",
    "BRN24 - Россия - Барнаул, ПВЗ СДЭК: 656057, Россия, Алтайский край, Барнаул, ПАВЛОВСКИЙ ТРАКТ УЛ, 134А",
    "BRN26 - Россия - Барнаул, ПВЗ СДЭК: 656065, Россия, Алтайский край, Барнаул, ул. 65 лет Победы, 29",
    "BRN29 - Россия - Барнаул, ПВЗ СДЭК: 656055, Россия, Алтайский край, Барнаул, ул. Юрина, 188Б, пом. Н4",
    "BRN36 - Россия - Барнаул, ПВЗ СДЭК: 656067, Россия, Алтайский край, Барнаул, ул. Северо-Западная, 171",
    "BRN40 - Россия - Барнаул, ПВЗ СДЭК: 656063, Россия, Алтайский край, Барнаул, ул. Попова, 5г",
    "BRN56 - Россия - Барнаул, ПВЗ СДЭК: 656049, Россия, Алтайский край, Барнаул, пр-т. Красноармейский, 64",
    "BRN61 - Россия - Барнаул, ПВЗ СДЭК: 656037, Россия, Алтайский край, Барнаул, пр-т. Ленина, 161",
    "BRN62 - Россия - Барнаул, ПВЗ СДЭК: 656065, Россия, Алтайский край, Барнаул, ул. 280-летия Барнаула, 21",
    "BRN70 - Россия - Барнаул, ПВЗ СДЭК: 656062, Россия, Алтайский край, Барнаул, ул. Попова, 82",
    "BRN71 - Россия - Барнаул, ПВЗ СДЭК: 656006, Россия, Алтайский край, Барнаул, УЛ. МАЛАХОВА, 179",
    "BRO1 - Россия - Бронницы, ПВЗ СДЭК: 140170, Россия, Московская область, Бронницы, пер. Каширский, 53",
    "BRO2 - Россия - Бронницы, ПВЗ СДЭК: 140171, Россия, Московская область, Бронницы, ул. Льва Толстого, 9Д",
    "BRO4 - Россия - Бронницы, ПВЗ СДЭК: 140170, Россия, Московская область, Бронницы, ул. Советская, 75",
    "BRV3 - Россия - Боровичи, Новгородская область, ПВЗ СДЭК: 174411, Россия, Новгородская область, Боровичи, Новгородская область, ул. Дзержинского, 8",
    "BRYU1 - Россия - Брюховецкая, ПВЗ СДЭК: 352750, Россия, Краснодарский край, Брюховецкая, ул. Ленина, 45В",
    "BRZ3 - Россия - Березники, ПВЗ СДЭК: 618417, Россия, Пермский край, Березники, Советская пл., 3",
    "BRZ4 - Россия - Березники, ПВЗ СДЭК: 618416, Россия, Пермский край, Березники, ул. Юбилейная, 77",
    "BRZH2 - Россия - Биробиджан, ПВЗ СДЭК: 679016, Россия, Еврейская автономная область, Биробиджан, ул. Пионерская, 66, лит.Б",
    "BRZH3 - Россия - Биробиджан, ПВЗ СДЭК: 679000, Россия, Еврейская автономная область, Биробиджан, ул. Советская, 48, 4",
    "BSHSH2 - Россия - Балашов, ПВЗ СДЭК: 412309, Россия, Саратовская область, Балашов, ул. 30 лет Победы, 188",
    "BSK2 - Россия - Бийск, ПВЗ СДЭК: 659300, Россия, Алтайский край, Бийск, ул. Советская, 27/3",
    "BSK3 - Россия - Бийск, ПВЗ СДЭК: 659315, Россия, Алтайский край, Бийск, ул. Васильева, 79",
    "BSK4 - Россия - Бийск, ПВЗ СДЭК: 659321, Россия, Алтайский край, Бийск, ул. Советская, 220, пом. Н-9",
    "BSK5 - Россия - Бийск, ПВЗ СДЭК: 659300, Россия, Алтайский край, Бийск, ул. Казанцевых, 58В",
    "BSK9 - Россия - Бийск, ПВЗ СДЭК: 659333, Россия, Алтайский край, Бийск, ул. Иркутская, 1/35",
    "BTS4 - Россия - Батайск, ПВЗ СДЭК: 346885, Россия, Ростовская область, Батайск, ул. Северный Массив, 5/2",
    "BTS5 - Россия - Батайск, ПВЗ СДЭК: 346880, Россия, Ростовская область, Батайск, ул. Луначарского, 188А",
    "BTV5 - Россия - Бутово Южное, ПВЗ СДЭК: 117042, Россия, Москва, Бутово Южное, б-р Адмирала Ушакова, 18Б",
    "BTV6 - Россия - Бутово Южное, ПВЗ СДЭК: 117623, Россия, Москва, Бутово Южное, ЖК Бутово-Парк, 21",
    "BTV7 - Россия - Бутово Южное, ПВЗ СДЭК: 117042, Россия, Москва, Бутово Южное, Новое шоссе, 5",
    "BTV15 - Россия - Бутово Южное, ПВЗ СДЭК: 108803, Россия, Москва, Бутово Южное, ул. Чечёрский проезд, 124, корп. 1, 17",
    "BUD1 - Россия - Буденновск, ПВЗ СДЭК: 356801, Россия, Ставропольский край, Буденновск, ул. Розы Люксембург, 23А",
    "BUD2 - Россия - Буденновск, ПВЗ СДЭК: 356800, Россия, Ставропольский край, Буденновск, ул. Борцов Революции, 191Г",
    "BUG2 - Россия - Бугульма, ПВЗ СДЭК: 423236, Россия, Татарстан, Бугульма, ул.Г.Гафиатуллина, 27",
    "BUG3 - Россия - Бугуруслан, ПВЗ СДЭК: 461630, Россия, Оренбургская область, Бугуруслан, ул. Чапаевская, 63",
    "BUG5 - Россия - Бугры, Всеволожский район, ПВЗ СДЭК: 188660, Россия, Ленинградская область, Бугры, Всеволожский район, ул. Нижняя, 5к3",
    "BUI3 - Россия - Буинск, ПВЗ СДЭК: 422430, Россия, Татарстан, Буинск, ул. Вахитова, 65",
    "BUI4 - Россия - Буй, ПВЗ СДЭК: 157000, Россия, Костромская область, Буй, ул. Октябрьской Революции, 25",
    "BUT1 - Россия - Бутурлиновка, ПВЗ СДЭК: 397500, Россия, Воронежская область, Бутурлиновка, ул. Ленина, 14А",
    "BUY1 - Россия - Буйнакск, ПВЗ СДЭК: 368220, Россия, Дагестан, Буйнакск, мкр. Дружба, 25",
    "BVV2 - Россия - Валуйки, Валуйский район, ПВЗ СДЭК: 309996, Россия, Белгородская область, Валуйки, Валуйский район, ул. Тимирязева, 101/1А",
    "BZL2 - Россия - Бузулук, ПВЗ СДЭК: 461045, Россия, Оренбургская область, Бузулук, ул. Фрунзе, 8",
    "BZL3 - Россия - Бузулук, ПВЗ СДЭК: 461042, Россия, Оренбургская область, Бузулук, 2 мкр-н, 7",
    "BZL7 - Россия - Бузулук, ПВЗ СДЭК: 461040, Россия, Оренбургская область, Бузулук, ул. Комсомольская, 106Б",
    "BZN1 - Россия - Безенчук, ПВЗ СДЭК: 446250, Россия, Самарская область, Безенчук, ул. Рабочая, 62",
    "CHAL1 - Россия - Чалтырь, ПВЗ СДЭК: 346800, Россия, Ростовская область, Чалтырь, ул. Социалистическая, 23Р",
    "CHAT1 - Россия - Курчатов, ПВЗ СДЭК: 307251, Россия, Курская область, Курчатов, пр-т. Коммунистический, 29",
    "CHBK1 - Россия - Чебоксары, ПВЗ СДЭК: 428003, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Юрия Гагарина, 27",
    "CHBK2 - Россия - Чебоксары, ПВЗ СДЭК: 428018, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Водопроводная, 22",
    "CHBK6 - Россия - Чебоксары, ПВЗ СДЭК: 428027, Россия, Чувашская Республика - Чувашия, Чебоксары, пр-т 9-й Пятилетки, 3",
    "CHBK7 - Россия - Чебоксары, ПВЗ СДЭК: 428038, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Гражданская, 95",
    "CHBK8 - Россия - Чебоксары, ПВЗ СДЭК: 428034, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Гузовского, 16",
    "CHBK9 - Россия - Чебоксары, ПВЗ СДЭК: 428011, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Новогородская, 34",
    "CHBK10 - Россия - Чебоксары, ПВЗ СДЭК: 428031, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Ленинского Комсомола, 23 кор. 3",
    "CHBK16 - Россия - Чебоксары, ПВЗ СДЭК: 428034, Россия, Чувашская Республика - Чувашия, Чебоксары, ул. Мичмана Павлова, 76",
    "CHE1 - Россия - Чемал, ПВЗ СДЭК: 649240, Россия, Республика Алтай, Чемал, ул. Тополиная, 3",
    "CHE2 - Россия - Черняховск, ПВЗ СДЭК: 238150, Россия, Калининградская область, Черняховск, ул. Ленина, 2",
    "CHEB1 - Россия - Чебаркуль, Чебаркульский район, ПВЗ СДЭК: 456441, Россия, Челябинская область, Чебаркуль, Чебаркульский район, ул. Ленина, 39",
    "CHEL6 - Россия - Челябинск, ПВЗ СДЭК: 454020, Россия, Челябинская область, Челябинск, ул. Худякова, 6",
    "CHEL13 - Россия - Челябинск, ПВЗ СДЭК: 454080, Россия, Челябинская область, Челябинск, ул. Энгельса, 24",
    "CHEL14 - Россия - Челябинск, ПВЗ СДЭК: 454021, Россия, Челябинская область, Челябинск, пр-т Комсомольский, 69",
    "CHEL15 - Россия - Челябинск, ПВЗ СДЭК: 454008, Россия, Челябинская область, Челябинск, пр-т Комсомольский, 10 г",
    "CHEL16 - Россия - Челябинск, ПВЗ СДЭК: 454078, Россия, Челябинская область, Челябинск, ул. Гагарина, 38",
    "CHEL18 - Россия - Челябинск, ПВЗ СДЭК: 454004, Россия, Челябинская область, Челябинск, ул. Академика Королева, 44",
    "CHEL20 - Россия - Челябинск, ПВЗ СДЭК: 454071, Россия, Челябинская область, Челябинск, ул. Комарова, 137",
    "CHEL22 - Россия - Челябинск, ПВЗ СДЭК: 454138, Россия, Челябинская область, Челябинск, ул. Пионерская, 3",
    "CHEL23 - Россия - Челябинск, ПВЗ СДЭК: 454091, Россия, Челябинская область, Челябинск, ул. Цвиллинга, 90",
    "CHEL28 - Россия - Челябинск, ПВЗ СДЭК: 454136, Россия, Челябинская область, Челябинск, ул. Братьев Кашириных, 115",
    "CHEL29 - Россия - Челябинск, ПВЗ СДЭК: 454010, Россия, Челябинская область, Челябинск, ул. Гагарина, 9",
    "CHEL30 - Россия - Челябинск, ПВЗ СДЭК: 454021, Россия, Челябинская область, Челябинск, ул. Молодогвардейцев, 62",
    "CHEL31 - Россия - Челябинск, ПВЗ СДЭК: 454047, Россия, Челябинская область, Челябинск, ул. Богдана Хмельницкого, 18",
    "CHEL32 - Россия - Челябинск, ПВЗ СДЭК: 454021, Россия, Челябинская область, Челябинск, ул. 40-летия Победы, 5",
    "CHEL33 - Россия - Челябинск, ПВЗ СДЭК: 454100, Россия, Челябинская область, Челябинск, ул. Чичерина, 13",
    "CHEL35 - Россия - Челябинск, ПВЗ СДЭК: 454016, Россия, Челябинская область, Челябинск, УЛ. БРАТЬЕВ КАШИРИНЫХ, 97",
    "CHEL37 - Россия - Челябинск, ПВЗ СДЭК: 454080, Россия, Челябинская область, Челябинск, ул. Труда, 174",
    "CHEL39 - Россия - Челябинск, ПВЗ СДЭК: 454028, Россия, Челябинская область, Челябинск, ул. Кузнецова, 6",
    "CHEL40 - Россия - Челябинск, ПВЗ СДЭК: 454003, Россия, Челябинская область, Челябинск, Ул. Героя России Родионова, 6",
    "CHEL41 - Россия - Челябинск, ПВЗ СДЭК: 454031, Россия, Челябинская область, Челябинск, ул. 50-летия ВЛКСМ, 13",
    "CHEL42 - Россия - Челябинск, ПВЗ СДЭК: 454004, Россия, Челябинская область, Челябинск, ул. Академика Королева, 15",
    "CHEL43 - Россия - Челябинск, ПВЗ СДЭК: 454084, Россия, Челябинская область, Челябинск, КИРОВА, 3",
    "CHEL44 - Россия - Челябинск, ПВЗ СДЭК: 454091, Россия, Челябинская область, Челябинск, ул.Свободы, 161",
    "CHEL45 - Россия - Челябинск, ПВЗ СДЭК: 454080, Россия, Челябинская область, Челябинск, пр-т. Свердловский, 62",
    "CHEL47 - Россия - Челябинск, ПВЗ СДЭК: 454079, Россия, Челябинская область, Челябинск, ул. Зальцмана, 10",
    "CHEL48 - Россия - Челябинск, ПВЗ СДЭК: 454020, Россия, Челябинская область, Челябинск, ул. Воровского, 34",
    "CHEL49 - Россия - Челябинск, ПВЗ СДЭК: 454030, Россия, Челябинская область, Челябинск, ул. Мусы Джалиля, 7",
    "CHEL51 - Россия - Челябинск, ПВЗ СДЭК: 454021, Россия, Челябинская область, Челябинск, ул. Молдавская, 14",
    "CHEL52 - Россия - Челябинск, ПВЗ СДЭК: 454007, Россия, Челябинская область, Челябинск, ул. Первой Пятилетки, 29, 1/2",
    "CHEL54 - Россия - Челябинск, ПВЗ СДЭК: 454018, Россия, Челябинская область, Челябинск, ул. Косарева, 52",
    "CHEL55 - Россия - Челябинск, ПВЗ СДЭК: 454048, Россия, Челябинская область, Челябинск, ул. Шаумяна, 79",
    "CHEL56 - Россия - Челябинск, ПВЗ СДЭК: 454080, Россия, Челябинская область, Челябинск, ул. Энгельса, 38",
    "CHEL59 - Россия - Челябинск, ПВЗ СДЭК: 454021, Россия, Челябинская область, Челябинск, Проспект Победы, 384",
    "CHEL60 - Россия - Челябинск, ПВЗ СДЭК: 454128, Россия, Челябинская область, Челябинск, ул. Чичерина, 29",
    "CHEL62 - Россия - Челябинск, ПВЗ СДЭК: 454010, Россия, Челябинская область, Челябинск, ул. Гагарина, 20",
    "CHEL63 - Россия - Челябинск, ПВЗ СДЭК: 454080, Россия, Челябинская область, Челябинск, ул. Сони Кривой, 83",
    "CHEL69 - Россия - Челябинск, ПВЗ СДЭК: 454071, Россия, Челябинская область, Челябинск, ул. Героев Танкограда, 102",
    "CHEL71 - Россия - Челябинск, ПВЗ СДЭК: 454091, Россия, Челябинская область, Челябинск, ул. Пушкина, 25",
    "CHEL76 - Россия - Челябинск, ПВЗ СДЭК: 454129, Россия, Челябинская область, Челябинск, ул. Машиностроителей, 40",
    "CHEL91 - Россия - Челябинск, ПВЗ СДЭК: 454085, Россия, Челябинская область, Челябинск, ул. Кулибина, 1Б",
    "CHEL102 - Россия - Челябинск, ПВЗ СДЭК: 454092, Россия, Челябинская область, Челябинск, ул. Курчатова, 4А",
    "CHEL125 - Россия - Челябинск, ПВЗ СДЭК: 454076, Россия, Челябинская область, Челябинск, Краснопольский пр-т, 11",
    "CHEL141 - Россия - Челябинск, ПВЗ СДЭК: 454076, Россия, Челябинская область, Челябинск, ул. Бейвеля, 116",
    "CHER2 - Россия - Черногорск, ПВЗ СДЭК: 655162, Россия, Республика Хакасия, Черногорск, ул. Советская, 71",
    "CHER3 - Россия - Черноголовка, ПВЗ СДЭК: 142432, Россия, Московская область, Черноголовка, ул. Береговая, 22",
    "CHER6 - Россия - Чертково, Чертковский район, ПВЗ СДЭК: 346000, Россия, Ростовская область, Чертково, Чертковский район, ул. Петровского, 202",
    "CHER7 - Россия - Черепаново, Черепановский район, ПВЗ СДЭК: 633520, Россия, Новосибирская область, Черепаново, Черепановский район, ул. Романова, 15",
    "CHER9 - Россия - Чернянка, Чернянский район, ПВЗ СДЭК: 309560, Россия, Белгородская область, Чернянка, Чернянский район, Октябрьская площадь, 11а",
    "CHEV1 - Россия - Чапаевск, ПВЗ СДЭК: 446100, Россия, Самарская область, Чапаевск, Ул. Железнодорожная, 33а",
    "CHGD2 - Россия - Чегдомын, ПВЗ СДЭК: 682030, Россия, Хабаровский край, Чегдомын, ул. Центральная, 52",
    "CHI1 - Россия - Чишмы, ПВЗ СДЭК: 452170, Россия, Республика Башкортостан, Чишмы, ул. Шоссейная, 2",
    "CHKHV1 - Россия - Чехов, ПВЗ СДЭК: 142300, Россия, Московская область, Чехов, Симферопольское шоссе, 4, стр.1",
    "CHKHV3 - Россия - Чехов, ПВЗ СДЭК: 142301, Россия, Московская область, Чехов, ул. Садовая, д.3 стр. 1",
    "CHKL1 - Россия - Чкаловск, Чкаловский район, ПВЗ СДЭК: 606540, Россия, Нижегородская область, Чкаловск, Чкаловский район, ул. Комсомольская, 15А",
    "CHKS3 - Россия - Чайковский, ПВЗ СДЭК: 617760, Россия, Пермский край, Чайковский, ул. Ленина, 22",
    "CHLM2 - Россия - Чулым, ПВЗ СДЭК: 632551, Россия, Новосибирская область, Чулым, ул. Кооперативная, 26",
    "CHNM1 - Россия - Черноморское, ПВЗ СДЭК: 296400, Россия, Республика Крым, Черноморское, ул. Южная, 56А",
    "CHRK6 - Россия - Черкесск, ПВЗ СДЭК: 369000, Россия, Карачаево-Черкесская Республика, Черкесск, ул. Октябрьская, 354 В",
    "CHRP5 - Россия - Череповец, ПВЗ СДЭК: 162612, Россия, Вологодская область, Череповец, ул. Гоголя, 6",
    "CHRP6 - Россия - Череповец, ПВЗ СДЭК: 162600, Россия, Вологодская область, Череповец, ул. Наседкина, 21",
    "CHRP8 - Россия - Череповец, ПВЗ СДЭК: 162626, Россия, Вологодская область, Череповец, Шекснинский пр-т, 27б",
    "CHRP17 - Россия - Череповец, ПВЗ СДЭК: 162622, Россия, Вологодская область, Череповец, пр-т. Победы, 83, 20",
    "CHSM1 - Россия - Черная Грязь, ПВЗ СДЭК: 141580, Россия, Московская область, Черная Грязь, ул. Сходненская, 2/1",
    "CHSP1 - Россия - Чистополь, Татарстан, ПВЗ СДЭК: 422951, Россия, Татарстан, Чистополь, Татарстан, ул. Карла Маркса, 160И",
    "CHSV2 - Россия - Чусовой, ПВЗ СДЭК: 618200, Россия, Пермский край, Чусовой, ул. Чайковского, 17Б",
    "CHT3 - Россия - Чита, ПВЗ СДЭК: 672007, Россия, Забайкальский край, Чита, ул. Малая, 4 стр. 1",
    "CHT4 - Россия - Чита, ПВЗ СДЭК: 672039, Россия, Забайкальский край, Чита, ул. 9 Января, 20 пом. 23",
    "CHT5 - Россия - Чита, ПВЗ СДЭК: 672049, Россия, Забайкальский край, Чита, ул. Виля Липатова, 22 цокольный этаж",
    "CHT9 - Россия - Чита, ПВЗ СДЭК: 672007, Россия, Забайкальский край, Чита, УЛ. БОГОМЯГКОВА, 55, пом. 4",
    "CHUD1 - Россия - Чудово, Чудовский район, ПВЗ СДЭК: 174210, Россия, Новгородская область, Чудово, Чудовский район, ул. Некрасова, 22",
    "CHUN1 - Россия - Чунский, ПВЗ СДЭК: 665514, Россия, Иркутская область, Чунский, ул. 50 лет Октября, 110",
    "DAG1 - Россия - Дагестанские Огни, ПВЗ СДЭК: 368670, Россия, Дагестан, Дагестанские Огни, пр-т Калинина, 37",
    "DAL2 - Россия - Дальнегорск, ПВЗ СДЭК: 692441, Россия, Приморский край, Дальнегорск, ул. Пионерская, 9",
    "DAN1 - Россия - Данков, ПВЗ СДЭК: 399852, Россия, Липецкая область, Данков, 1-й Спортивный переулок, 3",
    "DAV1 - Россия - Давлеканово, ПВЗ СДЭК: 453406, Россия, Республика Башкортостан, Давлеканово, ул. Энгельса, 52",
    "DBK1 - Россия - Дубовка, Дубовский район, ПВЗ СДЭК: 404002, Россия, Волгоградская область, Дубовка, Дубовский район, ул. Московская, 58А",
    "DBN4 - Россия - Дубна, ПВЗ СДЭК: 141981, Россия, Московская область, Дубна, ул. Академика Понтекорво, 5",
    "DBN9 - Россия - Дубна, ПВЗ СДЭК: 141983, Россия, Московская область, Дубна, ул. Володарского, 9",
    "DBR2 - Россия - Добрянка, ПВЗ СДЭК: 618740, Россия, Пермский край, Добрянка, ул. Советская, 66",
    "DED2 - Россия - Дедовск, ПВЗ СДЭК: 143530, Россия, Московская область, Дедовск, ул. Победы, 4",
    "DEM1 - Россия - Демянск, ПВЗ СДЭК: 175310, Россия, Новгородская область, Демянск, ул. Володарского, 4В",
    "DES2 - Россия - Десногорск, ПВЗ СДЭК: 216400, Россия, Смоленская область, Десногорск, 3-й микрорайон, 34/1",
    "DES7 - Россия - Десёновское, ПВЗ СДЭК: 108818, Россия, Москва, Десёновское, ул. 2-ая Нововатутинская, 3",
    "DGT2 - Россия - Дегтярск, ПВЗ СДЭК: 623270, Россия, Свердловская область, Дегтярск, ул. Калинина, 1Д",
    "DIG1 - Россия - Дигора, ПВЗ СДЭК: 363410, Россия, Республика Северная Осетия - Алания, Дигора, Дигора, 170",
    "DLP2 - Россия - Долгопрудный, ПВЗ СДЭК: 141707, Россия, Московская область, Долгопрудный, Лихачевское шоссе, 14 к1",
    "DLP3 - Россия - Долгопрудный, ПВЗ СДЭК: 141700, Россия, Московская область, Долгопрудный, ул. Циолковского, 34",
    "DLP7 - Россия - Долгопрудный, ПВЗ СДЭК: 141707, Россия, Московская область, Долгопрудный, пр-т Ракетостроителей, 1, 2 этаж",
    "DMD1 - Россия - Домодедово, ПВЗ СДЭК: 142005, Россия, Московская область, Домодедово, ул. Кирова, 13, корп. 1",
    "DMD3 - Россия - Домодедово, ПВЗ СДЭК: 142000, Россия, Московская область, Домодедово, мкр-н Северный, ул. Лесная, 21",
    "DMD8 - Россия - Домодедово, ПВЗ СДЭК: 142007, Россия, Московская область, Домодедово, пр-т. Академика Туполева, 8а",
    "DMD9 - Россия - Домодедово, ПВЗ СДЭК: 142003, Россия, Московская область, Домодедово, микр. Западный, ул. Лунная, 19, к. 1",
    "DMD10 - Россия - Домодедово, ПВЗ СДЭК: 142000, Россия, Московская область, Домодедово, ул. Курыжова, 14",
    "DMD12 - Россия - Домодедово, ПВЗ СДЭК: 142000, Россия, Московская область, Домодедово, Кутузовский пр-зд, 9а",
    "DMG3 - Россия - Димитровград, ПВЗ СДЭК: 433512, Россия, Ульяновская область, Димитровград, пр-т. Ленина, 44",
    "DMG4 - Россия - Димитровград, ПВЗ СДЭК: 433503, Россия, Ульяновская область, Димитровград, ул. Куйбышева, 226Е",
    "DMG5 - Россия - Димитровград, ПВЗ СДЭК: 433501, Россия, Ульяновская область, Димитровград, ул. Гагарина, 3А",
    "DMO7 - Россия - Дзержинский, городской округ Люберцы, ПВЗ СДЭК: 140090, Россия, Московская область, Дзержинский, городской округ Люберцы, Угрешский проезд, 3А, стр. 2",
    "DMO12 - Россия - Дзержинский, городской округ Люберцы, ПВЗ СДЭК: 140090, Россия, Московская область, Дзержинский, городской округ Люберцы, ул. Бондарева, 5",
    "DMT2 - Россия - Дмитров, ПВЗ СДЭК: 141800, Россия, Московская область, Дмитров, ул.Семенюка, 1",
    "DMT3 - Россия - Дмитров, ПВЗ СДЭК: 141800, Россия, Московская область, Дмитров, мкр-н Аверьянова, 12",
    "DMT4 - Россия - Дмитров, ПВЗ СДЭК: 141801, Россия, Московская область, Дмитров, ул. Спасская, 6А",
    "DNK4 - Россия - Джанкой, ПВЗ СДЭК: 296100, Россия, Республика Крым, Джанкой, ул. Крымская, 56",
    "DNS1 - Россия - Динская, ПВЗ СДЭК: 353200, Россия, Краснодарский край, Динская, ул. Тельмана, 98А",
    "DNS2 - Россия - Донской, городской округ Донской, ПВЗ СДЭК: 301764, Россия, Тульская область, Донской, городской округ Донской, ул. Октябрьская, 44",
    "DNS3 - Россия - Динская, ПВЗ СДЭК: 353204, Россия, Краснодарский край, Динская, ул. Комсомольская, 69",
    "DOG1 - Россия - Долгодеревенское, ПВЗ СДЭК: 456510, Россия, Челябинская область, Долгодеревенское, ул. Советская, 36А",
    "DOL1 - Россия - Долинск, Долинский городской округ, ПВЗ СДЭК: 694051, Россия, Сахалинская область, Долинск, Долинский городской округ, ул. Комсомольская, 30",
    "DON1 - Россия - Донецк, Ростовская область, ПВЗ СДЭК: 346333, Россия, Ростовская область, Донецк, Ростовская область, ул. Тимирязева, 68",
    "DON2 - Россия - Донецк, Ростовская область, ПВЗ СДЭК: 346330, Россия, Ростовская область, Донецк, Ростовская область, пр-т Ленина, 6",
    "DOR1 - Россия - Дорохово, Рузский гор.округ, ПВЗ СДЭК: 143160, Россия, Московская область, Дорохово, Рузский гор.округ, ул. Московская, 12",
    "DRB1 - Россия - Дербент, Дербентский район, ПВЗ СДЭК: 368608, Россия, Дагестан, Дербент, Дербентский район, ул. Гагарина, 105",
    "DRB3 - Россия - Дербент, Дербентский район, ПВЗ СДЭК: 368608, Россия, Дагестан, Дербент, Дербентский район, ул. 345 Дагестанской стрелковой дивизии, 12Е",
    "DRB4 - Россия - Дербент, Дербентский район, ПВЗ СДЭК: 368600, Россия, Дагестан, Дербент, Дербентский район, ул. Генриха Гасанова, 4А/2",
    "DTK1 - Россия - Дятьково, ПВЗ СДЭК: 242603, Россия, Брянская область, Дятьково, ул. Крупской, 20",
    "DYUR1 - Россия - Дюртюли, ПВЗ СДЭК: 452320, Россия, Республика Башкортостан, Дюртюли, ул. Матросова, 1",
    "DZH1 - Россия - Джубга, ПВЗ СДЭК: 352844, Россия, Краснодарский край, Джубга, Новороссийское шоссе, 9А",
    "DZZH1 - Россия - Дзержинск, городской округ Дзержинск, ПВЗ СДЭК: 606008, Россия, Нижегородская область, Дзержинск, городской округ Дзержинск, ул. Терешковой, 8",
    "DZZH3 - Россия - Дзержинск, городской округ Дзержинск, ПВЗ СДЭК: 606000, Россия, Нижегородская область, Дзержинск, городской округ Дзержинск, пр-т Ленина, 65",
    "DZZH4 - Россия - Дзержинск, городской округ Дзержинск, ПВЗ СДЭК: 606037, Россия, Нижегородская область, Дзержинск, городской округ Дзержинск, ул. Петрищева, 35, пом. П-10",
    "DZZH7 - Россия - Дзержинск, городской округ Дзержинск, ПВЗ СДЭК: 606039, Россия, Нижегородская область, Дзержинск, городской округ Дзержинск, пр-т. Циолковского, 92",
    "DZZH8 - Россия - Дзержинск, городской округ Дзержинск, ПВЗ СДЭК: 606007, Россия, Нижегородская область, Дзержинск, городской округ Дзержинск, ул. Чкалова, 29, пом. П-2",
    "EKB5 - Россия - Екатеринбург, ПВЗ СДЭК: 620130, Россия, Свердловская область, Екатеринбург, ул. Белинского, 232",
    "EKB8 - Россия - Екатеринбург, ПВЗ СДЭК: 620014, Россия, Свердловская область, Екатеринбург, ул. Вайнера, 51б, 1-5",
    "EKB9 - Россия - Екатеринбург, ПВЗ СДЭК: 620085, Россия, Свердловская область, Екатеринбург, ул. Титова, 19А, 106",
    "EKB13 - Россия - Екатеринбург, ПВЗ СДЭК: 620049, Россия, Свердловская область, Екатеринбург, ул. Студенческая, 35",
    "EKB15 - Россия - Екатеринбург, ПВЗ СДЭК: 620100, Россия, Свердловская область, Екатеринбург, ул. Сибирский тракт, 12, стр.3, 109/2 ",
    "EKK2 - Россия - Электрогорск, ПВЗ СДЭК: 142530, Россия, Московская область, Электрогорск, ул. Советская, 1А",
    "ELT1 - Россия - Электросталь, ПВЗ СДЭК: 144005, Россия, Московская область, Электросталь, ул. Захарченко, 7А",
    "ELT2 - Россия - Электросталь, ПВЗ СДЭК: 144000, Россия, Московская область, Электросталь, ул. Николаева, 29",
    "ELT5 - Россия - Элиста, ПВЗ СДЭК: 358001, Россия, Калмыкия, Элиста, ул. Максима Горького, 25",
    "ELT6 - Россия - Элиста, ПВЗ СДЭК: 358007, Россия, Калмыкия, Элиста, ул. Бульвар им. Т. Бембеева, 2",
    "ELT11 - Россия - Электросталь, ПВЗ СДЭК: 144010, Россия, Московская область, Электросталь, Ул. Бульвар 60-летия Победы, 14",
    "ELT13 - Россия - Электросталь, ПВЗ СДЭК: 144006, Россия, Московская область, Электросталь, ул. Северная, 9",
    "ELU1 - Россия - Электроугли, ПВЗ СДЭК: 142455, Россия, Московская область, Электроугли, ул. Маяковского, 6, пом. 1",
    "ELV3 - Россия - Елизово, ПВЗ СДЭК: 684000, Россия, Камчатский край, Елизово, ул. Ленина, 5а",
    "ELV4 - Россия - Елизово, ПВЗ СДЭК: 684000, Россия, Камчатский край, Елизово, ул. Вилюйская, 34",
    "ENG1 - Россия - Энгельс, ПВЗ СДЭК: 413113, Россия, Саратовская область, Энгельс, ул. Комсомольская, 160",
    "ENG8 - Россия - Энгельс, ПВЗ СДЭК: 413115, Россия, Саратовская область, Энгельс, ул. Нестерова, 103",
    "ENM1 - Россия - Энем, ПВЗ СДЭК: 385130, Россия, Адыгея, Энем, ул. Перова, 12а",
    "FDS6 - Россия - Феодосия, ПВЗ СДЭК: 298112, Россия, Республика Крым, Феодосия, ул. Гарнаева, 63к",
    "FOK1 - Россия - Фокино, Приморский край, ПВЗ СДЭК: 692880, Россия, Приморский край, Фокино, Приморский край, ул. Крымская, 28",
    "FRN2 - Россия - Фрязино, ПВЗ СДЭК: 141196, Россия, Московская область, Фрязино, ул. Мира, 29",
    "FUR1 - Россия - Фурманов, ПВЗ СДЭК: 155520, Россия, Ивановская область, Фурманов, ул. Студнева, 2",
    "GAL4 - Россия - Галич, ПВЗ СДЭК: 157202, Россия, Костромская область, Галич, ул. Калинина, 36",
    "GAY1 - Россия - Гай, ПВЗ СДЭК: 462631, Россия, Оренбургская область, Гай, ул. Октябрьская, 52",
    "GBK1 - Россия - Губкин, ПВЗ СДЭК: 309186, Россия, Белгородская область, Губкин, ул. Комсомольская, 12",
    "GBK3 - Россия - Губкин, ПВЗ СДЭК: 309183, Россия, Белгородская область, Губкин, ул. Королёва, 5",
    "GIG1 - Россия - Гиагинская, ПВЗ СДЭК: 385601, Россия, Адыгея, Гиагинская, ул. Ленина, 78А",
    "GKL2 - Россия - Горячий Ключ, ПВЗ СДЭК: 353290, Россия, Краснодарский край, Горячий Ключ, ул. Черняховского, 70, пом.10",
    "GKL3 - Россия - Горячий Ключ, ПВЗ СДЭК: 353290, Россия, Краснодарский край, Горячий Ключ, ул. Грибоедова, 25",
    "GKL4 - Россия - Горячий Ключ, ПВЗ СДЭК: 353293, Россия, Краснодарский край, Горячий Ключ, ул. Ярославского, 148",
    "GKV2 - Россия - Гуково, ПВЗ СДЭК: 347871, Россия, Ростовская область, Гуково, ул. Крупской, 49",
    "GLD5 - Россия - Геленджик, ПВЗ СДЭК: 353460, Россия, Краснодарский край, Геленджик, ул. Халтурина, 11, 11",
    "GLD8 - Россия - Геленджик, ПВЗ СДЭК: 353461, Россия, Краснодарский край, Геленджик, ул. Курзальная, 1",
    "GLD9 - Россия - Геленджик, ПВЗ СДЭК: 353477, Россия, Краснодарский край, Геленджик, ул. Солнцедарская, 2з",
    "GLV3 - Россия - Глазов, ПВЗ СДЭК: 427620, Россия, Удмуртия, Глазов, ул. Ленина, 19а",
    "GLV4 - Россия - Глазов, ПВЗ СДЭК: 427620, Россия, Удмуртия, Глазов, ул. Карла Маркса, 25",
    "GOD1 - Россия - Городец, Городецкий район, ПВЗ СДЭК: 606503, Россия, Нижегородская область, Городец, Городецкий район, ул. Республиканская, 81",
    "GOL1 - Россия - Голицыно, Одинцовский городской округ, ПВЗ СДЭК: 143040, Россия, Московская область, Голицыно, Одинцовский городской округ, пр-т. Заводской, 13",
    "GOR3 - Россия - Горно-Алтайск, ПВЗ СДЭК: 649000, Россия, Республика Алтай, Горно-Алтайск, ул. Чорос Гуркина, 39/6",
    "GOR5 - Россия - Горно-Алтайск, ПВЗ СДЭК: 649002, Россия, Республика Алтай, Горно-Алтайск, Проспект Коммунистический, 109/14",
    "GOR8 - Россия - Гороховец, ПВЗ СДЭК: 601480, Россия, Владимирская область, Гороховец, ул. Луначарского, 56А",
    "GRG2 - Россия - Георгиевск, ПВЗ СДЭК: 357820, Россия, Ставропольский край, Георгиевск, ул. Тронина, 10",
    "GRG3 - Россия - Георгиевск, ПВЗ СДЭК: 357820, Россия, Ставропольский край, Георгиевск, Ул. Пушкина, 33",
    "GRI2 - Россия - Грязи, Грязинский район, ПВЗ СДЭК: 399056, Россия, Липецкая область, Грязи, Грязинский район, ул. 30 лет Победы, 63",
    "GRI3 - Россия - Григорово, Новгородский район, ПВЗ СДЭК: 173018, Россия, Новгородская область, Григорово, Новгородский район, ул. Центральная, 3а",
    "GRK1 - Россия - Горки-10, ПВЗ СДЭК: 143032, Россия, Московская область, Горки-10, п. Горки -10, 27/2",
    "GRL1 - Россия - территория Горелово, ПВЗ СДЭК: 198323, Россия, Санкт-Петербург, территория Горелово, ш. Красносельское, 40 корп. 3, 16",
    "GRL3 - Россия - территория Горелово, ПВЗ СДЭК: 188510, Россия, Санкт-Петербург, территория Горелово, б-р Десантника Вадима Чугунова, 7",
    "GRN1 - Россия - Горняк, Локтевский район, ПВЗ СДЭК: 658422, Россия, Алтайский край, Горняк, Локтевский район, ул. Миронова, 107",
    "GRN2 - Россия - Горнозаводск, Горнозаводский г/о, ПВЗ СДЭК: 618820, Россия, Пермский край, Горнозаводск, Горнозаводский г/о, ул. Октябрьская, 39",
    "GRSHCH1 - Россия - Горный Щит, ПВЗ СДЭК: 620902, Россия, Свердловская область, Горный Щит, ул. Горнощитская, 42",
    "GRZ5 - Россия - Грозный, г/о Грозный, ПВЗ СДЭК: 364031, Россия, Чеченская Республика, Грозный, г/о Грозный, ул. Субры Кишиевой, 9",
    "GRZ7 - Россия - Грозный, г/о Грозный, ПВЗ СДЭК: 364024, Россия, Чеченская Республика, Грозный, г/о Грозный, ул. Гайрбекова, 50",
    "GRZ8 - Россия - Грозный, г/о Грозный, ПВЗ СДЭК: 364016, Россия, Чеченская Республика, Грозный, г/о Грозный, ул. Нагорная, 62",
    "GRZ10 - Россия - Грозный, г/о Грозный, ПВЗ СДЭК: 364061, Россия, Чеченская Республика, Грозный, г/о Грозный, ул. Тучина, 13",
    "GRZ15 - Россия - Грозный, г/о Грозный, ПВЗ СДЭК: 364024, Россия, Чеченская Республика, Грозный, г/о Грозный, ул. Орзамиева, 2",
    "GSP1 - Россия - Гаспра, ПВЗ СДЭК: 298662, Россия, Республика Крым, Гаспра, ул. Маратовская, 1Б",
    "GST1 - Россия - Гостагаевская, ПВЗ СДЭК: 353400, Россия, Краснодарский край, Гостагаевская, ул. Новороссийская, 100, пом. 6",
    "GTN3 - Россия - Гатчина, ПВЗ СДЭК: 188310, Россия, Ленинградская область, Гатчина, ул. Авиатриссы Зверевой, 14",
    "GUD1 - Россия - Гудермес, ПВЗ СДЭК: 366202, Россия, Чеченская Республика, Гудермес, ул. Белореченская, 38",
    "GUD2 - Россия - Гудермес, ПВЗ СДЭК: 366208, Россия, Чеченская Республика, Гудермес, ул. Умарова, 16В",
    "GUL1 - Россия - Гулькевичи, ПВЗ СДЭК: 352192, Россия, Краснодарский край, Гулькевичи, ул. Пионерская, 92А",
    "GUR1 - Россия - Гурьевск, Гурьевский муниципальный округ, ПВЗ СДЭК: 652780, Россия, Кемеровская область - Кузбасс, Гурьевск, Гурьевский муниципальный округ, ул.  Ленина, 76",
    "GUR2 - Россия - Гурьевск, Калининградская область, ПВЗ СДЭК: 238300, Россия, Калининградская область, Гурьевск, Калининградская область, Пражский бульвар, 3В",
    "GUS2 - Россия - Гусь-Хрустальный, ПВЗ СДЭК: 601508, Россия, Владимирская область, Гусь-Хрустальный, 50 ЛЕТ СОВЕТСКОЙ ВЛАСТИ ПР-КТ, 4а",
    "GUS5 - Россия - Гусев, ПВЗ СДЭК: 238050, Россия, Калининградская область, Гусев, ул. Вокзальная, 3",
    "GVA2 - Россия - Красногвардейское, Республика Крым, ПВЗ СДЭК: 297000, Россия, Республика Крым, Красногвардейское, Республика Крым, Энгельса, 38",
    "GVA3 - Россия - Красногвардейское, Красногвардейский район, ПВЗ СДЭК: 356030, Россия, Ставропольский край, Красногвардейское, Красногвардейский район, ул. Дружбы, 45",
    "IBR1 - Россия - Ибреси, ПВЗ СДЭК: 429700, Россия, Чувашская Республика - Чувашия, Ибреси, ул. Маресьева, 51А",
    "IGL2 - Россия - Иглино, ПВЗ СДЭК: 452410, Россия, Республика Башкортостан, Иглино, ул. Горького, 12/2",
    "IGR2 - Россия - Игра, ПВЗ СДЭК: 427145, Россия, Удмуртия, Игра, ул. Труда, 32",
    "ILS1 - Россия - Ильский, Северский район, ПВЗ СДЭК: 353230, Россия, Краснодарский край, Ильский, Северский район, ул. Мира, 199/3",
    "INO1 - Россия - Иноземцево, ПВЗ СДЭК: 357433, Россия, Ставропольский край, Иноземцево, ул. Маяковского, 27",
    "INZ1 - Россия - Инза, ПВЗ СДЭК: 433030, Россия, Ульяновская область, Инза, ул. Вокзальная, 18Л",
    "IPA1 - Россия - Ипатово, Ставропольский край, ПВЗ СДЭК: 356630, Россия, Ставропольский край, Ипатово, Ставропольский край, ул. Первомайская, 39",
    "IRB1 - Россия - Ирбит, ПВЗ СДЭК: 623850, Россия, Свердловская область, Ирбит, ул. Орджоникидзе, 23",
    "IRK5 - Россия - Иркутск, ПВЗ СДЭК: 664017, Россия, Иркутская область, Иркутск, ул. Лермонтова, 341/4",
    "IRK6 - Россия - Иркутск, ПВЗ СДЭК: 664003, Россия, Иркутская область, Иркутск, ул. Фурье, 8",
    "IRK9 - Россия - Иркутск, ПВЗ СДЭК: 664014, Россия, Иркутская область, Иркутск, ул. Полярная, 85",
    "IRK14 - Россия - Иркутск, ПВЗ СДЭК: 664043, Россия, Иркутская область, Иркутск, ул. Сергеева, 3Б/1, 104",
    "IRK17 - Россия - Иркутск, ПВЗ СДЭК: 664043, Россия, Иркутская область, Иркутск, ул. Маршала Конева, 16",
    "IRK19 - Россия - Иркутск, ПВЗ СДЭК: 664056, Россия, Иркутская область, Иркутск, ул. Академическая, 72",
    "IRK20 - Россия - Иркутск, ПВЗ СДЭК: 664025, Россия, Иркутская область, Иркутск, ул. Марата, 29",
    "IRK22 - Россия - Иркутск, ПВЗ СДЭК: 664019, Россия, Иркутская область, Иркутск, ул. Щорса, 12",
    "IRK27 - Россия - Иркутск, ПВЗ СДЭК: 664082, Россия, Иркутская область, Иркутск, ул. Байкальская, 126/3",
    "IRK28 - Россия - Иркутск, ПВЗ СДЭК: 664050, Россия, Иркутская область, Иркутск, ул. Байкальская, 342А",
    "IRK30 - Россия - Иркутск, ПВЗ СДЭК: 664075, Россия, Иркутская область, Иркутск, ул. Байкальская, 202/10",
    "IRK35 - Россия - Иркутск, ПВЗ СДЭК: 664019, Россия, Иркутская область, Иркутск, ул. Баррикад, 62/12",
    "IRK63 - Россия - Иркутск, ПВЗ СДЭК: 664040, Россия, Иркутская область, Иркутск, ул. Розы Люксембург, 215Б",
    "IRK64 - Россия - Иркутск, ПВЗ СДЭК: 664053, Россия, Иркутская область, Иркутск, ул. Баумана, 214/2",
    "ISHI5 - Россия - Ишим, ПВЗ СДЭК: 627750, Россия, Тюменская область, Ишим, ул. 8 Марта, 29",
    "ISK1 - Россия - Искитим, ПВЗ СДЭК: 633209, Россия, Новосибирская область, Искитим, ул. Советская, 219",
    "ISK4 - Россия - Исилькуль, ПВЗ СДЭК: 646024, Россия, Омская область, Исилькуль, ул. Коммунистическая, 47А",
    "IST6 - Россия - Истра, ПВЗ СДЭК: 143500, Россия, Московская область, Истра, ул. Ленина, 25",
    "IST8 - Россия - Истра, ПВЗ СДЭК: 143500, Россия, Московская область, Истра, ул. Рабочая, 5",
    "IUK1 - Россия - Ильинское-Усово, ПВЗ СДЭК: 143421, Россия, Московская область, Ильинское-Усово, ул. Заповедная, 2, пом. 13",
    "IVD2 - Россия - Ивдель, ПВЗ СДЭК: 624590, Россия, Свердловская область, Ивдель, ул. Октябрьская Набережная, 22а",
    "IVN6 - Россия - Иваново, ПВЗ СДЭК: 153000, Россия, Ивановская область, Иваново, ул. Варенцовой, 4",
    "IVN7 - Россия - Иваново, ПВЗ СДЭК: 153013, Россия, Ивановская область, Иваново, ул. Куконковых, 112",
    "IVN8 - Россия - Иваново, ПВЗ СДЭК: 153003, Россия, Ивановская область, Иваново, ул. Кузнецова, 67Б, корп. 1",
    "IVN10 - Россия - Иваново, ПВЗ СДЭК: 153032, Россия, Ивановская область, Иваново, ул. Лежневская, 164",
    "IVN11 - Россия - Иваново, ПВЗ СДЭК: 153051, Россия, Ивановская область, Иваново, ул. Кохомское шоссе, 1 Д, 868",
    "IVN13 - Россия - Иваново, ПВЗ СДЭК: 153032, Россия, Ивановская область, Иваново, ул. Воронина, 7",
    "IVN14 - Россия - Иваново, ПВЗ СДЭК: 153022, Россия, Ивановская область, Иваново, ул. Громобоя, 16/50",
    "IVN15 - Россия - Иваново, ПВЗ СДЭК: 153005, Россия, Ивановская область, Иваново, ул. Шошина, 15",
    "IVN16 - Россия - Иваново, ПВЗ СДЭК: 153005, Россия, Ивановская область, Иваново, ул. Сосновая, 1, В, пав. 1014",
    "IVN21 - Россия - Иваново, ПВЗ СДЭК: 153038, Россия, Ивановская область, Иваново, пр. Строителей, 50 А, пом.1002",
    "IVN23 - Россия - Иваново, ПВЗ СДЭК: 153003, Россия, Ивановская область, Иваново, ул. Парижской Коммуны, 16А",
    "IVN24 - Россия - Иваново, ПВЗ СДЭК: 153023, Россия, Ивановская область, Иваново, ул. Авдотьинская, 28",
    "IVN26 - Россия - Иваново, ПВЗ СДЭК: 153045, Россия, Ивановская область, Иваново, ул. Победы, 55",
    "IVT3 - Россия - Ивантеевка, ПВЗ СДЭК: 141281, Россия, Московская область, Ивантеевка, ул. Школьная, дом. 16, офис 12",
    "IZB1 - Россия - Избербаш, ПВЗ СДЭК: 368502, Россия, Дагестан, Избербаш, ул. Чкалова, 9A",
    "IZHV3 - Россия - Ижевск, ПВЗ СДЭК: 426011, Россия, Удмуртия, Ижевск, ул. 10 лет Октября, 32, лит.Р",
    "IZHV4 - Россия - Ижевск, ПВЗ СДЭК: 426057, Россия, Удмуртия, Ижевск, ул. Максима Горького, 43, 139",
    "IZHV5 - Россия - Ижевск, ПВЗ СДЭК: 426072, Россия, Удмуртия, Ижевск, ул. Молодежная, 103б",
    "IZHV7 - Россия - Ижевск, ПВЗ СДЭК: 426006, Россия, Удмуртия, Ижевск, ул. Баранова, 46",
    "IZHV8 - Россия - Ижевск, ПВЗ СДЭК: 426053, Россия, Удмуртия, Ижевск, ул. Ворошилова, 30",
    "IZHV9 - Россия - Ижевск, ПВЗ СДЭК: 426006, Россия, Удмуртия, Ижевск, ул Гагарина, 83/1, лит Д",
    "IZHV11 - Россия - Ижевск, ПВЗ СДЭК: 426008, Россия, Удмуртия, Ижевск, ул. Кирова, 142",
    "IZHV12 - Россия - Ижевск, ПВЗ СДЭК: 426076, Россия, Удмуртия, Ижевск, Ул. Коммунаров, 201",
    "IZHV13 - Россия - Ижевск, ПВЗ СДЭК: 426011, Россия, Удмуртия, Ижевск, Ул.Пушкинская, 290",
    "AKS3 - Казахстан - Аксай, Бурлинский район, ПВЗ СДЭК: 090300, Казахстан, Западно-Казахстанская область, Аксай, Бурлинский район, ул. Дружба Народов, 4/2",
    "AKT8 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, 101 стрелковой бригады, 13",
    "AKT9 - Казахстан - Актау, ПВЗ СДЭК: 130000, Казахстан, Мангистауская область, Актау,  27 мкр, 85/1, 113",
    "AKT10 - Казахстан - Актау, ПВЗ СДЭК: 130000, Казахстан, Мангистауская область, Актау, 8 микрорайон, 7, 80",
    "AKT17 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, пр-т Абилкайыр-хана, 13",
    "AKT19 - Казахстан - Актобе, ПВЗ СДЭК: 030008, Казахстан, Актюбинская область, Актобе, 11-ый мкр., 19",
    "AKT20 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, ул. Есет батыра, 118",
    "AKT21 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, ул. Маресьева, 83",
    "ALM1 - Казахстан - Алматы, ПВЗ СДЭК: 050004, Казахстан, Алматы, Алматы, ул. Маметовой, 67",
    "ALM6 - Казахстан - Алматы, ПВЗ СДЭК: 050022, Казахстан, Алматы, Алматы, ул. Шевченко, 118, оф. 128",
    "ALM8 - Казахстан - Алматы, ПВЗ СДЭК: 050026, Казахстан, Алматы, Алматы, ул. Айтеки Би, 187, 114",
    "ALM10 - Казахстан - Алматы, ПВЗ СДЭК: 050034, Казахстан, Алматы, Алматы, пр. Райымбека, 212/1, 113",
    "ALM11 - Казахстан - Алматы, ПВЗ СДЭК: 050062, Казахстан, Алматы, Алматы, ул. Кабдолова, 16/ 1",
    "ALM12 - Казахстан - Алматы, ПВЗ СДЭК: 050008, Казахстан, Алматы, Алматы, ул. Ауэзова, 82, 102",
    "ALM13 - Казахстан - Алматы, ПВЗ СДЭК: 050010, Казахстан, Алматы, Алматы, мкр-н Самал-1, 18, 1",
    "ALM14 - Казахстан - Алматы, ПВЗ СДЭК: 050011, Казахстан, Алматы, Алматы, пр-т. Сейфуллина, 287, А-18",
    "ALM15 - Казахстан - Алматы, ПВЗ СДЭК: 050043, Казахстан, Алматы, Алматы, ул. Торайгырова, 47",
    "ALM17 - Казахстан - Алматы, ПВЗ СДЭК: 050014, Казахстан, Алматы, Алматы, ул Северное кольцо, 99/4",
    "ALM19 - Казахстан - Алматы, ПВЗ СДЭК: 050002, Казахстан, Алматы, Алматы, ул. Джетысуйская, 4, 115",
    "ALM20 - Казахстан - Алматы, ПВЗ СДЭК: 050060, Казахстан, Алматы, Алматы, ул. Розыбакиева, 164",
    "ALM23 - Казахстан - Алматы, ПВЗ СДЭК: 050050, Казахстан, Алматы, Алматы, пр-т. Абылай хана, 3",
    "ALM24 - Казахстан - Алматы, ПВЗ СДЭК: 050010, Казахстан, Алматы, Алматы, ул. Пушкина, 129",
    "ALM25 - Казахстан - Алматы, ПВЗ СДЭК: 050059, Казахстан, Алматы, Алматы, Назарбаева, 65, каб. 102",
    "ALM26 - Казахстан - Алматы, ПВЗ СДЭК: 213560, Казахстан, Алматы, Алматы, пр. Гагарина, 236 б",
    "ALM28 - Казахстан - Алматы, ПВЗ СДЭК: 050010, Казахстан, Алматы, Алматы, ул. Зенкова, 22",
    "ALM29 - Казахстан - Алматы, ПВЗ СДЭК: 050000, Казахстан, Алматы, Алматы, ул. Сейфуллина, 531",
    "ALM30 - Казахстан - Алматы, ПВЗ СДЭК: 050054, Казахстан, Алматы, Алматы, ул. Федосеева, 38в",
    "ALM32 - Казахстан - Алматы, ПВЗ СДЭК: 050036, Казахстан, Алматы, Алматы, Мкр Жетысу -2, 69Б",
    "ALM36 - Казахстан - Алматы, ПВЗ СДЭК: 050063, Казахстан, Алматы, Алматы, Мкр.аксай-4, 70Б",
    "ALM41 - Казахстан - Алматы, ПВЗ СДЭК: 050000, Казахстан, Алматы, Алматы, ул. Луганского, 26",
    "ALM42 - Казахстан - Алматы, ПВЗ СДЭК: 050014, Казахстан, Алматы, Алматы, мкр. Айнабулак 2, 65Г",
    "ALM45 - Казахстан - Алматы, ПВЗ СДЭК: 050009, Казахстан, Алматы, Алматы, ул. Тургут Озала, 57",
    "ALM46 - Казахстан - Алматы, ПВЗ СДЭК: 050042, Казахстан, Алматы, Алматы, мкр.Таугуль, 20Б",
    "ALM54 - Казахстан - Алматы, ПВЗ СДЭК: 050031, Казахстан, Алматы, Алматы, мкр. Аксай 3-Б, 1Б",
    "ALM112 - Казахстан - Алматы, ПВЗ СДЭК: 050052, Казахстан, Алматы, Алматы, ул. Керуентау, 2/1",
    "ALM113 - Казахстан - Алматы, ПВЗ СДЭК: 050026, Казахстан, Алматы, Алматы, ул. Кожамкулова, 128, 3",
    "ALM115 - Казахстан - Алматы, ПВЗ СДЭК: 050057, Казахстан, Алматы, Алматы, ул. Жандосова, 3",
    "ALM116 - Казахстан - Алматы, ПВЗ СДЭК: 050006, Казахстан, Алматы, Алматы, ул. Жуалы, 39",
    "ALM121 - Казахстан - Алматы, ПВЗ СДЭК: 050023, Казахстан, Алматы, Алматы, мкр. Казахфильм, 35",
    "AST10 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Брусиловского, 5, ВП 13",
    "AST12 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Желтоксан, 3, НП4",
    "AST18 - Казахстан - Астана, ПВЗ СДЭК: 010017, Казахстан, Астана, Астана, пр-т. Кабанбай Батыра, 40 ВП 8",
    "AST23 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Майлина, 16/2, ВП1",
    "AST35 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Ауэзова, 38, 4",
    "AST36 - Казахстан - Астана, ПВЗ СДЭК: 010017, Казахстан, Астана, Астана, пр. Мангилик Ел, 53, блок С, 0",
    "AST42 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, пер. Ташенова, 1",
    "AST123 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Сакена Сейфуллина, 17",
    "AST138 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, пр-т. Абылай Хана, 24",
    "AST139 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Анет Баба, 9/1А",
    "AST140 - Казахстан - Астана, ПВЗ СДЭК: 030007, Казахстан, Астана, Астана, ул. Акмешит, 5А",
    "AST141 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Ильяса Омарова, 21",
    "ATY5 - Казахстан - Атырау, ПВЗ СДЭК: 060000, Казахстан, Атырауская область, Атырау, ул. Махамбета Утемисова, 116/2",
    "ATY6 - Казахстан - Атырау, ПВЗ СДЭК: 060004, Казахстан, Атырауская область, Атырау, Авангард 4 мкр.,  ул. Луговая, 11",
    "ATY7 - Казахстан - Атырау, ПВЗ СДЭК: 060002, Казахстан, Атырауская область, Атырау, мкр. Сары-Арка, 38, 91",
    "BAL3 - Казахстан - Балхаш, ПВЗ СДЭК: 100300, Казахстан, Карагандинская область, Балхаш, ул. Желтоксан, 5",
    "EKI1 - Казахстан - Экибастуз, ПВЗ СДЭК: 141200, Казахстан, Павлодарская область, Экибастуз, ул.  Шешембекова, 9А, строение 2, 3",
    "KAP1 - Казахстан - Конаев, ПВЗ СДЭК: 040800, Казахстан, Алматинская область, Конаев, 2 мкр, 2",
    "KAR1 - Казахстан - Караганда, ПВЗ СДЭК: 100020, Казахстан, Карагандинская область, Караганда, пр-т. Бухар Жырау, 96",
    "KAR6 - Казахстан - Караганда, ПВЗ СДЭК: 100000, Казахстан, Карагандинская область, Караганда, Гоголя, 50/1",
    "KAR7 - Казахстан - Караганда, ПВЗ СДЭК: 100024, Казахстан, Карагандинская область, Караганда, ул. Шахтеров, 40",
    "KAR8 - Казахстан - Караганда, ПВЗ СДЭК: 100019, Казахстан, Карагандинская область, Караганда, ул. Аманжолова, 30",
    "KAR10 - Казахстан - Караганда, ПВЗ СДЭК: 100009, Казахстан, Карагандинская область, Караганда, ул. Бухар Жырау, 70",
    "KAR11 - Казахстан - Караганда, ПВЗ СДЭК: 100029, Казахстан, Карагандинская область, Караганда, мкр. Мамраева, 22/5",
    "KAS2 - Казахстан - Каскелен, Карасайский район, ПВЗ СДЭК: 040903, Казахстан, Алматинская область, Каскелен, Карасайский район, ул. Кисикова, 88А",
    "KOR7 - Казахстан - Кордай, Кордайский район, ПВЗ СДЭК: 080400, Казахстан, Жамбылская область, Кордай, Кордайский район, ул. Байдибека, 148",
    "KOS3 - Казахстан - Костанай, ПВЗ СДЭК: 110000, Казахстан, Костанайская область, Костанай, ул. Толстого, 42/А",
    "KOS4 - Казахстан - Костанай, ПВЗ СДЭК: 110000, Казахстан, Костанайская область, Костанай, ул. Гоголя, 110",
    "KOS5 - Казахстан - Костанай, ПВЗ СДЭК: 110000, Казахстан, Костанайская область, Костанай, 8 микрорайон, 15",
    "KOS6 - Казахстан - Костанай, ПВЗ СДЭК: 110000, Казахстан, Костанайская область, Костанай, ул. Карбышева, 95",
    "OTE1 - Казахстан - Отеген-Батыр, ПВЗ СДЭК: 040700, Казахстан, Алматинская область, Отеген-Батыр, ул. Гагарина, 10",
    "PAV1 - Казахстан - Павлодар, ПВЗ СДЭК: 140000, Казахстан, Павлодарская область, Павлодар, ул. Лермонтова, 45/2",
    "PAV4 - Казахстан - Павлодар, ПВЗ СДЭК: 140000, Казахстан, Павлодарская область, Павлодар, ул. Торайгырова, 79/1",
    "PET6 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Жамбыла Жабаева, 3",
    "PET8 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Интернациональная, 94",
    "PET9 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Нурсултана Назарбаева, 115",
    "PET10 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Нурсултана Назарбаев, 252 В",
    "PET14 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Сатпаева, 38",
    "PET20 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Интернациональная, 22",
    "PRZ2 - Казахстан - Приозёрск, ПВЗ СДЭК: 101100, Казахстан, Карагандинская область, Приозёрск, ул. Кисунько, 7, пом. 6",
    "RID1 - Казахстан - Риддер, ПВЗ СДЭК: 071303, Казахстан, Восточно-Казахстанская область, Риддер, ул.Тохтарова, 17",
    "RUD1 - Казахстан - Рудный, Костанайская обл., ПВЗ СДЭК: 111500, Казахстан, Костанайская область, Рудный, Костанайская обл., пр-т. Комсомольский, 14",
    "SAR30 - Казахстан - Сарань, ПВЗ СДЭК: 101200, Казахстан, Карагандинская область, Сарань, ул. Победы, 34",
    "SHAKH4 - Казахстан - Шахтинск, ПВЗ СДЭК: 101600, Казахстан, Карагандинская область, Шахтинск, ул. Кунанбаева, 62",
    "SHCHUCH2 - Казахстан - Щучинск, ПВЗ СДЭК: 021700, Казахстан, Акмолинская область, Щучинск, ул. Бауыржан Момышулы, 21В, 6В",
    "SHET3 - Казахстан - Кокшетау, ПВЗ СДЭК: 020000, Казахстан, Акмолинская область, Кокшетау, ул. Мухтара Ауэзова, 252, 43",
    "SHET6 - Казахстан - Кокшетау, ПВЗ СДЭК: 020000, Казахстан, Акмолинская область, Кокшетау, ул. Акан Серэ, 113",
    "SHET7 - Казахстан - Кокшетау, ПВЗ СДЭК: 020000, Казахстан, Акмолинская область, Кокшетау, ул. Абая, 148, 34",
    "SHYM6 - Казахстан - Шымкент, ПВЗ СДЭК: 160012, Казахстан, Шымкент, Шымкент, ул. Байтореева, 283",
    "SHYM8 - Казахстан - Шымкент, ПВЗ СДЭК: 160008, Казахстан, Шымкент, Шымкент, ул. Аймаутова, 143",
    "SSM2 - Казахстан - Семей, ПВЗ СДЭК: 071400, Казахстан, Абайская область, Семей, ул. Козбагарова, 7",
    "STE1 - Казахстан - Степногорск, ПВЗ СДЭК: 021500, Казахстан, Акмолинская область, Степногорск, ул. 3 микрорайон, 80",
    "STP5 - Казахстан - Сатпаев, ПВЗ СДЭК: 100000, Казахстан, Улытауская область, Сатпаев, ул. Мангилик ел, 2",
    "TAL1 - Казахстан - Талдыкорган, ПВЗ СДЭК: 040000, Казахстан, Жетысуская область, Талдыкорган, ул. Казахстанская, 101",
    "TAL8 - Казахстан - Талгар, ПВЗ СДЭК: 041600, Казахстан, Алматинская область, Талгар, ул. Ломоносова, 81",
    "TAR5 - Казахстан - Тараз, ПВЗ СДЭК: 080003, Казахстан, Жамбылская область, Тараз, ул. Шерхана Муртазы, 97А",
    "TEM3 - Казахстан - Темиртау, ПВЗ СДЭК: 101403, Казахстан, Карагандинская область, Темиртау, МИРА ПРОСПЕКТ, 104",
    "TEM4 - Казахстан - Темиртау, ПВЗ СДЭК: 100000, Казахстан, Карагандинская область, Темиртау, пр-т. Металлургов, 10",
    "URA4 - Казахстан - Уральск, ПВЗ СДЭК: 090004, Казахстан, Западно-Казахстанская область, Уральск, ул. Самар, 99",
    "URA5 - Казахстан - Уральск, ПВЗ СДЭК: 090005, Казахстан, Западно-Казахстанская область, Уральск, ул. Жамбыла, 38/4",
    "URA6 - Казахстан - Уральск, ПВЗ СДЭК: 090000, Казахстан, Западно-Казахстанская область, Уральск, пр. Абулхаир хана, 87/1",
    "URA7 - Казахстан - Уральск, ПВЗ СДЭК: 090014, Казахстан, Западно-Казахстанская область, Уральск, 4-й мкр., 33",
    "UST5 - Казахстан - Усть-Каменогорск, ПВЗ СДЭК: 070018, Казахстан, Восточно-Казахстанская область, Усть-Каменогорск, ул. Стахановская, 70/1",
    "UST6 - Казахстан - Усть-Каменогорск, ПВЗ СДЭК: 070019, Казахстан, Восточно-Казахстанская область, Усть-Каменогорск, ул. Казахстан, 71, 1й этаж, справа",
    "UST7 - Казахстан - Усть-Каменогорск, ПВЗ СДЭК: 070010, Казахстан, Восточно-Казахстанская область, Усть-Каменогорск, ул. Виноградова, 19а",
    "ZHAN1 - Казахстан - Жанаозен, ПВЗ СДЭК: 130200, Казахстан, Мангистауская область, Жанаозен, ул. Мангыстау, 4",
    "ZHEZ1 - Казахстан - Жезказган, ПВЗ СДЭК: 100600, Казахстан, Улытауская область, Жезказган, пр-т. Мира, 4",
    "AST142 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Сагадата Нурмагамбетова, 29",
    "ALM124 - Казахстан - Алматы, ПВЗ СДЭК: 050000, Казахстан, Алматы, Алматы, пр-т. Гагарина, 287/1",
    "AKT22 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, пр-т. Абулхаир хана, 58/1",
    "AST145 - Казахстан - Астана, ПВЗ СДЭК: 020000, Казахстан, Астана, Астана, ул. Бектурова, 4",
    "AST146 - Казахстан - Астана, ПВЗ СДЭК: 101400, Казахстан, Астана, Астана, ул. Аманжола Болекпаева, 12",
    "ALM127 - Казахстан - Алматы, ПВЗ СДЭК: 050040, Казахстан, Алматы, Алматы, ул. Манаса, 52, 35",
    "ATY9 - Казахстан - Атырау, ПВЗ СДЭК: 060027, Казахстан, Атырауская область, Атырау, мкр. Нурсая, 63",
    "PAV15 - Казахстан - Павлодар, ПВЗ СДЭК: 140011, Казахстан, Павлодарская область, Павлодар, ул. Камзина, 74",
    "ALM131 - Казахстан - Алматы, ПВЗ СДЭК: 050019, Казахстан, Алматы, Алматы, МКР. КАЙРАТ, 181-182, корп. 2",
    "AST149 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Жошы-хан, 1",
    "AST154 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Турана, 55/6",
    "KAS7 - Казахстан - Каскелен, Карасайский район, ПВЗ СДЭК: 040900, Казахстан, Алматинская область, Каскелен, Карасайский район, ул. Аубая Байгазиева, 172",
    "TUR6 - Казахстан - Туркестан, ПВЗ СДЭК: 161200, Казахстан, Туркестанская область, Туркестан, проспект Тауке Хана, 149",
    "KOS9 - Казахстан - Костанай, ПВЗ СДЭК: 110005, Казахстан, Костанайская область, Костанай, мрк. 9-ый, 13",
    "ALM135 - Казахстан - Алматы, ПВЗ СДЭК: 050039, Казахстан, Алматы, Алматы, ул. Майлина, 77, 2",
    "URA8 - Казахстан - Уральск, ПВЗ СДЭК: 090002, Казахстан, Западно-Казахстанская область, Уральск, пр-т. Нурсултана Назарбаева, 221",
    "ALM136 - Казахстан - Алматы, ПВЗ СДЭК: 050000, Казахстан, Алматы, Алматы, мкр. Дарабоз, 57",
    "ATB1 - Казахстан - Атбасар, ПВЗ СДЭК: 020400, Казахстан, Акмолинская область, Атбасар, ул. Ч. Валиханова, 11",
    "TAR11 - Казахстан - Тараз, ПВЗ СДЭК: 080012, Казахстан, Жамбылская область, Тараз, ул. Айтеке Би, 26",
    "ALM138 - Казахстан - Алматы, ПВЗ СДЭК: 050011, Казахстан, Алматы, Алматы, ул. Михаила Шолохова, 3",
    "AKT26 - Казахстан - Актобе, ПВЗ СДЭК: 030019, Казахстан, Актюбинская область, Актобе, жилой массив Шестихатка, 104",
    "AKT28 - Казахстан - Актау, ПВЗ СДЭК: 130003, Казахстан, Мангистауская область, Актау, 17-й микрорайон, 7",
    "AKT30 - Казахстан - Актау, ПВЗ СДЭК: 130000, Казахстан, Мангистауская область, Актау, мкр. 9, 4, 52",
    "KAR26 - Казахстан - Караганда, ПВЗ СДЭК: 100024, Казахстан, Карагандинская область, Караганда, мкр. Гульдер-1, с3Б",
    "ALM144 - Казахстан - Алматы, ПВЗ СДЭК: 050056, Казахстан, Алматы, Алматы, ул. Руставели, 3",
    "ALM148 - Казахстан - Алматы, ПВЗ СДЭК: 050000, Казахстан, Алматы, Алматы, ул. Кабанбай батыра, 122",
    "YES10 - Казахстан - Есик, Енбекшиказахский район, ПВЗ СДЭК: 040400, Казахстан, Алматинская область, Есик, Енбекшиказахский район, ул. Токатаева, 136",
    "ALM149 - Казахстан - Алматы, ПВЗ СДЭК: 050006, Казахстан, Алматы, Алматы, мкр. Шугыла, 340/8к3",
    "SHET11 - Казахстан - Кокшетау, ПВЗ СДЭК: 020000, Казахстан, Акмолинская область, Кокшетау, ул. Домбыралы, 20а",
    "AKT31 - Казахстан - Актау, ПВЗ СДЭК: 130000, Казахстан, Мангистауская область, Актау, Микрорайон 12, 1, 78",
    "AST171 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул.Сарайшык, 34",
    "KSSH2 - Казахстан - Косшы, ПВЗ СДЭК: 010078, Казахстан, Акмолинская область, Косшы, ул. Абая, 31",
    "ALM151 - Казахстан - Алматы, ПВЗ СДЭК: 050059, Казахстан, Алматы, Алматы, пр-т. Аль-Фараби, 9, блок 5Г",
    "ALM152 - Казахстан - Алматы, ПВЗ СДЭК: 050000, Казахстан, Алматы, Алматы, ул. Тимирязева, 76",
    "URA9 - Казахстан - Уральск, ПВЗ СДЭК: 090000, Казахстан, Западно-Казахстанская область, Уральск, ул. Ш. Жексенбаева, 74",
    "AST175 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, пр-т. Кабанбай Батыра, 51",
    "LIS5 - Казахстан - Лисаковск, ПВЗ СДЭК: 110000, Казахстан, Костанайская область, Лисаковск, 6-й микрорайон, 9А",
    "AST176 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Сыганак, 14, НП 1В",
    "AKT32 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, ул. Братьев Жубановых, 290",
    "AKT33 - Казахстан - Актобе, ПВЗ СДЭК: 030000, Казахстан, Актюбинская область, Актобе, ул. Некрасова, 101",
    "PET38 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Карима Сутюшева, 51",
    "AKT34 - Казахстан - Актобе, ПВЗ СДЭК: 030019, Казахстан, Актюбинская область, Актобе, пр-т Алии Молдагуловой, 8",
    "KYZ5 - Казахстан - Кызылорда, ПВЗ СДЭК: 120000, Казахстан, Кызылординская область, Кызылорда, пер. Игилик, 3А",
    "AST181 - Казахстан - Астана, ПВЗ СДЭК: 010017, Казахстан, Астана, Астана, ул. Туркестан, 10",
    "ALM162 - Казахстан - Алматы, ПВЗ СДЭК: 050009, Казахстан, Алматы, Алматы, пр-т Гагарина, 33",
    "BES2 - Казахстан - Бесагаш, Талгарский район, ПВЗ СДЭК: 041609, Казахстан, Алматинская область, Бесагаш, Талгарский район, ул. Данеш Ракышева, 3",
    "AST185 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Гете, 10",
    "KAR34 - Казахстан - Караганда, ПВЗ СДЭК: 100022, Казахстан, Карагандинская область, Караганда, ул. Ашимова, 15",
    "SHYM17 - Казахстан - Шымкент, ПВЗ СДЭК: X09A3C9, Казахстан, Шымкент, Шымкент, ул. Жангильдина, 5А",
    "AST188 - Казахстан - Астана, ПВЗ СДЭК: 010000, Казахстан, Астана, Астана, ул. Фаризы Онгарсыновой, 8, 11",
    "AKT36 - Казахстан - Актау, ПВЗ СДЭК: 130000, Казахстан, Мангистауская область, Актау, 2-й микрорайон, 61, оф.10",
    "SSM6 - Казахстан - Семей, ПВЗ СДЭК: 071400, Казахстан, Абайская область, Семей, пр-т. Шоже Каржаубайулы, 109",
    "ABA6 - Казахстан - Абай, Карасайский район, ПВЗ СДЭК: 040905, Казахстан, Алматинская область, Абай, Карасайский район, ул. Карасай Батыра, 4",
    "LEN7 - Казахстан - Ленгер, Толебийский район, ПВЗ СДЭК: 161100, Казахстан, Туркестанская область, Ленгер, Толебийский район, ул. Казыбек Би , 143",
    "TAY8 - Казахстан - Тайынша, ПВЗ СДЭК: 151000, Казахстан, Северо-Казахстанская область, Тайынша, пер. Центральный, 9",
    "SHET13 - Казахстан - Кокшетау, ПВЗ СДЭК: 020000, Казахстан, Акмолинская область, Кокшетау, ул. Кенесары, 11",
    "TAR15 - Казахстан - Тараз, ПВЗ СДЭК: 080007, Казахстан, Жамбылская область, Тараз, мкр Салтанат, 19",
    "SHYM19 - Казахстан - Шымкент, ПВЗ СДЭК: 160000, Казахстан, Шымкент, Шымкент, мкр. Нурсат-2, 21",
    "NOV47 - Казахстан - Новоишимское, ПВЗ СДЭК: 150400, Казахстан, Северо-Казахстанская область, Новоишимское, ул. Школьная, 19",
    "ALM166 - Казахстан - Алматы, ПВЗ СДЭК: 050020, Казахстан, Алматы, Алматы, пр-т Достык, 111/4",
    "ALM167 - Казахстан - Алматы, ПВЗ СДЭК: 050011, Казахстан, Алматы, Алматы, ул. Чернышевского, 2",
    "TUZ1 - Казахстан - Туздыбастау, Талгарский район, ПВЗ СДЭК: 041626, Казахстан, Алматинская область, Туздыбастау, Талгарский район, ул.Жылкыбай, 105А",
    "SHYM21 - Казахстан - Шымкент, ПВЗ СДЭК: 160012, Казахстан, Шымкент, Шымкент, ул. Бауыржана Момышулы, 17",
    "UST20 - Казахстан - Усть-Каменогорск, ПВЗ СДЭК: 070004, Казахстан, Восточно-Казахстанская область, Усть-Каменогорск, ул. Протозанова, 51",
    "TAR16 - Казахстан - Тараз, ПВЗ СДЭК: 080000, Казахстан, Жамбылская область, Тараз, ул. Самаркандская, 29",
    "ALM169 - Казахстан - Алматы, ПВЗ СДЭК: 050037, Казахстан, Алматы, Алматы, пр-т. Рыскулова, 52",
    "BOR14 - Казахстан - Боралдай, Илийский район, ПВЗ СДЭК: 040707, Казахстан, Алматинская область, Боралдай, Илийский район, пр-т. Гагарина, 10",
    "ALM170 - Казахстан - Алматы, ПВЗ СДЭК: 050043, Казахстан, Алматы, Алматы, мкр. Орбита-1, 28, 66",
    "KOS13 - Казахстан - Костанай, ПВЗ СДЭК: 110003, Казахстан, Костанайская область, Костанай, ул. Победы, 104А",
    "ALM171 - Казахстан - Алматы, ПВЗ СДЭК: 050057, Казахстан, Алматы, Алматы, ул. Жарокова, 219",
    "AST198 - Казахстан - Астана, ПВЗ СДЭК: Z01E5A4, Казахстан, Астана, Астана, ул. Жумекен Нажимеденов, 16",
    "ALM172 - Казахстан - Алматы, ПВЗ СДЭК: 050016, Казахстан, Алматы, Алматы, ул. Пушкина, 25",
    "ALM173 - Казахстан - Алматы, ПВЗ СДЭК: 050046, Казахстан, Алматы, Алматы, ул. Сатпаева, 90",
    "PET42 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Нурсултана Назарбаева, 284А",
    "AST204 - Казахстан - Астана, ПВЗ СДЭК: 010017, Казахстан, Астана, Астана, ул. Кунаева, 14Б",
    "KAR41 - Казахстан - Караганда, ПВЗ СДЭК: 100010, Казахстан, Карагандинская область, Караганда, ул. Резника, 22",
    "PET44 - Казахстан - Петропавловск, ПВЗ СДЭК: 150000, Казахстан, Северо-Казахстанская область, Петропавловск, ул. Астаны, 61",
    "ALM176 - Казахстан - Алматы, ПВЗ СДЭК: 050062, Казахстан, Алматы, Алматы, 7-й микрорайон, 6",
    "SHYM23 - Казахстан - Шымкент, ПВЗ СДЭК: 160000, Казахстан, Шымкент, Шымкент, ул. Турысова, 56",
    "UST24 - Казахстан - Усть-Каменогорск, ПВЗ СДЭК: 070009, Казахстан, Восточно-Казахстанская область, Усть-Каменогорск, ул. Бажова, 488",
    "UST26 - Казахстан - Усть-Каменогорск, ПВЗ СДЭК: 0120, Казахстан, Восточно-Казахстанская область, Усть-Каменогорск, ул. Дружбы Народов, 32",
    "ALM178 - Казахстан - Алматы, ПВЗ СДЭК: 050009, Казахстан, Алматы, Алматы, ул. Розыбакиева, 92",
    "TOB3 - Казахстан - Тобыл, ПВЗ СДЭК: 111100, Казахстан, Костанайская область, Тобыл, ул. Механизаторов, 5",
    "ALM180 - Казахстан - Алматы, ПВЗ СДЭК: 050008, Казахстан, Алматы, Алматы, ул. Ауэзова, 52",
    "ALM181 - Казахстан - Алматы, ПВЗ СДЭК: 050070, Казахстан, Алматы, Алматы, ул. Кенесары Хана, 46",
    "ALM182 - Казахстан - Алматы, ПВЗ СДЭК: 050015, Казахстан, Алматы, Алматы, ш. Северное кольцо, 68/3",
    "ALM183 - Казахстан - Алматы, ПВЗ СДЭК: 050022, Казахстан, Алматы, Алматы, ул. Масанчи, 99",
    "ALM184 - Казахстан - Алматы, ПВЗ СДЭК: 050052, Казахстан, Алматы, Алматы, 10 мкр, 13",
    "ALM188 - Казахстан - Алматы, ПВЗ СДЭК: 050062, Казахстан, Алматы, Алматы, 5-й микрорайон, 19Б",
    "BAR1 - Беларусь - Барановичи, ПВЗ СДЭК: 225415, Республика Беларусь, Брестская область, Барановичи, ул. 50 Лет БССР, 25",
    "BAR3 - Беларусь - Барановичи, ПВЗ СДЭК: 225409, Республика Беларусь, Брестская область, Барановичи, ул. Ленина, 73",
    "BOB2 - Беларусь - Бобруйск, ПВЗ СДЭК: 213811, Республика Беларусь, Могилёвская область, Бобруйск, ул. Орджоникидзе, -, Рынок «АвтоСтройПрестиж»",
    "BOB6 - Беларусь - Бобруйск, ПВЗ СДЭК: 213827, Республика Беларусь, Могилёвская область, Бобруйск, ул. Советская, 129",
    "BOR4 - Беларусь - Борисов, Минская обл., ПВЗ СДЭК: 222515, Республика Беларусь, Минская область, Борисов, Минская обл., ул. Почтовая, 34, 10",
    "BRE2 - Беларусь - Брест, ПВЗ СДЭК: 224016, Республика Беларусь, Брестская область, Брест, ул. Карбышева, 37, 26",
    "BRE4 - Беларусь - Брест, ПВЗ СДЭК: 224012, Республика Беларусь, Брестская область, Брест, ул. Дмитрия Донского, 11/1",
    "BRE5 - Беларусь - Брест, ПВЗ СДЭК: 224011, Республика Беларусь, Брестская область, Брест, ул. 28 Июля, 30",
    "BRE6 - Беларусь - Брест, ПВЗ СДЭК: 224030, Республика Беларусь, Брестская область, Брест, ул. Московская, 340",
    "GOM4 - Беларусь - Гомель, ПВЗ СДЭК: 246008, Республика Беларусь, Гомельская область, Гомель, ул. Б.Хмельницкого, 59",
    "GOM5 - Беларусь - Гомель, ПВЗ СДЭК: 246017, Республика Беларусь, Гомельская область, Гомель, ул. Интернациональная, 11, 51",
    "GOM6 - Беларусь - Гомель, ПВЗ СДЭК: 246003, Республика Беларусь, Гомельская область, Гомель, ул. Рогачёвская, 4",
    "GRO5 - Беларусь - Гродно, ПВЗ СДЭК: 230003, Республика Беларусь, Гродненская область, Гродно, ул.Карского, 17",
    "KOB1 - Беларусь - Кобрин, ПВЗ СДЭК: 225303, Республика Беларусь, Брестская область, Кобрин, ул. Первомайская, 34",
    "LES4 - Беларусь - Лесной, Боровляны, ПВЗ СДЭК: 223040, Республика Беларусь, Минская область, Лесной, Боровляны, ул. Мирная, 3Б",
    "LID2 - Беларусь - Лида, ПВЗ СДЭК: 231300, Республика Беларусь, Гродненская область, Лида, ул. Интернациональная, 3",
    "MIN8 - Беларусь - Минск, ПВЗ СДЭК: 220114, Республика Беларусь, Минская область, Минск, ул. Кирилла Туровского, 18, 170",
    "MIN15 - Беларусь - Минск, ПВЗ СДЭК: 220089, Республика Беларусь, Минская область, Минск, пр. Дзержинского, 11",
    "MIN16 - Беларусь - Минск, ПВЗ СДЭК: 220137, Республика Беларусь, Минская область, Минск, ул. Ежи Гедройца, 14, пом.186",
    "MIN19 - Беларусь - Минск, ПВЗ СДЭК: 220021, Республика Беларусь, Минская область, Минск, ул. Центральная, 6",
    "MIN21 - Беларусь - Минск, ПВЗ СДЭК: 220099, Республика Беларусь, Минская область, Минск, ул. Казинца, 121-1Н",
    "MIN22 - Беларусь - Минск, ПВЗ СДЭК: 220063, Республика Беларусь, Минская область, Минск, ул. Нёманская, 45",
    "MIN23 - Беларусь - Минск, ПВЗ СДЭК: 220089, Республика Беларусь, Минская область, Минск, Ул. Кульман, 5-1",
    "MIN24 - Беларусь - Минск, ПВЗ СДЭК: 220140, Республика Беларусь, Минская область, Минск, ул. Притыцкого, 77, пом. 147н",
    "MIN28 - Беларусь - Минск, ПВЗ СДЭК: 220004, Республика Беларусь, Минская область, Минск, ул. Кальварийская, 1, 005",
    "MIN29 - Беларусь - Минск, ПВЗ СДЭК: 220033, Республика Беларусь, Минская область, Минск, Пр. Партизанский, 5, 1н",
    "MIN30 - Беларусь - Минск, ПВЗ СДЭК: 220082, Республика Беларусь, Минская область, Минск, пр-т. Пушкина, 39, 39,40",
    "MIN31 - Беларусь - Минск, ПВЗ СДЭК: 220034, Республика Беларусь, Минская область, Минск, ул. Козлова, 4",
    "MIN34 - Беларусь - Минск, ПВЗ СДЭК: 220068, Республика Беларусь, Минская область, Минск, Сморговский тракт, 3, 177",
    "MIN35 - Беларусь - Минск, ПВЗ СДЭК: 220029, Республика Беларусь, Минская область, Минск, ул. Киселева, 10, ком67",
    "MIN36 - Беларусь - Минск, ПВЗ СДЭК: 223062, Республика Беларусь, Минская область, Минск, ул. Воронянского, 7А",
    "MIN37 - Беларусь - Минск, ПВЗ СДЭК: 220059, Республика Беларусь, Минская область, Минск, ул. Сухаревская, 70",
    "MIN39 - Беларусь - Минск, ПВЗ СДЭК: 220090, Республика Беларусь, Минская область, Минск, ул. Олешева, 3",
    "MIN40 - Беларусь - Минск, ПВЗ СДЭК: 220035, Республика Беларусь, Минская область, Минск, ул. Тимирязева, 67",
    "MIN42 - Беларусь - Минск, ПВЗ СДЭК: 220125, Республика Беларусь, Минская область, Минск, ул. Ложинская, 20, 118",
    "MIN43 - Беларусь - Минск, ПВЗ СДЭК: 220062, Республика Беларусь, Минская область, Минск, ул. Мястровская, 5, 120",
    "MIN44 - Беларусь - Минск, ПВЗ СДЭК: 220040, Республика Беларусь, Минская область, Минск, ул. Богдановича, 155",
    "MIN45 - Беларусь - Минск, ПВЗ СДЭК: 220136, Республика Беларусь, Минская область, Минск, ул. Лобанка, 14",
    "MIN47 - Беларусь - Минск, ПВЗ СДЭК: 220089, Республика Беларусь, Минская область, Минск, ул. Прилукская, 60",
    "MIN52 - Беларусь - Минск, ПВЗ СДЭК: 220019, Республика Беларусь, Минская область, Минск, ул. Маршала Лосика, 31",
    "MIN55 - Беларусь - Минск, ПВЗ СДЭК: 220044, Республика Беларусь, Минская область, Минск, ул. Киреева, 25, 104",
    "MOG4 - Беларусь - Могилёв, ПВЗ СДЭК: 212026, Республика Беларусь, Могилёвская область, Могилёв, ул. Орловского, 3А, 1",
    "MOG5 - Беларусь - Могилёв, ПВЗ СДЭК: 212002, Республика Беларусь, Могилёвская область, Могилёв, пр-т. Пушкинский, 25",
    "MOG7 - Беларусь - Могилёв, ПВЗ СДЭК: 212030, Республика Беларусь, Могилёвская область, Могилёв, ул. Первомайская, 1",
    "MOL1 - Беларусь - Молодечно, ПВЗ СДЭК: 222306, Республика Беларусь, Минская область, Молодечно, ул. Виленская, 13а, 37",
    "MOZ2 - Беларусь - Мозырь, ПВЗ СДЭК: 247772, Республика Беларусь, Гомельская область, Мозырь, ул. Куйбышева, 32",
    "NOV1 - Беларусь - Новополоцк, Витебская обл., ПВЗ СДЭК: 211500, Республика Беларусь, Витебская область, Новополоцк, Витебская обл., ул. Еронько, 7а",
    "ORSH2 - Беларусь - Орша, Витебская обл., ПВЗ СДЭК: 211391, Республика Беларусь, Витебская область, Орша, Витебская обл., ул. Герцена, 4, 4",
    "PIN1 - Беларусь - Пинск, ПВЗ СДЭК: 225700, Республика Беларусь, Брестская область, Пинск, ул. Молодежная, 99",
    "POL4 - Беларусь - Полоцк, Витебская обл., ПВЗ СДЭК: 211413, Республика Беларусь, Витебская область, Полоцк, Витебская обл., ул. Шенягина, 52",
    "REC1 - Беларусь - Речица, Речицкий район, ПВЗ СДЭК: 247483, Республика Беларусь, Гомельская область, Речица, Речицкий район, ул. Розы Люксембург, 27",
    "SLO1 - Беларусь - Слоним, ПВЗ СДЭК: 231800, Республика Беларусь, Гродненская область, Слоним, ул. Ершова, 58а",
    "SMO2 - Беларусь - Сморгонь, ПВЗ СДЭК: 231045, Республика Беларусь, Гродненская область, Сморгонь, ул. Якуба Коласа, 120Б",
    "SMO3 - Беларусь - Смолевичи, ПВЗ СДЭК: 222201, Республика Беларусь, Минская область, Смолевичи, ул. Социалистическая, 56А",
    "SOL3 - Беларусь - Солигорск, ПВЗ СДЭК: 223707, Республика Беларусь, Минская область, Солигорск, ул. Ленина, 18",
    "VIT4 - Беларусь - Витебск, ПВЗ СДЭК: 210009, Республика Беларусь, Витебская область, Витебск, ул. Чапаева, 22/1",
    "VIT5 - Беларусь - Витебск, ПВЗ СДЭК: 210022, Республика Беларусь, Витебская область, Витебск, пр-т. Победы, 7/2",
    "VIT6 - Беларусь - Витебск, ПВЗ СДЭК: 210024, Республика Беларусь, Витебская область, Витебск, ул. Будённого, 7",
    "VIT7 - Беларусь - Витебск, ПВЗ СДЭК: 210039, Республика Беларусь, Витебская область, Витебск, пр-т. Московский, 53, 8",
    "VIT10 - Беларусь - Витебск, ПВЗ СДЭК: 210026, Республика Беларусь, Витебская область, Витебск, ул. Янки Купалы, 2",
    "ZHLO1 - Беларусь - Жлобин, ПВЗ СДЭК: 247210, Республика Беларусь, Гомельская область, Жлобин, ул. Первомайская, 75",
    "ZHOD1 - Беларусь - Жодино, Минская обл., ПВЗ СДЭК: 222167, Республика Беларусь, Минская область, Жодино, Минская обл., пр-т Ленина, 7/3, пом.7",
    "VOL7 - Беларусь - Волковыск, Волковысский район, ПВЗ СДЭК: 231900, Республика Беларусь, Гродненская область, Волковыск, Волковысский район, ул. Советская, 34",
    "MIN58 - Беларусь - Минск, ПВЗ СДЭК: 220067, Республика Беларусь, Минская область, Минск, Игуменский тракт, 14, 294",
    "GRO7 - Беларусь - Гродно, ПВЗ СДЭК: 230023, Республика Беларусь, Гродненская область, Гродно, ул. Кирова, 45",
    "MIN63 - Беларусь - Минск, ПВЗ СДЭК: 220096, Республика Беларусь, Минская область, Минск, ул. Уборевича, 88, 135",
    "GRO8 - Беларусь - Гродно, ПВЗ СДЭК: 230021, Республика Беларусь, Гродненская область, Гродно, ул. Белые Росы, 67",
    "MIN64 - Беларусь - Минск, ПВЗ СДЭК: 220028, Республика Беларусь, Минская область, Минск, ул. Козыревская, 32",
    "GRO9 - Беларусь - Гродно, ПВЗ СДЭК: 230001, Республика Беларусь, Гродненская область, Гродно, ул. Суворова, 76В",
    "GRO10 - Беларусь - Гродно, ПВЗ СДЭК: 230001, Республика Беларусь, Гродненская область, Гродно, ул. Янки Купала, 67",
    "MIN72 - Беларусь - Минск, ПВЗ СДЭК: 220065, Республика Беларусь, Минская область, Минск, ул. Игоря Лученка, 5",
    "MOG8 - Беларусь - Могилёв, ПВЗ СДЭК: 212008, Республика Беларусь, Могилёвская область, Могилёв, ул. Крупской, 178, 1",
    "NOV39 - Беларусь - Новолукомль, ПВЗ СДЭК: 211162, Республика Беларусь, Витебская область, Новолукомль, ул. Коммунальная, 1",
    "GOM7 - Беларусь - Гомель, ПВЗ СДЭК: 246021, Республика Беларусь, Гомельская область, Гомель, ул. Ильича, 26",
    "SVE9 - Беларусь - Светлогорск, Светлогорский район, ПВЗ СДЭК: 247434, Республика Беларусь, Гомельская область, Светлогорск, Светлогорский район, мкр. Октябрьский, 25",
    "MIN74 - Беларусь - Минск, ПВЗ СДЭК: 223021, Республика Беларусь, Минская область, Минск, Щомыслицкий сельсовет, 14/2",
    "FAN1 - Беларусь - Фаниполь, ПВЗ СДЭК: 222750, Республика Беларусь, Минская область, Фаниполь, ул. Якуба Коласа, 6",
    "GOM8 - Беларусь - Гомель, ПВЗ СДЭК: 246006, Республика Беларусь, Гомельская область, Гомель, ул. Мазурова, 22А",
    "MIN75 - Беларусь - Минск, ПВЗ СДЭК: 220051, Республика Беларусь, Минская область, Минск, ул. Слободская, 57",
    "MOZ4 - Беларусь - Мозырь, ПВЗ СДЭК: 247790, Республика Беларусь, Гомельская область, Мозырь, ул. Притыцкого, 2А",
    "MIN77 - Беларусь - Минск, ПВЗ СДЭК: 220065, Республика Беларусь, Минская область, Минск, ул. Михаила Савицкого, 12, 336",
    "MIN79 - Беларусь - Минск, ПВЗ СДЭК: 220030, Республика Беларусь, Минская область, Минск, ул. Октябрьская, 16, корп. 5 лит. А",
    "GRO12 - Беларусь - Гродно, ПВЗ СДЭК: 230027, Республика Беларусь, Гродненская область, Гродно, ул. Советских Пограничников, 57",
    "GRO13 - Беларусь - Гродно, ПВЗ СДЭК: 230009, Республика Беларусь, Гродненская область, Гродно, ул. Индустриальная, 5",
    "GOM11 - Беларусь - Гомель, ПВЗ СДЭК: 246053, Республика Беларусь, Гомельская область, Гомель, ул. Мазурова, 25",
    "GLU4 - Беларусь - Глубокое, Глубокский район, ПВЗ СДЭК: 211793, Республика Беларусь, Витебская область, Глубокое, Глубокский район, ул. Садовая, 4А",
    "BER13 - Беларусь - Берёза, Берёзовский район, ПВЗ СДЭК: 225209, Республика Беларусь, Брестская область, Берёза, Берёзовский район, ул. Якова Свердлова, 163B",
    "GOM12 - Беларусь - Гомель, ПВЗ СДЭК: 246007, Республика Беларусь, Гомельская область, Гомель, ул. Советская, 196",
    "MOG14 - Беларусь - Могилёв, ПВЗ СДЭК: 212030, Республика Беларусь, Могилёвская область, Могилёв, ул. Пионерская, 48",
    "BRE10 - Беларусь - Брест, ПВЗ СДЭК: 224002, Республика Беларусь, Брестская область, Брест, ул. Петра Ивашутина, 7",
    "TASH6 - Узбекистан - Ташкент, ПВЗ СДЭК: 100009, Узбекистан, Ташкент, Ташкент, ул. Шевченко, 33, 1",
    "TASH7 - Узбекистан - Ташкент, ПВЗ СДЭК: 100077, Узбекистан, Ташкент, Ташкент, ул. Мирзо Улугбек, 49",
    "TASH11 - Узбекистан - Ташкент, ПВЗ СДЭК: 700000, Узбекистан, Ташкент, Ташкент, ул. Массив Риёзи, 6/7, 1",
    "SAM170 - Узбекистан - Самарканд, ПВЗ СДЭК: 140100, Узбекистан, Самаркандская область, Самарканд, ул. Ялангтуш-Баходур, 9",
    "BISH1 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720040, Киргизия, Чуйская область, Бишкек, ул. Раззакова, 22",
    "BISH7 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720001, Киргизия, Чуйская область, Бишкек, ул. Ахунбаева, 187",
    "BISH8 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720011, Киргизия, Чуйская область, Бишкек, ул. Ахматбека Суюнбая, 16, 2",
    "BISH9 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720049, Киргизия, Чуйская область, Бишкек, ул. Нуркамала, 29",
    "BISH12 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720040, Киргизия, Чуйская область, Бишкек, пр-т. Чуйский, 124",
    "BISH13 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720040, Киргизия, Чуйская область, Бишкек, АБДРАХМАНОВА, 141",
    "BISH14 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720005, Киргизия, Чуйская область, Бишкек, ул. Юнусалиева, 119",
    "BISH15 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720031, Киргизия, Чуйская область, Бишкек, ул. Медерова, 103",
    "BISH16 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720083, Киргизия, Чуйская область, Бишкек, ул. Ауэзова, 59/2",
    "BISH18 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720075, Киргизия, Чуйская область, Бишкек, ул. Ахунбаева, 90/а",
    "BISH19 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720000, Киргизия, Чуйская область, Бишкек, пр-т. Жибек Жолу,  413",
    "BISH20 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720001, Киргизия, Чуйская область, Бишкек, ул. Токтогула, 146",
    "BISH21 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720075, Киргизия, Чуйская область, Бишкек, ул. Токомбаева, 46/2, 3",
    "BISH22 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720048, Киргизия, Чуйская область, Бишкек, ул. Чокана Валиханова, 2, эт.1",
    "BISH25 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720082, Киргизия, Чуйская область, Бишкек, ул. 7 апреля, 2/12",
    "BISH26 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720044, Киргизия, Чуйская область, Бишкек, пр-т. Айтматова, 3",
    "BISH27 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720038, Киргизия, Чуйская область, Бишкек, ул. Масалиева, 16",
    "BISH28 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720045, Киргизия, Чуйская область, Бишкек, ул. Уркуи Салиевой, 179А",
    "BISH30 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720025, Киргизия, Чуйская область, Бишкек, ул. Суеркулова, 45А",
    "BISH31 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720000, Киргизия, Чуйская область, Бишкек, ул. Сухэ-Батора, 5/3",
    "BISH32 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720001, Киргизия, Чуйская область, Бишкек, ул. Уметалиева, 101а",
    "BISH33 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720076, Киргизия, Чуйская область, Бишкек, ул. Дэн Сяопина, 457/1",
    "DZH2 - Кыргызстан - Джалал-Абад, ПВЗ СДЭК: 720900, Киргизия, Джалал-Абадская область, Джалал-Абад, ул. Токтогула, 26Б",
    "KAN5 - Кыргызстан - Кант, ПВЗ СДЭК: 725000, Киргизия, Чуйская область, Кант, ул. Ленина, 87",
    "KAR13 - Кыргызстан - Кара-Балта, ПВЗ СДЭК: 724410, Киргизия, Чуйская область, Кара-Балта, ул. Федорова, 24",
    "OSHSH2 - Кыргызстан - Ош, ПВЗ СДЭК: 723500, Киргизия, город Ош, Ош, пр. А.Масалиева, 73",
    "SOK4 - Кыргызстан - Сокулук, ПВЗ СДЭК: 724800, Киргизия, Чуйская область, Сокулук, ул. Фрунзе, 134",
    "TAL10 - Кыргызстан - Талас, ПВЗ СДЭК: 724200, Киргизия, Таласская область, Талас, ул. Чынгыза Айтматова, 96",
    "TOK2 - Кыргызстан - Токмок, ПВЗ СДЭК: 724910, Киргизия, Чуйская область, Токмок, ул. Султана Ибраимова, 29",
    "BISH34 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720065, Киргизия, Чуйская область, Бишкек, пр-т. Чуйский, 115, а",
    "BISH35 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720000, Киргизия, Чуйская область, Бишкек, ул. Горького, 154",
    "CHO1 - Кыргызстан - Чолпон-Ата, Иссык-Кульская область, ПВЗ СДЭК: 722125, Киргизия, Иссык-Кульская область, Чолпон-Ата, Иссык-Кульская область, ул. Советская, 53а/1",
    "BAL10 - Кыргызстан - Балыкчи, ПВЗ СДЭК: 721900, Киргизия, Иссык-Кульская область, Балыкчи, ул. Абдрахманова, 70",
    "BISH38 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720020, Киргизия, Чуйская область, Бишкек, ул. Байтик Баатыра, 1/4",
    "KAR24 - Кыргызстан - Каракол, ПВЗ СДЭК: 722200, Киргизия, Иссык-Кульская область, Каракол, ул. Орозова, 9",
    "KAR32 - Кыргызстан - Кара-Суу, Ошская область, ПВЗ СДЭК: 73300, Киргизия, Ошская область, Кара-Суу, Ошская область, ул. Ленина, 153",
    "BISH39 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720001, Киргизия, Чуйская область, Бишкек, ул. Шопокова, 37",
    "NOO1 - Кыргызстан - Ноокат, ПВЗ СДЭК: 723415, Киргизия, Ошская область, Ноокат, ул. Ленина, 9",
    "BISH40 - Кыргызстан - Бишкек, ПВЗ СДЭК: 720060, Киргизия, Чуйская область, Бишкек, мкр  Асанбай, 78",
    "GYU1 - Армения - Гюмри, ПВЗ СДЭК: 3101, Армения, Ширакская область, Гюмри, ул. Сергея Амбарцумян, 26/2",
    "YERE7 - Армения - Ереван, ПВЗ СДЭК: 0056, Армения, Ереван, Ереван, пр-т Гая, 16",
    "YERE14 - Армения - Ереван, ПВЗ СДЭК: 0010, Армения, Ереван, Ереван, ул. Закян, 5/5",
    "YERE15 - Армения - Ереван, ПВЗ СДЭК: 0028, Армения, Ереван, Ереван, УЛ. КИЕВЯН, 10",
    "YERE16 - Армения - Ереван, ПВЗ СДЭК: 0014, Армения, Ереван, Ереван, пр-т Азатутяна 24/15 / ул. Аветис Агароняна, 2/5",
    "YERE17 - Армения - Ереван, ПВЗ СДЭК: 0010, Армения, Ереван, Ереван, ул. Анрапетутян, 62",
    "YERE18 - Армения - Ереван, ПВЗ СДЭК: 0006, Армения, Ереван, Ереван, ул. Гарегин Нжде, 13",
    "YERE19 - Армения - Ереван, ПВЗ СДЭК: 0012, Армения, Ереван, Ереван, проспект Комитаса, 17",
    "YERE22 - Армения - Ереван, ПВЗ СДЭК: 0078, Армения, Ереван, Ереван, 2-й квартал Давташен, 46/4",
    "YERE24 - Армения - Ереван, ПВЗ СДЭК: 0018, Армения, Ереван, Ереван, пр-т Тигран Мец, 37",
    "YERE26 - Армения - Ереван, ПВЗ СДЭК: 0009, Армения, Ереван, Ереван, ул. Московян, 31",
    "VAG1 - Армения - Вагаршапат (Эчмиадзин), ПВЗ СДЭК: 1107, Армения, Армавирская область, Вагаршапат (Эчмиадзин), ул. Месропа Маштоца, 22",
    "YERE27 - Армения - Ереван, ПВЗ СДЭК: 0051, Армения, Ереван, Ереван, пр-т. Комитаса, 56",
    "ABO1 - Армения - Абовян, Абовянский район, ПВЗ СДЭК: 2204, Армения, Котайкская область, Абовян, Абовянский район, пр-т. Анрапетутян, 33",
    "YERE30 - Армения - Ереван, ПВЗ СДЭК: 0054, Армения, Ереван, Ереван, ул. Свачян, 30/7",
    "YERE31 - Армения - Ереван, ПВЗ СДЭК: 0052, Армения, Ереван, Ереван, ул. Царав Ахбюр, 55/5, 323",
    "YERE35 - Армения - Ереван, ПВЗ СДЭК: 0006, Армения, Ереван, Ереван, ул. Давида-Бека, 33",
    "YERE36 - Армения - Ереван, ПВЗ СДЭК: 0018, Армения, Ереван, Ереван, ул. Хоренаци, 27, 98",
    "YERE37 - Армения - Ереван, ПВЗ СДЭК: 0609, Армения, Ереван, Ереван, Ереванян, 8",
    "YERE38 - Армения - Ереван, ПВЗ СДЭК: 0054, Армения, Ереван, Ереван, ул. Мелкумова, 23/4",
    "BAK10 - Азербайджан - Баку, ПВЗ СДЭК: AZ1123, Азербайджан, Баку, Баку, ул. Магомеда Хади, 80",
    "YUK3 - Азербайджан - Юхары-Тала, ПВЗ СДЭК: 6200, Азербайджан, Шеки-Закатала, Юхары-Тала, пр-т Низами Гянджеви, 50",
    "BAK124 - Азербайджан - Баку, ПВЗ СДЭК: AZ1052, Азербайджан, Баку, Баку, ул. Алияр Алиев, 26А",
    "MAR21 - Азербайджан - Мардакян, ПВЗ СДЭК: AZ1044, Азербайджан, Баку, Мардакян, ул. 28 Мая, 31С",
    "BAK170 - Азербайджан - Баку, ПВЗ СДЭК: AZ1022, Азербайджан, Баку, Баку, ул. Сулейман Рустам, 16",
]

with open('templates/shop.html', encoding='utf-8') as _f:
    HTML_TEMPLATE = _f.read()


def add_sample_products():
    sample_products = [
        {
            "name": "Парфюм prime aura",
            "sizes": "ONESIZE",
            "price": 2000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/3156-768x1024.jpg",
            "description": "",
            "available_sizes": {"ONESIZE": "1953"},
            "images": []
        },
        {
            "name": "Парфюм blue blood",
            "sizes": "ONESIZE",
            "price": 2000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/3155-768x1024.jpg",
            "description": "",
            "available_sizes": {"ONESIZE": "1152"},
            "images": []
        },
        {
            "name": "Бейсболка vensko cap",
            "sizes": "ONESIZE",
            "price": 1000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/07/photo_2025-07-31-22.03.02-768x1024.jpeg",
            "description": "",
            "available_sizes": {"ONESIZE": "10"},
            "images": []
        },
        {
            "name": "Ремень gangster belt",
            "sizes": "ONESIZE",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/01/photo_2025-01-13_22-45-22-600x800.jpg",
            "description": "",
            "available_sizes": {"ONESIZE": "7"},
            "images": []
        },
        {
            "name": "Картхолдер VENSKO",
            "sizes": "ONESIZE",
            "price": 999,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/07/photo_2025-07-31-22.08.39.jpeg",
            "description": "",
            "available_sizes": {"ONESIZE": "9"},
            "images": []
        },
        {
            "name": "Baggy Pants (небесные)",
            "sizes": "S/M,M/L,L/XL,XL/XXL",
            "price": 5300,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/01/photo_5355115828137291614_y-600x800.jpg",
            "description": "",
            "available_sizes": {"S/M": "00447", "M/L": "00212", "L/XL": "00337", "XL/XXL": "00406"},
            "images": []
        },
        {
            "name": "Baggy Pants Dark blue (синие)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5300,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/07/photo_5422821254504773454_y-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00214", "M/L": "00182", "XL/XXL": "00333"},
            "images": []
        },
        {
            "name": "Baggy Pants (черные)",
            "sizes": "S/M,M/L,L/XL,XL/XXL",
            "price": 5300,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B1%D0%B0%D0%B3%D0%B3%D0%B8-%D1%87%D0%B5%D1%80%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"S/M": "00344", "M/L": "00343", "L/XL": "00232", "XL/XXL": "00233"},
            "images": []
        },
        {
            "name": "Джинсы Heavenly Jeans (небесный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4400,
            "image_url": "https://vnskwear.com/wp-content/uploads/2024/10/IMG_4027-scaled-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00355", "M/L": "00209", "XL/XXL": "00173"},
            "images": []
        },
        {
            "name": "Джинсы Classik Jeans",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4400,
            "image_url": "https://vnskwear.com/wp-content/uploads/2024/10/IMG_4170-scaled-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00238", "M/L": "00345", "XL/XXL": "00311"},
            "images": []
        },
        {
            "name": "Джинсы Millitary Pants",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4400,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D1%82%D0%B0%D0%BD%D1%8B-%D0%BC%D0%B8%D0%BB%D0%B8%D1%82%D0%B0%D1%80%D0%B8-1-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00298", "M/L": "00387", "XL/XXL": "00350"},
            "images": []
        },
        {
            "name": "FROSTY jeans (blue)",
            "sizes": "S,M,L,XL,XXL",
            "price": 4700,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/02/%D1%84%D1%80%D0%BE%D1%81%D1%82%D0%B8-%D0%B4%D0%B6%D0%B8%D0%BD%D1%81%D1%8B-%D0%B3%D0%BE%D0%BB%D1%83%D0%B1-768x1024.webp",
            "description": "",
            "available_sizes": {"S": "00390", "M": "00407", "L": "00378", "XL": "00247", "XXL": "00340"},
            "images": []
        },
        {
            "name": "FROSTY jeans (khaki)",
            "sizes": "S,M,L,XL,XXL",
            "price": 4700,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/02/%D1%84%D1%80%D0%BE%D1%81%D1%82%D0%B8-%D0%B4%D0%B6%D0%B8%D0%BD%D1%81%D1%8B-%D1%85%D0%B0%D0%BA%D0%B8-768x1024.webp",
            "description": "",
            "available_sizes": {"S": "00424", "M": "00381", "L": "00349", "XL": "00316", "XXL": "00258"},
            "images": []
        },
        {
            "name": "Джинсы Premium Jeans (чёрные)",
            "sizes": "S,M,L,XL,XXL",
            "price": 5600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B4%D0%B6%D0%B8%D0%BD%D1%81%D1%8B-%D0%BF%D1%80%D0%B5%D0%BC%D0%B8%D1%83%D0%BC-768x1024.webp",
            "description": "",
            "available_sizes": {"S": "00365", "M": "00376", "L": "00280", "XL": "00222", "XXL": "00239"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (Серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/3454.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00367", "M/L": "00313", "XL/XXL": "00293"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (коричневые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_20251211_234911_519.png",
            "description": "",
            "available_sizes": {"XS/S": "00484", "M/L": "00482", "XL/XXL": "00483"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (синие)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_7322-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00487", "M/L": "00485", "XL/XXL": "00486"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (Ivory)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_7320-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00472", "M/L": "00470", "XL/XXL": "00471"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (Светло-серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_7324-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00463", "M/L": "00461", "XL/XXL": "00462"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (графит)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5300,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D1%81%D0%B5%D1%80-%D0%B3%D1%80%D0%B0%D1%84%D0%B8%D1%82-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00323", "M/L": "00439", "XL/XXL": "00374"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants light (чёрные)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D1%87%D0%B5%D1%80%D0%BD2-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00425", "M/L": "00302", "XL/XXL": "00341"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants light (Серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/3454.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00433", "M/L": "00265", "XL/XXL": "00249"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants (чёрные)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4600,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D1%87%D0%B5%D1%80%D0%BD2-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00371", "M/L": "00219", "XL/XXL": "00391"},
            "images": []
        },
        {
            "name": "Штаны Cloud Pants (серый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BA%D0%BB%D0%B0%D1%83%D0%B4-%D1%81%D0%B5%D1%80-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00193", "M/L": "00375", "XL/XXL": "00251"},
            "images": []
        },
        {
            "name": "Штаны Cloud Pants (графит)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/02/5334827510732549058-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00324", "M/L": "00354", "XL/XXL": "00210"},
            "images": []
        },
        {
            "name": "Штаны Cloud Pants (чёрный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2024/10/IMG_2123-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00261", "M/L": "00357", "XL/XXL": "00377"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants black loose (чёрные)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D0%BB%D1%83%D0%B7-%D1%87%D0%B5%D1%80%D0%BD3-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00368", "M/L": "00198", "XL/XXL": "00242"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants black loose флис (чёрные)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D0%BB%D1%83%D0%B7-%D1%87%D0%B5%D1%80%D0%BD3-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00454", "M/L": "00452", "XL/XXL": "00453"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants melange loose(светло-серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D0%BB%D1%83%D0%B7-%D1%81%D0%B2%D0%B5%D1%82%D0%BB-%D1%81%D0%B5%D1%802-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00271", "M/L": "00224", "XL/XXL": "00279"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants melange loose утепленные (светло-серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D0%BB%D1%83%D0%B7-%D1%81%D0%B2%D0%B5%D1%82%D0%BB-%D1%81%D0%B5%D1%802-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00457", "M/L": "00455", "XL/XXL": "00456"},
            "images": []
        },
        {
            "name": "Штаны Sweatpants grey loose (серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D0%BB%D1%83%D0%B7-%D1%81%D0%B5%D1%803-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00353", "M/L": "00436", "XL/XXL": "00414"},
            "images": []
        },
        {
            "name": "Штаны Japanes Dragon Pants",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5799,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D1%82%D0%B0%D0%BD%D1%8B-%D1%8F%D0%BF%D0%BE%D0%BD%D1%81%D0%BA-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00394", "M/L": "00395", "XL/XXL": "00396"},
            "images": []
        },
        {
            "name": "Штаны Gorpcore pants",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D1%82%D0%B0%D0%BD%D1%8B-%D0%B3%D0%BE%D1%80%D0%BF%D0%BA%D0%BE%D1%80-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00204", "M/L": "00423", "XL/XXL": "00351"},
            "images": []
        },
        {
            "name": "Брюки Vensko pants black",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B1%D1%80%D1%8E%D0%BA%D0%B83-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00370", "M/L": "00262", "XL/XXL": "00309"},
            "images": []
        },
        {
            "name": "Шорты Millitary Shorts",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D0%BE%D1%80%D1%82%D1%8B-%D0%BC%D0%B8%D0%BB%D0%B8%D1%82%D0%B0%D1%80%D0%B8-1-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00230", "M/L": "00299", "XL/XXL": "00411"},
            "images": []
        },
        {
            "name": "Шорты Heavenly Shorts (голубые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D0%BE%D1%80%D1%82%D1%8B-%D0%B3%D0%BE%D0%BB%D1%83%D0%B1-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00180", "M/L": "00347", "XL/XXL": "00257"},
            "images": []
        },
        {
            "name": "Шорты Shorts dark blue (синие)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D0%BE%D1%80%D1%82%D1%8B-%D1%81%D0%B8%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00226", "M/L": "00294", "XL/XXL": "00326"},
            "images": []
        },
        {
            "name": "Шорты Shorts (Чёрные)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D0%BE%D1%80%D1%82%D1%8B-%D1%87%D0%B5%D1%80%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00403", "M/L": "00259", "XL/XXL": "00432"},
            "images": []
        },
        {
            "name": "Шорты business blue (голубой)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B1%D0%B8%D0%B7%D0%BD%D0%B5%D1%81-%D0%B3%D0%BE%D0%BB%D1%83%D0%B1-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00237", "M/L": "00382", "XL/XXL": "00342"},
            "images": []
        },
        {
            "name": "Шорты business white (белый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B1%D0%B8%D0%B7%D0%BD%D0%B5%D1%81-%D0%B1%D0%B5%D0%BB-1-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00443", "M/L": "00254", "XL/XXL": "00264"},
            "images": []
        },
        {
            "name": "Шорты sport grey shorts (тёмно-серые)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3400,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%88%D0%BE%D1%80%D1%82%D1%8B-%D1%81%D0%BF%D0%BE%D1%80%D1%82%D0%B8%D0%B2%D0%BA%D0%B8-%D1%81%D0%B5%D1%80-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00184", "M/L": "00317", "XL/XXL": "00408"},
            "images": []
        },
        {
            "name": "Шорты sport melange shorts",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3400,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/06/photo_5359563584599881271_y-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00398", "M/L": "00319", "XL/XXL": "00404"},
            "images": []
        },
        {
            "name": "Шорты VNSK midnight black",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/photo_2025-08-02-10.26.19-600x800.jpeg",
            "description": "",
            "available_sizes": {"XS/S": "00260", "M/L": "00278", "XL/XXL": "00235"},
            "images": []
        },
        {
            "name": "Шорты VNSK midnight blue",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B4%D0%B6%D0%B8%D0%BD%D1%81%D0%BE%D0%B2%D1%8B%D0%B5-%D1%88%D0%BE%D1%80%D1%82%D1%8B-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00352", "M/L": "00277", "XL/XXL": "00363"},
            "images": []
        },
        {
            "name": "Рубашка Cropped Shirt Молочная",
            "sizes": "S/M,L/XL",
            "price": 4200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D1%83%D0%B1%D0%B0%D1%88%D0%BA%D0%B0-1-600x800.png",
            "description": "",
            "available_sizes": {"S/M": "00199", "L/XL": "00440"},
            "images": []
        },
        {
            "name": "Рубашка Cropped Shirt (Чёрная)",
            "sizes": "S/M,L/XL",
            "price": 4200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D1%83%D0%B1%D0%B0%D1%88%D0%BA%D0%B0-%D1%87%D0%B5%D1%80%D0%BD-1-%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F.png",
            "description": "",
            "available_sizes": {"S/M": "00321", "L/XL": "00359"},
            "images": []
        },
        {
            "name": "Рубашка Cropped Shirt (полоска)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2700,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D1%83%D0%B1%D0%B0%D1%88%D0%BA%D0%B0-%D0%BF%D0%BE%D0%BB%D0%BE%D1%81%D0%B0%D1%82-1-%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F-768x1023.png",
            "description": "",
            "available_sizes": {"XS/S": "00383", "M/L": "00205", "XL/XXL": "00207"},
            "images": []
        },
        {
            "name": "Пиджак vensko jacket black",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 7000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BF%D0%B8%D0%B4%D0%B6%D0%B0%D0%BA2-scaled.webp",
            "description": "",
            "available_sizes": {"XS/S": "00329", "M/L": "00185", "XL/XXL": "00417"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie (чёрный)",
            "sizes": "S/M,M/L,X/XL,XL/XXL",
            "price": 4800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/04/IMG_7851.png",
            "description": "",
            "available_sizes": {"S/M": "00505", "M/L": "00183", "X/XL": "00301", "XL/XXL": "00315"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie (серый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7853-768x1024.png",
            "description": "",
            "available_sizes": {"XS/S": "00331", "M/L": "00330", "XL/XXL": "00310"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie (молочный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7856.png",
            "description": "",
            "available_sizes": {"XS/S": "00379", "M/L": "00253", "XL/XXL": "00244"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie (графит)",
            "sizes": "S/M,M/L,L/XL,XL/XXL",
            "price": 4700,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7854.png",
            "description": "",
            "available_sizes": {"S/M": "00510", "M/L": "00420", "L/XL": "00385", "XL/XXL": "00431"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie light (чёрный)",
            "sizes": "S/M,M/L,L/XL,XL/XXL",
            "price": 3900,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/04/IMG_7851.png",
            "description": "",
            "available_sizes": {"S/M": "00514", "M/L": "00435", "L/XL": "00211","XL/XXL": "00401"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie light (серый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3900,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7853-768x1024.png",
            "description": "",
            "available_sizes": {"XS/S": "00289", "M/L": "00410", "XL/XXL": "00442"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie melange light",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3900,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/04/IMG_7850.png",
            "description": "",
            "available_sizes": {"XS/S": "00272", "M/L": "00372", "XL/XXL": "00527"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie (синий)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/IMG_20251124_165432_473-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00506", "M/L": "00384", "XL/XXL": "00176"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie (коричневый)",
            "sizes": "XS/S,M/L,X/XL,XL/XXL",
            "price": 4800,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/IMG_20251124_165418_981-600x800.jpg",
            "description": "",
            "available_sizes": {"S/M": "00507", "M/L": "00392","L/XL": "00172", "XL/XXL": "00186"},
            "images": []
        },
        {
            "name": "Худи Cropped Zip Hoodie (чёрный)",
            "sizes": "S/M,L/XL,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7852.png",
            "description": "",
            "available_sizes": {"S/M": "00491", "L/XL": "00334", "XL/XXL": "00287"},
            "images": []
        },
        {
            "name": "Худи Cropped hoodie melange light",
            "sizes": "S/M,M/L,L/XL,XL/XXL",
            "price": 3900,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/04/IMG_7850.png",
            "description": "",
            "available_sizes": {"S/M": "00527", "M/L": "00372","L/XL": "00296", "XL/XXL": "00272"},
            "images": []
        },
        {
            "name": "Худи Cropped Zip Hoodie (графит)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/02/2926-768x1024.png",
            "description": "",
            "available_sizes": {"XS/S": "00509", "M/L": "00201", "XL/XXL": "00448"},
            "images": []
        },
        {
            "name": "Худи Cropped Zip Hoodie light (чёрный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7852.png",
            "description": "",
            "available_sizes": {"XS/S": "00513", "M/L": "00174", "XL/XXL": "00171"},
            "images": []
        },
        {
            "name": "Худи Cropped Zip Hoodie light (серый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7855.png",
            "description": "",
            "available_sizes": {"XS/S": "00175", "M/L": "00284", "XL/XXL": "00250"},
            "images": []
        },
        {
            "name": "Худи Cropped Zip Hoodie melange",
            "sizes": "S/M,M/L,L/XL,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7861-%D0%BA%D0%BE%D0%BF%D0%B8%D1%8F1111-768x1024.png",
            "description": "",
            "available_sizes": {"S/M": "00493", "M/L": "00478", "L/XL": "00476", "XL/XXL": "00477"},
            "images": []
        },
        {
            "name": "Худи Zip Cropped hoodie (синий)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/IMG_20251124_163520_653-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00320", "M/L": "00446", "XL/XXL": "00308"},
            "images": []
        },
        {
            "name": "Худи Zip hoodie Ivory ",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_7317-scaled.webp",
            "description": "",
            "available_sizes": {"XS/S": "00466", "M/L": "00464", "XL/XXL": "00465"},
            "images": []
        },
        {
            "name": "Худи Zip hoodie Olive ",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_7319-1-scaled.webp",
            "description": "",
            "available_sizes": {"XS/S": "00475", "M/L": "00473", "XL/XXL": "00474"},
            "images": []
        },
        {
            "name": "Худи Zip hoodie Mist ",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_7318-scaled.webp",
            "description": "",
            "available_sizes": {"XS/S": "00469", "M/L": "00467", "XL/XXL": "00468"},
            "images": []
        },
        {
            "name": "Худи Zip Cropped hoodie (коричневый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/21.11-1-1.png",
            "description": "",
            "available_sizes": {"XS/S": "00190", "M/L": "00449", "XL/XXL": "00386"},
            "images": []
        },
        {
            "name": "Kofta (серый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3900,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_6939-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00218", "M/L": "00246", "XL/XXL": "00203"},
            "images": []
        },
        {
            "name": "Kofta (графит)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3900,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BA%D0%BE%D1%84%D1%82%D0%B0-%D1%81%D0%B5%D1%80-scaled.webp",
            "description": "",
            "available_sizes": {"XS/S": "00282", "M/L": "00269", "XL/XXL": "00358"},
            "images": []
        },
        {
            "name": "Худи ninja Zip Hoodie (чёрный) (длинная молния)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5130,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/IMG_7858.png",
            "description": "",
            "available_sizes": {"XS/S": "00202", "M/L": "00270", "XL/XXL": "00234"},
            "images": []
        },
        {
            "name": "Худи ninja Hoodie (чёрный) (короткая молния)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5130,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BD%D0%B8%D0%BD%D0%B4%D0%B7%D1%8F-%D1%85%D1%83%D0%B4%D0%B8-2.png",
            "description": "",
            "available_sizes": {"XS/S": "00179", "M/L": "00268", "XL/XXL": "00225"},
            "images": []
        },
        {
            "name": "Куртка Bandit jacket",
            "sizes": "S/M,L/XL",
            "price": 6200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/bandit-jacket-scaled.webp",
            "description": "",
            "available_sizes": {"S/M": "00362", "L/XL": "00335"},
            "images": []
        },
        {
            "name": "Куртка Waterproof Jacket (серый)",
            "sizes": "S/M,L/XL",
            "price": 6700,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%B2%D0%BE%D0%B4%D0%BE%D0%BD%D0%B5%D0%BF%D1%80-%D0%BA%D1%83%D1%80%D1%82%D0%BA%D0%B0-768x1024.webp",
            "description": "",
            "available_sizes": {"S/M": "00416", "L/XL": "00195"},
            "images": []
        },
        {
            "name": "Куртка Waterproof Jacket (черный)",
            "sizes": "S/M,L/XL",
            "price": 6700,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%87%D0%B5%D1%80%D0%BD-%D0%B2%D0%BE%D0%B4%D0%BE%D0%BD%D0%B5%D0%BF%D1%80-%D0%BA%D1%83%D1%80%D1%82%D0%BA%D0%B0-768x1024.webp",
            "description": "",
            "available_sizes": {"S/M": "00245", "L/XL": "00189"},
            "images": []
        },
        {
            "name": "Пуховик vnsk Puffer",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 11000,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BF%D1%83%D1%85%D0%BE%D0%B2%D0%B8%D0%BA-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00380", "M/L": "00215", "XL/XXL": "00450"},
            "images": []
        },
        {
            "name": "Куртка Classic bomber",
            "sizes": "S/M,L/XL",
            "price": 7500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BA%D1%83%D1%80%D1%82%D0%BA%D0%B0-768x1024.webp",
            "description": "",
            "available_sizes": {"S/M": "00297", "L/XL": "00291"},
            "images": []
        },
        {
            "name": "Куртка джинсовая Denim jacket",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/IMG_6325-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00178", "M/L": "00273", "XL/XXL": "00240"},
            "images": []
        },
        {
            "name": "Куртка джинсовая Denim jacket (синяя)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 5500,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/11/IMG_6278-600x800.jpg",
            "description": "",
            "available_sizes": {"XS/S": "00194", "M/L": "00441", "XL/XXL": "00191"},
            "images": []
        },
        {
            "name": "Джемпер vnsk Sweater (стальной)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%B2%D0%B8%D1%82%D0%B5%D1%80-%D1%81%D0%B5%D1%80-768x1023.png",
            "description": "",
            "available_sizes": {"XS/S": "00393", "M/L": "00206", "XL/XXL": "00263"},
            "images": []
        },
        {
            "name": "Джемпер vnsk Sweater (болотный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%B2%D0%B8%D1%82%D0%B5%D1%80-%D0%B7%D0%B5%D0%BB-768x1023.png",
            "description": "",
            "available_sizes": {"XS/S": "00412", "M/L": "00255", "XL/XXL": "00216"},
            "images": []
        },
        {
            "name": "Джемпер vnsk Sweater (чёрный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%81%D0%B2%D0%B8%D1%82%D0%B5%D1%80-%D1%87%D0%B5%D1%80%D0%BD-768x1023.png",
            "description": "",
            "available_sizes": {"XS/S": "00223", "M/L": "00327", "XL/XXL": "00286"},
            "images": []
        },
        {
            "name": "Кардиган (серый)",
            "sizes": "S/M,L/XL",
            "price": 4490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BA%D0%B0%D1%80%D0%B4%D0%B8%D0%B3%D0%B0%D0%BD-%D1%81%D0%B5%D1%80-1-1-768x1024.png",
            "description": "",
            "available_sizes": {"S/M": "00356", "L/XL": "00314"},
            "images": []
        },
        {
            "name": "Кардиган (чёрный)",
            "sizes": "S/M,L/XL",
            "price": 4490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D0%BA%D0%B0%D1%80%D0%B4%D0%B8%D0%B3%D0%B0%D0%BD-%D1%87%D0%B5%D1%80%D0%BD-1-768x1024.png",
            "description": "",
            "available_sizes": {"S/M": "00305", "L/XL": "00322"},
            "images": []
        },
        {
            "name": "Sweater sand regular fit",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 4200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/12/IMG_20251207_175646_293-768x1024.png",
            "description": "",
            "available_sizes": {"XS/S": "00415", "M/L": "00444", "XL/XXL": "00364"},
            "images": []
        },
        {
            "name": "Майка rash guard (красный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D0%BA%D1%80%D0%B0%D1%81%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00437", "M/L": "00325", "XL/XXL": "00252"},
            "images": []
        },
        {
            "name": "Майка rash guard (хаки)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D0%B7%D0%B5%D0%BB%D0%B5%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00338", "M/L": "00213", "XL/XXL": "00217"},
            "images": []
        },
        {
            "name": "Майка rash guard (белый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D0%B1%D0%B5%D0%BB-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00312", "M/L": "00418", "XL/XXL": "00274"},
            "images": []
        },
        {
            "name": "Майка rash guard (чёрный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D1%87%D0%B5%D1%80%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00248", "M/L": "00428", "XL/XXL": "00170"},
            "images": []
        },
        {
            "name": "Майка rash guard (бежевый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D0%B1%D0%B5%D0%B6-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00400", "M/L": "00181", "XL/XXL": "00328"},
            "images": []
        },
        {
            "name": "Майка rash guard (серый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D1%81%D0%B5%D1%80-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00196", "M/L": "00227", "XL/XXL": "00241"},
            "images": []
        },
        {
            "name": "Майка rash guard (синий)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%80%D0%B0%D1%88%D0%B3%D0%B0%D1%80%D0%B4-%D1%81%D0%B8%D0%BD%D0%B8%D0%B9-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00438", "M/L": "00348", "XL/XXL": "00445"},
            "images": []
        },
        {
            "name": "Майка Skinform Melange",
            "sizes": "XS,S,M,L",
            "price": 3490,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%84%D1%83%D1%82%D0%B1%D0%BE%D0%BB%D0%BA%D0%B0-%D0%BC%D0%B5%D0%BB%D0%B0%D0%BD%D0%B6-768x1024.webp",
            "description": "",
            "available_sizes": {"XS": "00288", "S": "00426", "M": "00413", "L": "00451"},
            "images": []
        },
        {
            "name": "Майка tank top gray",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%82%D0%B0%D0%BD%D0%BA-%D1%82%D0%BE%D0%BF-%D1%81%D0%B5%D1%80-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00177", "M/L": "00361", "XL/XXL": "00422"},
            "images": []
        },
        {
            "name": "Майка tank top melange",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%82%D0%B0%D0%BD%D0%BA-%D1%82%D0%BE%D0%BF-%D0%BC%D0%B5%D0%BB%D0%B0%D0%BD%D0%B6-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00402", "M/L": "00231", "XL/XXL": "00336"},
            "images": []
        },
        {
            "name": "Майка tank top white rib (белый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%82%D0%B0%D0%BD%D0%BA-%D1%82%D0%BE%D0%BF-%D0%B1%D0%B5%D0%BB-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00236", "M/L": "00281", "XL/XXL": "00434"},
            "images": []
        },
        {
            "name": "Майка tank top black rib (чёрный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%82%D0%B0%D0%BD%D0%BA-%D1%82%D0%BE%D0%BF-%D1%87%D0%B5%D1%80%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00275", "M/L": "00290", "XL/XXL": "00303"},
            "images": []
        },
        {
            "name": "Футболка tshirt white (белый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%84%D1%83%D1%82%D0%B1%D0%BE%D0%BB%D0%BA%D0%B0-%D0%B1%D0%B5%D0%BB-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00208", "M/L": "00360", "XL/XXL": "00397"},
            "images": []
        },
        {
            "name": "Футболка tshirt deep burgundy (бордовый)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%84%D1%83%D1%82%D0%B1%D0%BE%D0%BB%D0%BA%D0%B0-%D0%BA%D1%80%D0%B0%D1%81%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00267", "M/L": "00409", "XL/XXL": "00283"},
            "images": []
        },
        {
            "name": "Футболка tshirt black (чёрный)",
            "sizes": "XS/S,M/L,XL/XXL",
            "price": 2200,
            "image_url": "https://vnskwear.com/wp-content/uploads/2025/08/%D1%84%D1%83%D1%82%D0%B1%D0%BE%D0%BB%D0%BA%D0%B0-%D1%87%D0%B5%D1%80%D0%BD-768x1024.webp",
            "description": "",
            "available_sizes": {"XS/S": "00188", "M/L": "00266", "XL/XXL": "00373"},
            "images": []
        }
    ]

    for product in sample_products:
        db.add_product(
            name=product["name"],
            sizes=product["sizes"],
            price=product["price"],
            image_url=product["image_url"],
            description=product["description"],
            available_sizes=product["available_sizes"],
            images = product["images"],

        )


def check_paykeeper_payment_status(invoice_id):
    try:
        import requests
        from requests.auth import HTTPBasicAuth

        paykeeper_login = secretss.get('paykeeper_login', '')
        paykeeper_password = secretss.get('paykeeper_password', '')

        endpoints = [
            f"{PAYKEEPER_SERVER}/info/invoice/byid/?id={invoice_id}",
            f"{PAYKEEPER_SERVER}/invoice/{invoice_id}/",
            f"{PAYKEEPER_SERVER}/api/invoice/{invoice_id}/"
        ]

        for check_url in endpoints:
            try:
                logger.info(f"Проверка статуса платежа в PayKeeper: {check_url}")

                response = requests.get(
                    check_url,
                    auth=HTTPBasicAuth(paykeeper_login, paykeeper_password),
                    timeout=10
                )

                if response.status_code == 200:
                    data = response.json()
                    logger.info(f"Ответ от PayKeeper: {data}")

                    status = None
                    if isinstance(data, dict):
                        status = data.get('status') or data.get('payment_status') or data.get('state')

                        if data.get('paid') == True or data.get('is_paid') == True:
                            return 'paid'

                        if data.get('payment_date') or data.get('payed_at') or data.get('paid_at'):
                            return 'paid'

                    if status:
                        status = status.lower()
                        if status in ['paid', 'success', 'completed', 'done', 'payed', 'оплачен']:
                            return 'paid'
                        elif status in ['pending', 'waiting', 'processing', 'wait', 'new', 'ожидает']:
                            return 'pending'
                        else:
                            return 'failed'

                    return 'paid'

            except Exception as e:
                logger.error(f"Ошибка при запросе к {check_url}: {str(e)}")
                continue

        conn = get_connection('paykeeper.db')
        c = conn.cursor()
        c.execute("SELECT paykeeper_id, status FROM paykeeper_transactions WHERE invoice_id = ?", (invoice_id,))
        result = c.fetchone()
        conn.close()

        if result:
            if result[1] == 'completed' or result[0] is not None:
                logger.info(f"Транзакция {invoice_id} уже завершена по callback")
                return 'paid'

        return 'unknown'

    except Exception as e:
        logger.error(f"Ошибка при проверке статуса платежа в PayKeeper: {str(e)}")
        return 'unknown'


def init_products_if_empty():
    try:
        conn = get_connection('products.db')
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM products")
        count = c.fetchone()[0]

        if count == 0:
            logger.info("Таблица products пуста, добавляем товары...")
            add_sample_products()
            logger.info("Товары успешно добавлены")
        else:
            logger.info(f"В таблице products уже есть {count} товаров, пропускаем инициализацию")

    except Exception as e:
        logger.error(f"Ошибка при инициализации товаров: {str(e)}")
    finally:
        try:
            conn.close()
        except:
            pass


init_products_if_empty()


@app.route('/')
def mini_app():
    try:
        return app.response_class(HTML_TEMPLATE, mimetype='text/html')
    except Exception as e:
        logger.error(f"Ошибка загрузки главной страницы: {str(e)}")
        logger.error(traceback.format_exc())
        return "Ошибка загрузки страницы", 500

@app.route('/update_product_images', methods=['POST'])
def update_product_images():
    try:
        data = request.json
        product_id = data.get('product_id')
        images = data.get('images', [])
        if not product_id:
            return jsonify({'success': False, 'message': 'Missing product_id'})
        db.update_product_images(product_id, images)
        return jsonify({'success': True})
    except Exception as e:
        logger.error(f"Ошибка обновления изображений: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/api/find_payment_by_invoice', methods=['POST'])
def find_payment_by_invoice():
    try:
        data = request.json
        invoice_id = data.get('invoice_id')

        if not invoice_id:
            return jsonify({'success': False, 'message': 'Missing invoice_id'})

        auth = HTTPBasicAuth(PAYKEEPER_USERNAME, PAYKEEPER_PASSWORD)

        end_date = datetime.now().strftime('%Y-%m-%d')
        start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

        search_url = f"{PAYKEEPER_SERVER}/info/payments/search/"
        params = {
            'query': invoice_id,
            'beg_date': start_date,
            'end_date': end_date
        }

        response = requests.get(search_url, auth=auth, params=params, timeout=10, verify=False)

        log_paykeeper_response('FIND_PAYMENT_BY_INVOICE', params,
                               response.json() if response.status_code == 200 else response.text, response.status_code)

        if response.status_code == 200:
            payments = response.json()
            return jsonify({
                'success': True,
                'payments': payments,
                'count': len(payments)
            })
        else:
            return jsonify({
                'success': False,
                'message': f'PayKeeper API error: {response.status_code}',
                'response': response.text
            })

    except Exception as e:
        logger.error(f"Error finding payment: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})

@app.route('/get_pvz_addresses', methods=['GET'])
def get_pvz_addresses():
    try:
        logger.info("Запрошены адреса ПВЗ")
        return jsonify({'success': True, 'pvz_addresses': PVZ_SDEK_LIST})
    except Exception as e:
        logger.error(f"Ошибка получения адресов ПВЗ: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_user_data', methods=['POST'])
def get_user_data():
    try:
        data = request.json
        user_id = data.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'message': 'User ID required'})
        email = db.get_user_email(user_id)
        balance = db.get_user_balance(user_id)
        logger.info(f"Получены данные пользователя {user_id}: баланс={balance}")
        return jsonify({'success': True, 'email': email, 'balance': balance})
    except Exception as e:
        logger.error(f"Ошибка получения данных пользователя: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/update_user_email', methods=['POST'])
def update_user_email():
    try:
        data = request.json
        user_id = data.get('user_id')
        email = data.get('email')
        if not user_id or not email:
            return jsonify({'success': False, 'message': 'Missing required fields'})
        success = db.update_user_email(user_id, email)
        return jsonify({'success': success})
    except Exception as e:
        logger.error(f"Ошибка обновления email: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/register_or_get_balance', methods=['POST'])
def register_or_get_balance():
    try:
        data = request.json
        user_id = data.get('user_id')
        username = data.get('username')
        first_name = data.get('first_name')
        last_name = data.get('last_name')
        email = data.get('email')
        if not user_id:
            return jsonify({'success': False, 'message': 'User ID required'})
        db.register_user(user_id, username, first_name, last_name, email)
        balance = db.get_user_balance(user_id)
        logger.info(f"Пользователь {user_id} зарегистрирован/обновлен, баланс: {balance}")
        return jsonify({'success': True, 'balance': balance})
    except Exception as e:
        logger.error(f"Ошибка регистрации/получения баланса: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_user_balance', methods=['POST'])
def get_user_balance():
    try:
        data = request.json
        user_id = data.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'message': 'User ID required'})
        balance = db.get_user_balance(user_id)
        return jsonify({'success': True, 'balance': balance})
    except Exception as e:
        logger.error(f"Ошибка получения баланса: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_balance_history', methods=['POST'])
def get_balance_history():
    try:
        data = request.json
        user_id = data.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'message': 'User ID required'})
        conn = get_connection('transactions.db')
        c = conn.cursor()
        c.execute("SELECT * FROM transactions WHERE user_id = ? ORDER BY created_at DESC LIMIT 50", (user_id,))
        transactions = c.fetchall()
        conn.close()
        history = []
        for t in transactions:
            history.append({
                'id': t[0],
                'amount': t[2],
                'type': 'deposit' if t[2] > 0 else 'withdrawal',
                'description': t[4],
                'status': t[5],
                'timestamp': t[7]
            })
        logger.info(f"Получена история операций пользователя {user_id}: {len(history)} записей")
        return jsonify({'success': True, 'history': history})
    except Exception as e:
        logger.error(f"Ошибка получения истории операций: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/create_paykeeper_payment', methods=['POST'])
def create_paykeeper_payment():
    try:
        data = request.json
        user_id = data.get('user_id')
        email = data.get('email')
        amount = data.get('amount')

        db.get_or_create_user(user_id, None, None, None, email)

        conn = get_connection('paykeeper.db')
        c = conn.cursor()
        invoice_id = f"inv_{user_id}_{int(time.time())}_{random.randint(1000, 9999)}"

        c.execute('''INSERT INTO paykeeper_transactions
                    (user_id, email, amount, invoice_id, status)
                    VALUES (?, ?, ?, ?, 'pending')''',
                  (user_id, email, amount, invoice_id))
        conn.commit()
        conn.close()

        sign_string = f"{invoice_id};{amount};{PAYKEEPER_SECRET}"
        signature = hashlib.md5(sign_string.encode()).hexdigest()

        payment_url = f"{PAYKEEPER_SERVER}/create/"

        form_data = {
            'sum': str(amount),
            'orderid': invoice_id,
            'service_name': f"Пополнение баланса на {amount}₽",
            'client_email': email,
            'clientid': f"user_{user_id}",
            'sign': signature
        }

        return jsonify({
            'success': True,
            'payment_url': payment_url,
            'form_data': form_data,
            'invoice_id': invoice_id
        })

    except Exception as e:
        logger.error(f"Ошибка создания платежа: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/check_payment_status', methods=['POST'])
def check_payment_status():
    try:
        data = request.json
        invoice_id = data.get('invoice_id')

        if not invoice_id:
            return jsonify({'success': False, 'message': 'Missing invoice ID'})

        conn = get_connection('paykeeper.db')
        c = conn.cursor()
        c.execute("SELECT status, amount FROM paykeeper_transactions WHERE invoice_id = ?", (invoice_id,))
        result = c.fetchone()
        conn.close()

        if not result:
            return jsonify({'success': False, 'message': 'Транзакция не найдена'})

        return jsonify({
            'success': True,
            'status': result[0],
            'amount': result[1],
            'invoice_id': invoice_id
        })

    except Exception as e:
        logger.error(f"Error checking payment status: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/process_balance_payment', methods=['POST'])
def process_balance_payment():
    try:
        data = request.json
        user_id = data.get('user_id')
        amount = data.get('amount')
        description = data.get('description', '')
        if not user_id or not amount:
            return jsonify({'success': False, 'message': 'Missing required fields'})
        current_balance = db.get_user_balance(user_id)
        if current_balance < amount:
            return jsonify({'success': False, 'message': 'Недостаточно средств'})
        db.update_user_balance(user_id, -amount)
        db.add_transaction(user_id, -amount, 'purchase', description)
        logger.info(f"Обработан платеж с баланса: user_id={user_id}, amount={amount}")
        return jsonify({'success': True, 'new_balance': db.get_user_balance(user_id)})
    except Exception as e:
        logger.error(f"Ошибка обработки платежа с баланса: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_products')
def get_products():
    try:
        products = db.get_products()
        for product in products:
            if 'description' in product:
                del product['description']
        logger.info(f"Запрошены товары: {len(products)} шт.")
        return jsonify(products)
    except Exception as e:
        logger.error(f"Ошибка получения товаров: {str(e)}")
        return jsonify([])


@app.route('/spin_wheel', methods=['POST'])
def spin_wheel():
    try:
        data = request.json
        user_id = data.get('user_id')
        amount = 2500
        if not db.check_user_balance(user_id, amount):
            return jsonify({'success': False, 'message': 'Недостаточно средств на балансе'})
        products = db.get_products()
        if not products:
            return jsonify({'success': False, 'message': 'Нет доступных товаров'})
        db.update_user_balance(user_id, -amount)
        db.add_transaction(user_id, -amount, "wheel_spin", "Списание за вращение рулетки")
        db.update_user_wheel_stats(user_id, add_spent=amount)
        profit = db.get_wheel_profit()
        if profit['current_profit'] >= 10000:
            if random.random() < 0.3:
                expensive_products = [p for p in products if p['price'] > amount]
                if expensive_products:
                    prize_product = random.choice(expensive_products)
                    win_code = db.generate_win_code(user_id, prize_product['name'], prize_product['price'])
                    extra_profit = amount - prize_product['price']
                    db.update_wheel_profit(is_daily_reset=True, extra_daily_profit=extra_profit)
                else:
                    affordable_products = [p for p in products if p['price'] <= amount]
                    if not affordable_products:
                        affordable_products = sorted(products, key=lambda x: x['price'])[:3]
                    prize_product = random.choice(affordable_products)
                    profit_added = amount - prize_product['price']
                    db.update_wheel_profit(add_profit=profit_added)
                    win_code = db.generate_win_code(user_id, prize_product['name'], prize_product['price'])
            else:
                affordable_products = [p for p in products if p['price'] <= amount]
                if not affordable_products:
                    affordable_products = sorted(products, key=lambda x: x['price'])[:3]
                prize_product = random.choice(affordable_products)
                profit_added = amount - prize_product['price']
                db.update_wheel_profit(add_profit=profit_added)
                win_code = db.generate_win_code(user_id, prize_product['name'], prize_product['price'])
        else:
            affordable_products = [p for p in products if p['price'] <= amount]
            if not affordable_products:
                affordable_products = sorted(products, key=lambda x: x['price'])[:3]
            weighted_products = []
            for product in affordable_products:
                weight = max(1, (amount - product['price']) // 100)
                weighted_products.extend([product] * weight)
            prize_product = random.choice(weighted_products)
            profit_added = amount - prize_product['price']
            db.update_wheel_profit(add_profit=profit_added)
            win_code = db.generate_win_code(user_id, prize_product['name'], prize_product['price'])
        db.update_user_wheel_stats(user_id, add_won=prize_product['price'])
        wheel_products = products[:60]
        prize_index = next((i for i, p in enumerate(wheel_products) if p['id'] == prize_product['id']), 0)
        logger.info(f"Вращение рулетки: user_id={user_id}, выигран товар {prize_product['name']}")
        return jsonify({
            'success': True,
            'prize': {
                'id': prize_product['id'],
                'name': prize_product['name'],
                'price': prize_product['price']
            },
            'target_index': prize_index,
            'win_code': win_code,
            'balance_deducted': True
        })
    except Exception as e:
        logger.error(f"Ошибка вращения рулетки: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({'success': False, 'message': str(e)})


@app.route('/check_win_code', methods=['POST'])
def check_win_code():
    try:
        data = request.json
        code = data.get('win_code')
        user_id = data.get('user_id')
        win_code = db.check_win_code(code, user_id)
        if not win_code:
            return jsonify({'success': False, 'message': 'Неверный или уже использованный код'})
        product = db.get_product_by_name(win_code['product_name'])
        if not product:
            return jsonify({'success': False, 'message': 'Товар для этого кода не найден'})
        logger.info(f"Проверен win-код {code}: действителен")
        return jsonify(
            {'success': True, 'product_name': win_code['product_name'], 'product_price': win_code['product_price']})
    except Exception as e:
        logger.error(f"Ошибка проверки win-кода: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/check_win_code_without_use', methods=['POST'])
def check_win_code_without_use():
    try:
        data = request.json
        code = data.get('win_code')
        user_id = data.get('user_id')
        win_code = db.check_win_code_without_use(code, user_id)
        if not win_code:
            return jsonify({'available': False, 'message': 'Код не найден или уже использован'})
        return jsonify({'available': True, 'message': 'Код доступен'})
    except Exception as e:
        logger.error(f"Ошибка проверки win-кода без использования: {str(e)}")
        return jsonify({'available': False, 'message': str(e)})


@app.route('/use_win_code', methods=['POST'])
def use_win_code():
    try:
        data = request.json
        code = data.get('win_code')
        if not code:
            return jsonify({'success': False, 'message': 'Не указан код'})
        success = db.use_win_code(code)
        return jsonify({'success': success})
    except Exception as e:
        logger.error(f"Ошибка использования win-кода: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/check_size_availability', methods=['POST'])
def check_size_availability():
    try:
        data = request.json
        product_id = data.get('product_id')
        size = data.get('size')
        if not product_id or not size:
            return jsonify({'available': False, 'message': 'Не указан товар или размер'})
        is_available = db.check_size_availability(product_id, size)
        if is_available:
            return jsonify({'available': True})
        else:
            return jsonify({'available': False, 'message': 'Выбранный размер временно отсутствует'})
    except Exception as e:
        logger.error(f"Ошибка проверки доступности размера: {str(e)}")
        return jsonify({'available': False, 'message': str(e)})


@app.route('/create_order', methods=['POST'])
def create_order():
    try:
        data = request.json
        user_id = data.get('user_id')
        product_id = data.get('product_id')
        size = data.get('size')
        product_name = data.get('product_name')
        product_type = data.get('product_type')
        payment_method = data.get('payment_method')
        win_code = data.get('win_code')
        full_name = data.get('full_name')
        email = data.get('email')
        phone = data.get('phone')
        pvz_address = data.get('pvz_address')
        telegram_username = data.get('telegram_username')
        if not all([user_id, product_id, size, product_name, full_name, email, phone, pvz_address]):
            return jsonify({'success': False, 'message': 'Заполните все обязательные поля'})
        product = db.get_product_by_id(product_id)
        if not product:
            return jsonify({'success': False, 'message': 'Товар не найден'})
        price = product[3]
        is_win_code_order = win_code is not None or payment_method == 'win_code'
        if not is_win_code_order and payment_method == 'balance':
            user_balance = db.get_user_balance(user_id)
            if user_balance < price:
                return jsonify({'success': False, 'message': 'Недостаточно средств на балансе'})
        is_available = db.check_size_availability(product_id, size)
        if not is_available:
            return jsonify({'success': False, 'message': 'Выбранный размер больше не доступен'})
        order_id = db.create_order(
            user_id=user_id,
            product_id=product_id,
            product_name=product_name,
            product_type=product_type or 'regular',
            full_name=full_name,
            email=email,
            phone=phone,
            pvz_address=pvz_address,
            telegram_username=telegram_username or '',
            size=size,
            win_code=win_code if is_win_code_order else None,
            payment_method='win_code' if is_win_code_order else (payment_method or 'balance')
        )
        if not order_id:
            return jsonify({'success': False, 'message': 'Ошибка создания заказа'})
        if not db.reduce_size_quantity(product_id, size):
            db.delete_order(order_id)
            return jsonify({'success': False, 'message': 'Ошибка при резервировании размера'})
        if not is_win_code_order and payment_method == 'balance':
            db.update_user_balance(user_id, -price)
            db.add_transaction(user_id, -price, "purchase", f"Покупка товара: {product_name}")
        logger.info(f"Создан заказ {order_id}: user_id={user_id}, product={product_name}")
        return jsonify({'success': True, 'order_id': order_id})
    except Exception as e:
        logger.error(f"Ошибка создания заказа: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_win_codes', methods=['POST'])
def get_win_codes():
    try:
        data = request.json
        limit = data.get('limit', 100)
        offset = data.get('offset', 0)
        user_id = data.get('user_id')
        status = data.get('status')
        win_codes = db.get_win_codes(limit, offset, user_id, status)
        stats = db.get_win_code_stats()
        return jsonify({'success': True, 'win_codes': win_codes, 'stats': stats})
    except Exception as e:
        logger.error(f"Ошибка получения win-кодов: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/delete_win_code', methods=['POST'])
def delete_win_code():
    try:
        data = request.json
        code_id = data.get('code_id')
        if not code_id:
            return jsonify({'success': False, 'message': 'Не указан ID кода'})
        success = db.delete_win_code(code_id)
        return jsonify({'success': success})
    except Exception as e:
        logger.error(f"Ошибка удаления win-кода: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_wheel_profit_info', methods=['GET'])
def get_wheel_profit_info():
    try:
        profit = db.get_wheel_profit()
        return jsonify({'success': True, 'profit': profit})
    except Exception as e:
        logger.error(f"Ошибка получения информации о прибыли рулетки: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_orders', methods=['POST'])
def get_orders():
    try:
        data = request.json
        limit = data.get('limit', 100)
        offset = data.get('offset', 0)
        user_id = data.get('user_id')
        if user_id:
            orders = db.get_orders_by_user_id(user_id, limit, offset)
        else:
            orders = db.get_all_orders(limit, offset)
        return jsonify({'success': True, 'orders': orders})
    except Exception as e:
        logger.error(f"Ошибка получения заказов: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_order_details', methods=['POST'])
def get_order_details():
    try:
        data = request.json
        order_id = data.get('order_id')
        if not order_id:
            return jsonify({'success': False, 'message': 'Не указан ID заказа'})
        order = db.get_order_by_id(order_id)
        if not order:
            return jsonify({'success': False, 'message': 'Заказ не найден'})
        return jsonify({'success': True, 'order': order})
    except Exception as e:
        logger.error(f"Ошибка получения деталей заказа: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/update_order_status', methods=['POST'])
def update_order_status():
    try:
        data = request.json
        order_id = data.get('order_id')
        status = data.get('status')
        if not order_id or not status:
            return jsonify({'success': False, 'message': 'Missing required fields'})
        success = db.update_order_status(order_id, status)
        return jsonify({'success': success})
    except Exception as e:
        logger.error(f"Ошибка обновления статуса заказа: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/delete_order', methods=['POST'])
def delete_order():
    try:
        data = request.json
        order_id = data.get('order_id')
        if not order_id:
            return jsonify({'success': False, 'message': 'Не указан ID заказа'})
        success = db.delete_order(order_id)
        return jsonify({'success': success})
    except Exception as e:
        logger.error(f"Ошибка удаления заказа: {str(e)}")
        return jsonify({'success': False, 'message': str(e)})


@app.route('/get_pending_payments', methods=['POST'])
def get_pending_payments():
    try:
        data = request.json
        user_id = data.get('user_id')

        if not user_id:
            return jsonify({'success': False, 'message': 'User ID required'})

        payments = db.get_pending_paykeeper_transactions(user_id)

        log_paykeeper_check('GET_PENDING', None, {'user_id': user_id}, {
            'count': len(payments),
            'payments': payments
        }, 200)

        return jsonify({'success': True, 'payments': payments})

    except Exception as e:
        log_paykeeper_check('GET_PENDING_ERROR', None, data, {'error': str(e)}, 500)
        return jsonify({'success': False, 'message': str(e)})


@app.route('/manual_confirm_payment', methods=['POST'])
def manual_confirm_payment():
    try:
        data = request.json
        invoice_id = data.get('invoice_id')

        if not invoice_id:
            return jsonify({'success': False, 'message': 'Missing invoice ID'})

        conn = get_connection('paykeeper.db')
        c = conn.cursor()
        c.execute("SELECT user_id, amount, status FROM paykeeper_transactions WHERE invoice_id = ?", (invoice_id,))
        transaction = c.fetchone()

        if not transaction:
            conn.close()
            return jsonify({'success': False, 'message': 'Транзакция не найдена'})

        if transaction[2] == 'completed':
            conn.close()
            return jsonify({
                'success': True,
                'amount': transaction[1],
                'already_completed': True,
                'message': 'Платеж уже подтвержден'
            })

        try:
            auth = HTTPBasicAuth(PAYKEEPER_USERNAME, PAYKEEPER_PASSWORD)

            end_date = datetime.now().strftime('%Y-%m-%d')
            start_date = (datetime.now() - timedelta(days=30)).strftime('%Y-%m-%d')

            search_url = f"{PAYKEEPER_SERVER}/info/payments/search/"
            params = {
                'query': invoice_id,
                'beg_date': start_date,
                'end_date': end_date
            }

            logger.info(f"Searching payment for invoice {invoice_id}")
            response = requests.get(search_url, auth=auth, params=params, timeout=10, verify=False)

            log_paykeeper_response('SEARCH_PAYMENT', params,
                                   response.json() if response.status_code == 200 else response.text,
                                   response.status_code)

            if response.status_code == 200:
                payments = response.json()

                if payments and len(payments) > 0:
                    payment = payments[0]
                    payment_id = payment.get('id')
                    status = payment.get('status')
                    pay_amount = float(payment.get('pay_amount', 0))

                    logger.info(f"Found payment: id={payment_id}, status={status}, amount={pay_amount}")

                    if status in ['success', 'obtained', 'stuck']:
                        user_id = transaction[0]
                        amount_val = transaction[1]

                        if abs(float(amount_val) - pay_amount) > 0.01:
                            logger.warning(f"Amount mismatch: expected {amount_val}, got {pay_amount}")
                            conn.close()
                            return jsonify({'success': False, 'message': 'Несоответствие суммы платежа'})

                        conn.execute("BEGIN EXCLUSIVE TRANSACTION")

                        c.execute("SELECT status FROM paykeeper_transactions WHERE invoice_id = ?", (invoice_id,))
                        current_status = c.fetchone()[0]

                        if current_status == 'completed':
                            conn.rollback()
                            conn.close()
                            return jsonify({
                                'success': True,
                                'amount': amount_val,
                                'already_completed': True,
                                'message': 'Платеж уже подтвержден'
                            })

                        c.execute('''UPDATE paykeeper_transactions
                                    SET status = 'completed', paykeeper_id = ?, completed_at = CURRENT_TIMESTAMP
                                    WHERE invoice_id = ?''', (payment_id, invoice_id))

                        if c.rowcount == 0:
                            conn.rollback()
                            conn.close()
                            return jsonify({'success': False, 'message': 'Не удалось обновить статус'})

                        conn.commit()

                        conn_users = get_connection('users.db')
                        cu = conn_users.cursor()

                        cu.execute("BEGIN EXCLUSIVE TRANSACTION")
                        cu.execute("UPDATE user_balances SET balance = balance + ? WHERE user_id = ?",
                                   (amount_val, user_id))

                        if cu.rowcount == 0:
                            cu.execute("INSERT INTO user_balances (user_id, balance) VALUES (?, ?)",
                                       (user_id, amount_val))

                        cu.execute("COMMIT")
                        conn_users.close()

                        conn_trans = get_connection('transactions.db')
                        ct = conn_trans.cursor()

                        ct.execute('''SELECT id FROM transactions
                                    WHERE invoice_id = ? AND type = 'deposit' AND amount = ?''',
                                   (invoice_id, amount_val))

                        if not ct.fetchone():
                            ct.execute('''INSERT INTO transactions
                                        (user_id, amount, type, description, status, invoice_id)
                                        VALUES (?, ?, 'deposit', ?, 'completed', ?)''',
                                       (user_id, amount_val, f'Пополнение через PayKeeper (платеж #{payment_id})',
                                        invoice_id))
                            conn_trans.commit()

                        conn_trans.close()

                        logger.info(
                            f"Payment confirmed for user {user_id}, amount {amount_val}, payment_id {payment_id}")

                        conn.close()
                        return jsonify({
                            'success': True,
                            'amount': amount_val,
                            'already_completed': False,
                            'message': 'Платеж подтвержден'
                        })
                    else:
                        logger.info(f"Payment status is {status}, not completed yet")
                        conn.close()
                        return jsonify({
                            'success': False,
                            'message': f'Статус платежа: {status}'
                        })
                else:
                    logger.info(f"No payment found for invoice {invoice_id}")
                    conn.close()
                    return jsonify({
                        'success': False,
                        'message': 'Платеж не найден в системе PayKeeper'
                    })
            else:
                logger.error(f"PayKeeper API error: {response.status_code} - {response.text}")
                conn.close()
                return jsonify({
                    'success': False,
                    'message': f'Ошибка при проверке платежа: {response.status_code}'
                })

        except Exception as e:
            logger.error(f"Error checking payment: {str(e)}")
            logger.error(traceback.format_exc())
            conn.close()
            return jsonify({
                'success': False,
                'message': f'Ошибка при проверке: {str(e)}'
            })

    except Exception as e:
        logger.error(f"Manual confirm error: {str(e)}")
        logger.error(traceback.format_exc())
        return jsonify({'success': False, 'message': str(e)})


@app.route('/view_paykeeper_log', methods=['GET'])
def view_paykeeper_log():
    try:
        if not os.path.exists(PAYKEEPER_LOG_FILE):
            return jsonify({'success': True, 'logs': []})

        with open(PAYKEEPER_LOG_FILE, 'r', encoding='utf-8') as f:
            logs = f.read().split('=' * 50)

        log_entries = []
        for log in logs:
            if log.strip():
                log_entries.append(log.strip())

        return jsonify({'success': True, 'logs': log_entries[-50:]})

    except Exception as e:
        return jsonify({'success': False, 'message': str(e)})


@app.route('/paykeeper_callback', methods=['POST'])
def paykeeper_callback():
    try:
        callback_data = request.form.to_dict()
        logger.info(f"PayKeeper callback (не доверяем полям напрямую): orderid={callback_data.get('orderid')}")

        invoice_id = callback_data.get('orderid')
        if not invoice_id:
            return "OK", 200

        conn = get_connection('paykeeper.db')
        c = conn.cursor()
        c.execute("SELECT user_id, amount, status FROM paykeeper_transactions WHERE invoice_id = ?", (invoice_id,))
        transaction = c.fetchone()

        if not transaction or transaction[2] == 'completed':
            conn.close()
            return "OK", 200

        verified_status = check_paykeeper_payment_status(invoice_id)

        if verified_status == 'paid':
            user_id, amount_val = transaction[0], transaction[1]

            c.execute('''UPDATE paykeeper_transactions
                        SET status = 'completed', completed_at = CURRENT_TIMESTAMP
                        WHERE invoice_id = ? AND status != 'completed' ''', (invoice_id,))
            conn.commit()

            if c.rowcount > 0:
                conn_users = get_connection('users.db')
                cu = conn_users.cursor()
                cu.execute("UPDATE user_balances SET balance = balance + ? WHERE user_id = ?", (amount_val, user_id))
                conn_users.commit()
                conn_users.close()

                conn_trans = get_connection('transactions.db')
                ct = conn_trans.cursor()
                ct.execute('''INSERT INTO transactions
                            (user_id, amount, type, description, status, invoice_id)
                            VALUES (?, ?, 'deposit', ?, 'completed', ?)''',
                           (user_id, amount_val, f'Пополнение через PayKeeper (чек: {invoice_id})', invoice_id))
                conn_trans.commit()
                conn_trans.close()

                logger.info(f"Payment {invoice_id} verified & completed for user {user_id}")
        else:
            logger.info(f"Payment {invoice_id} callback received, but PayKeeper status is '{verified_status}' — not crediting")

        conn.close()
        return "OK", 200

    except Exception as e:
        logger.error(f"Callback error: {str(e)}")
        return "OK", 200


if __name__ == '__main__':
    logger.info("Запуск приложения (dev-режим)")
    try:
        app.run(host='127.0.0.1', port=5000, debug=False)
    except Exception as e:
        logger.error(f"Ошибка запуска приложения: {str(e)}")
        logger.error(traceback.format_exc())
