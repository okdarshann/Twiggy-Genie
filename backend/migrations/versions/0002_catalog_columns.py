"""Catalogue columns from the official dataset.

Additive: columns are added as nullable, backfilled from source_data, then made
required. PostgreSQL runs this in one transaction, so any failure changes nothing.

Revision ID: 0002
Revises: 0001
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _columns() -> dict[str, list[tuple[str, sa.types.TypeEngine, str]]]:
    """(column, type, backfill expression) per table."""
    def text(key):
        return f"source_data->>'{key}'"

    def cast(key, kind):
        return f"(source_data->>'{key}')::{kind}"

    return {
        "restaurants": [
            ("city", sa.String(100), text("city")),
            ("cuisine", sa.String(100), text("cuisine")),
            ("description", sa.Text(), text("description")),
            ("lat", sa.Numeric(9, 6), cast("lat", "numeric")),
            ("lng", sa.Numeric(9, 6), cast("lng", "numeric")),
            ("rating", sa.Numeric(2, 1), cast("rating", "numeric")),
            ("open_hours", sa.String(11), text("open_hours")),
            ("is_open", sa.Boolean(), cast("is_open", "boolean")),
            ("price_band", sa.SmallInteger(), cast("price_band", "smallint")),
        ],
        "dishes": [
            ("veg_type", sa.String(10), text("veg_type")),
            ("jain_friendly", sa.Boolean(), cast("jain_friendly", "boolean")),
            ("spice_level", sa.SmallInteger(), cast("spice_level", "smallint")),
            ("allergens", postgresql.ARRAY(sa.Text()),
             "CASE WHEN jsonb_typeof(source_data->'allergens') = 'array' THEN "
             "ARRAY(SELECT jsonb_array_elements_text(source_data->'allergens')) END"),
            ("prep_minutes", sa.SmallInteger(), cast("prep_minutes", "smallint")),
            ("rating", sa.Numeric(2, 1), cast("rating", "numeric")),
        ],
    }


CHECKS = {
    "restaurants": {
        "lat": "lat BETWEEN -90 AND 90",
        "lng": "lng BETWEEN -180 AND 180",
        "rating": "rating BETWEEN 0 AND 5",
        "price_band": "price_band BETWEEN 1 AND 4",
    },
    "dishes": {
        "veg_type": "veg_type IN ('veg', 'egg', 'nonveg')",
        "spice_level": "spice_level BETWEEN 0 AND 5",
        "prep_minutes": "prep_minutes >= 0",
        "rating": "rating BETWEEN 0 AND 5",
    },
}


def upgrade() -> None:
    for table, columns in _columns().items():
        for name, kind, _ in columns:
            op.add_column(table, sa.Column(name, kind, nullable=True))
        assignments = ", ".join(f"{name} = {expression}" for name, _, expression in columns)
        op.execute(f"UPDATE {table} SET {assignments}")
        for name, _, _ in columns:
            op.alter_column(table, name, nullable=False)
        for name, condition in CHECKS[table].items():
            op.create_check_constraint(op.f(f"ck_{table}_{name}"), table, condition)
    op.create_index("ix_restaurants_city_cuisine", "restaurants", ["city", "cuisine"])
    op.create_index("ix_dishes_allergens", "dishes", ["allergens"], postgresql_using="gin")


def downgrade() -> None:
    """Drops only the new columns; their values remain in source_data."""
    op.drop_index("ix_dishes_allergens", table_name="dishes")
    op.drop_index("ix_restaurants_city_cuisine", table_name="restaurants")
    for table, columns in _columns().items():
        for name, _, _ in columns:
            op.drop_column(table, name)  # Also drops that column's check constraint.
