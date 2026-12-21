import numpy as np
import pandas as pd

def metrics(d, extra_cost=0):
    n=len(d)
    gmv=float(d.gmv.sum())
    margin=float((d.net_revenue-d.rider_cost_per_order-d.packaging_cost-d.night_store_cost).sum()-extra_cost)
    counts=d.groupby("customer_id").size()
    return {"orders":n,"gmv":gmv,"net_gmv":gmv-float(d.refund_amount.sum()),
            "aov":gmv/n if n else np.nan,"cm":margin,"cm_per_order":margin/n if n else np.nan,
            "repeat_pct":100*counts.ge(2).mean() if len(counts) else np.nan,
            "on_time_pct":100*d.on_time.mean() if n else np.nan,
            "refund_pct":100*d.refund_amount.sum()/gmv if gmv else np.nan}

def breakdown(d, group, zero_cost=None):
    rows=[]
    for key, part in d.groupby(group):
        rows.append({group:key, **metrics(part, 0 if zero_cost is None else zero_cost.get(key,0))})
    return pd.DataFrame(rows)
