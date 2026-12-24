# Data dictionary for the six value problems

This is all that a domain expert is told: the tables, the validity rules, and what a correct
pipeline returns. It does not say what is wrong with any pipeline. All data is invented.

Every table uses `int64` numbers and non-empty ASCII text without nulls. Both tables in a valid
input have at least one row and exactly the columns listed. "Left" is listed first. Every left
table has a unique integer id, and a pipeline returns one row per left id.

## samples

- `samples`: `sample_id`, `site` text
- `sites`: `site` text, `city` text
- Link: `site`. A site code is three capital letters and two digits, for example `KRT07`. In
  `samples` it is written either bare or with the prefix `LAB-` (`LAB-KRT07`); both mean the same
  site. In `sites` it is always bare.
- Valid when `site` is unique in `sites`, codes are written as above, and every sample's site is
  listed.
- Correct: each sample gets `city`, the city of its site.

## devices

- `devices`: `device_id`, `device` text
- `installs`: `device` text, `version` text
- Link: `device`. A version is `major.minor`, two whole numbers from 0 to 99 written without
  leading zeros, for example `3.4` or `12.0`. Versions are ordered by major number, then by minor
  number. A device may have no install.
- Valid when `device` is unique in `devices`, `(device, version)` is unique in `installs`, versions
  are written as above, and every installed device is listed in `devices`.
- Correct: each device gets `version`, its latest installed version, or a missing value.

## deliveries

- `deliveries`: `delivery_id`, `block` integer from 1 to 5,000, `flat` integer from 1 to 999
- `residents`: `block` integer from 1 to 5,000, `flat` integer from 1 to 999, `resident` text
- Link: `block` and `flat` together. A flat may have no registered resident.
- Valid when `(block, flat)` is unique in `residents`.
- Correct: each delivery gets `resident`, the resident of its flat, or a missing value.

## checkouts

- `checkouts`: `checkout_id`, `tool` text, `out_at`, `back_at`
- `tools`: `tool` text, `hourly_fee` integer from 1 to 500
- Link: `tool`. `out_at` and `back_at` are seconds since the start of the rental year, from 0 to
  31,536,000. A tool may be kept for at most 30 days (2,592,000 seconds).
- Valid when `tool` is unique in `tools`, every checked-out tool is listed, and
  `0 <= back_at - out_at <= 2,592,000`.
- Correct: each checkout gets `fee`, the `hourly_fee` times the number of started hours between
  `out_at` and `back_at` (0 seconds is 0 hours, 1 to 3,600 seconds is 1 hour, and so on).

## parcels

- `parcels`: `parcel_id`, `carrier` text, `grams` integer from 1 to 30,000
- `fees`: `carrier` text, `band` text, `fee` integer from 1 to 10,000
- Link: `carrier`, and the parcel's weight band. Bands are `small` (1 to 500 g), `medium` (501 to
  5,000 g) and `large` (5,001 to 30,000 g).
- Valid when `(carrier, band)` is unique in `fees`, every carrier in `fees` has all three bands,
  and every parcel's carrier is listed.
- Correct: each parcel gets `fee`, its carrier's fee for its weight band.

## expenses

- `expenses`: `expense_id`, `employee` text, `cents` integer from 1 to 100,000,000
- `staff`: `employee` text, `limit_cents` integer from 0 to 100,000,000
- Link: `employee`. An employee without an entry in `staff` has a limit of 0.
- Valid when `employee` is unique in `staff`.
- Correct: each expense gets `excess`, the part of `cents` above the employee's limit, or 0.
