import os
import sqlite3
import json
import random
import logging
import asyncio
import string
import threading
import time
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, date, timedelta
from contextlib import contextmanager
from pathlib import Path
import traceback
import aiohttp
import requests
from aiogram import Bot, Dispatcher, types, F, Router
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from aiogram.filters import Command, CommandStart
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiosend import CryptoPay, TESTNET, MAINNET
from aiosend.types import Invoice
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.strategy import FSMStrategy

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv('BOT_TOKEN', '')
CRYPTO_PAY_TOKEN = os.getenv('CRYPTO_PAY_TOKEN', '')
USE_TESTNET = os.getenv('USE_TESTNET', 'True').lower() == 'False'
ADMIN_IDS = [1488076193, 1078203548, 6553608287, 1180051654, 947828219, 1300883446]

USDT_RUB_RATE = Decimal('80')

bot_settings = {
    'bot_name': 'VNSK Магазин',
    'min_deposit': 100,
    'max_deposit': 100000,
    'support_contact': '@vnsk_22',
    'welcome_message': 'Добро пожаловать в VNSK Магазин!',
    'maintenance_mode': 'false'
}

session = AiohttpSession()

try:
    if USE_TESTNET:
        logger.info("Using CryptoPay TESTNET")
        crypto_pay = CryptoPay(CRYPTO_PAY_TOKEN, TESTNET)
    else:
        logger.info("Using CryptoPay MAINNET")
        crypto_pay = CryptoPay(CRYPTO_PAY_TOKEN, MAINNET)
except Exception as e:
    logger.error(f"Error initializing CryptoPay: {e}")
    raise

try:
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
        session=session
    )
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage, fsm_strategy=FSMStrategy.CHAT)
    logger.info("Bot initialized successfully")
except Exception as e:
    logger.error(f"Error initializing bot: {e}")
    raise

db_lock = threading.Lock()


