import multiprocessing, os
bind = f"0.0.0.0:{os.getenv('PORT', '8000')}"
worker_class = "app.core.workers.QuietUvicornWorker"   # same as UvicornWorker but sends no "Server: uvicorn" header
workers = int(os.getenv("WEB_CONCURRENCY", max(2, min(multiprocessing.cpu_count() * 2 + 1, 8))))
timeout = 60            # a stuck AI call can't hang a worker forever
graceful_timeout = 30
keepalive = 5
max_requests = 2000     # recycle workers occasionally to bound memory
max_requests_jitter = 200
accesslog = "-"
errorlog = "-"
