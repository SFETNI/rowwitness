"""The second example: a dropped order, with no sales-specific rules involved."""
import unittest

import pandas as pd

from orders_demo import LINK, inner_join, is_valid, left_join, make_check, make_orders
from rowwitness import PASS, Refusal, reduce_tables, verify


def unmatched(tables):
    orders, profiles = tables["orders"], tables["profiles"]
    return orders[~orders["customer"].isin(profiles["customer_id"])]


class OrdersTests(unittest.TestCase):
    def reduce(self, source, validity=is_valid):
        return reduce_tables(source, LINK, make_check(inner_join), validity)

    def test_dropped_order_case(self):
        source = make_orders()
        result = self.reduce(source)
        orders, profiles = result.tables["orders"], result.tables["profiles"]
        self.assertEqual(result.label, "order-dropped")
        self.assertTrue(is_valid(orders, profiles))
        self.assertEqual([len(orders), len(profiles)], [2, 1])
        lost = unmatched(result.tables)["order_no"].tolist()
        self.assertEqual(len(lost), 1)
        self.assertIn(lost[0], source["orders"]["order_no"].iloc[[137, 402]].tolist())
        self.assertEqual(verify(orders, profiles, make_check(left_join), is_valid), PASS)

    def test_empty_profiles_when_allowed(self):
        def allows_empty(orders, profiles):
            return not orders.empty

        source = make_orders()
        result = self.reduce(source, allows_empty)
        self.assertEqual([len(t) for t in result.tables.values()], [1, 0])
        for name, table in result.tables.items():
            self.assertEqual(table.dtypes.to_dict(), source[name].dtypes.to_dict())

    def test_orphan_profile_in_source(self):
        source = make_orders()
        orphan = pd.DataFrame({"customer_id": ["buyer-nobody"], "region": ["north"]})
        source["profiles"] = pd.concat([source["profiles"], orphan], ignore_index=True)
        result = self.reduce(source)
        self.assertTrue(is_valid(*result.tables.values()))
        lost = unmatched(result.tables)["customer"]
        self.assertEqual(len(lost), 1)
        self.assertNotIn(lost.iloc[0], source["profiles"]["customer_id"].tolist())

    def test_clean_control(self):
        source = make_orders(missing=())
        for candidate in (inner_join, left_join):
            self.assertEqual(verify(*source.values(), make_check(candidate), is_valid), PASS)
        with self.assertRaises(Refusal) as caught:
            self.reduce(source)
        self.assertEqual(caught.exception.reason, "passing-input")


if __name__ == "__main__":
    unittest.main()
