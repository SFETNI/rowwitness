# Data dictionary for the nine benchmark problems

This is all that a domain expert is told: the tables, the validity rules, and what a correct
pipeline returns. It does not say what is wrong with any pipeline. All data is invented.

Every table uses `int64` numbers and non-empty ASCII text without nulls. Unless stated otherwise,
both tables in a valid input have at least one row. "Left" is listed first. Every left table has a
unique integer id, and a pipeline returns one row per left id unless stated otherwise.

## shipments (development)

- `shipments`: `shipment_id`, `sku` text
- `products`: `sku` text, `supplier` text, `priority` integer from 1 to 9
- Link: `sku`. A product can be listed under several suppliers.
- Valid when `(sku, priority)` is unique in `products` and every shipped sku is listed.
- Correct: each shipment gets the supplier with the lowest priority number for its sku.

## sales (development)

- `sales`: `ticket`, `item` text, `sold_at` integer time
- `prices`: `item` text, `valid_from` integer time, `price` integer from 1
- Link: `item`. An item's price can change over time.
- Valid when `(item, valid_from)` is unique and every sale has a price with `valid_from <= sold_at`.
- Correct: each sale gets the price with the latest `valid_from` not after `sold_at`.

## bookings (development)

- `bookings`: `booking_id`, `guest` text
- `guests`: `guest` text, `country` text
- Link: `guest`. A booking's guest may have no entry in `guests`.
- Valid when `guest` is unique in `guests`.
- Correct: every booking appears once, with its guest's country or a missing value.

## trips

- `trips`: `trip_id`, `vehicle` text, `day` integer from 0 to 3650
- `permits`: `vehicle` text, `valid_from`, `valid_to`, integer days from 0 to 3650
- Link: `vehicle`. A vehicle may have no permit.
- Valid when `vehicle` is unique in `permits` and `valid_from <= valid_to`.
- Correct: each trip gets `covered`, true when `valid_from <= day <= valid_to`, else false.

## orders

- `orders`: `order_id`, `customer` text, `status` text, `amount` integer from 1 to 10,000
- `customers`: `customer` text, `region` text
- Link: `customer`. Documented statuses are `NEW`, `PAID`, `SHIPPED` and `CANCELLED`.
- Valid when `customer` is unique in `customers` and every order's customer is listed.
- Correct: one row per region in `customers`, with `revenue` the sum of `amount` over that region's
  orders whose status is exactly `PAID`. A region without such orders has revenue 0.

## tickets

- `tickets`: `ticket_id`, `client` text
- `clients`: `client` text, `tier` text
- Link: `client`. Codes are typed by hand in one system. Two codes mean the same client when they are
  equal after trimming spaces at both ends and ignoring letter case.
- Valid when codes contain at least one non-space character and are unique in `clients` in that sense.
- Correct: every ticket appears once, with its client's tier, or a missing value for an unknown client.

## usage

- `usage`: `reading_id`, `meter` text, `units` integer from 0 to 1,000,000
- `meters`: `meter` text, `rate` integer from 1 to 10,000
- Link: `meter`.
- Valid when `meter` is unique in `meters` and every reading's meter is listed.
- Correct: one row per meter in `meters`, with `charge` the sum of `units * rate` over its readings, or 0.

## accounts

- `accounts`: `account_id`, `account` text
- `events`: `account` text, `event_no` integer
- Link: `account`. Most accounts have one or two events, a few have many, some have none.
- Valid when `account` is unique in `accounts` and `(account, event_no)` is unique in `events`.
- Correct: each account gets `events`, the number of its rows in `events`.

## loans

- `loans`: `loan_id`, `member` text, `day` integer from 0 to 3650
- `members`: `member` text, `joined` integer day from 0 to 3650
- Link: `member`. A loan's member may be unlisted.
- Valid when `member` is unique in `members`.
- Correct: each loan gets `early`, true when the member is listed and `day < joined`, else false.
