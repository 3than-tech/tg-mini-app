# VNSK Shop — Telegram-магазин одежды (Mini App + Bot + Admin API)

Полноценная торговая платформа бренда одежды **VNSK**, построенная вокруг Telegram: каталог и оформление заказа через Telegram Mini App, приём оплат, доставка СДЭК, синхронизация с МойСклад и админ-панель для управления заказами.

## Состав проекта

| Файл / папка | Назначение |
|---|---|
| `tg_bot.py` | Telegram-бот на **aiogram 3** — приветствие, баланс, пополнение через CryptoPay, уведомления о заказах |
| `flask_app.py` | Backend на **Flask** — REST API для Mini App и админки: заказы, баланс, оплата PayKeeper, колесо фортуны, промокоды |
| `worker.py` | Фоновый воркер — опрос статусов платежей, отложенные задачи |
| `sdek.py` | Синхронизация с API **СДЭК** (пункты выдачи, тарифы, отправка заказов) |
| `templates/shop.html` | Frontend Telegram Mini App (витрина, корзина, оформление заказа) |
| `db.py`, `config.py` | Общая работа с SQLite (WAL-режим) и загрузка конфигурации из `.env` |
| `gunicorn_conf.py`, `wsgi.py` | Запуск Flask-приложения через Gunicorn |

## Основные возможности

- 🛍 **Каталог товаров** с размерами, фото и остатками, синхронизация изображений с МойСклад
- 🛒 **Оформление заказа** прямо в Telegram Mini App
- 💳 **Оплата**: банковские карты через **PayKeeper**, а также пополнение баланса криптовалютой через **CryptoPay**
- 🚚 **Доставка**: интеграция с **СДЭК** — выбор ПВЗ, расчёт тарифа, передача заказа в доставку
- 🎡 **Колесо фортуны** и промокоды на скидку
- 👤 **Личный кабинет**: баланс, история пополнений, статус заказов
- 🛠 **Админ-панель (API)**: управление заказами, ручное подтверждение платежей, просмотр логов PayKeeper, статистика по колесу фортуны

## Стек технологий

- **Python 3.11**
- **aiogram 3** — Telegram Bot API
- **Flask** + **Gunicorn** — backend/API
- **SQLite** (WAL) — хранение данных (пользователи, заказы, транзакции, товары, промокоды)
- **aiosend** — интеграция с CryptoPay
- **requests / aiohttp** — интеграции с PayKeeper, СДЭК, МойСклад

## Быстрый старт

```bash
git clone <repo_url>
cd vnsk
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # заполнить своими ключами и токенами
python3 tg_bot.py               # запуск Telegram-бота
python3 wsgi.py                 # запуск Flask-приложения (или через gunicorn -c gunicorn_conf.py wsgi:app)
python3 worker.py               # запуск фонового воркера
```

## Переменные окружения

Все чувствительные данные и настройки берутся из `.env` (шаблон — `.env.example`):

- `TELEGRAM_BOT_TOKEN`, `CRYPTO_PAY_TOKEN`, `ADMIN_TELEGRAM_IDS`
- `PAYKEEPER_SERVER`, `PAYKEEPER_SECRET`, `PAYKEEPER_LOGIN`, `PAYKEEPER_PASSWORD`
- `CDEK_CLIENT_ID`, `CDEK_CLIENT_SECRET`, `CDEK_SHIPMENT_POINT`, `CDEK_TARIFF_CODE`, данные отправителя
- `SKLAD_API_KEY` — интеграция с МойСклад
- `FLASK_SECRET_KEY`
- `DATA_DIR`, `LOG_DIR` — пути для БД и логов