@contextmanager
def get_db_connection(db_name):
    conn = None
    try:
        conn = sqlite3.connect(db_name, timeout=30.0, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA cache_size=10000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA temp_store=MEMORY")
        conn.execute("PRAGMA mmap_size=268435456")
        conn.execute("PRAGMA busy_timeout=10000")
        yield conn
    except sqlite3.OperationalError as e:
        logger.error(f"Database operational error ({db_name}): {e}")
        raise
    except Exception as e:
        logger.error(f"Database error ({db_name}): {e}")
        raise
    finally:
        if conn:
            try:
                conn.close()
            except:
                pass


def convert_rub_to_usdt(rub_amount: int) -> Decimal:
    rub_decimal = Decimal(str(rub_amount))
    usdt_amount = rub_decimal / USDT_RUB_RATE
    usdt_amount = usdt_amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    min_usdt = Decimal('0.01')
    if usdt_amount < min_usdt:
        usdt_amount = min_usdt
    logger.info(f"Converted {rub_amount} RUB to {usdt_amount} USDT (rate: {USDT_RUB_RATE})")
    return usdt_amount


class Database:
    def __init__(self):
        self.init_db()
        self.load_settings()

    def load_settings(self):
        global bot_settings
        with get_db_connection('admin.db') as conn:
            c = conn.cursor()
            c.execute("SELECT key, value FROM admin_settings")
            settings = c.fetchall()
            for key, value in settings:
                if key in bot_settings:
                    bot_settings[key] = value
            logger.info(f"Loaded bot settings: {bot_settings}")

    def init_db(self):
        with db_lock:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute('''CREATE TABLE IF NOT EXISTS users
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             user_id INTEGER UNIQUE,
                             username TEXT,
                             first_name TEXT,
                             last_name TEXT,
                             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                c.execute('''CREATE TABLE IF NOT EXISTS user_balances
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             user_id INTEGER UNIQUE,
                             balance INTEGER DEFAULT 0,
                             updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                c.execute('''CREATE TABLE IF NOT EXISTS balance_history
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             user_id INTEGER,
                             amount INTEGER,
                             type TEXT,
                             description TEXT,
                             admin_id INTEGER,
                             timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                c.execute('''CREATE TABLE IF NOT EXISTS payment_invoices
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             user_id INTEGER,
                             amount INTEGER,
                             method TEXT,
                             invoice_id TEXT UNIQUE,
                             crypto_invoice_id TEXT UNIQUE,
                             status TEXT DEFAULT 'pending',
                             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                             completed_at TIMESTAMP)''')
                c.execute('''CREATE TABLE IF NOT EXISTS blocked_users
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             user_id INTEGER UNIQUE,
                             reason TEXT,
                             admin_id INTEGER,
                             blocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                conn.commit()
            with get_db_connection('products.db') as conn:
                c = conn.cursor()
                c.execute('''CREATE TABLE IF NOT EXISTS products
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             name TEXT UNIQUE,
                             sizes TEXT,
                             price INTEGER,
                             image_url TEXT,
                             description TEXT,
                             available_sizes TEXT,
                             created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                conn.commit()
            with get_db_connection('orders.db') as conn:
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
            with get_db_connection('win_codes.db') as conn:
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
            with get_db_connection('admin.db') as conn:
                c = conn.cursor()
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
                conn.commit()
            with get_db_connection('admin.db') as conn:
                c = conn.cursor()
                c.execute('''CREATE TABLE IF NOT EXISTS admin_settings
                            (id INTEGER PRIMARY KEY AUTOINCREMENT,
                             key TEXT UNIQUE,
                             value TEXT,
                             updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                default_settings = [
                    ('bot_name', 'VNSK Магазин'),
                    ('min_deposit', '100'),
                    ('max_deposit', '100000'),
                    ('support_contact', '@vnsk_support'),
                    ('welcome_message', 'Добро пожаловать в VNSK Магазин!'),
                    ('maintenance_mode', 'false')
                ]
                for key, value in default_settings:
                    c.execute("INSERT OR IGNORE INTO admin_settings (key, value) VALUES (?, ?)", (key, value))
                conn.commit()

    def is_admin(self, user_id: int) -> bool:
        return user_id in ADMIN_IDS

    def is_user_blocked(self, user_id: int) -> bool:
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("SELECT 1 FROM blocked_users WHERE user_id = ?", (user_id,))
                return c.fetchone() is not None
        except Exception as e:
            logger.error(f"Error checking if user is blocked: {e}")
            return False

    def block_user(self, user_id: int, reason: str, admin_id: int) -> bool:
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("INSERT OR REPLACE INTO blocked_users (user_id, reason, admin_id) VALUES (?, ?, ?)",
                          (user_id, reason, admin_id))
                conn.commit()
                logger.info(f"User {user_id} blocked by admin {admin_id}. Reason: {reason}")
                return True
        except Exception as e:
            logger.error(f"Error blocking user: {e}")
            return False

    def unblock_user(self, user_id: int) -> bool:
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("DELETE FROM blocked_users WHERE user_id = ?", (user_id,))
                conn.commit()
                logger.info(f"User {user_id} unblocked")
                return True
        except Exception as e:
            logger.error(f"Error unblocking user: {e}")
            return False

    def add_user(self, user_id, username, first_name, last_name):
        if self.is_user_blocked(user_id):
            return False
        with db_lock:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("INSERT OR IGNORE INTO users (user_id, username, first_name, last_name) VALUES (?, ?, ?, ?)",
                          (user_id, username, first_name, last_name))
                c.execute("INSERT OR IGNORE INTO user_balances (user_id, balance) VALUES (?, 0)",
                          (user_id,))
                conn.commit()
                return True

    def get_user_balance(self, user_id):
        with get_db_connection('users.db') as conn:
            c = conn.cursor()
            c.execute("SELECT balance FROM user_balances WHERE user_id = ?", (user_id,))
            result = c.fetchone()
            return result[0] if result else 0

    def update_user_balance(self, user_id, amount, description=None, admin_id=None):
        if self.is_user_blocked(user_id):
            return False
        with db_lock:
            try:
                with get_db_connection('users.db') as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    c = conn.cursor()

                    c.execute("SELECT balance FROM user_balances WHERE user_id = ?", (user_id,))
                    result = c.fetchone()

                    if not result:
                        new_balance = max(0, amount)
                        c.execute("INSERT INTO user_balances (user_id, balance) VALUES (?, ?)",
                                  (user_id, new_balance))
                        c.execute('''INSERT INTO balance_history 
                                    (user_id, amount, type, description, admin_id) 
                                    VALUES (?, ?, ?, ?, ?)''',
                                  (user_id, amount, 'deposit' if amount > 0 else 'withdrawal',
                                   description or 'Изменение баланса', admin_id))
                    else:
                        current_balance = result[0]
                        new_balance = current_balance + amount

                        if new_balance < 0:
                            conn.rollback()
                            return False

                        c.execute(
                            "UPDATE user_balances SET balance = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                            (new_balance, user_id)
                        )

                        if amount > 0:
                            history_type = 'deposit'
                        elif amount < 0:
                            history_type = 'withdrawal'
                        else:
                            history_type = 'admin_adjustment'

                        c.execute('''INSERT INTO balance_history 
                                    (user_id, amount, type, description, admin_id) 
                                    VALUES (?, ?, ?, ?, ?)''',
                                  (user_id, amount, history_type, description or 'Изменение баланса', admin_id))

                    conn.commit()
                    logger.info(f"Balance updated for user {user_id}: {amount:+} RUB, new balance: {new_balance} RUB")
                    return True

            except sqlite3.OperationalError as e:
                logger.error(f"Database operational error in update_user_balance: {e}")
                if 'conn' in locals():
                    try:
                        conn.rollback()
                    except:
                        pass
                return False
            except Exception as e:
                logger.error(f"Error in update_user_balance: {e}")
                if 'conn' in locals():
                    try:
                        conn.rollback()
                    except:
                        pass
                return False

    def update_user_balance_with_retry(self, user_id, amount, description=None, admin_id=None, max_retries=3):
        for attempt in range(max_retries):
            try:
                success = self.update_user_balance(user_id, amount, description, admin_id)
                if success:
                    return True
            except sqlite3.OperationalError as e:
                if ('locked' in str(e) or 'database is locked' in str(e)) and attempt < max_retries - 1:
                    wait_time = (attempt + 1) * 0.1
                    logger.warning(f"Database locked, retry {attempt + 1}/{max_retries} after {wait_time}s")
                    time.sleep(wait_time)
                    continue
                else:
                    raise
            except Exception as e:
                logger.error(f"Error in update_user_balance_with_retry attempt {attempt}: {e}")
                if attempt == max_retries - 1:
                    raise
        return False

    def create_payment_invoice(self, user_id, amount, method, crypto_invoice_id=None):
        if self.is_user_blocked(user_id):
            return None
        with db_lock:
            try:
                with get_db_connection('users.db') as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    c = conn.cursor()
                    db_invoice_id = f"inv_{user_id}_{int(time.time())}_{random.randint(1000, 9999)}"
                    c.execute('''INSERT INTO payment_invoices 
                                (user_id, amount, method, invoice_id, crypto_invoice_id, status) 
                                VALUES (?, ?, ?, ?, ?, 'pending')''',
                              (user_id, amount, method, db_invoice_id, crypto_invoice_id))
                    invoice_db_id = c.lastrowid
                    conn.commit()
                    logger.info(
                        f"Created payment invoice: id={invoice_db_id}, user_id={user_id}, amount={amount}, method={method}")
                    return invoice_db_id
            except Exception as e:
                logger.error(f"Error creating payment invoice: {e}")
                if 'conn' in locals():
                    try:
                        conn.rollback()
                    except:
                        pass
                return None

    def get_pending_invoice_by_crypto_id(self, crypto_invoice_id):
        try:
            with db_lock:
                with get_db_connection('users.db') as conn:
                    c = conn.cursor()
                    c.execute("SELECT * FROM payment_invoices WHERE crypto_invoice_id = ? AND status = 'pending'",
                              (crypto_invoice_id,))
                    result = c.fetchone()
                    if result:
                        return {
                            'id': result[0],
                            'user_id': result[1],
                            'amount': result[2],
                            'method': result[3],
                            'invoice_id': result[4],
                            'crypto_invoice_id': result[5],
                            'status': result[6],
                            'created_at': result[7],
                            'completed_at': result[8]
                        }
        except Exception as e:
            logger.error(f"Error getting pending invoice: {e}")
        return None

    def mark_invoice_as_completed(self, crypto_invoice_id, status='completed'):
        with db_lock:
            try:
                with get_db_connection('users.db') as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    c = conn.cursor()
                    c.execute('''UPDATE payment_invoices 
                                SET status = ?, completed_at = CURRENT_TIMESTAMP 
                                WHERE crypto_invoice_id = ? AND status = 'pending' ''',
                              (status, crypto_invoice_id))
                    conn.commit()
                    logger.info(f"Invoice {crypto_invoice_id} marked as {status}")
                    return True
            except Exception as e:
                logger.error(f"Error marking invoice as completed: {e}")
                if 'conn' in locals():
                    try:
                        conn.rollback()
                    except:
                        pass
                return False

    def complete_payment_invoice_safe(self, crypto_invoice_id, status='completed'):
        try:
            logger.info(f"SAFE: Processing invoice {crypto_invoice_id}")

            invoice = None
            with db_lock:
                with get_db_connection('users.db') as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    c = conn.cursor()

                    c.execute("SELECT * FROM payment_invoices WHERE crypto_invoice_id = ?", (crypto_invoice_id,))
                    result = c.fetchone()

                    if result:
                        invoice = {
                            'id': result[0],
                            'user_id': result[1],
                            'amount': result[2],
                            'method': result[3],
                            'invoice_id': result[4],
                            'crypto_invoice_id': result[5],
                            'status': result[6],
                            'created_at': result[7],
                            'completed_at': result[8]
                        }

                        if invoice['status'] != 'pending':
                            conn.commit()
                            logger.info(
                                f"Invoice {crypto_invoice_id} already processed with status: {invoice['status']}")
                            return invoice['status'] == 'completed'

                    if not invoice:
                        conn.commit()
                        logger.warning(f"No invoice found with crypto_invoice_id: {crypto_invoice_id}")
                        return False

                    c.execute('''UPDATE payment_invoices 
                                SET status = ?, completed_at = CURRENT_TIMESTAMP 
                                WHERE crypto_invoice_id = ? AND status = 'pending' ''',
                              (status, crypto_invoice_id))

                    conn.commit()
                    logger.info(f"Invoice {crypto_invoice_id} marked as {status}")

            if status == 'completed':
                user_id = invoice['user_id']
                amount = invoice['amount']
                description = f'Пополнение баланса через Crypto Pay (чек: {crypto_invoice_id})'

                logger.info(f"SAFE: Processing balance update for user {user_id}: +{amount} RUB")

                success = self.update_user_balance_with_retry(user_id, amount, description)

                if success:
                    new_balance = self.get_user_balance(user_id)
                    logger.info(
                        f"SAFE: Balance updated for user {user_id}: +{amount} RUB, new balance: {new_balance} RUB")
                else:
                    logger.error(f"SAFE: Failed to update balance for user {user_id}")

                    try:
                        with db_lock:
                            with get_db_connection('users.db') as conn:
                                conn.execute("BEGIN IMMEDIATE")
                                c = conn.cursor()

                                c.execute("SELECT balance FROM user_balances WHERE user_id = ?", (user_id,))
                                result = c.fetchone()

                                if result:
                                    current_balance = result[0]
                                    new_balance = current_balance + amount

                                    c.execute(
                                        "UPDATE user_balances SET balance = ?, updated_at = CURRENT_TIMESTAMP WHERE user_id = ?",
                                        (new_balance, user_id)
                                    )

                                    c.execute('''INSERT INTO balance_history 
                                                (user_id, amount, type, description) 
                                                VALUES (?, ?, 'deposit', ?)''',
                                              (user_id, amount, f'Альтернативное зачисление: {description}'))

                                    conn.commit()
                                    logger.info(f"SAFE: Alternative balance update successful for user {user_id}")
                    except Exception as alt_e:
                        logger.error(f"SAFE: Alternative balance update also failed: {alt_e}")

            logger.info(f"SAFE: Payment completed: crypto_invoice_id={crypto_invoice_id}, status={status}")
            return True

        except Exception as e:
            logger.error(f"SAFE: Error in complete_payment_invoice_safe: {e}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            return False

    def get_invoice_by_crypto_id(self, crypto_invoice_id):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM payment_invoices WHERE crypto_invoice_id = ?", (crypto_invoice_id,))
                result = c.fetchone()
                if result:
                    return {
                        'id': result[0],
                        'user_id': result[1],
                        'amount': result[2],
                        'method': result[3],
                        'invoice_id': result[4],
                        'crypto_invoice_id': result[5],
                        'status': result[6],
                        'created_at': result[7],
                        'completed_at': result[8]
                    }
        except Exception as e:
            logger.error(f"Error getting invoice by crypto id: {e}")
        return None

    def get_all_users(self, limit=100, offset=0):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute('''SELECT u.user_id, u.username, u.first_name, u.last_name, u.created_at, 
                            COALESCE(b.balance, 0) as balance,
                            CASE WHEN bu.user_id IS NOT NULL THEN 1 ELSE 0 END as is_blocked
                            FROM users u
                            LEFT JOIN user_balances b ON u.user_id = b.user_id
                            LEFT JOIN blocked_users bu ON u.user_id = bu.user_id
                            ORDER BY u.created_at DESC
                            LIMIT ? OFFSET ?''', (limit, offset))
                users = c.fetchall()
                formatted_users = []
                for user in users:
                    formatted_users.append({
                        'user_id': user[0],
                        'username': user[1],
                        'first_name': user[2],
                        'last_name': user[3],
                        'created_at': user[4],
                        'balance': user[5],
                        'is_blocked': user[6]
                    })
                return formatted_users
        except Exception as e:
            logger.error(f"Error getting all users: {e}")
            return []

    def get_user_by_id(self, user_id):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute('''SELECT u.*, 
                            CASE WHEN bu.user_id IS NOT NULL THEN 1 ELSE 0 END as is_blocked
                            FROM users u
                            LEFT JOIN blocked_users bu ON u.user_id = bu.user_id
                            WHERE u.user_id = ?''', (user_id,))
                user = c.fetchone()
                if user:
                    return {
                        'id': user[0],
                        'user_id': user[1],
                        'username': user[2],
                        'first_name': user[3],
                        'last_name': user[4],
                        'created_at': user[5],
                        'is_blocked': user[6]
                    }
        except Exception as e:
            logger.error(f"Error getting user by id: {e}")
        return None

    def get_user_payments(self, user_id, limit=20):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute('''SELECT invoice_id, amount, status, created_at 
                            FROM payment_invoices 
                            WHERE user_id = ? 
                            ORDER BY created_at DESC 
                            LIMIT ?''', (user_id, limit))
                payments = c.fetchall()
                formatted_payments = []
                for payment in payments:
                    formatted_payments.append({
                        'invoice_id': payment[0],
                        'amount': payment[1],
                        'status': payment[2],
                        'created_at': payment[3]
                    })
                return formatted_payments
        except Exception as e:
            logger.error(f"Error getting user payments: {e}")
            return []

    def get_user_balance_history(self, user_id, limit=20):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute('''SELECT amount, type, description, admin_id, timestamp 
                            FROM balance_history 
                            WHERE user_id = ? 
                            ORDER BY timestamp DESC 
                            LIMIT ?''', (user_id, limit))
                history = c.fetchall()
                formatted_history = []
                for item in history:
                    formatted_history.append({
                        'amount': item[0],
                        'type': item[1],
                        'description': item[2],
                        'admin_id': item[3],
                        'timestamp': item[4]
                    })
                return formatted_history
        except Exception as e:
            logger.error(f"Error getting user balance history: {e}")
            return []

    def get_user_orders(self, user_id, limit=20):
        try:
            with get_db_connection('orders.db') as conn:
                c = conn.cursor()
                c.execute('''SELECT * FROM orders 
                            WHERE user_id = ? 
                            ORDER BY created_at DESC 
                            LIMIT ?''', (user_id, limit))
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
                        'address': order[8],
                        'telegram_username': order[9],
                        'size': order[10],
                        'win_code': order[11],
                        'payment_method': order[12],
                        'status': order[13],
                        'created_at': order[14]
                    })
                return formatted_orders
        except Exception as e:
            logger.error(f"Error getting user orders: {e}")
            return []

    def get_all_orders(self, limit=100, offset=0):
        try:
            with get_db_connection('orders.db') as conn:
                c = conn.cursor()
                c.execute('''SELECT * FROM orders 
                            ORDER BY created_at DESC 
                            LIMIT ? OFFSET ?''', (limit, offset))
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
                        'address': order[8],
                        'telegram_username': order[9],
                        'size': order[10],
                        'win_code': order[11],
                        'payment_method': order[12],
                        'status': order[13],
                        'created_at': order[14]
                    })
                return formatted_orders
        except Exception as e:
            logger.error(f"Error getting all orders: {e}")
            return []

    def get_order_by_id(self, order_id):
        try:
            with get_db_connection('orders.db') as conn:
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
                        'address': order[8],
                        'telegram_username': order[9],
                        'size': order[10],
                        'win_code': order[11],
                        'payment_method': order[12],
                        'status': order[13],
                        'created_at': order[14]
                    }
        except Exception as e:
            logger.error(f"Error getting order by id: {e}")
        return None

    def update_order_status(self, order_id, status):
        try:
            with get_db_connection('orders.db') as conn:
                c = conn.cursor()
                c.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
                conn.commit()
                logger.info(f"Order {order_id} status updated to {status}")
                return True
        except Exception as e:
            logger.error(f"Error updating order status: {e}")
            return False

    def delete_order(self, order_id):
        try:
            with get_db_connection('orders.db') as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
                order = c.fetchone()
                if order:
                    order_data = {
                        'id': order[0],
                        'user_id': order[1],
                        'product_name': order[3],
                        'status': order[13],
                        'created_at': order[14]
                    }
                    c.execute("DELETE FROM orders WHERE id = ?", (order_id,))
                    conn.commit()
                    logger.info(f"Order {order_id} deleted")
                    return order_data
                return None
        except Exception as e:
            logger.error(f"Error deleting order: {e}")
            return None

    def get_total_users_count(self):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM users")
                return c.fetchone()[0]
        except Exception as e:
            logger.error(f"Error getting total users count: {e}")
            return 0

    def get_bot_statistics(self):
        stats = {}
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM users")
                stats['total_users'] = c.fetchone()[0]
                c.execute("SELECT COUNT(*) FROM users WHERE created_at >= datetime('now', '-1 day')")
                stats['new_users_24h'] = c.fetchone()[0]
                c.execute("SELECT SUM(balance) FROM user_balances")
                total_balance = c.fetchone()[0]
                stats['total_balance'] = total_balance if total_balance else 0
                c.execute("SELECT SUM(amount) FROM balance_history WHERE type = 'deposit'")
                total_deposits = c.fetchone()[0]
                stats['total_deposits'] = total_deposits if total_deposits else 0
                c.execute("SELECT COUNT(*) FROM payment_invoices WHERE status = 'completed'")
                stats['successful_payments'] = c.fetchone()[0]
                c.execute("SELECT SUM(amount) FROM payment_invoices WHERE status = 'completed'")
                total_payments = c.fetchone()[0]
                stats['total_payments'] = total_payments if total_payments else 0
                c.execute("SELECT COUNT(*) FROM blocked_users")
                stats['blocked_users'] = c.fetchone()[0]
            with get_db_connection('orders.db') as conn:
                c = conn.cursor()
                c.execute("SELECT COUNT(*) FROM orders")
                stats['total_orders'] = c.fetchone()[0]
                c.execute("SELECT status, COUNT(*) FROM orders GROUP BY status")
                status_counts = c.fetchall()
                stats['orders_by_status'] = {status: count for status, count in status_counts}
        except Exception as e:
            logger.error(f"Error getting bot statistics: {e}")
            stats = {
                'total_users': 0,
                'new_users_24h': 0,
                'total_balance': 0,
                'total_deposits': 0,
                'successful_payments': 0,
                'total_payments': 0,
                'blocked_users': 0,
                'total_orders': 0,
                'orders_by_status': {}
            }
        return stats

    def get_admin_settings(self):
        try:
            with get_db_connection('admin.db') as conn:
                c = conn.cursor()
                c.execute("SELECT key, value FROM admin_settings")
                settings = c.fetchall()
                settings_dict = {}
                for key, value in settings:
                    settings_dict[key] = value
                return settings_dict
        except Exception as e:
            logger.error(f"Error getting admin settings: {e}")
            return {}

    def update_admin_setting(self, key, value):
        with db_lock:
            try:
                with get_db_connection('admin.db') as conn:
                    conn.execute("BEGIN IMMEDIATE")
                    c = conn.cursor()
                    c.execute("UPDATE admin_settings SET value = ?, updated_at = CURRENT_TIMESTAMP WHERE key = ?",
                              (value, key))
                    if c.rowcount == 0:
                        c.execute(
                            "INSERT INTO admin_settings (key, value, updated_at) VALUES (?, ?, CURRENT_TIMESTAMP)",
                            (key, value))
                    conn.commit()
                    global bot_settings
                    if key in bot_settings:
                        bot_settings[key] = value
                    logger.info(f"Updated setting {key} to {value}")
                    return True
            except Exception as e:
                logger.error(f"Error updating admin setting {key}: {e}")
                if 'conn' in locals():
                    try:
                        conn.rollback()
                    except:
                        pass
                return False

    def search_users(self, search_term):
        try:
            with get_db_connection('users.db') as conn:
                c = conn.cursor()
                try:
                    user_id = int(search_term)
                    c.execute('''SELECT u.user_id, u.username, u.first_name, u.last_name, u.created_at, 
                                COALESCE(b.balance, 0) as balance,
                                CASE WHEN bu.user_id IS NOT NULL THEN 1 ELSE 0 END as is_blocked
                                FROM users u
                                LEFT JOIN user_balances b ON u.user_id = b.user_id
                                LEFT JOIN blocked_users bu ON u.user_id = bu.user_id
                                WHERE u.user_id = ?''', (user_id,))
                    user = c.fetchone()
                    if user:
                        return [{
                            'user_id': user[0],
                            'username': user[1],
                            'first_name': user[2],
                            'last_name': user[3],
                            'created_at': user[4],
                            'balance': user[5],
                            'is_blocked': user[6]
                        }]
                except ValueError:
                    pass
                search_pattern = f"%{search_term}%"
                c.execute('''SELECT u.user_id, u.username, u.first_name, u.last_name, u.created_at, 
                            COALESCE(b.balance, 0) as balance,
                            CASE WHEN bu.user_id IS NOT NULL THEN 1 ELSE 0 END as is_blocked
                            FROM users u
                            LEFT JOIN user_balances b ON u.user_id = b.user_id
                            LEFT JOIN blocked_users bu ON u.user_id = bu.user_id
                            WHERE u.username LIKE ? OR u.first_name LIKE ? OR u.last_name LIKE ?
                            LIMIT 20''', (search_pattern, search_pattern, search_pattern))
                users = c.fetchall()
                formatted_users = []
                for user in users:
                    formatted_users.append({
                        'user_id': user[0],
                        'username': user[1],
                        'first_name': user[2],
                        'last_name': user[3],
                        'created_at': user[4],
                        'balance': user[5],
                        'is_blocked': user[6]
                    })
                return formatted_users
        except Exception as e:
            logger.error(f"Error searching users: {e}")
            return []

    def get_win_codes(self, limit=50, offset=0, user_id=None, status=None):
        try:
            with get_db_connection('win_codes.db') as conn:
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
            logger.error(f"Error getting win codes: {e}")
            return []

    def get_win_code_by_id(self, code_id):
        try:
            with get_db_connection('win_codes.db') as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM win_codes WHERE id = ?", (code_id,))
                code = c.fetchone()
                if code:
                    return {
                        'id': code[0],
                        'code': code[1],
                        'user_id': code[2],
                        'product_name': code[3],
                        'product_price': code[4],
                        'status': code[5],
                        'used_in_order': code[6],
                        'created_at': code[7],
                        'used_at': code[8]
                    }
        except Exception as e:
            logger.error(f"Error getting win code by id: {e}")
        return None

    def delete_win_code(self, code_id):
        try:
            with get_db_connection('win_codes.db') as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM win_codes WHERE id = ?", (code_id,))
                code = c.fetchone()
                if code:
                    code_data = {
                        'id': code[0],
                        'code': code[1],
                        'product_name': code[3],
                        'product_price': code[4],
                        'status': code[5]
                    }
                    c.execute("DELETE FROM win_codes WHERE id = ?", (code_id,))
                    conn.commit()
                    logger.info(f"Win code {code_id} deleted")
                    return code_data
                return None
        except Exception as e:
            logger.error(f"Error deleting win code: {e}")
            return None

    def get_win_code_stats(self):
        try:
            with get_db_connection('win_codes.db') as conn:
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
            logger.error(f"Error getting win code stats: {e}")
            return {'total': 0, 'active': 0, 'used': 0, 'total_value': 0}

    def get_wheel_profit(self):
        try:
            with get_db_connection('admin.db') as conn:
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
                else:
                    c.execute('''INSERT INTO wheel_profit (id, current_profit, daily_profit, total_profit) 
                                VALUES (1, 0, 0, 0)''')
                    conn.commit()
                    return {'current_profit': 0, 'daily_profit': 0, 'total_profit': 0, 'last_reset_date': None}
        except Exception as e:
            logger.error(f"Error getting wheel profit: {e}")
            return {'current_profit': 0, 'daily_profit': 0, 'total_profit': 0, 'last_reset_date': None}

    def reset_daily_profit_if_needed(self):
        try:
            with get_db_connection('admin.db') as conn:
                c = conn.cursor()
                profit = self.get_wheel_profit()
                today = date.today()
                if profit['last_reset_date']:
                    last_reset = datetime.strptime(profit['last_reset_date'], '%Y-%m-%d').date()
                    if last_reset != today:
                        c.execute('''UPDATE wheel_profit 
                                    SET daily_profit = 0, last_reset_date = ?, updated_at = CURRENT_TIMESTAMP 
                                    WHERE id = 1''', (today,))
                        conn.commit()
                        logger.info(f"Daily profit reset for new day: {today}")
                else:
                    c.execute('''UPDATE wheel_profit 
                                SET last_reset_date = ?, updated_at = CURRENT_TIMESTAMP 
                                WHERE id = 1''', (today,))
                    conn.commit()
        except Exception as e:
            logger.error(f"Error resetting daily profit: {e}")

    def generate_win_code(self, user_id, product_name, product_price):
        try:
            with get_db_connection('win_codes.db') as conn:
                conn.execute("BEGIN IMMEDIATE")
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
            logger.error(f"Error generating win code: {e}")
            if 'conn' in locals():
                try:
                    conn.rollback()
                except:
                    pass
            return None

    def check_win_code(self, code, user_id=None):
        try:
            with get_db_connection('win_codes.db') as conn:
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
            logger.error(f"Error checking win code: {e}")
            return None

    def mark_win_code_as_used(self, code, order_id=None):
        try:
            with get_db_connection('win_codes.db') as conn:
                conn.execute("BEGIN IMMEDIATE")
                c = conn.cursor()
                if order_id:
                    c.execute('''UPDATE win_codes 
                                SET status = 'used', used_in_order = ?, used_at = CURRENT_TIMESTAMP 
                                WHERE code = ? AND status = 'active' ''',
                              (order_id, code))
                else:
                    c.execute('''UPDATE win_codes 
                                SET status = 'used', used_at = CURRENT_TIMESTAMP 
                                WHERE code = ? AND status = 'active' ''',
                              (code,))
                conn.commit()
                rows_affected = c.rowcount
                if rows_affected > 0:
                    logger.info(f"Win code {code} marked as used with order {order_id}")
                    return True
                else:
                    logger.warning(f"Win code {code} not found or already used")
                    return False
        except Exception as e:
            logger.error(f"Error marking win code as used: {e}")
            if 'conn' in locals():
                try:
                    conn.rollback()
                except:
                    pass
            return False

    def update_wheel_profit(self, add_profit=0, is_daily_reset=False, extra_daily_profit=0):
        try:
            with get_db_connection('admin.db') as conn:
                conn.execute("BEGIN IMMEDIATE")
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
            logger.error(f"Error updating wheel profit: {e}")
            if 'conn' in locals():
                try:
                    conn.rollback()
                except:
                    pass
            return None

    def get_user_wheel_stats(self, user_id):
        try:
            with get_db_connection('admin.db') as conn:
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
            logger.error(f"Error getting user wheel stats: {e}")
            return {'user_id': user_id, 'total_spent': 0, 'total_won': 0}

    def update_user_wheel_stats(self, user_id, add_spent=0, add_won=0):
        try:
            with get_db_connection('admin.db') as conn:
                conn.execute("BEGIN IMMEDIATE")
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
            logger.error(f"Error updating user wheel stats: {e}")
            if 'conn' in locals():
                try:
                    conn.rollback()
                except:
                    pass
            return None


