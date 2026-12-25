"""Post-create_all schema bits SQLAlchemy cannot express (indexes, enums). Safe on empty DB."""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.orm import Session


def ensure_database_schema(db: Session) -> None:
    """Idempotent extras after Base.metadata.create_all — new servers need no separate migration scripts."""
    db.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_enum
                WHERE enumlabel = 'finished'
                AND enumtypid = (SELECT oid FROM pg_type WHERE typname = 'orderstatus')
            ) THEN
                ALTER TYPE orderstatus ADD VALUE 'finished';
            END IF;
        END $$;
    """))

    db.execute(text("ALTER TABLE users DROP CONSTRAINT IF EXISTS users_email_key"))
    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_admin_email_unique "
        "ON users (email) WHERE is_admin = true"
    ))
    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_staff_email_business_unique "
        "ON users (email, created_by_id) WHERE is_admin = false AND created_by_id IS NOT NULL"
    ))

    for con in (
        "app_settings_business_id_key",
        "uq_app_settings_business_id",
        "app_settings_business_id_unique",
    ):
        db.execute(text(f"ALTER TABLE app_settings DROP CONSTRAINT IF EXISTS {con}"))
    db.execute(text("DROP INDEX IF EXISTS ix_app_settings_business_id"))
    db.execute(text(
        "CREATE INDEX IF NOT EXISTS ix_app_settings_business_id ON app_settings (business_id)"
    ))
    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_app_settings_store_id "
        "ON app_settings (store_id) WHERE store_id IS NOT NULL"
    ))

    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_product_store_yandex_id "
        "ON products (store_id, yandex_market_id) "
        "WHERE yandex_market_id IS NOT NULL AND yandex_market_id <> ''"
    ))
    db.execute(text(
        "CREATE UNIQUE INDEX IF NOT EXISTS uq_product_store_yandex_sku "
        "ON products (store_id, yandex_market_sku) "
        "WHERE yandex_market_sku IS NOT NULL AND yandex_market_sku <> ''"
    ))

    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_products_yandex_market_id ON products(yandex_market_id)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_products_yandex_market_sku ON products(yandex_market_sku)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_products_store_id ON products (store_id)
    """))

    db.execute(text("""
        ALTER TABLE orders DROP CONSTRAINT IF EXISTS orders_yandex_order_id_key
    """))
    db.execute(text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.table_constraints
                WHERE table_name = 'orders' AND constraint_name = 'uq_order_yandex_product'
            ) THEN
                ALTER TABLE orders
                ADD CONSTRAINT uq_order_yandex_product UNIQUE (yandex_order_id, product_id);
            END IF;
        END $$;
    """))

    db.execute(text("""
        CREATE UNIQUE INDEX IF NOT EXISTS uq_chat_msg_sender_biz_mid
        ON chat_message_senders (business_id, yandex_message_id)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_chat_message_senders_order_id ON chat_message_senders(order_id)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_chat_read_status_order_id ON chat_read_status(order_id)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_product_cost_history_product_id ON product_cost_history(product_id)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS idx_product_cost_history_dates
        ON product_cost_history(product_id, start_date, end_date)
    """))
    db.execute(text("""
        ALTER TABLE products
        ADD COLUMN IF NOT EXISTS marketplace_purchase_links JSONB NOT NULL DEFAULT '{}'::jsonb
    """))
    db.execute(text("""
        UPDATE products
        SET marketplace_purchase_links = jsonb_build_object('yandex', yandex_purchase_link)
        WHERE yandex_purchase_link IS NOT NULL
          AND btrim(yandex_purchase_link) <> ''
          AND (marketplace_purchase_links IS NULL OR marketplace_purchase_links = '{}'::jsonb)
    """))

    db.execute(text("""
        CREATE TABLE IF NOT EXISTS order_activation_deliveries (
            id SERIAL PRIMARY KEY,
            business_id INTEGER NOT NULL REFERENCES users(id),
            yandex_order_id VARCHAR NOT NULL,
            manual_activation_keys JSONB,
            skip_greeting BOOLEAN NOT NULL DEFAULT FALSE,
            greeting_retrying BOOLEAN NOT NULL DEFAULT FALSE,
            greeting_last_error TEXT,
            next_greeting_retry_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ DEFAULT now(),
            updated_at TIMESTAMPTZ,
            CONSTRAINT uq_activation_delivery_order UNIQUE (business_id, yandex_order_id)
        )
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_order_activation_deliveries_retry
        ON order_activation_deliveries (greeting_retrying, next_greeting_retry_at)
        WHERE greeting_retrying = TRUE
    """))

    db.execute(text("""
        ALTER TABLE products
        ADD COLUMN IF NOT EXISTS fulfillment_mode VARCHAR(32) NOT NULL DEFAULT 'inventory'
    """))
    db.execute(text("""
        ALTER TABLE products
        ADD COLUMN IF NOT EXISTS supply_offers JSONB NOT NULL DEFAULT '[]'::jsonb
    """))
    db.execute(text("""
        ALTER TABLE orders
        ADD COLUMN IF NOT EXISTS marketplace_delivery_snapshot JSONB
    """))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS fulfillment_templates (
            id SERIAL PRIMARY KEY,
            business_id INTEGER NOT NULL REFERENCES users(id),
            family VARCHAR(64) NOT NULL,
            name VARCHAR NOT NULL,
            buyer_slip_html TEXT NOT NULL,
            staff_markdown TEXT NOT NULL,
            activate_till_days INTEGER NOT NULL DEFAULT 30,
            version INTEGER NOT NULL DEFAULT 1,
            created_at TIMESTAMPTZ DEFAULT now(),
            updated_at TIMESTAMPTZ
        )
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_fulfillment_templates_business_family
        ON fulfillment_templates (business_id, family)
    """))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS product_fulfillment_profiles (
            id SERIAL PRIMARY KEY,
            product_id INTEGER NOT NULL REFERENCES products(id),
            template_id INTEGER NOT NULL REFERENCES fulfillment_templates(id),
            shop_parser_overrides JSONB NOT NULL DEFAULT '{}'::jsonb,
            activate_till_days INTEGER,
            created_at TIMESTAMPTZ DEFAULT now(),
            CONSTRAINT uq_product_fulfillment_profile UNIQUE (product_id)
        )
    """))
    db.execute(text("""
        CREATE TABLE IF NOT EXISTS supply_fulfillment_jobs (
            id SERIAL PRIMARY KEY,
            business_id INTEGER NOT NULL REFERENCES users(id),
            order_id INTEGER NOT NULL REFERENCES orders(id),
            marketplace VARCHAR(32) NOT NULL DEFAULT 'yandex',
            marketplace_order_id VARCHAR NOT NULL,
            status VARCHAR(32) NOT NULL DEFAULT 'queued',
            chosen_offer JSONB,
            supplier_order_ref VARCHAR,
            error_code VARCHAR,
            error_detail TEXT,
            attempt_log JSONB NOT NULL DEFAULT '[]'::jsonb,
            parsed_payload JSONB,
            email_deadline_at TIMESTAMPTZ,
            alert_sent BOOLEAN NOT NULL DEFAULT FALSE,
            created_at TIMESTAMPTZ DEFAULT now(),
            updated_at TIMESTAMPTZ
        )
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_supply_jobs_status ON supply_fulfillment_jobs (status)
    """))
    db.execute(text("""
        CREATE INDEX IF NOT EXISTS ix_supply_jobs_order ON supply_fulfillment_jobs (order_id)
    """))

    db.commit()