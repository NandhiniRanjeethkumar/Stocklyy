# Permanent Closed-TEST Quarantine Lock

- Approved development horizon ceiling: `Date <= 2022-06-24`
- Quarantined partitions (NEVER fetched, stored, or inspected): `PURGE_2` (`2022-06-27..2022-07-01`) and `TEST` (`2022-07-04..2023-12-29`).
- Enforcement: All upstream API calls set `end='2022-06-25'` (exclusive) and assert `max(Date) <= '2022-06-24'` before writing raw files.