db = Database()


class AdminStates(StatesGroup):
    waiting_for_user_search = State()
    waiting_for_amount = State()
    waiting_for_description = State()
    waiting_for_setting_value = State()
    waiting_for_broadcast_message = State()
    waiting_for_broadcast_photo = State()
    waiting_for_broadcast_caption = State()
    waiting_for_deposit_amount = State()
    waiting_for_win_code_user_id = State()
    waiting_for_win_code_product_name = State()
    waiting_for_win_code_price = State()


async def errors_handler(update, exception):
    logger.error(f"Global error handler caught exception: {exception}")
    try:
        if isinstance(exception, asyncio.CancelledError):
            return
        error_message = str(exception)
        if update and hasattr(update, 'message') and update.message:
            user_id = update.message.from_user.id
            try:
                await bot.send_message(
                    user_id,
                    "❌ <b>Произошла ошибка при обработке вашего запроса</b>\n\n"
                    "Пожалуйста, попробуйте еще раз или обратитесь в поддержку."
                )
            except:
                pass
        logger.error(f"Update: {update}")
        logger.error(f"Exception: {exception}")
        logger.error(f"Traceback: {traceback.format_exc()}")
    except Exception as e:
        logger.error(f"Error in errors_handler itself: {e}")
    return True


dp.error.register(errors_handler)


