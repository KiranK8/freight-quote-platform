-- V006: website users and their data in schema app.

CREATE TABLE app.web_user (
    user_id       text        PRIMARY KEY,
    email         citext      NOT NULL UNIQUE CHECK (email ~ '^[^@[:space:]]+@[^@[:space:]]+$'),
    name          text,
    customer_id   text,
    role          text        NOT NULL DEFAULT 'CUSTOMER' CHECK (role IN ('CUSTOMER', 'ANALYST', 'ADMIN')),
    status        text        NOT NULL DEFAULT 'PENDING' CHECK (status IN ('ACTIVE', 'PENDING', 'BLOCKED')),
    created_at    timestamptz NOT NULL DEFAULT now(),
    last_login_at timestamptz
);

COMMENT ON TABLE app.web_user IS 'One person who has logged in to the website.';
COMMENT ON COLUMN app.web_user.user_id IS 'User id from the login system (Keycloak subject)';
COMMENT ON COLUMN app.web_user.email IS 'Login e-mail, case-insensitive';
COMMENT ON COLUMN app.web_user.name IS 'Display name';
COMMENT ON COLUMN app.web_user.customer_id IS 'Linked customer; empty = guest or prospect';
COMMENT ON COLUMN app.web_user.role IS 'Access level: CUSTOMER, ANALYST, ADMIN';
COMMENT ON COLUMN app.web_user.status IS 'Account state: ACTIVE, PENDING, BLOCKED';
COMMENT ON COLUMN app.web_user.created_at IS 'First login';
COMMENT ON COLUMN app.web_user.last_login_at IS 'Most recent login';

-- ---------------------------------------------------------------------------
CREATE TABLE app.customer_domain (
    email_domain citext      PRIMARY KEY
                             CHECK (email_domain ~ '^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$'),
    customer_id  text        NOT NULL,
    approved_by  text        REFERENCES app.web_user (user_id) ON DELETE RESTRICT,
    approved_at  timestamptz,
    CONSTRAINT customer_domain_approved_together CHECK ((approved_by IS NULL) = (approved_at IS NULL))
);

COMMENT ON TABLE app.customer_domain IS 'One e-mail domain linked to one customer.';
COMMENT ON COLUMN app.customer_domain.email_domain IS 'Users with this e-mail domain belong to the customer';
COMMENT ON COLUMN app.customer_domain.customer_id IS 'Customer the domain belongs to';
COMMENT ON COLUMN app.customer_domain.approved_by IS 'Who approved the link';
COMMENT ON COLUMN app.customer_domain.approved_at IS 'When it was approved';

-- ---------------------------------------------------------------------------
CREATE TABLE app.saved_address (
    address_id  bigint  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     text    NOT NULL REFERENCES app.web_user (user_id) ON DELETE RESTRICT,
    label       text    NOT NULL,
    company     text,
    street      text    NOT NULL,
    plz         char(5) NOT NULL CHECK (plz ~ '^[0-9]{5}$'),
    city        text    NOT NULL,
    default_for text    NOT NULL DEFAULT 'NONE' CHECK (default_for IN ('PICKUP', 'DELIVERY', 'NONE')),
    CONSTRAINT saved_address_user_label_unique UNIQUE (user_id, label)
);
-- At most one default pickup and one default delivery address per user.
CREATE UNIQUE INDEX ux_saved_address_default
    ON app.saved_address (user_id, default_for) WHERE default_for <> 'NONE';

COMMENT ON TABLE app.saved_address IS 'One address saved by one user.';
COMMENT ON COLUMN app.saved_address.address_id IS 'Running number';
COMMENT ON COLUMN app.saved_address.user_id IS 'Owner of the address';
COMMENT ON COLUMN app.saved_address.label IS 'Name the user gives the address, e.g. Main warehouse';
COMMENT ON COLUMN app.saved_address.company IS 'Company at the address';
COMMENT ON COLUMN app.saved_address.street IS 'Street and house number';
COMMENT ON COLUMN app.saved_address.plz IS 'Postcode';
COMMENT ON COLUMN app.saved_address.city IS 'City';
COMMENT ON COLUMN app.saved_address.default_for IS 'Pre-filled as pickup or delivery address: PICKUP, DELIVERY, NONE';

-- Users may remove their own saved addresses (the only delete the API may do).
GRANT DELETE ON app.saved_address TO role_api;
