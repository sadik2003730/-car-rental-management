CREATE TABLE branches (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code text NOT NULL UNIQUE CHECK (code = upper(btrim(code)) AND code <> ''),
    name text NOT NULL CHECK (btrim(name) <> ''),
    address text NOT NULL CHECK (btrim(address) <> ''),
    phone text CHECK (btrim(phone) <> '')
);

CREATE TABLE car_models (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    make text NOT NULL CHECK (btrim(make) <> ''),
    model_name text NOT NULL CHECK (btrim(model_name) <> ''),
    model_year smallint NOT NULL CHECK (model_year BETWEEN 1000 AND 9999),
    daily_rate numeric(12,2) NOT NULL CHECK (daily_rate > 0 AND daily_rate < 'Infinity'),
    UNIQUE (make, model_name, model_year)
);

CREATE TABLE cars (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    branch_id bigint NOT NULL REFERENCES branches ON UPDATE RESTRICT ON DELETE RESTRICT,
    model_id bigint NOT NULL REFERENCES car_models ON UPDATE RESTRICT ON DELETE RESTRICT,
    plate text NOT NULL UNIQUE CHECK (plate = upper(btrim(plate)) AND plate <> ''),
    mileage_km integer NOT NULL CHECK (mileage_km >= 0),
    is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE customers (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name text NOT NULL CHECK (btrim(full_name) <> ''),
    phone text NOT NULL CHECK (btrim(phone) <> ''),
    email text CHECK (btrim(email) <> ''),
    license_number text NOT NULL UNIQUE
        CHECK (license_number = upper(btrim(license_number)) AND license_number <> ''),
    license_expires_on date NOT NULL CHECK (isfinite(license_expires_on))
);

CREATE TABLE maintenance_records (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    car_id bigint NOT NULL REFERENCES cars ON UPDATE RESTRICT ON DELETE RESTRICT,
    starts_at timestamptz NOT NULL CHECK (isfinite(starts_at)),
    ends_at timestamptz NOT NULL CHECK (isfinite(ends_at)),
    description text NOT NULL CHECK (btrim(description) <> ''),
    completed_at timestamptz CHECK (isfinite(completed_at)),
    completion_notes text CHECK (btrim(completion_notes) <> ''),
    CHECK (starts_at < ends_at),
    CHECK ((completed_at IS NULL AND completion_notes IS NULL)
        OR (completed_at IS NOT NULL AND completed_at >= starts_at))
);

CREATE TABLE reservations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    car_id bigint NOT NULL REFERENCES cars ON UPDATE RESTRICT ON DELETE RESTRICT,
    customer_id bigint NOT NULL REFERENCES customers ON UPDATE RESTRICT ON DELETE RESTRICT,
    branch_id bigint NOT NULL REFERENCES branches ON UPDATE RESTRICT ON DELETE RESTRICT,
    starts_at timestamptz NOT NULL CHECK (isfinite(starts_at)),
    ends_at timestamptz NOT NULL CHECK (isfinite(ends_at)),
    status text NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed','cancelled','converted')),
    created_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(created_at)),
    cancelled_at timestamptz CHECK (isfinite(cancelled_at)),
    review_required boolean NOT NULL DEFAULT false,
    UNIQUE (id, car_id),
    CHECK (created_at <= starts_at AND starts_at < ends_at),
    CHECK ((status = 'cancelled' AND cancelled_at IS NOT NULL AND cancelled_at >= created_at)
        OR (status <> 'cancelled' AND cancelled_at IS NULL)),
    CHECK (NOT review_required OR status = 'confirmed')
);

CREATE TABLE rentals (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reservation_id bigint NOT NULL UNIQUE,
    car_id bigint NOT NULL REFERENCES cars ON UPDATE RESTRICT ON DELETE RESTRICT,
    picked_up_at timestamptz NOT NULL CHECK (isfinite(picked_up_at)),
    due_at timestamptz NOT NULL CHECK (isfinite(due_at)),
    returned_at timestamptz CHECK (isfinite(returned_at)),
    pickup_km integer NOT NULL CHECK (pickup_km >= 0),
    return_km integer,
    daily_rate numeric(12,2) NOT NULL CHECK (daily_rate > 0 AND daily_rate < 'Infinity'),
    total_charge numeric(12,2) CHECK (total_charge < 'Infinity'),
    FOREIGN KEY (reservation_id, car_id) REFERENCES reservations(id, car_id)
        ON UPDATE RESTRICT ON DELETE RESTRICT,
    CHECK (picked_up_at < due_at),
    CHECK ((returned_at IS NULL AND return_km IS NULL AND total_charge IS NULL)
        OR (returned_at IS NOT NULL AND return_km IS NOT NULL AND total_charge IS NOT NULL
            AND returned_at > picked_up_at AND return_km >= pickup_km AND total_charge >= daily_rate))
);