@dp.message(CommandStart())
async def cmd_start(message: types.Message):
    try:
        user_id = message.from_user.id
        if db.is_user_blocked(user_id):
            await message.answer("❌ Вы заблокированы в этом боте.")
            return

        username = message.from_user.username or ""
        first_name = message.from_user.first_name or ""
        last_name = message.from_user.last_name or ""
        db.add_user(user_id, username, first_name, last_name)
        welcome_text = bot_settings['welcome_message']

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Баланс", callback_data="user_balance")],
            [InlineKeyboardButton(text="❓ Помощь", callback_data="help")]
        ])

        await message.answer(welcome_text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in cmd_start: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")


@dp.message(Command("menu"))
async def cmd_menu(message: types.Message):
    try:
        user_id = message.from_user.id
        if db.is_user_blocked(user_id):
            await message.answer("❌ Вы заблокированы в этом боте.")
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Баланс", callback_data="user_balance")],
            [InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders")],
            [InlineKeyboardButton(text="💳 Мои платежи", callback_data="my_payments_user")],
            [InlineKeyboardButton(text="❓ Помощь", callback_data="help")]
        ])

        await message.answer("🏠 <b>Главное меню</b>\n\nВыберите действие:", reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in cmd_menu: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")


@dp.message(Command("admin"))
async def cmd_admin(message: types.Message):
    try:
        user_id = message.from_user.id
        if not db.is_admin(user_id):
            await message.answer("❌ У вас нет доступа к админ-панели.")
            return

        text = """
👑 <b>Панель администратора</b>
Выберите раздел для управления:
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 Статистика бота", callback_data="admin_stats")],
            [InlineKeyboardButton(text="👥 Управление пользователями", callback_data="admin_users")],
            [InlineKeyboardButton(text="📦 Управление заказами", callback_data="admin_orders")],
            [InlineKeyboardButton(text="🎰 Управление win-кодами", callback_data="admin_win_codes")],
            [InlineKeyboardButton(text="🎡 Статистика рулетки", callback_data="admin_wheel_stats")],
            [InlineKeyboardButton(text="⚙️ Настройки бота", callback_data="admin_settings")],
            [InlineKeyboardButton(text="📢 Рассылка сообщений", callback_data="admin_broadcast")],
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_menu")]
        ])
        await message.answer(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in cmd_admin: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")


@dp.message(Command("balance"))
async def cmd_balance(message: types.Message):
    try:
        user_id = message.from_user.id
        if db.is_user_blocked(user_id):
            await message.answer("❌ Вы заблокированы в этом боте.")
            return

        balance = db.get_user_balance(user_id)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Пополнить баланс", callback_data="user_deposit")],
            [InlineKeyboardButton(text="📊 История операций", callback_data="user_history")],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="refresh_balance")]
        ])
        await message.answer(
            f"💰 <b>Ваш баланс:</b> {balance} ₽\n\n"
            "Выберите действие:",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in cmd_balance: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")


@dp.callback_query(F.data == "user_balance")
async def user_balance_callback(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        balance = db.get_user_balance(user_id)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Пополнить баланс", callback_data="user_deposit")],
            [InlineKeyboardButton(text="📊 История операций", callback_data="user_history")],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="refresh_balance")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
        ])
        await callback.message.edit_text(
            f"💰 <b>Ваш баланс:</b> {balance} ₽\n\n"
            "Выберите действие:",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in user_balance_callback: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "back_to_menu")
async def back_to_menu(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Баланс", callback_data="user_balance")],
            [InlineKeyboardButton(text="📦 Мои заказы", callback_data="my_orders")],
            [InlineKeyboardButton(text="💳 Мои платежи", callback_data="my_payments_user")],
            [InlineKeyboardButton(text="❓ Помощь", callback_data="help")]
        ])

        await callback.message.edit_text("🏠 <b>Главное меню</b>\n\nВыберите действие:", reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in back_to_menu: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "user_deposit")
async def user_deposit(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        min_deposit = int(bot_settings['min_deposit'])
        max_deposit = int(bot_settings['max_deposit'])
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="100 ₽", callback_data="deposit_100"),
                InlineKeyboardButton(text="500 ₽", callback_data="deposit_500"),
                InlineKeyboardButton(text="1000 ₽", callback_data="deposit_1000")
            ],
            [
                InlineKeyboardButton(text="2500 ₽", callback_data="deposit_2500"),
                InlineKeyboardButton(text="5000 ₽", callback_data="deposit_5000"),
                InlineKeyboardButton(text="Другая сумма", callback_data="deposit_custom")
            ],
            [InlineKeyboardButton(text="₿ Crypto Pay", callback_data="deposit_crypto")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="user_balance")]
        ])
        await callback.message.edit_text(
            f"💰 <b>Пополнение баланса</b>\n\n"
            f"Минимальная сумма: {min_deposit} ₽\n"
            f"Максимальная сумма: {max_deposit} ₽\n\n"
            "Выберите способ оплаты и сумму:",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in user_deposit: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("deposit_"))
async def handle_deposit(callback: types.CallbackQuery, state: FSMContext):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        data = callback.data
        if data == "deposit_custom":
            min_deposit = int(bot_settings['min_deposit'])
            max_deposit = int(bot_settings['max_deposit'])
            await callback.message.edit_text(
                f"💰 <b>Введите сумму для пополнения:</b>\n\n"
                f"Минимальная сумма: {min_deposit} ₽\n"
                f"Максимальная сумма: {max_deposit} ₽\n\n"
                "Отправьте числовое значение в рублях."
            )
            await state.set_state(AdminStates.waiting_for_deposit_amount)
            return
        elif data == "deposit_crypto":
            await show_crypto_methods(callback)
            return
        amount = int(data.replace("deposit_", ""))
        await show_payment_methods(callback, amount)
    except Exception as e:
        logger.error(f"Error in handle_deposit: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


async def show_payment_methods(callback: types.CallbackQuery, amount: int):
    try:
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="₿ Crypto Pay", callback_data=f"pay_crypto_{amount}")
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="user_deposit")]
        ])
        await callback.message.edit_text(
            f"💰 <b>Пополнение баланса</b>\n\n"
            f"Сумма: <b>{amount} ₽</b>\n\n"
            "Выберите способ оплаты:",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in show_payment_methods: {e}")
        try:
            await callback.answer("❌ Ошибка при обработке.", show_alert=True)
        except:
            pass


async def show_crypto_methods(callback: types.CallbackQuery):
    try:
        min_deposit = int(bot_settings['min_deposit'])
        max_deposit = int(bot_settings['max_deposit'])
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="100 ₽", callback_data="pay_crypto_100"),
                InlineKeyboardButton(text="500 ₽", callback_data="pay_crypto_500"),
                InlineKeyboardButton(text="1000 ₽", callback_data="pay_crypto_1000")
            ],
            [
                InlineKeyboardButton(text="2500 ₽", callback_data="pay_crypto_2500"),
                InlineKeyboardButton(text="5000 ₽", callback_data="pay_crypto_5000"),
                InlineKeyboardButton(text="Другая сумма", callback_data="deposit_custom_crypto")
            ],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="user_deposit")]
        ])
        await callback.message.edit_text(
            f"₿ <b>Crypto Pay пополнение</b>\n\n"
            f"Минимальная сумма: {min_deposit} ₽\n"
            f"Максимальная сумма: {max_deposit} ₽\n\n"
            "Выберите сумму для пополнения:",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in show_crypto_methods: {e}")
        try:
            await callback.answer("❌ Ошибка при обработке.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("pay_"))
async def handle_payment(callback: types.CallbackQuery, state: FSMContext):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        data = callback.data
        if data.startswith("pay_crypto_"):
            amount_str = data.replace("pay_crypto_", "")
            if amount_str == "custom":
                min_deposit = int(bot_settings['min_deposit'])
                max_deposit = int(bot_settings['max_deposit'])
                await callback.message.edit_text(
                    f"₿ <b>Введите сумму для пополнения через Crypto Pay:</b>\n\n"
                    f"Минимальная сумма: {min_deposit} ₽\n"
                    f"Максимальная сумма: {max_deposit} ₽\n\n"
                    "Отправьте числовое значение в рублях."
                )
                await state.set_state(AdminStates.waiting_for_deposit_amount)
                await state.update_data(payment_method='crypto')
                return
            else:
                amount = int(amount_str)
                await process_deposit(callback, amount)
    except Exception as e:
        logger.error(f"Error in handle_payment: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


async def process_deposit(callback: types.CallbackQuery, amount: int):
    try:
        user_id = callback.from_user.id
        min_deposit = int(bot_settings['min_deposit'])
        max_deposit = int(bot_settings['max_deposit'])
        if amount < min_deposit or amount > max_deposit:
            await callback.answer(f"⚠️ Сумма должна быть от {min_deposit} до {max_deposit} ₽", show_alert=True)
            return
        usdt_amount = convert_rub_to_usdt(amount)
        usdt_amount_str = str(usdt_amount)
        logger.info(f"Creating invoice: amount={amount} RUB, usdt_amount={usdt_amount_str} USDT")
        try:
            invoice = await crypto_pay.create_invoice(usdt_amount_str, "USDT")
            logger.info(f"Invoice created: invoice_id={invoice.invoice_id}, amount={invoice.amount} {invoice.asset}")
        except Exception as e:
            logger.error(f"CryptoPay API error: {e}")
            await callback.answer("❌ Ошибка подключения к платежной системе. Пожалуйста, попробуйте позже.",
                                  show_alert=True)
            return
        invoice_db_id = db.create_payment_invoice(user_id, amount, 'crypto', invoice.invoice_id)
        logger.info(f"Payment invoice saved to DB: id={invoice_db_id}, user_id={user_id}, amount={amount}")
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=invoice.mini_app_invoice_url)],
            [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_payment_{invoice.invoice_id}")],
            [InlineKeyboardButton(text="🔄 Обновить баланс", callback_data="refresh_balance")]
        ])
        await callback.message.edit_text(
            f"💰 <b>Счет на оплату создан</b>\n\n"
            f"Сумма в рублях: <b>{amount} ₽</b>\n"
            f"Сумма в USDT: <b>{usdt_amount_str} USDT</b>\n"
            f"Курс: 1 USDT ≈ {USDT_RUB_RATE} ₽\n\n"
            f"ID счета: <code>{invoice.invoice_id}</code>\n"
            f"Счет будет активен 15 минут.\n\n"
            f"💡 <i>После оплаты нажмите 'Проверить оплату' для обновления баланса.</i>\n"
            f"Вы также можете нажать 'Обновить баланс' чтобы проверить статус.",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in process_deposit: {e}")
        try:
            await callback.answer("❌ Ошибка создания счета", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_deposit_amount)
async def handle_custom_deposit(message: types.Message, state: FSMContext):
    try:
        user_id = message.from_user.id
        if db.is_user_blocked(user_id):
            await message.answer("❌ Вы заблокированы в этом боте.")
            await state.clear()
            return

        data = await state.get_data()
        payment_method = data.get('payment_method', 'crypto')
        try:
            amount = int(message.text.strip())
            min_deposit = int(bot_settings['min_deposit'])
            max_deposit = int(bot_settings['max_deposit'])
            if amount < min_deposit or amount > max_deposit:
                await message.answer(
                    f"⚠️ Сумма должна быть от {min_deposit} до {max_deposit} ₽\nПожалуйста, введите другую сумму:")
                return
            usdt_amount = convert_rub_to_usdt(amount)
            usdt_amount_str = str(usdt_amount)
            logger.info(f"Creating custom invoice: {amount} RUB -> {usdt_amount_str} USDT")
            try:
                invoice = await crypto_pay.create_invoice(usdt_amount_str, "USDT")
                logger.info(f"Custom invoice created: {invoice.invoice_id}")
            except Exception as e:
                logger.error(f"Error creating custom invoice: {e}")
                await message.answer("❌ Ошибка создания счета. Пожалуйста, попробуйте позже.")
                await state.clear()
                return
            invoice_db_id = db.create_payment_invoice(user_id, amount, 'crypto', invoice.invoice_id)
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Оплатить", url=invoice.mini_app_invoice_url)],
                [InlineKeyboardButton(text="✅ Проверить оплату", callback_data=f"check_payment_{invoice.invoice_id}")],
            ])
            await message.answer(
                f"💰 <b>Счет на оплату создан</b>\n\n"
                f"Сумма в рублях: <b>{amount} ₽</b>\n"
                f"Сумма в USDT: <b>{usdt_amount_str} USDT</b>\n"
                f"Курс: 1 USDT ≈ {USDT_RUB_RATE} ₽\n\n"
                f"ID счета: <code>{invoice.invoice_id}</code>\n"
                f"Счет будет активен 15 минут.\n\n"
                f"💡 <i>После оплаты нажмите 'Проверить оплату' для обновления баланса.</i>",
                reply_markup=keyboard
            )
            await state.clear()
        except ValueError:
            await message.answer("⚠️ Пожалуйста, введите числовое значение (например: 199)")
            return
    except Exception as e:
        logger.error(f"Error in handle_custom_deposit: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.callback_query(F.data.startswith("check_payment_"))
async def check_payment(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        invoice_id = callback.data.replace("check_payment_", "")
        logger.info(f"Checking payment status for invoice: {invoice_id}")
        try:
            invoice = await crypto_pay.get_invoice(invoice_id)
            logger.info(f"Invoice status: {invoice.status}, amount: {invoice.amount} {invoice.asset}")
        except Exception as e:
            logger.error(f"Error checking invoice status: {e}")
            await callback.message.edit_text(
                "❌ <b>Не удалось проверить статус счета</b>\n\n"
                "Пожалуйста, попробуйте позже или обратитесь в поддержку.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Попробовать снова", callback_data=f"check_payment_{invoice_id}")],
                ])
            )
            return
        if invoice.status == "paid":
            await asyncio.sleep(1)
            db_invoice = db.get_invoice_by_crypto_id(invoice_id)
            if db_invoice and db_invoice['status'] == 'completed':
                balance = db.get_user_balance(user_id)
                await callback.message.edit_text(
                    f"✅ <b>Оплата уже была зачислена!</b>\n\n"
                    f"Сумма: <b>{invoice.amount} {invoice.asset}</b>\n"
                    f"Текущий баланс: <b>{balance} ₽</b>\n\n"
                    f"Спасибо за пополнение! 🎉",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Обновить баланс", callback_data="refresh_balance")],
                        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_menu")]
                    ])
                )
                return
            success = db.complete_payment_invoice_safe(invoice_id, 'completed')
            if success:
                balance = db.get_user_balance(user_id)
                await callback.message.edit_text(
                    f"✅ <b>Оплата подтверждена!</b>\n\n"
                    f"Сумма в USDT: <b>{invoice.amount} {invoice.asset}</b>\n"
                    f"Новый баланс: <b>{balance} ₽</b>\n\n"
                    f"Спасибо за пополнение! 🎉",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Обновить баланс", callback_data="refresh_balance")],
                        [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_menu")]
                    ])
                )
            else:
                db_invoice = db.get_invoice_by_crypto_id(invoice_id)
                if db_invoice:
                    amount = db_invoice['amount']
                    await callback.message.edit_text(
                        f"⚠️ <b>Платеж получен, но требуется ручная проверка</b>\n\n"
                        f"ID счета: <code>{invoice_id}</code>\n"
                        f"Сумма: {amount} ₽\n\n"
                        f"Ваш платеж получен, но возникла техническая ошибка при зачислении.\n"
                        f"Пожалуйста, обратитесь в поддержку для ручной проверки.",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="📞 Техподдержка",
                                                  url=f"https://t.me/{bot_settings['support_contact'].replace('@', '')}")],
                            [InlineKeyboardButton(text="🔄 Попробовать снова",
                                                  callback_data=f"check_payment_{invoice_id}")]
                        ])
                    )
                else:
                    await callback.message.edit_text(
                        f"⚠️ <b>Платеж получен, но информация о счете не найдена</b>\n\n"
                        f"ID счета: <code>{invoice_id}</code>\n"
                        f"Сумма: {invoice.amount} {invoice.asset}\n\n"
                        f"Пожалуйста, обратитесь к администратору.",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="📞 Техподдержка",
                                                  url=f"https://t.me/{bot_settings['support_contact'].replace('@', '')}")],
                        ])
                    )
        elif invoice.status == "active":
            await callback.answer("⏳ Ожидание оплаты...", show_alert=True)
            await callback.message.edit_text(
                f"⏳ <b>Ожидание оплаты</b>\n\n"
                f"ID счета: <code>{invoice_id}</code>\n"
                f"Статус: <b>активен</b>\n\n"
                f"Пожалуйста, оплатите счет в течение 15 минут.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💳 Оплатить", url=invoice.mini_app_invoice_url)],
                    [InlineKeyboardButton(text="🔄 Проверить снова", callback_data=f"check_payment_{invoice_id}")],
                ])
            )
        else:
            await callback.message.edit_text(
                "❌ <b>Счет не оплачен или отменен</b>\n\n"
                f"Статус: <b>{invoice.status}</b>\n"
                "Пожалуйста, создайте новый счет для пополнения.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💰 Создать новый счет", callback_data="user_deposit")]
                ])
            )
    except Exception as e:
        logger.error(f"Error in check_payment: {e}")
        try:
            await callback.answer("❌ Ошибка проверки платежа", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "user_history")
async def user_history(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        history = db.get_user_balance_history(user_id, 10)
        if not history:
            text = "📊 <b>История операций</b>\n\nУ вас еще нет операций."
        else:
            text = "📊 <b>История операций</b>\n\n"
            for item in history:
                try:
                    date_obj = datetime.strptime(item['timestamp'], '%Y-%m-%d %H:%M:%S')
                    date_str = date_obj.strftime('%d.%m %H:%M')
                except:
                    date_str = item['timestamp']
                type_icon = "⬆️" if item['type'] == 'deposit' else "⬇️"
                amount_color = "🟢" if item['amount'] > 0 else "🔴"
                text += f"{type_icon} <b>{date_str}</b>\n"
                text += f"{amount_color} <b>{item['amount']:+} ₽</b>\n"
                text += f"<i>{item['description']}</i>\n\n"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="user_history")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="user_balance")]
        ])
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except Exception as e:
            if "message is not modified" in str(e):
                await callback.answer("✅ История уже актуальна", show_alert=True)
            else:
                raise
    except Exception as e:
        logger.error(f"Error in user_history: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "refresh_balance")
async def refresh_balance(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        balance = db.get_user_balance(user_id)
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💰 Пополнить баланс", callback_data="user_deposit")],
            [InlineKeyboardButton(text="📊 История операций", callback_data="user_history")],
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="refresh_balance")]
        ])
        try:
            await callback.message.edit_text(
                f"💰 <b>Ваш баланс:</b> {balance} ₽\n\n"
                "Выберите действия:",
                reply_markup=keyboard
            )
        except Exception as e:
            if "message is not modified" in str(e):
                await callback.answer("✅ Баланс уже актуален", show_alert=True)
            else:
                raise
    except Exception as e:
        logger.error(f"Error in refresh_balance: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@crypto_pay.invoice_paid()
async def handle_invoice_paid(invoice: Invoice):
    try:
        logger.info(f"Invoice paid via webhook: {invoice.invoice_id}, amount: {invoice.amount} {invoice.asset}")
        success = db.complete_payment_invoice_safe(invoice.invoice_id, 'completed')
        if success:
            db_invoice = db.get_invoice_by_crypto_id(invoice.invoice_id)
            if db_invoice:
                user_id = db_invoice['user_id']
                balance = db.get_user_balance(user_id)
                logger.info(f"Payment processed successfully via webhook! User: {user_id}")
                try:
                    await bot.send_message(
                        chat_id=user_id,
                        text=f"✅ <b>Платеж успешно получен!</b>\n\n"
                             f"💰 Сумма в рублях: <b>{db_invoice['amount']} ₽</b>\n"
                             f"💳 Новый баланс: <b>{balance} ₽</b>\n\n"
                             f"Спасибо за пополнение! 🎉\n\n"
                             f"<i>Баланс обновлен автоматически.</i>"
                    )
                    logger.info(f"Webhook notification sent to user {user_id}")
                except Exception as e:
                    logger.error(f"Error sending webhook notification to user {user_id}: {e}")
        else:
            logger.error(f"Failed to complete payment via webhook for invoice: {invoice.invoice_id}")
    except Exception as e:
        logger.error(f"Error in handle_invoice_paid webhook: {e}")


@crypto_pay.invoice_expired()
async def handle_invoice_expired(invoice: Invoice):
    try:
        logger.info(f"Invoice expired: {invoice.invoice_id}")
        db.mark_invoice_as_completed(invoice.invoice_id, 'expired')
    except Exception as e:
        logger.error(f"Error in handle_invoice_expired: {e}")


@dp.message(Command("my_payments"))
async def cmd_my_payments(message: types.Message):
    try:
        user_id = message.from_user.id
        if db.is_user_blocked(user_id):
            await message.answer("❌ Вы заблокированы в этом боте.")
            return

        payments = db.get_user_payments(user_id, 5)
        if not payments:
            await message.answer("📋 <b>Ваши платежи</b>\n\nУ вас еще нет платежей.")
            return
        text = "📋 <b>Ваши последние платежи</b>\n\n"
        for payment in payments:
            status_emoji = "✅" if payment['status'] == 'completed' else "⏳" if payment['status'] == 'pending' else "❌"
            try:
                date_obj = datetime.strptime(payment['created_at'], '%Y-%m-%d %H:%M:%S')
                date_str = date_obj.strftime('%d.%m %H:%M')
            except:
                date_str = payment['created_at']
            text += f"{status_emoji} <b>{date_str}</b>\n"
            text += f"💰 Сумма: {payment['amount']} ₽\n"
            text += f"🆔 ID: <code>{payment['invoice_id'] or 'N/A'}</code>\n"
            text += f"📊 Статус: {payment['status']}\n\n"
        text += "<i>Для проверки статуса платежа используйте кнопку 'Проверить оплату' в меню оплаты.</i>"
        await message.answer(text)
    except Exception as e:
        logger.error(f"Error in cmd_my_payments: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")


@dp.callback_query(F.data == "my_payments_user")
async def my_payments_user(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        payments = db.get_user_payments(user_id, 5)
        if not payments:
            await callback.message.edit_text(
                "📋 <b>Ваши платежи</b>\n\nУ вас еще нет платежей.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
                ])
            )
            return
        text = "📋 <b>Ваши последние платежи</b>\n\n"
        for payment in payments:
            status_emoji = "✅" if payment['status'] == 'completed' else "⏳" if payment['status'] == 'pending' else "❌"
            try:
                date_obj = datetime.strptime(payment['created_at'], '%Y-%m-%d %H:%M:%S')
                date_str = date_obj.strftime('%d.%m %H:%M')
            except:
                date_str = payment['created_at']
            text += f"{status_emoji} <b>{date_str}</b>\n"
            text += f"💰 Сумма: {payment['amount']} ₽\n"
            text += f"🆔 ID: <code>{payment['invoice_id'] or 'N/A'}</code>\n"
            text += f"📊 Статус: {payment['status']}\n\n"
        text += "<i>Для проверки статуса платежа используйте кнопку 'Проверить оплату' в меню оплаты.</i>"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="my_payments_user")],
            [InlineKeyboardButton(text="💰 Пополнить баланс", callback_data="user_deposit")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in my_payments_user: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "my_orders")
async def my_orders(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        orders = db.get_user_orders(user_id, 5)
        if not orders:
            await callback.message.edit_text(
                "📦 <b>Мои заказы</b>\n\n"
                "У вас пока нет заказов.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
                ])
            )
            return
        text = "📦 <b>Мои заказы</b>\n\n"
        for order in orders:
            status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚"
            created_at = datetime.strptime(order['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y')
            text += f"📦 <b>Заказ #{order['id']}</b>\n"
            text += f"🛍️ Товар: {order['product_name']}\n"
            text += f"📏 Размер: {order['size']}\n"
            text += f"📅 Дата: {created_at}\n"
            text += f"📊 Статус: {status_emoji} {order['status']}\n\n"
        if len(orders) > 5:
            text += f"<i>Показаны последние 5 из {len(orders)} заказов</i>\n\n"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="my_orders")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="back_to_menu")]
        ])
        try:
            await callback.message.edit_text(text, reply_markup=keyboard)
        except Exception as e:
            if "message is not modified" in str(e):
                await callback.answer("✅ Список заказов уже актуален", show_alert=True)
            else:
                raise
    except Exception as e:
        logger.error(f"Error in my_orders: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "help")
async def show_help(callback: types.CallbackQuery):
    try:
        user_id = callback.from_user.id
        if db.is_user_blocked(user_id):
            await callback.answer("❌ Вы заблокированы в этом боте.", show_alert=True)
            return

        support_contact = bot_settings['support_contact']
        text = f"""
❓ <b>Помощь</b>
<b>Как пополнить баланс:</b>
1. Нажмите "Баланс"
2. Выберите "Пополнить баланс"
3. Выберите сумму и способ оплаты (Crypto Pay)
4. Оплатите счет
5. Нажмите "Проверить оплату"
<b>Доступные способы оплаты:</b>
• ₿ Crypto Pay (криптовалюта)
<b>Конвертация валют (Crypto Pay):</b>
• Курс: 1 USDT ≈ {USDT_RUB_RATE} ₽
• Сумма автоматически конвертируется
• Например: 199 ₽ → 2.49 USDT
<b>Если платеж не зачисляется:</b>
1. Убедитесь что оплата прошла успешно
2. Нажмите "Проверить оплату" 
3. Если проблема не решилась, обратитесь в поддержку
<b>Техническая поддержка:</b>
Если у вас возникли проблемы, обратитесь к администратору: {support_contact}
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_menu")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in show_help: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_panel")
async def admin_panel_callback(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа к админ-панели.", show_alert=True)
        return
    try:
        text = """
👑 <b>Панель администратора</b>
Выберите раздел для управления:
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📊 Статистика бота", callback_data="admin_stats")],
            [InlineKeyboardButton(text="👥 Управление пользователями", callback_data="admin_users")],
            [InlineKeyboardButton(text="📦 Управление заказами", callback_data="admin_orders")],
            [InlineKeyboardButton(text="🎰 Управление win-кодами", callback_data="admin_win_codes")],
            [InlineKeyboardButton(text="🎡 Статистика рулетки", callback_data="admin_wheel_stats")],
            [InlineKeyboardButton(text="⚙️ Настройки бота", callback_data="admin_settings")],
            [InlineKeyboardButton(text="📢 Рассылка сообщений", callback_data="admin_broadcast")],
            [InlineKeyboardButton(text="🏠 В главное меню", callback_data="back_to_menu")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_panel_callback: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_stats")
async def admin_stats(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        stats = db.get_bot_statistics()
        text = f"""
📊 <b>Статистика бота</b>
<b>Основные показатели:</b>
👥 Всего пользователей: <b>{stats['total_users']}</b>
🆕 Новых за 24ч: <b>{stats['new_users_24h']}</b>
💰 Общая сумма балансов: <b>{stats['total_balance']} ₽</b>
💳 Всего пополнений: <b>{stats['total_deposits']} ₽</b>
✅ Успешных платежей: <b>{stats['successful_payments']}</b>
📦 Всего заказов: <b>{stats['total_orders']}</b>
🚫 Заблокированных пользователей: <b>{stats['blocked_users']}</b>
<b>Заказы по статусам:</b>
"""
        for status, count in stats.get('orders_by_status', {}).items():
            text += f"  • {status}: <b>{count}</b>\n"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_stats")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_stats: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_users")
async def admin_users(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        text = """
👥 <b>Управление пользователями</b>
Выберите действие:
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📋 Список пользователей", callback_data="admin_users_list")],
            [InlineKeyboardButton(text="🔍 Поиск пользователя", callback_data="admin_users_search")],
            [InlineKeyboardButton(text="💰 Изменить баланс", callback_data="admin_users_balance")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_users: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_users_list")
async def admin_users_list(callback: types.CallbackQuery):
    try:
        await admin_users_list_page(callback, 0)
    except Exception as e:
        logger.error(f"Error in admin_users_list: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


async def admin_users_list_page(callback: types.CallbackQuery, page: int = 0):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        limit = 10
        users = db.get_all_users(limit, page * limit)
        total_users = db.get_total_users_count()
        total_pages = (total_users + limit - 1) // limit

        text = f"👥 <b>Список пользователей</b>\n"
        text += f"Страница {page + 1}/{total_pages or 1}\n"
        text += f"Всего пользователей: {total_users}\n\n"
        text += "Выберите пользователя для управления:"

        keyboard_buttons = []

        for user in users:
            username_display = f"@{user['username']}" if user['username'] else "Без username"
            status_emoji = "🚫" if user['is_blocked'] else "✅"
            button_text = f"{status_emoji} {user['user_id']} - {username_display}"
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"admin_user_view_{user['user_id']}"
                )
            ])

        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_users_list_{page - 1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages or 1}", callback_data="noop"))
        if page < total_pages - 1 and total_pages > 1:
            nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"admin_users_list_{page + 1}"))

        if nav_buttons:
            keyboard_buttons.append(nav_buttons)

        keyboard_buttons.append([
            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users")
        ])

        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_users_list_page: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_users_list_"))
