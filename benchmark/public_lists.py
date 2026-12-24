"""Public value lists written from the data dictionaries alone; every value is invented."""

LISTS = {
    "shipments": {
        "shipments.sku": ["A1", "B2", "C3", "SKU-001", "SKU-010", "sku-001", "001", "1",
                          "AB 12", "X_9.5"],
        "products.supplier": ["Acme", "Beta", "Gamma", "Delta Supply", "acme", "O'Brien & Co",
                              "Smith, Jones Ltd", "NA", "Z"],
        "products.priority": [1, 2, 3, 4, 5, 8, 9],
    },
    "sales": {
        "sales.item": ["apple", "bread", "milk", "Apple", "green tea", "ITEM-001", "001",
                       "nuts, mixed"],
        "sales.sold_at": [1, 2, 3, 10, 100, 0, -1, 1700000000, 1700086400,
                          9223372036854775807],
        "prices.price": [1, 2, 5, 10, 100, 999, 1000000, 9223372036854775807],
    },
    "bookings": {
        "bookings.guest": ["Alex", "Sam", "Kim", "alex", "Alex Doe", "O'Neil", "Mary-Jane",
                           "Doe, John", "G001", " Sam"],
        "guests.country": ["France", "Japan", "Brazil", "NA", "US", "Cote d'Ivoire",
                           "Korea, Republic of", "None", "Unknown"],
    },
    "trips": {
        "trips.vehicle": ["V1", "V2", "V3", "VAN-01", "van-01", "AB-123-CD", "007", "Truck 5"],
        "trips.day": [1, 2, 3, 10, 100, 0, 365, 3649, 3650],
    },
    "orders": {
        "orders.customer": ["C1", "C2", "C3", "Alice", "alice", "Bob Ltd", "007",
                            "O'Hara & Sons"],
        "orders.status": ["PAID", "NEW", "SHIPPED", "CANCELLED", "paid", "Paid", "PAID ",
                          "REFUNDED"],
        "orders.amount": [1, 2, 3, 10, 100, 999, 5000, 9999, 10000],
        "customers.region": ["North", "South", "East", "West", "north", "NA",
                             "Asia Pacific", "None"],
    },
    "tickets": {
        "tickets.client": ["ACME", "BETA", "C1", "acme", "Acme", " ACME", "ACME ", "  beta  ",
                           "AC ME", "007", "O'Brien"],
        "clients.tier": ["gold", "silver", "bronze", "Gold", "free", "NA", "None",
                         "tier 1"],
    },
    "usage": {
        "usage.meter": ["M1", "M2", "M3", "MTR-001", "mtr-001", "001", "Main Hall"],
        "usage.units": [1, 2, 10, 100, 0, 999, 10000, 999999, 1000000],
        "meters.rate": [1, 2, 3, 10, 100, 9999, 10000],
    },
    "accounts": {
        "accounts.account": ["A1", "A2", "A3", "ACC-001", "acc-001", "001", "Alex Doe",
                             "O'Neil"],
        "events.event_no": [1, 2, 3, 10, 0, -1, 1000000, 9223372036854775807],
    },
    "loans": {
        "loans.member": ["M1", "M2", "M3", "Alex", "alex", "007", "Mary-Jane", "O'Neil"],
        "loans.day": [1, 2, 3, 10, 100, 0, 365, 3649, 3650],
    },
    "samples": {
        "samples.site": ["KRT07", "ABC01", "XYZ42", "LAB-KRT07", "LAB-ABC01", "LAB-XYZ42",
                         "AAA00", "LAB-AAA00", "ZZZ99", "LAB-ZZZ99", "LAB01", "LAB-LAB01",
                         "BAL10", "LAB-BAL10"],
        "sites.site": ["KRT07", "ABC01", "XYZ42", "AAA00", "ZZZ99", "LAB01", "BAL10"],
        "sites.city": ["Paris", "Lyon", "Oslo", "New York", "Saint-Denis", "L'Aquila", "NA",
                       "Washington, D.C."],
    },
    "devices": {
        "devices.device": ["D1", "D2", "D3", "DEV-001", "dev-001", "001", "Lab Printer"],
        "installs.version": ["1.0", "1.1", "2.0", "3.4", "1.9", "1.10", "9.0", "10.0",
                             "12.0", "0.0", "0.1", "99.99"],
    },
    "deliveries": {
        "deliveries.block": [1, 2, 3, 11, 12, 100, 111, 4999, 5000],
        "deliveries.flat": [1, 2, 3, 11, 12, 23, 101, 111, 998, 999],
        "residents.resident": ["Alex", "Sam", "Kim Lee", "O'Neil", "Doe, John", "NA", "None",
                               "Mary-Jane"],
    },
    "checkouts": {
        "checkouts.tool": ["drill", "saw", "ladder", "Drill", "DR-01", "001", "pressure washer"],
        "checkouts.out_at": [0, 1, 60, 3599, 3600, 3601, 7200, 86400, 2592000, 2592001,
                             28944000, 31535999, 31536000],
        "tools.hourly_fee": [1, 2, 5, 10, 25, 499, 500],
    },
    "parcels": {
        "parcels.carrier": ["DHL-X", "PostA", "PostB", "posta", "Fast Ship", "001",
                            "A&B Freight"],
        "parcels.grams": [1, 100, 1000, 10000, 2, 499, 500, 501, 4999, 5000, 5001, 29999,
                          30000],
        "fees.band": ["small", "medium", "large", "Small", "SMALL"],
        "fees.fee": [1, 2, 5, 10, 100, 999, 9999, 10000],
    },
    "expenses": {
        "expenses.employee": ["E1", "E2", "E3", "Alex", "alex", "007", "Mary-Jane", "O'Neil"],
        "expenses.cents": [1, 2, 100, 1000, 2500, 9999, 10000, 10001, 99999999, 100000000],
    },
}
