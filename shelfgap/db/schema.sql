-- ShelfGap database schema (PostgreSQL)

CREATE TABLE IF NOT EXISTS products (
    upc             TEXT PRIMARY KEY,
    walmart_id      TEXT,
    asin            TEXT,
    title           TEXT NOT NULL DEFAULT '',
    brand           TEXT NOT NULL DEFAULT '',
    category        TEXT NOT NULL DEFAULT '',
    image_url       TEXT NOT NULL DEFAULT '',
    first_seen      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_updated    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_products_asin ON products (asin);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products (brand);

-- Point-in-time price snapshots for history tracking
CREATE TABLE IF NOT EXISTS price_history (
    id              SERIAL PRIMARY KEY,
    upc             TEXT NOT NULL REFERENCES products(upc),
    marketplace     TEXT NOT NULL,  -- 'walmart', 'amazon', 'ebay'
    price           NUMERIC(10,2) NOT NULL,
    seller_count    INT,
    stock_status    TEXT NOT NULL DEFAULT 'unknown',
    captured_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_price_history_upc ON price_history (upc, marketplace);
CREATE INDEX IF NOT EXISTS idx_price_history_time ON price_history (captured_at DESC);

-- All seller offers on a Walmart listing
CREATE TABLE IF NOT EXISTS walmart_offers (
    id              SERIAL PRIMARY KEY,
    upc             TEXT NOT NULL REFERENCES products(upc),
    seller_id       TEXT NOT NULL,
    seller_name     TEXT NOT NULL DEFAULT '',
    seller_type     TEXT NOT NULL DEFAULT '',
    price           NUMERIC(10,2) NOT NULL,
    shipping_price  NUMERIC(10,2) NOT NULL DEFAULT 0,
    condition       TEXT NOT NULL DEFAULT 'new',
    is_in_stock     BOOLEAN NOT NULL DEFAULT TRUE,
    captured_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_walmart_offers_upc ON walmart_offers (upc);

-- Distributor catalog products
CREATE TABLE IF NOT EXISTS distributor_catalog (
    id              SERIAL PRIMARY KEY,
    upc             TEXT NOT NULL,
    sku             TEXT NOT NULL DEFAULT '',
    title           TEXT NOT NULL DEFAULT '',
    brand           TEXT NOT NULL DEFAULT '',
    wholesale_price NUMERIC(10,2) NOT NULL,
    msrp            NUMERIC(10,2),
    case_pack       INT NOT NULL DEFAULT 1,
    minimum_order   INT NOT NULL DEFAULT 1,
    delivery_cost   NUMERIC(10,2) NOT NULL DEFAULT 0,
    distributor     TEXT NOT NULL,
    category        TEXT NOT NULL DEFAULT '',
    in_stock        BOOLEAN NOT NULL DEFAULT TRUE,
    last_updated    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE(upc, distributor)
);

CREATE INDEX IF NOT EXISTS idx_distributor_upc ON distributor_catalog (upc);

-- Scored opportunities
CREATE TABLE IF NOT EXISTS opportunities (
    id                  SERIAL PRIMARY KEY,
    upc                 TEXT NOT NULL REFERENCES products(upc),
    opportunity_type    TEXT NOT NULL,
    decision            TEXT NOT NULL,
    score_overall       NUMERIC(5,1) NOT NULL,
    score_profit        NUMERIC(5,1) NOT NULL,
    score_sell_through  NUMERIC(5,1) NOT NULL,
    score_competition   NUMERIC(5,1) NOT NULL,
    score_demand        NUMERIC(5,1) NOT NULL,
    score_stock_instab  NUMERIC(5,1) NOT NULL,
    score_supply_avail  NUMERIC(5,1) NOT NULL,
    buy_price           NUMERIC(10,2) NOT NULL,
    sell_price          NUMERIC(10,2) NOT NULL,
    net_profit          NUMERIC(10,2) NOT NULL,
    roi_pct             NUMERIC(7,2) NOT NULL,
    margin_pct          NUMERIC(7,2) NOT NULL,
    buy_marketplace     TEXT NOT NULL,
    sell_marketplace    TEXT NOT NULL,
    seller_count        INT NOT NULL DEFAULT 1,
    title               TEXT NOT NULL DEFAULT '',
    brand               TEXT NOT NULL DEFAULT '',
    category            TEXT NOT NULL DEFAULT '',
    product_url         TEXT NOT NULL DEFAULT '',
    distributor_name    TEXT,
    detected_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    alerted             BOOLEAN NOT NULL DEFAULT FALSE,
    notes               TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_opp_decision ON opportunities (decision);
CREATE INDEX IF NOT EXISTS idx_opp_type ON opportunities (opportunity_type);
CREATE INDEX IF NOT EXISTS idx_opp_score ON opportunities (score_overall DESC);
CREATE INDEX IF NOT EXISTS idx_opp_detected ON opportunities (detected_at DESC);