async def admin_users_list_page_callback(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        page = int(callback.data.replace("admin_users_list_", ""))
        await admin_users_list_page(callback, page)
    except Exception as e:
        logger.error(f"Error in admin_users_list_page_callback: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_users_search")
async def admin_users_search_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        await callback.message.edit_text(
            "🔍 <b>Поиск пользователя</b>\n\n"
            "Введите ID пользователя, username или имя для поиска:"
        )
        await state.set_state(AdminStates.waiting_for_user_search)
        await state.update_data(action="user_search")
    except Exception as e:
        logger.error(f"Error in admin_users_search_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_user_search)
async def admin_users_search_process(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        data = await state.get_data()
        action = data.get('action', 'user_search')
        if action == "user_search":
            search_term = message.text.strip()
            users = db.search_users(search_term)
            if not users:
                await message.answer(
                    "❌ Пользователи не найдены.\n\n"
                    "Попробуйте снова:",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users")]
                    ])
                )
                return

            text = f"🔍 <b>Результаты поиска:</b> '{search_term}'\n\n"
            text += "Выберите пользователя для управления:"

            keyboard_buttons = []
            for user in users[:10]:
                username_display = f"@{user['username']}" if user['username'] else "Без username"
                status_emoji = "🚫" if user['is_blocked'] else "✅"
                button_text = f"{status_emoji} {user['user_id']} - {username_display}"
                keyboard_buttons.append([
                    InlineKeyboardButton(
                        text=button_text,
                        callback_data=f"admin_user_view_{user['user_id']}"
                    )
                ])

            keyboard_buttons.append([
                InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users")
            ])

            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
            await message.answer(text, reply_markup=keyboard)
        await state.clear()
    except Exception as e:
        logger.error(f"Error in admin_users_search_process: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.callback_query(F.data.startswith("admin_user_view_"))
async def admin_user_view(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_view_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        balance = db.get_user_balance(user_id)
        payments = db.get_user_payments(user_id, 3)
        orders = db.get_user_orders(user_id, 3)

        text = f"""
👤 <b>Управление пользователем</b>

<b>Основная информация:</b>
🆔 ID: <b>{user['user_id']}</b>
👤 Имя: <b>{user['first_name']} {user['last_name']}</b>
📱 Username: @{user['username'] if user['username'] else 'Нет'}
💰 Баланс: <b>{balance} ₽</b>
📅 Регистрация: <b>{user['created_at']}</b>
🚫 Статус: {'Заблокирован' if user['is_blocked'] else 'Активен'}

<b>Последние платежи:</b>
"""
        if payments:
            for payment in payments:
                status_emoji = "✅" if payment['status'] == 'completed' else "⏳" if payment[
                                                                                       'status'] == 'pending' else "❌"
                text += f"\n{status_emoji} {payment['created_at'][:16]} - {payment['amount']} ₽"
        else:
            text += "\nНет платежей"

        text += "\n\n<b>Последние заказы:</b>"
        if orders:
            for order in orders:
                status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚"
                text += f"\n{status_emoji} Заказ #{order['id']} - {order['product_name'][:20]}..."
        else:
            text += "\nНет заказов"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 Изменить баланс", callback_data=f"admin_user_balance_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="🚫 Заблокировать", callback_data=f"admin_user_block_{user_id}") if not user[
                    'is_blocked'] else
                InlineKeyboardButton(text="✅ Разблокировать", callback_data=f"admin_user_unblock_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="📊 История платежей", callback_data=f"admin_user_payments_{user_id}"),
                InlineKeyboardButton(text="📦 Заказы", callback_data=f"admin_user_orders_{user_id}")
            ],
            [
                InlineKeyboardButton(text="📋 История операций", callback_data=f"admin_user_history_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users_list_0")
            ]
        ])

        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_user_view: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_user_block_"))
async def admin_user_block_confirm(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_block_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        await callback.message.edit_text(
            f"🚫 <b>Блокировка пользователя</b>\n\n"
            f"Пользователь: {user['first_name']} {user['last_name']}\n"
            f"ID: {user_id}\n\n"
            f"Введите причину блокировки:"
        )
        await state.update_data(user_id=user_id)
        await state.set_state(AdminStates.waiting_for_description)
        await state.update_data(action="block_user")
    except Exception as e:
        logger.error(f"Error in admin_user_block_confirm: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_user_unblock_"))
async def admin_user_unblock(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_unblock_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        success = db.unblock_user(user_id)
        if success:
            await callback.answer(f"✅ Пользователь {user_id} разблокирован", show_alert=True)
            try:
                await bot.send_message(
                    chat_id=user_id,
                    text="✅ <b>Ваша блокировка снята</b>\n\nВы снова можете пользоваться ботом."
                )
            except:
                pass
            await admin_user_view(callback)
        else:
            await callback.answer("❌ Ошибка при разблокировке пользователя", show_alert=True)
    except Exception as e:
        logger.error(f"Error in admin_user_unblock: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_user_balance_"))
async def admin_user_balance_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_balance_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        # Сначала очищаем предыдущее состояние
        await state.clear()

        # Сохраняем данные в состояние
        await state.update_data(
            user_id=user_id,
            action="change_balance"
        )

        await callback.message.edit_text(
            f"💰 <b>Изменение баланса пользователя</b>\n\n"
            f"👤 Пользователь: {user['first_name']} {user['last_name']}\n"
            f"💰 Текущий баланс: {db.get_user_balance(user_id)} ₽\n\n"
            "Введите сумму для изменения баланса (положительная - пополнение, отрицательная - списание):"
        )
        await state.set_state(AdminStates.waiting_for_amount)
    except Exception as e:
        logger.error(f"Error in admin_user_balance_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_amount)
async def admin_users_balance_get_amount(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        # Проверяем, есть ли данные состояния
        data = await state.get_data()
        if 'user_id' not in data:
            await message.answer("❌ Сессия истекла. Начните заново.")
            await state.clear()
            return

        try:
            amount = int(message.text.strip())
        except ValueError:
            await message.answer("❌ Неверный формат суммы. Введите числовое значение:")
            return

        user_id = data['user_id']
        user = db.get_user_by_id(user_id)

        if not user:
            await message.answer("❌ Пользователь не найден.")
            await state.clear()
            return

        # Обновляем состояние с суммой
        await state.update_data(amount=amount)

        await message.answer(
            f"👤 Пользователь: {user['first_name']} {user['last_name']}\n"
            f"💰 Сумма изменения: {amount:+} ₽\n"
            f"💰 Новый баланс: {db.get_user_balance(user_id) + amount} ₽\n\n"
            "Введите описание операции:"
        )
        await state.set_state(AdminStates.waiting_for_description)
    except Exception as e:
        logger.error(f"Error in admin_users_balance_get_amount: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.message(AdminStates.waiting_for_description)
async def admin_users_balance_get_description(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        description = message.text.strip()
        data = await state.get_data()

        # Проверяем наличие всех необходимых данных
        if 'user_id' not in data or 'amount' not in data:
            await message.answer("❌ Данные сессии утеряны. Начните заново.")
            await state.clear()
            return

        user_id = data['user_id']
        amount = data['amount']
        action = data.get('action', '')

        if action == 'change_balance':
            user = db.get_user_by_id(user_id)
            if not user:
                await message.answer(f"❌ Пользователь с ID {user_id} не найден.")
                await state.clear()
                return

            # Логируем перед попыткой изменения
            logger.info(f"Attempting to update balance for user {user_id}: amount={amount}, description={description}")

            success = db.update_user_balance_with_retry(
                user_id,
                amount,
                f"Корректировка администратором: {description}",
                admin_id=message.from_user.id
            )

            if success:
                new_balance = db.get_user_balance(user_id)
                await message.answer(
                    f"✅ <b>Баланс успешно обновлен!</b>\n\n"
                    f"👤 Пользователь: {user['first_name']} {user['last_name']}\n"
                    f"💰 Изменение: {amount:+} ₽\n"
                    f"💰 Новый баланс: {new_balance} ₽\n"
                    f"📝 Описание: {description}"
                )
                logger.info(f"Balance updated successfully for user {user_id}: new_balance={new_balance}")

                # Уведомляем пользователя
                try:
                    await bot.send_message(
                        chat_id=user_id,
                        text=f"💰 <b>Ваш баланс был изменен администратором</b>\n\n"
                             f"Сумма изменения: {amount:+} ₽\n"
                             f"Новый баланс: {new_balance} ₽\n"
                             f"Причина: {description}"
                    )
                except Exception as e:
                    logger.error(f"Error notifying user {user_id}: {e}")

                # Возвращаемся к просмотру пользователя
                try:
                    await admin_user_view_after_balance_change(message.from_user.id, user_id)
                except:
                    pass
            else:
                await message.answer(
                    "❌ Ошибка при обновлении баланса. Возможно, недостаточно средств на счете или пользователь заблокирован."
                )
                logger.error(f"Failed to update balance for user {user_id}")

        # Очищаем состояние в любом случае
        await state.clear()

    except Exception as e:
        logger.error(f"Error in admin_users_balance_get_description: {e}", exc_info=True)
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


async def admin_user_view_after_balance_change(admin_id: int, user_id: int):
    """Возвращает к просмотру пользователя после изменения баланса"""
    try:
        user = db.get_user_by_id(user_id)
        if not user:
            return

        balance = db.get_user_balance(user_id)
        payments = db.get_user_payments(user_id, 3)
        orders = db.get_user_orders(user_id, 3)

        text = f"""
👤 <b>Управление пользователем</b>

<b>Основная информация:</b>
🆔 ID: <b>{user['user_id']}</b>
👤 Имя: <b>{user['first_name']} {user['last_name']}</b>
📱 Username: @{user['username'] if user['username'] else 'Нет'}
💰 Баланс: <b>{balance} ₽</b>
📅 Регистрация: <b>{user['created_at']}</b>
🚫 Статус: {'Заблокирован' if user['is_blocked'] else 'Активен'}

<b>Последние платежи:</b>
"""
        if payments:
            for payment in payments:
                status_emoji = "✅" if payment['status'] == 'completed' else "⏳" if payment[
                                                                                       'status'] == 'pending' else "❌"
                text += f"\n{status_emoji} {payment['created_at'][:16]} - {payment['amount']} ₽"
        else:
            text += "\nНет платежей"

        text += "\n\n<b>Последние заказы:</b>"
        if orders:
            for order in orders:
                status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚"
                text += f"\n{status_emoji} Заказ #{order['id']} - {order['product_name'][:20]}..."
        else:
            text += "\nНет заказов"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="💰 Изменить баланс", callback_data=f"admin_user_balance_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="🚫 Заблокировать", callback_data=f"admin_user_block_{user_id}") if not user[
                    'is_blocked'] else
                InlineKeyboardButton(text="✅ Разблокировать", callback_data=f"admin_user_unblock_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="📊 История платежей", callback_data=f"admin_user_payments_{user_id}"),
                InlineKeyboardButton(text="📦 Заказы", callback_data=f"admin_user_orders_{user_id}")
            ],
            [
                InlineKeyboardButton(text="📋 История операций", callback_data=f"admin_user_history_{user_id}"),
            ],
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data="admin_users_list_0")
            ]
        ])

        await bot.send_message(
            chat_id=admin_id,
            text=text,
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in admin_user_view_after_balance_change: {e}")


@dp.callback_query(F.data.startswith("admin_user_payments_"))
async def admin_user_payments(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_payments_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        payments = db.get_user_payments(user_id, 10)
        if not payments:
            text = f"📋 <b>Платежи пользователя {user_id}</b>\n\nУ пользователя еще нет платежей."
        else:
            text = f"📋 <b>Платежи пользователя {user_id}</b>\n\n"
            for payment in payments:
                status_emoji = "✅" if payment['status'] == 'completed' else "⏳" if payment[
                                                                                       'status'] == 'pending' else "❌"
                try:
                    date_obj = datetime.strptime(payment['created_at'], '%Y-%m-%d %H:%M:%S')
                    date_str = date_obj.strftime('%d.%m %H:%M')
                except:
                    date_str = payment['created_at']
                text += f"{status_emoji} <b>{date_str}</b>\n"
                text += f"💰 Сумма: {payment['amount']} ₽\n"
                text += f"🆔 ID: <code>{payment['invoice_id'] or 'N/A'}</code>\n"
                text += f"📊 Статус: {payment['status']}\n\n"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_user_view_{user_id}")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_user_payments: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_user_orders_"))
