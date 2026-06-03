"""Valkey demo app: cache-aside, rate limiting, sessions.
Connects with the standard redis-py client to prove Valkey is wire-compatible.
"""
import time
import psycopg2
import redis
from fastapi import FastAPI, Request, HTTPException

# redis-py talks to Valkey unchanged (RESP2/RESP3 wire-compatible)
cache = redis.Redis(host="127.0.0.1", port=6379, db=0, decode_responses=True)

def db():
    return psycopg2.connect(host="127.0.0.1", dbname="shop",
                            user="shopapp", password="shoppass")

app = FastAPI()

CACHE_TTL = 60          # seconds
RATE_LIMIT = 5          # requests
RATE_WINDOW = 10        # seconds

@app.get("/products/{pid}")
def get_product(pid: int):
    """Cache-aside: serve from Valkey, fall back to a slow Postgres query."""
    t0 = time.perf_counter()
    key = f"product:{pid}"
    cached = cache.hgetall(key)
    if cached:
        ms = (time.perf_counter() - t0) * 1000
        return {"source": "valkey-cache", "elapsed_ms": round(ms, 2), "product": cached}
    # MISS: pg_sleep(0.5) makes this a genuinely expensive query
    conn = db(); cur = conn.cursor()
    cur.execute("SELECT id,name,price,stock,pg_sleep(0.5) FROM products WHERE id=%s", (pid,))
    row = cur.fetchone(); cur.close(); conn.close()
    if not row:
        raise HTTPException(404, "product not found")
    product = {"id": row[0], "name": row[1], "price": str(row[2]), "stock": row[3]}
    cache.hset(key, mapping=product)
    cache.expire(key, CACHE_TTL)
    ms = (time.perf_counter() - t0) * 1000
    return {"source": "postgres-db", "elapsed_ms": round(ms, 2), "product": product}

@app.get("/limited")
def limited(request: Request):
    """Fixed-window rate limiter using INCR + EXPIRE."""
    ip = request.client.host
    key = f"rl:{ip}"
    count = cache.incr(key)
    if count == 1:
        cache.expire(key, RATE_WINDOW)
    if count > RATE_LIMIT:
        ttl = cache.ttl(key)
        raise HTTPException(429, f"rate limit exceeded, retry in {ttl}s")
    return {"ok": True, "request": count, "limit": RATE_LIMIT}

@app.post("/session/{user}")
def make_session(user: str):
    token = f"sess:{int(time.time())}"
    cache.set(token, user, ex=30)
    return {"token": token, "ttl": cache.ttl(token)}

@app.get("/session/{token}")
def read_session(token: str):
    user = cache.get(token)
    if not user:
        raise HTTPException(401, "session expired or invalid")
    return {"token": token, "user": user, "ttl": cache.ttl(token)}
