-- Builds the practice data in the `exam` database. Run on reset.
-- The candidate creates their own tables alongside these.

CREATE TABLE exam.deliveries (
    delivery_id UInt64,
    depot_id UInt32,
    delivery_date Date,
    country String,
    service String,
    fee Float64,
    status String
) ENGINE = MergeTree ORDER BY (delivery_date, delivery_id);

INSERT INTO exam.deliveries
SELECT
    number + 1,
    toUInt32(rand(1) % 200 + 1),
    toDate('2025-01-01') + rand(2) % 365,
    arrayElement(['UK', 'FR', 'DE', 'US', 'IN'], rand(3) % 5 + 1),
    arrayElement(['express', 'standard', 'economy', 'freight', 'same_day', 'bulk'], rand(4) % 6 + 1),
    round(rand(5) % 50000 / 100 + 5, 2),
    arrayElement(['delivered', 'delivered', 'delivered', 'in_transit', 'failed'], rand(6) % 5 + 1)
FROM numbers(30000);

CREATE TABLE exam.courier_raw (
    courier_id UInt32,
    email String,
    updated_at DateTime
) ENGINE = MergeTree ORDER BY (courier_id, updated_at);

INSERT INTO exam.courier_raw VALUES
    (1, 'a@example.com', '2025-01-01 10:00:00'),
    (1, 'a2@example.com', '2025-02-01 09:00:00'),
    (2, 'b@example.com', '2025-01-15 12:00:00'),
    (2, 'b@example.com', '2025-01-10 12:00:00'),
    (3, 'c@example.com', '2025-03-03 08:00:00');

CREATE TABLE exam.raw_delivery (
    delivery_id String,
    delivery_date String,
    fee String,
    status String
) ENGINE = MergeTree ORDER BY delivery_id;

INSERT INTO exam.raw_delivery VALUES
    ('1', '2025-01-05', '19.99', 'delivered'),
    ('2', '2025-01-06', '', 'delivered'),
    ('3', '2025-02-28', '5.00', 'in_transit'),
    ('4', '2025-02-10', '100.50', 'failed'),
    ('5', '2025-03-01', '7', 'delivered');

CREATE TABLE exam.depots (
    depot_id UInt32,
    name String,
    country String
) ENGINE = MergeTree ORDER BY depot_id;

INSERT INTO exam.depots
SELECT toUInt32(number + 1), concat('Depot ', toString(number + 1)), arrayElement(['UK', 'FR', 'DE', 'US', 'IN'], number % 5 + 1)
FROM numbers(200);

-- Added for the deduplication and JSON questions.
CREATE TABLE exam.account_changes (
    account_id UInt32,
    status String,
    version UInt32,
    deleted UInt8
) ENGINE = MergeTree ORDER BY (account_id, version);
INSERT INTO exam.account_changes VALUES
    (1, 'open', 1, 0),
    (1, 'frozen', 2, 0),
    (2, 'open', 1, 0),
    (2, 'open', 2, 1),
    (3, 'open', 1, 0),
    (4, 'open', 1, 0),
    (4, 'closed', 2, 1),
    (4, 'open', 3, 0);
CREATE TABLE exam.events_json (
    event_id UInt32,
    payload String
) ENGINE = MergeTree ORDER BY event_id;
INSERT INTO exam.events_json
SELECT toUInt32(number + 1),
       concat('{"user": ', toString(number % 10), ', "action": "', arrayElement(['click', 'view', 'buy'], number % 3 + 1),
              '", "value": ', toString((number % 7) * 1.5), '}')
FROM numbers(60);

-- Added for the sorting key and compact type questions.
CREATE TABLE exam.web_logs (
    ts DateTime,
    service String,
    level String,
    user_id UInt32,
    message String
) ENGINE = MergeTree ORDER BY ts;
INSERT INTO exam.web_logs
SELECT toDateTime('2025-01-01 00:00:00') + number * 60,
       arrayElement(['api', 'web', 'worker', 'db'], number % 4 + 1),
       arrayElement(['debug', 'info', 'notice', 'warn', 'error', 'fatal'], intDiv(number, 4) % 6 + 1),
       toUInt32(rand() % 5000),
       concat('event ', toString(number))
FROM numbers(200000);
CREATE TABLE exam.raw_requests (
    ts String,
    method String,
    path String,
    status_code String,
    bytes String,
    duration_ms String,
    retries String
) ENGINE = MergeTree ORDER BY ts;
INSERT INTO exam.raw_requests
SELECT toString(toDateTime('2025-03-01 00:00:00') + number * 30),
       arrayElement(['GET', 'POST', 'PUT', 'DELETE'], number % 4 + 1),
       concat('/item/', toString(number % 977)),
       arrayElement(['200', '201', '301', '404', '500'], number % 5 + 1),
       toString(1000 + (number * 7919) % 1900000),
       toString((number * 37) % 60000),
       toString(number % 4)
FROM numbers(2000);
