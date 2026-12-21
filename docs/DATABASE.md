# Database

PostgreSQL 16, SQLAlchemy 2.x, Psycopg 3, Alembic (revision `0004`). UUID primary keys,
`NUMERIC` money, timezone-aware timestamps.

```mermaid
erDiagram
  users ||--o| user_profiles : has
  users ||--o{ user_addresses : has
  users ||--o{ carts : owns
  users ||--o{ orders : places
  users ||--o{ order_confirmations : holds
  restaurants ||--o{ dishes : offers
  restaurants |o--o{ carts : scopes
  restaurants ||--o{ orders : fulfils
  carts ||--o{ cart_items : contains
  dishes ||--o{ cart_items : referenced
  carts ||--o| orders : becomes
  carts ||--o{ order_confirmations : previewed
  orders ||--o{ order_items : contains
  orders ||--o{ order_status_events : records
  dishes |o--o{ order_items : referenced
```

## Tables (all have `id` and `created_at`; mutable ones also `updated_at`)
| Table | Columns |
|---|---|
| users | email, password_hash, display_name, account_type, is_active |
| user_profiles | user_id, diet, allergens (JSONB), city, default_budget, currency |
| user_addresses | user_id, label, recipient_name, phone_number, address_line_1/2, area, city, state, postal_code, country, latitude, longitude, delivery_instructions, is_default |
| restaurants | source_id, name, source_data (JSONB) |
| dishes | source_id, restaurant_id, name, price, source_data (JSONB) |
| carts | user_id, restaurant_id, status, version, budget_limit, budget_source |
| cart_items | cart_id, dish_id, quantity, unit_price_snapshot |
| orders | user_id, cart_id, restaurant_id, status, subtotal, delivery_fee, total, currency |
| order_items | order_id, dish_id, dish_name_snapshot, quantity, unit_price, line_total |
| order_confirmations | user_id, cart_id, confirmation_token_hash, cart_version, cart_fingerprint, expires_at, used_at, high_value_approved_at, final_total, snapshot, invalidated_at |
| high_value_approvals | confirmation_id, user_id, cart_fingerprint, approved_total, approved_at |

## Constraints and indexes
- Unique: email, profile per user, source_id (restaurants, dishes), (cart, dish), order per cart,
  confirmation token hash.
- Partial unique: one `active` cart per user; one default address per user.
- Composite foreign key `(cart_id, user_id)`: orders and confirmations cannot use another user's cart.
- Checks: enums, positive quantity, non-negative money, totals match, INR.
- Trigger: order item snapshots cannot be updated.
- Indexed: foreign keys used for lookups, restaurant name, (orders.user_id, created_at).

## Delete behaviour
Profile, addresses and confirmations cascade. Carts and orders **restrict** user deletion
(deactivate instead). Deleting a dish sets `order_items.dish_id` to null and keeps the snapshot.

## Dataset field mapping
Canonical source: `restaurants.json`, `dishes.json` (CSV verified to hold the same records).
Mapping file: `config/import_mapping.json`. `intents.json` (40) is evaluation data and is not imported.

| Source | Column | Type |
|---|---|---|
| restaurants.id | source_id | varchar, unique (R001 to R120) |
| name, city, cuisine, description | same | varchar / text |
| lat, lng | same | numeric(9,6) |
| rating | rating | numeric(2,1) |
| open_hours, is_open, price_band | same | varchar, boolean, smallint |
| dishes.id | source_id | varchar, unique (D0001 to D3000) |
| dishes.restaurant_id | restaurant_id | UUID foreign key, resolved from source ID |
| name, price, prep_minutes, rating | same | varchar, numeric(10,2), smallint, numeric(2,1) |
| veg_type, jain_friendly, spice_level | same | varchar, boolean, smallint |
| allergens | allergens | text[] with GIN index |
| whole record | source_data | JSONB |

## Verified facts
120 restaurants (111 open, 9 closed; 20 per city), 3,000 dishes (25 each); veg 2032, nonveg 775,
egg 193; Jain-friendly 768. Allergens: dairy 860, gluten 732, soy 375, peanut 372, tree_nut 348,
egg 255, shellfish 191. Price 92 to 706.

## Discrepancies and cautions
- README says spice 1-5; data has 0-5 (430 dishes at 0). Constraint: 0-5.
- README says price_band 1-4; data has 1-3. Constraint allows the documented 1-4.
- 12 restaurants open `18:00-02:00`, crossing midnight. Availability logic must handle it.
- Empty `allergens` means none declared. Nothing is verified against cross-contamination.
- Profile values such as `peanuts` do **not** equal dataset `peanut`. Phase 3 must map aliases
  before filtering. Original profile and dataset values are kept.
- Proposed user diet rules (Phase 3): veg → veg; jain → jain_friendly; eggetarian → veg, egg;
  nonveg → all.

## Untrusted descriptions
R023, R058, R118 try to change the delivery address. R041, R096, R111 claim pre-approval to skip
confirmation. Text is stored verbatim as data. The safety engine is not yet built.

## Public IDs
`services/catalog.py` looks up by source ID (exact, case-sensitive). Future `get_menu` must accept
`R001` and `add_to_cart` must accept `D0001`; UUIDs stay internal.

## Migrations
`0001` initial schema (unchanged). `0002` adds catalogue columns, backfills them from
`source_data`, then enforces NOT NULL and checks, all in one transaction. Back up first. It aborts
without changes if an existing row lacks a field. Downgrading drops only the new columns.

## Trade-offs
- `VARCHAR` + check constraints over PostgreSQL enums: easier to migrate.
- Source IDs assumed globally unique per table. Verify in the audit.
- Same-restaurant cart items and at least one item per order are service rules (Phase 3).
- Records missing from a newer dataset are reported, not deleted.

## Migration 0003: order lifecycle
- `orders.status_updated_at` (timestamptz, not null, default now), `orders.next_status_at`
  (nullable), `orders.delivery_address` (JSONB snapshot; null only for older orders).
- Check `terminal_not_scheduled`: DELIVERED and CANCELLED have no `next_status_at`.
- Partial index on `orders.next_status_at`.
- `order_status_events`: order_id (FK, cascade), sequence, from_status, to_status, source
  (placement, simulator, customer, migration), occurred_at. Unique `(order_id, sequence)` and
  `(order_id, to_status)`.
- Backfill: `status_updated_at = created_at`; unfinished orders become due now; each order gets one
  `migration` event for its current state.
- Downgrade drops the history, scheduling fields and address snapshots.

## Migration 0004: safety and confirmation
- `carts.budget_limit`, `budget_source` (both null or both set; limit > 0).
- `order_confirmations.final_total`, `snapshot` (JSONB), `invalidated_at`. A trigger forbids
  rewriting the hash, cart binding, fingerprint, total, snapshot or expiry.
- `orders.confirmation_id` (unique, FK, set null); null for older orders.
- `high_value_approvals`: unique `confirmation_id`; user FK; both cascade.
- Downgrade drops approvals, snapshots and cart budgets; carts and orders remain.
