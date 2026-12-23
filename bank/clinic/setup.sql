-- Builds the practice data in the `exam` database. Run on reset.
-- The candidate creates their own tables alongside these.

CREATE TABLE exam.visits (
    visit_id UInt64,
    patient_id UInt32,
    visit_date Date,
    country String,
    treatment String,
    cost Float64,
    status String
) ENGINE = MergeTree ORDER BY (visit_date, visit_id);

INSERT INTO exam.visits
SELECT
    number + 1,
    toUInt32(rand(1) % 200 + 1),
    toDate('2025-01-01') + rand(2) % 365,
    arrayElement(['UK', 'FR', 'DE', 'US', 'IN'], rand(3) % 5 + 1),
    arrayElement(['checkup', 'physio', 'dental', 'radiology', 'optics', 'cardio'], rand(4) % 6 + 1),
    round(rand(5) % 50000 / 100 + 5, 2),
    arrayElement(['attended', 'attended', 'attended', 'booked', 'no_show'], rand(6) % 5 + 1)
FROM numbers(30000);

CREATE TABLE exam.patient_record_raw (
    patient_record_id UInt32,
    email String,
    updated_at DateTime
) ENGINE = MergeTree ORDER BY (patient_record_id, updated_at);

INSERT INTO exam.patient_record_raw VALUES
    (1, 'a@example.com', '2025-01-01 10:00:00'),
    (1, 'a2@example.com', '2025-02-01 09:00:00'),
    (2, 'b@example.com', '2025-01-15 12:00:00'),
    (2, 'b@example.com', '2025-01-10 12:00:00'),
    (3, 'c@example.com', '2025-03-03 08:00:00');

CREATE TABLE exam.raw_visit (
    visit_id String,
    visit_date String,
    cost String,
    status String
) ENGINE = MergeTree ORDER BY visit_id;

INSERT INTO exam.raw_visit VALUES
    ('1', '2025-01-05', '19.99', 'attended'),
    ('2', '2025-01-06', '', 'attended'),
    ('3', '2025-02-28', '5.00', 'booked'),
    ('4', '2025-02-10', '100.50', 'no_show'),
    ('5', '2025-03-01', '7', 'attended');

CREATE TABLE exam.patients (
    patient_id UInt32,
    name String,
    country String
) ENGINE = MergeTree ORDER BY patient_id;

INSERT INTO exam.patients
SELECT toUInt32(number + 1), concat('Patient ', toString(number + 1)), arrayElement(['UK', 'FR', 'DE', 'US', 'IN'], number % 5 + 1)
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
