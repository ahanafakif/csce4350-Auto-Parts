BEGIN;

CREATE TABLE IF NOT EXISTS checkout_request (
    customer_id INTEGER NOT NULL,
    request_id UUID NOT NULL,
    payload_hash VARCHAR(64) NOT NULL,
    order_id INTEGER,
    response_body JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT pk_checkout_request
        PRIMARY KEY (customer_id, request_id),

    CONSTRAINT fk_checkout_request_customer
        FOREIGN KEY (customer_id)
        REFERENCES customer (customer_id)
        ON DELETE CASCADE,

    CONSTRAINT fk_checkout_request_order
        FOREIGN KEY (order_id)
        REFERENCES customer_order (order_id)
        ON DELETE RESTRICT,

    CONSTRAINT uq_checkout_request_order
        UNIQUE (order_id),

    CONSTRAINT ck_checkout_request_result
        CHECK (
            (order_id IS NULL AND response_body IS NULL)
            OR
            (order_id IS NOT NULL AND response_body IS NOT NULL)
        )
);

COMMIT;