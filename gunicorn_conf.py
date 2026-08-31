import multiprocessing
import os

bind = os.environ.get('GUNICORN_BIND', '127.0.0.1:8000')

workers = int(os.environ.get('GUNICORN_WORKERS', min(8, multiprocessing.cpu_count() * 2)))
worker_class = 'gevent'
worker_connections = int(os.environ.get('GUNICORN_WORKER_CONNECTIONS', 2000))

timeout = int(os.environ.get('GUNICORN_TIMEOUT', 60))
graceful_timeout = 30
keepalive = 5

max_requests = 5000
max_requests_jitter = 500

accesslog = os.environ.get('GUNICORN_ACCESS_LOG', 'logs/gunicorn_access.log')
errorlog = os.environ.get('GUNICORN_ERROR_LOG', 'logs/gunicorn_error.log')
loglevel = 'info'

preload_app = True

