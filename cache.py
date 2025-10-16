import time
import os
from collections import defaultdict

# rate limit на API клиентов: 5 запросов в секунду
client_calls = defaultdict(list)

def check_rate_limit(client_ip: str, rate_limit: int = 5):
    now = time.time()
    window = [t for t in client_calls[client_ip] if now - t < 1]
    if len(window) >= rate_limit:
        return False
    window.append(now)
    client_calls[client_ip] = window
    return True