async def admin_user_orders(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_orders_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        orders = db.get_user_orders(user_id, 10)
        if not orders:
            text = f"📦 <b>Заказы пользователя {user_id}</b>\n\nУ пользователя еще нет заказов."
        else:
            text = f"📦 <b>Заказы пользователя {user_id}</b>\n\n"
            for order in orders:
                status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚"
                created_at = datetime.strptime(order['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y')
                text += f"📦 <b>Заказ #{order['id']}</b>\n"
                text += f"🛍️ Товар: {order['product_name']}\n"
                text += f"📏 Размер: {order['size']}\n"
                text += f"📅 Дата: {created_at}\n"
                text += f"📊 Статус: {status_emoji} {order['status']}\n\n"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_user_view_{user_id}")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_user_orders: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_user_history_"))
async def admin_user_history(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        user_id = int(callback.data.replace("admin_user_history_", ""))
        user = db.get_user_by_id(user_id)
        if not user:
            await callback.answer("❌ Пользователь не найден.", show_alert=True)
            return

        history = db.get_user_balance_history(user_id, 10)
        if not history:
            text = f"📊 <b>История операций пользователя {user_id}</b>\n\nУ пользователя еще нет операций."
        else:
            text = f"📊 <b>История операций пользователя {user_id}</b>\n\n"
            for item in history:
                try:
                    date_obj = datetime.strptime(item['timestamp'], '%Y-%m-%d %H:%M:%S')
                    date_str = date_obj.strftime('%d.%m %H:%M')
                except:
                    date_str = item['timestamp']
                type_icon = "⬆️" if item['type'] == 'deposit' else "⬇️"
                amount_color = "🟢" if item['amount'] > 0 else "🔴"
                text += f"{type_icon} <b>{date_str}</b>\n"
                text += f"{amount_color} <b>{item['amount']:+} ₽</b>\n"
                text += f"<i>{item['description']}</i>\n\n"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_user_view_{user_id}")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_user_history: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_orders")
