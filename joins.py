"""Three example implementations. These are handwritten, not AI-generated."""
import pandas as pd


def plain_join(sales, prices):
    return sales.merge(prices, on="sku", how="left")


def keep_latest(sales, prices):
    latest = prices.sort_values("valid_from").drop_duplicates("sku", keep="last")
    return sales.merge(latest, on="sku", how="left")


def by_sale_time(sales, prices):
    return pd.merge_asof(
        sales.sort_values("sold_at"), prices.sort_values("valid_from"),
        left_on="sold_at", right_on="valid_from", by="sku", direction="backward"
    )
