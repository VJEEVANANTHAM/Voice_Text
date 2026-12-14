import math
import os
from datetime import datetime, timezone


def rate(kind):
    try:
        value = float(os.getenv(kind + "_USD_PER_MILLION", ""))
        if math.isfinite(value) and value >= 0:
            return value
    except ValueError:
        pass
    return None


def record(store, user_id, metadata):
    info = metadata or {}
    incoming = info.get("input_tokens", 0)
    outgoing = info.get("output_tokens", 0)
    cached = min(incoming, (info.get("input_token_details") or {}).get("cache_read", 0))
    cost = 0 if metadata else None
    for kind, tokens in (("INPUT", incoming-cached), ("OUTPUT", outgoing), ("CACHE", cached)):
        price = rate(kind)
        if tokens and price is None:
            cost = None
            break
        if tokens and cost is not None:
            cost += tokens * price / 1_000_000
    day = datetime.now(timezone.utc).date().isoformat()
    with store.connection() as db:
        db.execute("""
            INSERT INTO daily_usage VALUES (?,?,?,?,?,?,?,?)
            ON CONFLICT(user_id,day) DO UPDATE SET
                input_token=input_token+excluded.input_token,
                output_token=output_token+excluded.output_token,
                cache_token=cache_token+excluded.cache_token,
                cost_usd=cost_usd+excluded.cost_usd,
                unpriced=unpriced+excluded.unpriced,
                missing=missing+excluded.missing
        """, (user_id, day, incoming, outgoing, cached, cost or 0, int(cost is None), int(not metadata)))
    return dict(input_token=incoming, output_token=outgoing, cache_token=cached,
                cost_usd=cost, measured=bool(metadata))


def report(store, user_id):
    with store.connection() as db:
        rows = db.execute("""SELECT day,input_token,output_token,cache_token,cost_usd,unpriced,missing
                            FROM daily_usage WHERE user_id=? ORDER BY day""", (user_id,)).fetchall()
    daily = [dict(row) for row in rows]
    totals = {key: sum(row[key] for row in daily) for key in
              ("input_token","output_token","cache_token","cost_usd","unpriced","missing")}
    return {"daily": daily, "totals": totals}
