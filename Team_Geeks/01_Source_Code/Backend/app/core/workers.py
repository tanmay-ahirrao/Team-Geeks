from uvicorn.workers import UvicornWorker


class QuietUvicornWorker(UvicornWorker):
    CONFIG_KWARGS = {**UvicornWorker.CONFIG_KWARGS, "server_header": False,
                     # Uvicorn would otherwise take the client IP from X-Forwarded-For for localhost peers on its own.
                     # Only app/core/ratelimit.py reads that header, and only for TRUSTED_PROXIES.
                     "proxy_headers": False}