CREATE TABLE extras (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    unit_price numeric(12,2) NOT NULL CHECK (unit_price >= 0 AND unit_price < 'Infinity'),
    is_active boolean NOT NULL DEFAULT true
);

CREATE TABLE rental_extras (
    rental_id bigint NOT NULL REFERENCES rentals ON UPDATE RESTRICT ON DELETE RESTRICT,
    extra_id bigint NOT NULL REFERENCES extras ON UPDATE RESTRICT ON DELETE RESTRICT,
    quantity integer NOT NULL CHECK (quantity > 0),
    unit_price numeric(12,2) NOT NULL CHECK (unit_price >= 0 AND unit_price < 'Infinity'),
    PRIMARY KEY (rental_id, extra_id)
);

CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE
        CHECK (username = lower(btrim(username) COLLATE "C") AND username <> ''),
    display_name text NOT NULL CHECK (btrim(display_name) <> ''),
    password_hash text NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
    role text NOT NULL CHECK (role IN ('Admin','Staff')),
    is_active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(created_at)),
    updated_at timestamptz NOT NULL DEFAULT now() CHECK (isfinite(updated_at)),
    CHECK (updated_at >= created_at)
);

CREATE TABLE payments (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    rental_id bigint NOT NULL REFERENCES rentals ON UPDATE RESTRICT ON DELETE RESTRICT,
    paid_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(paid_at)),
    amount numeric(12,2) NOT NULL CHECK (amount > 0 AND amount < 'Infinity'),
    method text NOT NULL CHECK (btrim(method) <> ''),
    recorded_by bigint NOT NULL REFERENCES users ON UPDATE RESTRICT ON DELETE RESTRICT,
    request_id uuid NOT NULL UNIQUE
);

CREATE TABLE admin_audit_log (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor_id bigint REFERENCES users ON UPDATE RESTRICT ON DELETE RESTRICT,
    target_user_id bigint REFERENCES users ON UPDATE RESTRICT ON DELETE RESTRICT,
    action text NOT NULL CHECK (action IN ('setup','upgrade','bootstrap','create_user',
        'edit_user','set_role','set_active')),
    outcome text NOT NULL CHECK (outcome IN ('success','denied','failed')),
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(occurred_at)),
    old_role text CHECK (old_role IN ('Admin','Staff')),
    new_role text CHECK (new_role IN ('Admin','Staff')),
    old_active boolean,
    new_active boolean,
    schema_version integer CHECK (schema_version > 0),
    CHECK ((actor_id IS NULL) = (action IN ('setup','bootstrap'))),
    CHECK ((schema_version IS NOT NULL) = (action IN ('setup','upgrade'))),
    CHECK (action <> 'setup' OR schema_version = 1),
    CHECK (action <> 'upgrade' OR schema_version > 1),
    CHECK (schema_version IS NULL OR target_user_id IS NULL),
    CHECK (outcome <> 'success' OR schema_version IS NOT NULL OR target_user_id IS NOT NULL),
    CHECK (CASE
        WHEN outcome <> 'success' OR action IN ('setup','upgrade','edit_user')
            THEN num_nonnulls(old_role,new_role,old_active,new_active) = 0
        WHEN action IN ('bootstrap','create_user')
            THEN old_role IS NULL AND old_active IS NULL AND new_role IS NOT NULL
                AND new_active IS NOT NULL AND (action <> 'bootstrap' OR (new_role='Admin' AND new_active))
        WHEN action = 'set_role'
            THEN old_role IS NOT NULL AND new_role IS NOT NULL AND old_role <> new_role
                AND old_active IS NULL AND new_active IS NULL
        WHEN action = 'set_active'
            THEN old_active IS NOT NULL AND new_active IS NOT NULL AND old_active <> new_active
                AND old_role IS NULL AND new_role IS NULL
        ELSE false END)
);

CREATE TABLE schema_migrations (
    version integer PRIMARY KEY CHECK (version >= 1),
    name text NOT NULL UNIQUE CHECK (btrim(name) <> ''),
    applied_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(applied_at)),
    applied_by bigint REFERENCES users ON UPDATE RESTRICT ON DELETE RESTRICT,
    CHECK ((version = 1) = (applied_by IS NULL))
);