async def admin_orders(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        text = """
📦 <b>Управление заказами</b>
Выберите действие:
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📋 Список заказов", callback_data="admin_orders_list")],
            [InlineKeyboardButton(text="🔍 Поиск заказа", callback_data="admin_order_search")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_orders: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_orders_list")
async def admin_orders_list(callback: types.CallbackQuery):
    try:
        await admin_orders_list_page(callback, 0)
    except Exception as e:
        logger.error(f"Error in admin_orders_list: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


async def admin_orders_list_page(callback: types.CallbackQuery, page: int = 0):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        limit = 10
        orders = db.get_all_orders(limit, page * limit)
        total_orders = len(db.get_all_orders(1000, 0))

        text = f"📦 <b>Список заказов</b>\n"
        text += f"Страница {page + 1}\n"
        text += "Выберите заказ для управления:"

        keyboard_buttons = []

        for order in orders:
            status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚" if order[
                                                                                                                      'status'] == 'shipping' else "❌"
            created_at = datetime.strptime(order['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m')
            button_text = f"📦 #{order['id']} - {order['product_name'][:15]}... {status_emoji}"
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"order_view_{order['id']}"
                )
            ])

        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_orders_list_{page - 1}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page + 1}", callback_data="noop"))
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"admin_orders_list_{page + 1}"))

        if nav_buttons:
            keyboard_buttons.append(nav_buttons)

        keyboard_buttons.append([
            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_orders")
        ])

        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_orders_list_page: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_orders_list_"))
async def admin_orders_list_page_callback(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        page = int(callback.data.replace("admin_orders_list_", ""))
        await admin_orders_list_page(callback, page)
    except Exception as e:
        logger.error(f"Error in admin_orders_list_page_callback: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_order_search")
async def admin_order_search_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        await callback.message.edit_text(
            "🔍 <b>Поиск заказа</b>\n\n"
            "Введите ID заказа для поиска:"
        )
        await state.set_state(AdminStates.waiting_for_user_search)
        await state.update_data(action="order_search")
    except Exception as e:
        logger.error(f"Error in admin_order_search_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_user_search)
async def admin_order_search_process(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        data = await state.get_data()
        action = data.get('action', 'order_search')
        if action == "order_search":
            try:
                order_id = int(message.text.strip())
                order = db.get_order_by_id(order_id)
                if order:
                    await show_order_details(message, order)
                else:
                    await message.answer(
                        f"❌ Заказ #{order_id} не найден.\n\n"
                        "Попробуйте снова:",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_orders")]
                        ])
                    )
            except ValueError:
                await message.answer(
                    "❌ Неверный формат ID заказа.\n\n"
                    "Введите числовое значение:",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_orders")]
                    ])
                )
                return
        await state.clear()
    except Exception as e:
        logger.error(f"Error in admin_order_search_process: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


async def show_order_details(message: types.Message, order: dict):
    try:
        status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚" if order[
                                                                                                                  'status'] == 'shipping' else "❌"
        created_at = datetime.strptime(order['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M')
        text = f"""
📦 <b>Управление заказом #{order['id']}</b>

<b>Основная информация:</b>
🆔 ID заказа: <b>{order['id']}</b>
👤 ID пользователя: <b>{order['user_id']}</b>
🛍️ Товар: <b>{order['product_name']}</b>
📏 Размер: <b>{order['size']}</b>
💰 Метод оплаты: <b>{order['payment_method']}</b>
📊 Статус: {status_emoji} <b>{order['status']}</b>
📅 Дата создания: <b>{created_at}</b>
🎟️ Win-код: <b>{order['win_code'] if order['win_code'] else 'Не использован'}</b>

<b>Данные покупателя:</b>
👤 ФИО: <b>{order['full_name']}</b>
📧 Email: <b>{order['email']}</b>
📱 Телефон: <b>{order['phone']}</b>
🏠 Адрес: <b>{order['address']}</b>
📱 Telegram: <b>{order['telegram_username'] if order['telegram_username'] else 'Не указан'}</b>
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Изменить статус", callback_data=f"order_change_status_menu_{order['id']}"),
                InlineKeyboardButton(text="🗑️ Удалить", callback_data=f"order_confirm_delete_{order['id']}")
            ],
            [
                InlineKeyboardButton(text="📋 Информация", callback_data=f"order_view_{order['id']}"),
            ],
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data="admin_orders_list_0")
            ]
        ])
        await message.answer(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in show_order_details: {e}")
        await message.answer("❌ Ошибка при отображении информации о заказе.")


@dp.callback_query(F.data.startswith("order_view_"))
async def order_view(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        order_id = int(callback.data.replace("order_view_", ""))
        order = db.get_order_by_id(order_id)
        if not order:
            await callback.answer("❌ Заказ не найден.", show_alert=True)
            return
        await show_order_details_callback(callback, order)
    except Exception as e:
        logger.error(f"Error in order_view: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


async def show_order_details_callback(callback: types.CallbackQuery, order: dict):
    try:
        status_emoji = "🆕" if order['status'] == 'new' else "✅" if order['status'] == 'completed' else "🚚" if order[
                                                                                                                  'status'] == 'shipping' else "❌"
        created_at = datetime.strptime(order['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M')
        text = f"""
📦 <b>Детальная информация о заказе #{order['id']}</b>

<b>Основная информация:</b>
🆔 ID заказа: <b>{order['id']}</b>
👤 ID пользователя: <b>{order['user_id']}</b>
🛍️ Товар: <b>{order['product_name']}</b>
📏 Размер: <b>{order['size']}</b>
💰 Метод оплаты: <b>{order['payment_method']}</b>
📊 Статус: {status_emoji} <b>{order['status']}</b>
📅 Дата создания: <b>{created_at}</b>
🎟️ Win-код: <b>{order['win_code'] if order['win_code'] else 'Не использован'}</b>

<b>Данные покупателя:</b>
👤 ФИО: <b>{order['full_name']}</b>
📧 Email: <b>{order['email']}</b>
📱 Телефон: <b>{order['phone']}</b>
🏠 Адрес: <b>{order['address']}</b>
📱 Telegram: <b>{order['telegram_username'] if order['telegram_username'] else 'Не указан'}</b>
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_orders_list_0")
            ]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in show_order_details_callback: {e}")
        try:
            await callback.answer("❌ Ошибка при отображении информации.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("order_change_status_menu_"))
async def order_change_status_menu(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        order_id = int(callback.data.replace("order_change_status_menu_", ""))
        order = db.get_order_by_id(order_id)
        if not order:
            await callback.answer("❌ Заказ не найден.", show_alert=True)
            return

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🆕 Новый", callback_data=f"order_change_status_{order_id}_new"),
                InlineKeyboardButton(text="🚚 Отправлен", callback_data=f"order_change_status_{order_id}_shipping")
            ],
            [
                InlineKeyboardButton(text="✅ Выполнен", callback_data=f"order_change_status_{order_id}_completed"),
                InlineKeyboardButton(text="❌ Отменен", callback_data=f"order_change_status_{order_id}_cancelled")
            ],
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data=f"admin_orders_list_0")
            ]
        ])

        await callback.message.edit_text(
            f"📊 <b>Изменение статуса заказа #{order_id}</b>\n\n"
            f"Текущий статус: {order['status']}\n\n"
            f"Выберите новый статус:",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in order_change_status_menu: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("order_change_status_"))
async def order_change_status(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        parts = callback.data.replace("order_change_status_", "").split("_")
        order_id = int(parts[0])
        status = parts[1]

        success = db.update_order_status(order_id, status)
        if success:
            await callback.answer(f"✅ Статус заказа #{order_id} изменен на '{status}'", show_alert=True)
            order = db.get_order_by_id(order_id)
            if order:
                await show_order_details_callback(callback, order)
        else:
            await callback.answer("❌ Ошибка при изменении статуса", show_alert=True)
    except Exception as e:
        logger.error(f"Error in order_change_status: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("order_confirm_delete_"))
async def order_confirm_delete(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        order_id = int(callback.data.replace("order_confirm_delete_", ""))
        order = db.get_order_by_id(order_id)
        if not order:
            await callback.answer("❌ Заказ не найден.", show_alert=True)
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"order_delete_{order_id}"),
                InlineKeyboardButton(text="❌ Нет, отмена", callback_data=f"admin_orders_list_0")
            ]
        ])
        await callback.message.edit_text(
            f"🗑️ <b>Подтверждение удаления заказа #{order_id}</b>\n\n"
            f"Вы уверены, что хотите удалить этот заказ?\n\n"
            f"<b>Информация о заказе:</b>\n"
            f"Товар: {order['product_name']}\n"
            f"Пользователь: {order['user_id']}\n"
            f"Статус: {order['status']}\n"
            f"Дата: {order['created_at'][:16]}\n\n"
            f"<i>Это действие нельзя отменить!</i>",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in order_confirm_delete: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("order_delete_"))
async def order_delete(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        order_id = int(callback.data.replace("order_delete_", ""))
        deleted_order = db.delete_order(order_id)
        if deleted_order:
            await callback.message.edit_text(
                f"✅ <b>Заказ успешно удален</b>\n\n"
                f"ID заказа: {order_id}\n"
                f"Товар: {deleted_order['product_name']}\n"
                f"Пользователь: {deleted_order['user_id']}\n"
                f"Дата: {deleted_order['created_at'][:16]}\n\n"
                f"Заказ удален из базы данных.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ К списку заказов", callback_data="admin_orders_list_0")]
                ])
            )
        else:
            await callback.answer("❌ Ошибка при удалении заказа", show_alert=True)
    except Exception as e:
        logger.error(f"Error in order_delete: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_win_codes")
async def admin_win_codes(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        text = """
🎰 <b>Управление win-кодами</b>
Выберите действие:
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📋 Список win-кодов", callback_data="admin_win_codes_list")],
            [InlineKeyboardButton(text="📊 Статистика win-кодов", callback_data="admin_win_codes_stats")],
            [InlineKeyboardButton(text="➕ Создать win-код", callback_data="admin_win_codes_create")],
            [InlineKeyboardButton(text="🔍 Поиск win-кода", callback_data="admin_win_code_search")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_win_codes: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_win_codes_list")
async def admin_win_codes_list(callback: types.CallbackQuery, page: int = 0, status_filter: str = None):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        limit = 10
        win_codes = db.get_win_codes(limit, page * limit, status=status_filter)

        filter_text = ""
        if status_filter:
            filter_text = f" (фильтр: {status_filter})"

        text = f"📋 <b>Список win-кодов</b>{filter_text}\n"
        text += f"Страница {page + 1}\n"
        text += "Выберите код для управления:"

        keyboard_buttons = []

        filter_buttons = [
            InlineKeyboardButton(text="📋 Все", callback_data="admin_win_codes_list_0_all"),
            InlineKeyboardButton(text="🔄 Активные", callback_data="admin_win_codes_list_0_active"),
            InlineKeyboardButton(text="✅ Использованные", callback_data="admin_win_codes_list_0_used")
        ]
        keyboard_buttons.append(filter_buttons)

        for code in win_codes:
            status_emoji = "✅" if code['status'] == 'used' else "🔄" if code['status'] == 'active' else "❌"
            button_text = f"🎟️ {code['code'][:8]}... {status_emoji}"
            keyboard_buttons.append([
                InlineKeyboardButton(
                    text=button_text,
                    callback_data=f"win_code_view_{code['id']}"
                )
            ])

        nav_buttons = []
        if page > 0:
            nav_buttons.append(InlineKeyboardButton(text="◀️ Назад",
                                                    callback_data=f"admin_win_codes_list_{page - 1}_{status_filter or 'all'}"))
        nav_buttons.append(InlineKeyboardButton(text=f"{page + 1}",
                                                callback_data="noop"))
        if page < 100:
            nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️",
                                                    callback_data=f"admin_win_codes_list_{page + 1}_{status_filter or 'all'}"))
        if nav_buttons:
            keyboard_buttons.append(nav_buttons)

        keyboard_buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_win_codes")])

        keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_win_codes_list: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_win_codes_list_"))
async def admin_win_codes_list_page(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        parts = callback.data.replace("admin_win_codes_list_", "").split("_")
        page = int(parts[0])
        status_filter = parts[1] if len(parts) > 1 else None
        if status_filter == 'all':
            status_filter = None
        await admin_win_codes_list(callback, page, status_filter)
    except Exception as e:
        logger.error(f"Error in admin_win_codes_list_page: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("win_code_view_"))
async def win_code_view(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        code_id = int(callback.data.replace("win_code_view_", ""))
        win_code = db.get_win_code_by_id(code_id)
        if not win_code:
            await callback.answer("❌ Win-код не найден.", show_alert=True)
            return
        await show_win_code_details(callback, win_code)
    except Exception as e:
        logger.error(f"Error in win_code_view: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


async def show_win_code_details(callback: types.CallbackQuery, win_code: dict):
    try:
        status_emoji = "✅" if win_code['status'] == 'used' else "🔄" if win_code['status'] == 'active' else "❌"
        created_at = datetime.strptime(win_code['created_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M')
        used_at = datetime.strptime(win_code['used_at'], '%Y-%m-%d %H:%M:%S').strftime('%d.%m.%Y %H:%M') if win_code[
            'used_at'] else 'Не использован'
        text = f"""
🎟️ <b>Управление win-кодом</b>

<b>Основная информация:</b>
🎟️ Код: <code>{win_code['code']}</code>
🆔 ID кода: <b>{win_code['id']}</b>
👤 ID пользователя: <b>{win_code['user_id'] if win_code['user_id'] else 'Универсальный'}</b>
🛍️ Товар: <b>{win_code['product_name']}</b>
💰 Цена: <b>{win_code['product_price']} ₽</b>
📊 Статус: {status_emoji} <b>{win_code['status']}</b>
📅 Создан: <b>{created_at}</b>
⏰ Использован: <b>{used_at}</b>
📦 ID заказа: <b>{win_code['used_in_order'] if win_code['used_in_order'] else 'Не использован'}</b>
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="🗑️ Удалить код", callback_data=f"win_code_confirm_delete_{win_code['id']}"),
            ],
            [
                InlineKeyboardButton(text="◀️ Назад", callback_data="admin_win_codes_list_0_all")
            ]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in show_win_code_details: {e}")
        try:
            await callback.answer("❌ Ошибка при отображении информации.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("win_code_confirm_delete_"))
async def win_code_confirm_delete(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        code_id = int(callback.data.replace("win_code_confirm_delete_", ""))
        win_code = db.get_win_code_by_id(code_id)
        if not win_code:
            await callback.answer("❌ Win-код не найден.", show_alert=True)
            return
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Да, удалить", callback_data=f"win_code_delete_{code_id}"),
                InlineKeyboardButton(text="❌ Нет, отмена", callback_data=f"win_code_view_{code_id}")
            ]
        ])
        await callback.message.edit_text(
            f"🗑️ <b>Подтверждение удаления win-кода</b>\n\n"
            f"Вы уверены, что хотите удалить этот win-код?\n\n"
            f"<b>Информация о коде:</b>\n"
            f"Код: <code>{win_code['code']}</code>\n"
            f"Товар: {win_code['product_name']}\n"
            f"Цена: {win_code['product_price']} ₽\n"
            f"Статус: {win_code['status']}\n"
            f"Пользователь: {win_code['user_id'] if win_code['user_id'] else 'Универсальный'}\n\n"
            f"<i>Это действие нельзя отменить!</i>",
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Error in win_code_confirm_delete: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("win_code_delete_"))
async def win_code_delete(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        code_id = int(callback.data.replace("win_code_delete_", ""))
        deleted_code = db.delete_win_code(code_id)
        if deleted_code:
            await callback.message.edit_text(
                f"✅ <b>Win-код успешно удален</b>\n\n"
                f"ID кода: {code_id}\n"
                f"Код: <code>{deleted_code['code']}</code>\n"
                f"Товар: {deleted_code['product_name']}\n"
                f"Цена: {deleted_code['product_price']} ₽\n"
                f"Статус: {deleted_code['status']}\n\n"
                f"Код удален из базы данных.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="◀️ К списку кодов", callback_data="admin_win_codes_list_0_all")]
                ])
            )
        else:
            await callback.answer("❌ Ошибка при удалении win-кода", show_alert=True)
    except Exception as e:
        logger.error(f"Error in win_code_delete: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_win_codes_stats")
async def admin_win_codes_stats(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        stats = db.get_win_code_stats()
        text = f"""
📊 <b>Статистика win-кодов</b>
<b>Общая статистика:</b>
📋 Всего кодов: <b>{stats['total']}</b>
🔄 Активных кодов: <b>{stats['active']}</b>
✅ Использованных кодов: <b>{stats['used']}</b>
💰 Общая стоимость использованных: <b>{stats['total_value']} ₽</b>
<b>Процент использования:</b>
📈 Эффективность: <b>{stats['used'] / stats['total'] * 100 if stats['total'] > 0 else 0:.1f}%</b>
<b>Финансовые показатели:</b>
💵 Средняя стоимость кода: <b>{stats['total_value'] / stats['used'] if stats['used'] > 0 else 0:.0f} ₽</b>
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_win_codes_stats")],
            [InlineKeyboardButton(text="📋 Список кодов", callback_data="admin_win_codes_list")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_win_codes")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_win_codes_stats: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_win_codes_create")
async def admin_win_codes_create_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        await callback.message.edit_text(
            "➕ <b>Создание win-кода</b>\n\n"
            "Введите ID пользователя для которого создается код (или 0 для универсального кода):"
        )
        await state.set_state(AdminStates.waiting_for_win_code_user_id)
    except Exception as e:
        logger.error(f"Error in admin_win_codes_create_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_win_code_user_id)
async def admin_win_codes_create_user_id(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        user_id = int(message.text.strip())
        await state.update_data(user_id=user_id)
        await message.answer(
            "🛍️ <b>Введите название товара:</b>\n\n"
            "Пример: Футболка VNSK Premium"
        )
        await state.set_state(AdminStates.waiting_for_win_code_product_name)
    except ValueError:
        await message.answer("❌ Неверный формат ID. Введите числовое значение:")
    except Exception as e:
        logger.error(f"Error in admin_win_codes_create_user_id: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.message(AdminStates.waiting_for_win_code_product_name)
async def admin_win_codes_create_product_name(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        product_name = message.text.strip()
        await state.update_data(product_name=product_name)
        await message.answer(
            "💰 <b>Введите цену товара в рублях:</b>\n\n"
            "Пример: 2500"
        )
        await state.set_state(AdminStates.waiting_for_win_code_price)
    except Exception as e:
        logger.error(f"Error in admin_win_codes_create_product_name: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.message(AdminStates.waiting_for_win_code_price)
async def admin_win_codes_create_price(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        price = int(message.text.strip())
        data = await state.get_data()
        user_id = data['user_id']
        product_name = data['product_name']
        win_code = db.generate_win_code(user_id if user_id > 0 else None, product_name, price)
        if win_code:
            await message.answer(
                f"✅ <b>Win-код успешно создан!</b>\n\n"
                f"🛍️ Товар: <b>{product_name}</b>\n"
                f"💰 Цена: <b>{price} ₽</b>\n"
                f"👤 Пользователь: <b>{user_id if user_id > 0 else 'Универсальный'}</b>\n\n"
                f"🎟️ <b>Код:</b> <code>{win_code}</code>\n\n"
                f"<i>Код уже добавлен в базу данных и готов к использованию.</i>",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="📋 К списку кодов", callback_data="admin_win_codes_list")]
                ])
            )
        else:
            await message.answer("❌ Ошибка при создании win-кода.")
        await state.clear()
    except ValueError:
        await message.answer("❌ Неверный формат цены. Введите числовое значение:")
    except Exception as e:
        logger.error(f"Error in admin_win_codes_create_price: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.callback_query(F.data == "admin_win_code_search")
async def admin_win_code_search_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        await callback.message.edit_text(
            "🔍 <b>Поиск win-кода</b>\n\n"
            "Введите код для поиска:"
        )
        await state.set_state(AdminStates.waiting_for_user_search)
        await state.update_data(action="win_code_search")
    except Exception as e:
        logger.error(f"Error in admin_win_code_search_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_user_search)
async def admin_win_code_search_process(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        data = await state.get_data()
        action = data.get('action', 'win_code_search')
        if action == "win_code_search":
            code = message.text.strip()
            with get_db_connection('win_codes.db') as conn:
                c = conn.cursor()
                c.execute("SELECT * FROM win_codes WHERE code = ?", (code,))
                result = c.fetchone()

                if result:
                    win_code = {
                        'id': result[0],
                        'code': result[1],
                        'user_id': result[2],
                        'product_name': result[3],
                        'product_price': result[4],
                        'status': result[5],
                        'used_in_order': result[6],
                        'created_at': result[7],
                        'used_at': result[8]
                    }

                    text = f"🔍 <b>Результат поиска win-кода</b>\n\n"
                    text += f"Код: <code>{win_code['code']}</code>\n"
                    text += f"Статус: {win_code['status']}\n"
                    text += f"Товар: {win_code['product_name']}</b>\n"
                    text += f"Цена: {win_code['product_price']} ₽</b>\n"

                    keyboard = InlineKeyboardMarkup(inline_keyboard=[
                        [
                            InlineKeyboardButton(text="👁️ Просмотр", callback_data=f"win_code_view_{win_code['id']}"),
                            InlineKeyboardButton(text="◀️ Назад", callback_data="admin_win_codes")
                        ]
                    ])

                    await message.answer(text, reply_markup=keyboard)
                else:
                    await message.answer(
                        f"❌ Win-код '{code}' не найден.</b>\n\n"
                        "Попробуйте снова:",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_win_codes")]
                        ])
                    )
        await state.clear()
    except Exception as e:
        logger.error(f"Error in admin_win_code_search_process: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.callback_query(F.data == "admin_wheel_stats")
async def admin_wheel_stats(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        db.reset_daily_profit_if_needed()
        profit = db.get_wheel_profit()
        text = f"""
🎡 <b>Статистика рулетки</b>
<b>Текущая прибыль:</b>
💰 Текущая прибыль: <b>{profit['current_profit']} ₽</b>
📈 Дневная прибыль: <b>{profit['daily_profit']} ₽</b>
🏆 Общая прибыль: <b>{profit['total_profit']} ₽</b>
<b>Дата последнего сброса:</b>
📅 {profit['last_reset_date'] or 'Не установлено'}
<b>Эффективность рулетки:</b>
🎰 Стоимость вращения: <b>2,500 ₽</b>
📊 Прибыль на вращение: <b>{profit['current_profit'] / 2500 * 100 if 2500 > 0 else 0:.1f}%</b>
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Обновить", callback_data="admin_wheel_stats")],
            [InlineKeyboardButton(text="📋 Список win-кодов", callback_data="admin_win_codes_list")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_wheel_stats: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_settings")
async def admin_settings(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        settings = db.get_admin_settings()
        text = """
⚙️ <b>Настройки бота</b>
Текущие настройки:
"""
        for key, value in settings.items():
            text += f"\n<b>{key}:</b> {value}"
        text += "\n\n<i>Эти настройки применяются ко всем пользователям бота.</i>"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✏️ Изменить настройки", callback_data="admin_settings_edit")],
            [InlineKeyboardButton(text="🔄 Перезагрузить настройки", callback_data="admin_settings_reload")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_settings: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_settings_reload")
async def admin_settings_reload(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        db.load_settings()
        await callback.answer("✅ Настройки перезагружены из базы данных!", show_alert=True)
        await admin_settings(callback)
    except Exception as e:
        logger.error(f"Error in admin_settings_reload: {e}")
        try:
            await callback.answer("❌ Произошла ошибка.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_settings_edit")
async def admin_settings_edit(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        settings = db.get_admin_settings()
        text = """
✏️ <b>Изменение настроек</b>
Текущие настройки:
"""
        for key, value in settings.items():
            text += f"\n<b>{key}:</b> {value}"
        text += "\n\nВыберите настройку для изменения:"
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📝 Приветственное сообщение", callback_data="admin_setting_welcome_message")],
            [InlineKeyboardButton(text="🔧 Режим техобслуживания", callback_data="admin_setting_maintenance_mode")],
            [InlineKeyboardButton(text="📞 Контакт поддержки", callback_data="admin_setting_support_contact")],
            [InlineKeyboardButton(text="💰 Мин. сумма пополнения", callback_data="admin_setting_min_deposit")],
            [InlineKeyboardButton(text="💵 Макс. сумма пополнения", callback_data="admin_setting_max_deposit")],
            [InlineKeyboardButton(text="🏷️ Название бота", callback_data="admin_setting_bot_name")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_settings")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_settings_edit: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data.startswith("admin_setting_"))
async def admin_setting_select(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        setting_key = callback.data.replace("admin_setting_", "")
        setting_names = {
            'welcome_message': 'приветственное сообщение',
            'maintenance_mode': 'режим техобслуживания (true/false)',
            'support_contact': 'контакт поддержки',
            'min_deposit': 'минимальная сумма пополнения',
            'max_deposit': 'максимальная сумма пополнения',
            'bot_name': 'название бота'
        }
        setting_name = setting_names.get(setting_key, setting_key)
        current_value = db.get_admin_settings().get(setting_key, '')
        await callback.message.edit_text(
            f"✏️ <b>Изменение настройки</b>\n\n"
            f"Настройка: <b>{setting_name}</b>\n"
            f"Текущее значение: <code>{current_value}</code>\n\n"
            f"Введите новое значение:"
        )
        await state.update_data(setting_key=setting_key)
        await state.set_state(AdminStates.waiting_for_setting_value)
    except Exception as e:
        logger.error(f"Error in admin_setting_select: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_setting_value)
async def admin_setting_save(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        data = await state.get_data()
        setting_key = data['setting_key']
        new_value = message.text.strip()
        if setting_key == 'maintenance_mode':
            if new_value.lower() not in ['true', 'false']:
                await message.answer("❌ Неверное значение. Введите 'true' или 'false':")
                return
        elif setting_key in ['min_deposit', 'max_deposit']:
            try:
                int_value = int(new_value)
                if int_value <= 0:
                    await message.answer("❌ Значение должно быть больше 0. Введите положительное число:")
                    return
            except ValueError:
                await message.answer("❌ Неверное значение. Введите число:")
                return
        success = db.update_admin_setting(setting_key, new_value)
        if success:
            await message.answer(f"✅ Настройка '{setting_key}' успешно обновлена на значение: {new_value}")
        else:
            await message.answer("❌ Ошибка при сохранении настройки.")
        await state.clear()
    except Exception as e:
        logger.error(f"Error in admin_setting_save: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.callback_query(F.data == "admin_broadcast")
async def admin_broadcast_start(callback: types.CallbackQuery):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        text = """
📢 <b>Рассылка сообщений</b>
Выберите тип рассылки:
"""
        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📝 Текстовая рассылка", callback_data="admin_broadcast_text")],
            [InlineKeyboardButton(text="🖼️ Рассылка с фото", callback_data="admin_broadcast_photo")],
            [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
        ])
        await callback.message.edit_text(text, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Error in admin_broadcast_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_broadcast_text")
async def admin_broadcast_text_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        await callback.message.edit_text(
            "📝 <b>Текстовая рассылка</b>\n\n"
            "Введите текст для рассылки всем пользователям:"
        )
        await state.set_state(AdminStates.waiting_for_broadcast_message)
        await state.update_data(broadcast_type="text")
    except Exception as e:
        logger.error(f"Error in admin_broadcast_text_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.callback_query(F.data == "admin_broadcast_photo")
async def admin_broadcast_photo_start(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        await callback.message.edit_text(
            "🖼️ <b>Рассылка с фото</b>\n\n"
            "Отправьте фото для рассылки:"
        )
        await state.set_state(AdminStates.waiting_for_broadcast_photo)
        await state.update_data(broadcast_type="photo")
    except Exception as e:
        logger.error(f"Error in admin_broadcast_photo_start: {e}")
        try:
            await callback.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.", show_alert=True)
        except:
            pass


@dp.message(AdminStates.waiting_for_broadcast_photo)
async def admin_broadcast_get_photo(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        if not message.photo:
            await message.answer("❌ Пожалуйста, отправьте фото. Попробуйте снова:")
            return

        photo = message.photo[-1]
        await state.update_data(photo_file_id=photo.file_id)

        await message.answer(
            "📝 <b>Теперь введите подпись к фото</b>\n\n"
            "Если подпись не нужна, отправьте точку (.)"
        )
        await state.set_state(AdminStates.waiting_for_broadcast_caption)
    except Exception as e:
        logger.error(f"Error in admin_broadcast_get_photo: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.message(AdminStates.waiting_for_broadcast_caption)
async def admin_broadcast_get_caption(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        caption = message.text.strip()
        if caption == ".":
            caption = ""

        data = await state.get_data()
        photo_file_id = data['photo_file_id']

        all_users = []
        page = 0
        while True:
            users = db.get_all_users(200, page * 200)
            if not users:
                break
            all_users.extend(users)
            page += 1

        total_users = len(all_users)
        if total_users == 0:
            await message.answer("❌ В базе данных нет пользователей для рассылки.")
            await state.clear()
            return

        await state.update_data(
            caption=caption,
            total_users=total_users,
            all_users_count=total_users
        )

        preview_text = f"🖼️ <b>Предпросмотр рассылки</b>\n\n"
        if caption:
            preview_text += f"<b>Подпись:</b>\n{caption[:200]}{'...' if len(caption) > 200 else ''}\n\n"
        preview_text += f"<b>Количество получателей:</b> {total_users}\n\n"
        preview_text += "<b>Отправить рассылку?</b>"

        keyboard = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="✅ Да, отправить", callback_data="broadcast_confirm_photo")],
            [InlineKeyboardButton(text="❌ Отменить", callback_data="admin_panel")]
        ])

        await bot.send_photo(
            chat_id=message.chat.id,
            photo=photo_file_id,
            caption=preview_text,
            reply_markup=keyboard
        )

    except Exception as e:
        logger.error(f"Error in admin_broadcast_get_caption: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.message(AdminStates.waiting_for_broadcast_message)
async def admin_broadcast_process(message: types.Message, state: FSMContext):
    if not db.is_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа.")
        await state.clear()
        return
    try:
        broadcast_message = message.text.strip()
        data = await state.get_data()
        broadcast_type = data.get('broadcast_type', 'text')
        if len(broadcast_message) < 2 and broadcast_type == 'text':
            await message.answer("❌ Сообщение слишком короткое. Введите сообщение длиной от 2 символов:")
            return
        all_users = []
        page = 0
        while True:
            users = db.get_all_users(200, page * 200)
            if not users:
                break
            all_users.extend(users)
            page += 1
        total_users = len(all_users)
        if total_users == 0:
            await message.answer("❌ В базе данных нет пользователей для рассылки.")
            await state.clear()
            return
        if broadcast_type == 'text':
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Да, отправить",
                                      callback_data=f"broadcast_confirm_text:{message.message_id}")],
                [InlineKeyboardButton(text="❌ Отменить", callback_data="admin_panel")]
            ])
            await message.answer(
                f"📝 <b>Подтверждение текстовой рассылки</b>\n\n"
                f"Сообщение:\n<code>{broadcast_message[:500]}{'...' if len(broadcast_message) > 500 else ''}</code>\n\n"
                f"Количество получателей: <b>{total_users}</b>\n\n"
                f"Отправить рассылку?",
                reply_markup=keyboard
            )
        await state.clear()
    except Exception as e:
        logger.error(f"Error in admin_broadcast_process: {e}")
        await message.answer("❌ Произошла ошибка. Пожалуйста, попробуйте еще раз.")
        await state.clear()


@dp.callback_query(F.data.startswith("broadcast_confirm_text:"))
async def admin_broadcast_confirm_text(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return
    try:
        message_id = int(callback.data.split(":")[1])
        original_message = await bot.forward_message(
            chat_id=callback.from_user.id,
            from_chat_id=callback.from_user.id,
            message_id=message_id
        )
        broadcast_message = original_message.text.strip()
        all_users = []
        page = 0
        while True:
            users = db.get_all_users(200, page * 200)
            if not users:
                break
            all_users.extend(users)
            page += 1
        total_users = len(all_users)
        if total_users == 0:
            await callback.answer("❌ В базе данных нет пользователей.", show_alert=True)
            return
        await process_broadcast(callback, all_users, 'text', message=broadcast_message)
    except Exception as e:
        logger.error(f"Error in broadcast confirm text: {e}")
        await callback.answer("❌ Ошибка при отправке рассылки.", show_alert=True)


@dp.callback_query(F.data == "broadcast_confirm_photo")
async def admin_broadcast_confirm_photo(callback: types.CallbackQuery, state: FSMContext):
    if not db.is_admin(callback.from_user.id):
        await callback.answer("❌ У вас нет доступа.", show_alert=True)
        return

    try:
        data = await state.get_data()
        photo_file_id = data.get('photo_file_id')
        caption = data.get('caption', '')

        if not photo_file_id:
            await callback.answer("❌ Данные фото не найдены. Начните заново.", show_alert=True)
            await state.clear()
            return

        all_users = []
        page = 0
        while True:
            users = db.get_all_users(200, page * 200)
            if not users:
                break
            all_users.extend(users)
            page += 1

        total_users = len(all_users)
        if total_users == 0:
            await callback.answer("❌ В базе данных нет пользователей.", show_alert=True)
            await state.clear()
            return

        try:
            await callback.message.delete()
        except:
            pass

        progress_message = await bot.send_message(
            callback.from_user.id,
            f"📢 <b>Начало рассылки с фото</b>\n\n"
            f"Отправка {total_users} пользователям...\n"
            f"✅ Успешно: 0\n"
            f"❌ Ошибок: 0\n"
            f"🚫 Заблокировали: 0"
        )

        successful = 0
        failed = 0
        blocked = 0

        for i, user in enumerate(all_users):
            try:
                await bot.send_photo(
                    chat_id=user['user_id'],
                    photo=photo_file_id,
                    caption=caption if caption else None
                )
                successful += 1
            except Exception as e:
                error_msg = str(e).lower()
                if "bot was blocked" in error_msg or "user is deactivated" in error_msg or "chat not found" in error_msg:
                    blocked += 1
                else:
                    failed += 1
                    logger.error(f"Error sending broadcast to user {user['user_id']}: {e}")

            if i % 10 == 0 or i == total_users - 1:
                try:
                    await progress_message.edit_text(
                        f"📢 <b>Рассылка с фото в процессе</b>\n\n"
                        f"Прогресс: {i + 1}/{total_users}\n"
                        f"✅ Успешно: {successful}\n"
                        f"❌ Ошибок: {failed}\n"
                        f"🚫 Заблокировали: {blocked}"
                    )
                except:
                    pass

            await asyncio.sleep(0.05)

        delivery_rate = (successful / total_users * 100) if total_users > 0 else 0
        await progress_message.edit_text(
            f"✅ <b>Рассылка с фото завершена</b>\n\n"
            f"Всего получателей: {total_users}\n"
            f"✅ Успешно отправлено: {successful}\n"
            f"❌ Не удалось отправить: {failed}\n"
            f"🚫 Заблокировали бота: {blocked}\n\n"
            f"Процент доставки: {delivery_rate:.1f}%",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="admin_panel")]
            ])
        )

        await state.clear()

    except Exception as e:
        logger.error(f"Error in admin_broadcast_confirm_photo: {e}")
        await callback.answer("❌ Ошибка при отправке рассылки.", show_alert=True)
        await state.clear()

async def process_broadcast(callback: types.CallbackQuery, all_users: list, broadcast_type: str,
                            message: str = None, photo_file_id: str = None, caption: str = None):
    try:
        total_users = len(all_users)
        successful = 0
        failed = 0
        blocked = 0
        progress_message = await callback.message.edit_text(
            f"📢 <b>Начало рассылки</b>\n\n"
            f"Отправка {total_users} пользователям...\n"
            f"✅ Успешно: 0\n"
            f"❌ Ошибок: 0\n"
            f"🚫 Заблокировали: 0"
        )
        for i, user in enumerate(all_users):
            try:
                if broadcast_type == 'text':
                    await bot.send_message(
                        chat_id=user['user_id'],
                        text=message
                    )
                elif broadcast_type == 'photo':
                    await bot.send_photo(
                        chat_id=user['user_id'],
                        photo=photo_file_id,
                        caption=caption if caption else None
                    )
                successful += 1
            except Exception as e:
                error_msg = str(e).lower()
                if "bot was blocked" in error_msg or "user is deactivated" in error_msg or "chat not found" in error_msg:
                    blocked += 1
                else:
                    failed += 1
                    logger.error(f"Error sending broadcast to user {user['user_id']}: {e}")
            if i % 10 == 0 or i == total_users - 1:
                try:
                    await progress_message.edit_text(
                        f"📢 <b>Рассылка в процессе</b>\n\n"
                        f"Прогресс: {i + 1}/{total_users}\n"
                        f"✅ Успешно: {successful}\n"
                        f"❌ Ошибок: {failed}\n"
                        f"🚫 Заблокировали: {blocked}"
                    )
                except:
                    pass
            await asyncio.sleep(0.05)
        await progress_message.edit_text(
            f"✅ <b>Рассылка завершена</b>\n\n"
            f"Всего получателей: {total_users}\n"
            f"✅ Успешно отправлено: {successful}\n"
            f"❌ Не удалось отправить: {failed}\n"
            f"🚫 Заблокировали бота: {blocked}\n\n"
            f"Процент доставки: {successful / total_users * 100:.1f}%",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")]
            ])
        )
    except Exception as e:
        logger.error(f"Error in process_broadcast: {e}")
        await callback.answer("❌ Ошибка при отправке рассылки.", show_alert=True)


@dp.callback_query(F.data == "noop")
async def noop_callback(callback: types.CallbackQuery):
    await callback.answer()


async def main():
    logger.info("Starting bot...")
    logger.info(f"Admin IDs: {ADMIN_IDS}")
    logger.info(f"Current bot settings: {bot_settings}")
    logger.info(f"USDT to RUB rate: {USDT_RUB_RATE}")

    try:
        await dp.start_polling(bot, skip_updates=True)
    except Exception as e:
        logger.error(f"Error in main polling: {e}")
        raise


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")