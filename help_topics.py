"""Built-in help for the exam terminal.

    help                 overview and list of topics
    help mergetree       a syntax reference topic from TOPICS below
    help sumIf           a function, table engine or setting, read live from the ClickHouse server
Standard library only.
"""
from __future__ import annotations
import json
import re

TOPICS: dict[str, tuple[str, str]] = {}


def topic(key: str, title: str, text: str, *aliases: str) -> None:
    for name in (key, *aliases):
        TOPICS[name] = (title, text.strip("\n"))


topic("mergetree", "MergeTree family: CREATE TABLE", """
CREATE TABLE [IF NOT EXISTS] db.table
(
    col1 Type [DEFAULT expr | MATERIALIZED expr | ALIAS expr] [CODEC(...)] [TTL expr],
    col2 Type,
    INDEX idx_name expr TYPE minmax GRANULARITY 4,
    PROJECTION proj_name (SELECT ... GROUP BY ...)
)
ENGINE = MergeTree
ORDER BY (col1, col2)            -- required (or PRIMARY KEY); the sorting key
[PARTITION BY toYYYYMM(date_col)]
[PRIMARY KEY (col1)]             -- prefix of ORDER BY; defaults to ORDER BY
[SAMPLE BY expr]
[TTL date_col + INTERVAL 30 DAY [DELETE | TO DISK 'd' | TO VOLUME 'v']]
[SETTINGS index_granularity = 8192];

Other engines in the family (same clauses):
  ReplacingMergeTree([version [, is_deleted]])   keeps the last row per sorting key after a merge
  SummingMergeTree([columns])                    sums numeric columns per sorting key on merge
  AggregatingMergeTree                           merges AggregateFunction columns
  CollapsingMergeTree(sign)                      cancels +1/-1 row pairs
  VersionedCollapsingMergeTree(sign, version)
Merges happen in the background. Use SELECT ... FINAL or OPTIMIZE TABLE t FINAL to see merged results.

See also: help create table, help ttl, help index, help projection, help partition, help codec
""", "merge tree", "mergetree engine", "replacingmergetree", "summingmergetree", "aggregatingmergetree",
      "collapsingmergetree", "versionedcollapsingmergetree", "engine")

topic("create table", "CREATE TABLE", """
CREATE TABLE [IF NOT EXISTS] db.t (col Type, ...) ENGINE = MergeTree ORDER BY col;
CREATE TABLE db.t2 AS db.t;                                 same structure and engine as t
CREATE TABLE db.t3 ENGINE = MergeTree ORDER BY col AS SELECT ...;   structure from a query
CREATE TABLE db.t4 CLONE AS db.t;                           copies structure and data (MergeTree)
CREATE OR REPLACE TABLE db.t ...;
CREATE TEMPORARY TABLE tmp (x UInt8) ENGINE = Memory;

Column modifiers: DEFAULT expr, MATERIALIZED expr, EPHEMERAL, ALIAS expr, CODEC(...), TTL expr, COMMENT 'text'
Constraints:      CONSTRAINT c CHECK expr
Table comment:    ... COMMENT 'text'

See also: help mergetree, help types, help show
""", "create", "createtable", "ctas")

topic("types", "Data types", """
Integers      UInt8 UInt16 UInt32 UInt64 UInt128 UInt256, Int8 ... Int256
Floats        Float32 Float64, BFloat16
Decimal       Decimal(P, S), Decimal32(S) Decimal64(S) Decimal128(S) Decimal256(S)
Strings       String, FixedString(N)
Dates/times   Date, Date32, DateTime[('tz')], DateTime64(precision[, 'tz'])
Other scalars Bool, UUID, IPv4, IPv6, Enum8('a' = 1, 'b' = 2), Enum16
Wrappers      Nullable(T), LowCardinality(T)
Composite     Array(T), Tuple(T1, T2), Tuple(a T1, b T2), Map(K, V), Nested(a T1, b T2), JSON
Aggregates    AggregateFunction(fn, T), SimpleAggregateFunction(fn, T)

Check a value's type with: SELECT toTypeName(expr);
Convert with toInt32(x), toDate(x), toDateTime(x), CAST(x AS T), x::T, or the ...OrNull / ...OrZero variants.
""", "type", "datatypes", "data types", "datatype", "nullable", "lowcardinality")

topic("insert", "INSERT", """
INSERT INTO db.t [(col1, col2)] VALUES (1, 'a'), (2, 'b');
INSERT INTO db.t SELECT ... FROM ...;
INSERT INTO db.t FROM INFILE 'file.csv' FORMAT CSVWithNames;     this exam app: files from the dataset's data folder
INSERT INTO db.t FROM INFILE 'file.csv.gz' COMPRESSION 'gzip' FORMAT CSV;     clickhouse-client

See also: help infile, help formats
""", "inserts", "insert into")

topic("infile", "Loading files with INSERT ... FROM INFILE", """
INSERT INTO db.t FROM INFILE 'orders_part1.csv' FORMAT CSVWithNames;
INSERT INTO db.t FROM INFILE 'orders_part2.tsv' FORMAT TabSeparatedWithNames;
INSERT INTO db.t FROM INFILE 'orders_part3.parquet' FORMAT Parquet;

The file name is relative to the dataset's data folder. The table must already exist.
Settings go after the file name, before FORMAT:
INSERT INTO db.t FROM INFILE 'file.csv' SETTINGS format_csv_delimiter = ';' FORMAT CSVWithNames;
A column list is allowed too: INSERT INTO db.t (col1, col2) FROM INFILE ...
Dates in other layouts (such as 31/01/2025) can't be read straight into a Date column: load them as String, then
INSERT ... SELECT with parseDateTime(col, '%d/%m/%Y') or parseDateTimeBestEffort(col).
CSVWithNames and TabSeparatedWithNames skip the header row; plain CSV and TabSeparated do not.
Format names are listed by: SELECT name FROM system.formats WHERE is_input;

See also: help formats, help insert
""", "from infile", "load", "loading", "load data", "files", "file")

topic("formats", "Input and output formats", """
CSV, CSVWithNames, CSVWithNamesAndTypes
TabSeparated (TSV), TabSeparatedWithNames, TSVRaw
JSONEachRow, JSON, JSONCompact
Parquet, Native, Avro, ORC, Arrow
Pretty, PrettyCompact, Vertical, Markdown

Append to a SELECT:      SELECT ... FORMAT Vertical;
Use in an INSERT:        INSERT INTO t FROM INFILE 'f' FORMAT CSVWithNames;
List them:               SELECT name, is_input, is_output FROM system.formats;
""", "format")

topic("select", "SELECT clause order", """
[WITH expr AS alias | name AS (subquery) ...]
SELECT [DISTINCT] expr [AS alias], ...
FROM db.table [FINAL] [SAMPLE n]
[ARRAY JOIN arr AS a]
[[type] JOIN other ON cond | USING (cols)]
[PREWHERE cond]
[WHERE cond]
[GROUP BY exprs [WITH ROLLUP | WITH CUBE | WITH TOTALS]]
[HAVING cond]
[WINDOW w AS (PARTITION BY ... ORDER BY ...)]
[ORDER BY expr [ASC | DESC] [NULLS FIRST | NULLS LAST] [WITH FILL]]
[LIMIT n [OFFSET m]]  or  [LIMIT n BY cols]
[SETTINGS name = value]
[FORMAT fmt]
[UNION ALL | INTERSECT | EXCEPT  another SELECT]

See also: help join, help window, help array join, help aggregate
""", "query", "queries")

topic("join", "JOIN", """
SELECT ... FROM a [INNER | LEFT | RIGHT | FULL] [OUTER] JOIN b ON a.id = b.id;
SELECT ... FROM a JOIN b USING (id);
SELECT ... FROM a CROSS JOIN b;

Strictness:  ANY (first match only), ALL (default), SEMI, ANTI, ASOF (nearest value, needs an inequality)
  LEFT ANY JOIN, LEFT SEMI JOIN (rows of a that have a match), LEFT ANTI JOIN (rows of a with no match)
  ASOF JOIN b ON a.id = b.id AND a.ts >= b.ts

Put the smaller table on the right. Choose the algorithm with SETTINGS join_algorithm = 'hash' | 'parallel_hash' | 'partial_merge' | 'full_sorting_merge' | 'auto'
Enable NULLs for unmatched rows (instead of defaults): join_use_nulls = 1
""", "joins", "left join", "inner join", "asof")

topic("window", "Window functions", """
fn(args) OVER ([PARTITION BY cols] [ORDER BY cols] [ROWS | RANGE BETWEEN frame_start AND frame_end])
fn(args) OVER w ... WINDOW w AS (PARTITION BY ... ORDER BY ...)

Frames: UNBOUNDED PRECEDING, n PRECEDING, CURRENT ROW, n FOLLOWING, UNBOUNDED FOLLOWING
Ranking:       row_number(), rank(), dense_rank(), ntile(n), percent_rank(), cume_dist()
Value access:  lagInFrame(x, n), leadInFrame(x, n), first_value(x), last_value(x), nth_value(x, n)
Aggregates:    sum(x), avg(x), min(x), max(x), count() ... OVER (...)

Note: lagInFrame and leadInFrame respect the frame; use ROWS BETWEEN UNBOUNDED PRECEDING AND UNBOUNDED FOLLOWING
for whole-partition behaviour. ClickHouse also has lag/lead for compatibility; see: help lagInFrame
""", "windows", "over", "window function", "window functions")

topic("array join", "ARRAY JOIN and arrays", """
SELECT id, tag FROM t ARRAY JOIN tags AS tag;           one output row per array element, empty arrays dropped
SELECT id, tag FROM t LEFT ARRAY JOIN tags AS tag;      keeps rows with empty arrays (default value)
SELECT arrayJoin(tags) AS tag FROM t;                   same idea as a function

Useful functions: groupArray(x), arrayMap(x -> ..., arr), arrayFilter(x -> cond, arr), arrayExists, arrayAll,
  has(arr, x), length(arr), arrayElement(arr, i) / arr[i] (1-based), arraySort, arrayDistinct, arrayStringConcat,
  range(n), arrayEnumerate, arrayZip, arrayFold
Look any of them up with: help arrayMap
""", "arrayjoin", "arrays", "array", "lambda")

topic("aggregate", "Aggregation", """
SELECT key, count(), sum(x), avg(x), uniq(y), uniqExact(y), min(x), max(x),
       argMax(a, b), argMin(a, b), any(x), anyLast(x), groupArray(x), topK(3)(x), quantile(0.9)(x)
FROM t GROUP BY key HAVING count() > 1 WITH ROLLUP | WITH CUBE | WITH TOTALS;

Combinators (suffix on any aggregate):
  -If      sumIf(x, cond)           -Array   sumArray(arr)         -OrNull / -OrDefault
  -State   sumState(x)              -Merge   sumMerge(state_col)   -Distinct   sumDistinct(x)

Pre-aggregated storage: help aggregatingmergetree, help materialized view
Look a function up with: help uniq
""", "aggregates", "aggregation", "group by", "groupby", "combinators", "combinator", "-if", "-state", "-merge")

topic("materialized view", "Materialized views and views", """
CREATE VIEW db.v AS SELECT ...;                                  stores only the query
CREATE MATERIALIZED VIEW db.mv TO db.target AS SELECT ...;       runs on each INSERT into the source table,
                                                                 writes to an existing target table
CREATE MATERIALIZED VIEW db.mv ENGINE = SummingMergeTree ORDER BY k [POPULATE] AS SELECT ...;
                                                                 creates a hidden .inner table; POPULATE copies old data
Refreshable:  CREATE MATERIALIZED VIEW db.rmv REFRESH EVERY 1 HOUR [APPEND] TO db.target AS SELECT ...;

A materialized view only sees rows inserted after it is created (unless POPULATE is used).
Show it:  SHOW CREATE TABLE db.mv;      Remove it:  DROP VIEW db.mv;
""", "materialized", "mv", "view", "views", "materializedview", "materialized views", "refreshable")

topic("alter", "ALTER TABLE", """
ALTER TABLE db.t ADD COLUMN [IF NOT EXISTS] c Type [DEFAULT expr] [AFTER other | FIRST];
ALTER TABLE db.t DROP COLUMN c;
ALTER TABLE db.t MODIFY COLUMN c NewType;
ALTER TABLE db.t RENAME COLUMN a TO b;
ALTER TABLE db.t COMMENT COLUMN c 'text';
ALTER TABLE db.t MODIFY TTL expr;                 ALTER TABLE db.t REMOVE TTL;
ALTER TABLE db.t MODIFY SETTING name = value;
ALTER TABLE db.t ADD INDEX i expr TYPE minmax GRANULARITY 1;    ... MATERIALIZE INDEX i;   ... DROP INDEX i;
ALTER TABLE db.t ADD PROJECTION p (SELECT ...);                 ... MATERIALIZE PROJECTION p;
ALTER TABLE db.t UPDATE c = expr WHERE cond;      mutation, rewrites parts in the background
ALTER TABLE db.t DELETE WHERE cond;               mutation
DELETE FROM db.t WHERE cond;                      lightweight delete
ALTER TABLE db.t DROP PARTITION 'id';   ... DETACH PARTITION, ATTACH PARTITION, REPLACE PARTITION ... FROM other
ALTER TABLE db.t MODIFY ORDER BY (a, b, new_col); only appends columns added in the same ALTER

Watch mutations: SELECT * FROM system.mutations WHERE table = 't';
Rename or swap whole tables: RENAME TABLE a TO b;   EXCHANGE TABLES a AND b;
""", "alter table", "update", "delete", "mutation", "mutations", "modify")

topic("ttl", "TTL", """
Table TTL:   TTL date_col + INTERVAL 90 DAY [DELETE]
             TTL date_col + INTERVAL 7 DAY TO DISK 'cold', date_col + INTERVAL 90 DAY DELETE
             TTL date_col + INTERVAL 1 MONTH GROUP BY key SET total = sum(total)
Column TTL:  col Type TTL date_col + INTERVAL 30 DAY        (resets the value to its default)
Add later:   ALTER TABLE db.t MODIFY TTL ...;   REMOVE TTL
Apply to old data: ALTER TABLE db.t MATERIALIZE TTL;      Force a merge: OPTIMIZE TABLE db.t FINAL;
""", "time to live")

topic("partition", "Partitions", """
Define:    ... ENGINE = MergeTree PARTITION BY toYYYYMM(date_col) ORDER BY ...
Inspect:   SELECT partition, name, rows FROM system.parts WHERE table = 't' AND active;
           SELECT partition, sum(rows) FROM system.parts WHERE table = 't' AND active GROUP BY partition;
Manage:    ALTER TABLE db.t DROP PARTITION '202401';  DETACH PARTITION ...;  ATTACH PARTITION ...;
           ALTER TABLE db.t FREEZE PARTITION ...;
Filter by the partition expression in WHERE to skip partitions. Keep the partition count low (months, not days or ids).
""", "partitions", "partition by", "parts", "part")

topic("index", "Primary key and skip indexes", """
The primary key (ORDER BY) is sparse: one entry per granule (8192 rows). Filter on a leading key column to skip granules.

Data skipping indexes:
  INDEX name expr TYPE minmax GRANULARITY n
  INDEX name expr TYPE set(max_rows) GRANULARITY n
  INDEX name expr TYPE bloom_filter([false_positive_rate]) GRANULARITY n
  INDEX name expr TYPE ngrambf_v1(n, bloom_bytes, hash_count, seed) GRANULARITY n     substring search
  INDEX name expr TYPE tokenbf_v1(bloom_bytes, hash_count, seed) GRANULARITY n         whole tokens
Add later: ALTER TABLE db.t ADD INDEX ...;  then ALTER TABLE db.t MATERIALIZE INDEX name;  to build for old data
Inspect:   SELECT * FROM system.data_skipping_indices WHERE table = 't';
Check use: EXPLAIN indexes = 1 SELECT ...;
""", "indexes", "skip index", "skipping index", "data skipping index", "primary key", "primarykey", "order by", "orderby", "sorting key")

topic("projection", "Projections", """
In CREATE TABLE:   PROJECTION p (SELECT col, sum(x) GROUP BY col)
                   PROJECTION p (SELECT * ORDER BY other_col)
Add later:         ALTER TABLE db.t ADD PROJECTION p (SELECT ...);
Build for old data: ALTER TABLE db.t MATERIALIZE PROJECTION p;
Remove:            ALTER TABLE db.t DROP PROJECTION p;
Inspect:           SELECT * FROM system.projections WHERE table = 't';
Check use:         EXPLAIN SELECT ...;   (look for ReadFromMergeTree (projection name))
""", "projections")

topic("codec", "Compression codecs", """
col Type CODEC(Delta, ZSTD(3))

General:      LZ4 (default), LZ4HC(level), ZSTD(level), NONE
Specialised:  Delta(n), DoubleDelta (timestamps, counters), Gorilla (floats), T64 (integers), FPC
Chain a specialised codec before a general one, for example CODEC(DoubleDelta, LZ4).
Inspect: SELECT name, compression_codec FROM system.columns WHERE table = 't';
""", "codecs", "compression")

topic("dictionary", "Dictionaries", """
CREATE DICTIONARY db.d
(
    id UInt64,
    name String DEFAULT 'unknown'
)
PRIMARY KEY id
SOURCE(CLICKHOUSE(TABLE 'src_table' DB 'db'))
LAYOUT(HASHED())            -- FLAT(), HASHED(), COMPLEX_KEY_HASHED(), RANGE_HASHED(), CACHE(SIZE_IN_CELLS n), DIRECT() ...
LIFETIME(MIN 0 MAX 300);    -- or LIFETIME(300)

Read:    dictGet('db.d', 'name', toUInt64(5)), dictGetOrDefault(...), dictHas('db.d', key)
Reload:  SYSTEM RELOAD DICTIONARY db.d;
Inspect: SHOW CREATE DICTIONARY db.d;   SELECT * FROM system.dictionaries;
Dictionary engine table: CREATE TABLE db.t (...) ENGINE = Dictionary(db.d);
""", "dictionaries", "dict", "dictget")

topic("show", "SHOW, DESCRIBE and EXISTS", """
SHOW DATABASES;
SHOW TABLES [FROM db] [LIKE '%pattern%'];
SHOW CREATE TABLE db.t;            full DDL of a table (also works for a view)
SHOW CREATE VIEW db.v;
SHOW CREATE DATABASE db;
SHOW CREATE DICTIONARY db.d;
SHOW COLUMNS FROM t FROM db;
SHOW DICTIONARIES [FROM db];
DESCRIBE TABLE db.t;               column names, types, defaults, codecs, TTL
DESCRIBE (SELECT ...);             result column names and types of a query
EXISTS TABLE db.t;

SHOW CREATE output is printed with real line breaks so you can read it, as in clickhouse-client.
""", "show create", "showcreate", "show create table", "describe", "desc", "exists", "show tables", "show databases")

topic("explain", "EXPLAIN", """
EXPLAIN SELECT ...;                       query plan (same as EXPLAIN PLAN)
EXPLAIN PLAN actions = 1, indexes = 1 SELECT ...;     adds actions and which indexes pruned how many parts and granules
EXPLAIN PIPELINE SELECT ...;              execution pipeline
EXPLAIN AST SELECT ...;                   parse tree
EXPLAIN SYNTAX SELECT ...;                query after rewrites and optimisations
EXPLAIN ESTIMATE SELECT ...;              estimated rows, marks and parts to read
""", "explain plan", "plan", "pipeline", "query plan")

topic("system", "System tables", """
system.databases, system.tables, system.columns       objects and their definitions
system.parts, system.parts_columns, system.partitions  storage layout (use WHERE active)
system.data_skipping_indices, system.projections       indexes and projections
system.dictionaries                                    dictionaries and load status
system.mutations                                       ALTER UPDATE / DELETE progress
system.functions, system.table_engines, system.settings, system.formats, system.data_type_families
system.query_log, system.processes, system.metrics, system.errors
Example: SELECT name, engine, sorting_key, partition_key, primary_key FROM system.tables WHERE database = 'exam';
Example: SELECT name, type, default_expression FROM system.columns WHERE database = 'exam' AND table = 't';
""", "system tables", "systemtables", "system.tables", "system.columns", "system.parts", "metadata")

topic("optimize", "OPTIMIZE, TRUNCATE, DROP, RENAME", """
OPTIMIZE TABLE db.t [PARTITION 'p'] FINAL [DEDUPLICATE [BY cols]];     force merges
TRUNCATE TABLE db.t;                    remove all rows
DROP TABLE [IF EXISTS] db.t [SYNC];     DROP VIEW, DROP DICTIONARY, DROP DATABASE likewise
RENAME TABLE db.a TO db.b;              EXCHANGE TABLES db.a AND db.b;
CREATE DATABASE [IF NOT EXISTS] db;
""", "truncate", "drop", "rename", "exchange", "merge", "final")

topic("settings", "Settings", """
Per query:   SELECT ... SETTINGS max_threads = 4, join_algorithm = 'hash';
Per session: SET max_threads = 4;
Look up:     help max_threads            description from the server
Find some:   SELECT name, value, changed FROM system.settings WHERE name LIKE '%join%';
Table level: CREATE TABLE ... SETTINGS index_granularity = 8192;   SELECT * FROM system.merge_tree_settings;
""", "setting", "set")

topic("functions", "Functions", """
help <name> shows description, syntax, arguments and examples for any function, for example:
  help toStartOfMonth      help dateDiff      help formatDateTime     help arrayMap
  help splitByChar         help replaceRegexpAll      help JSONExtractString     help multiIf
Find functions:  SELECT name FROM system.functions WHERE name ILIKE '%date%' ORDER BY name;
Function names are case-sensitive except a few SQL-standard ones (see case_insensitive in system.functions).
""", "function", "fn", "funcs")

topic("operators", "Operators and conditionals", """
Arithmetic  + - * / %  intDiv(a, b)  modulo(a, b)
Comparison  = != <> < <= > >=  BETWEEN a AND b  IN (...)  LIKE / ILIKE 'x%'  IS [NOT] NULL
Logic       AND OR NOT
Conditional if(cond, a, b)   multiIf(c1, a, c2, b, default)   CASE WHEN c THEN a ELSE b END
NULL        ifNull(x, d)  coalesce(a, b, ...)  nullIf(a, b)  assumeNotNull(x)
""", "operator", "conditional", "case", "null", "nulls")

topic("json", "JSON text functions", """
JSONExtractString(json, 'key')        a String field          JSONExtractInt(json, 'key')     an integer field
JSONExtractFloat(json, 'key')         a Float64 field         JSONExtractBool(json, 'key')    0 or 1
JSONExtract(json, 'key', 'Type')      any type, e.g. JSONExtract(j, 'tags', 'Array(String)')
JSONExtractKeys(json)                 the keys                JSONHas(json, 'key')            whether a key exists
JSON_VALUE(json, '$.a.b')             path syntax             isValidJSON(json)
Nested fields: JSONExtractString(json, 'a', 'b') walks a -> b.
Example: SELECT JSONExtractString(payload, 'action') AS action, count() FROM t GROUP BY action;
Look any of them up with: help JSONExtractString
""", "jsonextract", "json functions", "payload")

topic("dedup", "Deduplication and mutations", """
ReplacingMergeTree([version [, is_deleted]])   keeps one row per sorting key after a merge
  SELECT ... FINAL                              applies the dedup at read time (is_deleted = 1 rows are hidden)
  OPTIMIZE TABLE t FINAL;                       forces the merge
CollapsingMergeTree(sign)                       cancel a row by inserting it again with sign = -1
VersionedCollapsingMergeTree(sign, version)     same, safe when rows arrive out of order
OPTIMIZE TABLE t FINAL DEDUPLICATE [BY cols];   removes identical rows in any MergeTree table
Lightweight delete:  DELETE FROM t WHERE cond;
Mutations:           ALTER TABLE t UPDATE col = expr WHERE cond;   ALTER TABLE t DELETE WHERE cond;
                     add SETTINGS mutations_sync = 2 to wait; progress is in system.mutations
Drop data fast:      ALTER TABLE t DROP PARTITION 'id';
Insert-level dedup:  setting insert_deduplicate (identical blocks are skipped on replicated tables)
See also: help mergetree, help alter, help partition
""", "deduplication", "duplicates", "deduplicate", "replacing", "collapsing")

topic("file", "The file() table function", """
SELECT ... FROM file('name.csv', 'CSVWithNames');                       read a bundled file as a table
SELECT ... FROM file('orders_m*.csv', 'CSVWithNames');                  a pattern (*, ?) reads every matching file
file('name', 'Format', 'col1 UInt64, col2 String')                      give the columns instead of inferring them
DESCRIBE file('name.csv', 'CSVWithNames');                              the columns and types ClickHouse infers
INSERT INTO db.t SELECT col1, toDate(col2), col3 / 100 FROM file('name.csv', 'CSVWithNames');     transform while loading
SETTINGS format_csv_delimiter = ';'                                     add at the end of the query for other delimiters

In this app file() reads the dataset's bundled text files (CSV, TSV, JSONEachRow). Parquet needs INSERT ... FROM INFILE.
On a real server file() also takes paths under user_files, and s3('https://bucket/path/*.csv', ...) reads object storage.
See also: help infile, help insert
""", "file()", "table function", "s3", "glob", "describe file")

topic("topics", "Topics", "")  # filled in by overview()

OVERVIEW = """ClickHouse exam terminal help

  help <topic>       syntax reference, for example:  help mergetree
  help <name>        a function, table engine or setting from the server, for example:  help sumIf
  help topics        list every topic
  SHOW CREATE TABLE db.t;     print a table's definition

Topics: {topics}"""

# One canonical name per topic for the listing.
CANONICAL = ["mergetree", "create table", "types", "insert", "infile", "formats", "file", "select", "join", "window",
             "array join", "aggregate", "materialized view", "alter", "ttl", "partition", "index", "projection",
             "codec", "dictionary", "show", "explain", "system", "optimize", "dedup", "json", "settings", "functions", "operators"]


def overview() -> str:
    return OVERVIEW.format(topics=", ".join(CANONICAL))


def sql_str(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def rows(run, sql: str) -> list[dict]:
    out = run(sql, "JSONEachRow")
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def clip(text: str, limit: int = 1500) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0] + " ..."


def function_help(run, name: str) -> str | None:
    found = rows(run, "SELECT name, is_aggregate, alias_to, description, syntax, arguments, returned_value, examples "
                      f"FROM system.functions WHERE lower(name) = lower({sql_str(name)}) LIMIT 1")
    if not found:
        return None
    f = found[0]
    out = [f"{f['name']}  ({'aggregate function' if f['is_aggregate'] else 'function'})"]
    if f["alias_to"]:
        out.append(f"Alias of {f['alias_to']}.")
    for label, key in (("Description", "description"), ("Syntax", "syntax"), ("Arguments", "arguments"),
                       ("Returned value", "returned_value"), ("Examples", "examples")):
        if f[key].strip():
            out.append(f"\n{label}:\n{clip(f[key], 1200)}")
    if not any(f[k].strip() for k in ("description", "syntax")):
        out.append("No description is available on this server.")
    return "\n".join(out)


COMBINATORS = {
    "If": "adds a final condition argument; only rows where it is true are aggregated. Example: sumIf(x, x > 0)",
    "Array": "aggregates every element of array arguments. Example: sumArray(arr)",
    "Map": "aggregates map values per key. Example: sumMap(m)",
    "State": "returns the intermediate aggregation state (AggregateFunction type) instead of a final value",
    "Merge": "combines intermediate states from a -State function or an AggregateFunction column into a final value",
    "MergeState": "combines intermediate states and returns a new state",
    "SimpleState": "returns the state as a SimpleAggregateFunction value",
    "ForEach": "applies the aggregate to each position of array arguments, returning an array",
    "Distinct": "aggregates each distinct argument value once. Example: sumDistinct(x)",
    "OrDefault": "returns the default value instead of failing when there are no rows",
    "OrNull": "returns NULL when there are no rows",
    "Resample": "aggregates into buckets of a key range",
    "ArgMin": "evaluates the aggregate on the row where an extra argument is smallest",
    "ArgMax": "evaluates the aggregate on the row where an extra argument is largest",
}


def combinator_help(run, name: str) -> str | None:
    """Aggregate combinators such as sumIf are not rows in system.functions; explain them from the base function."""
    for suffix in sorted(COMBINATORS, key=len, reverse=True):
        if name.lower().endswith(suffix.lower()) and len(name) > len(suffix):
            base = name[: -len(suffix)]
            text = function_help(run, base)
            if text and "(aggregate function)" in text.splitlines()[0]:
                return (f"{name}  is {base} with the -{suffix} combinator: {COMBINATORS[suffix]}.\n"
                        f"Other combinators: -If -Array -Map -State -Merge -Distinct -OrNull -OrDefault -ForEach.\n\n"
                        f"Base function:\n{text}")
    return None


def engine_help(run, name: str) -> str | None:
    found = rows(run, "SELECT * FROM system.table_engines "
                      f"WHERE lower(name) = lower({sql_str(name)}) LIMIT 1")
    if not found:
        return None
    e = found[0]
    flags = [k.replace("supports_", "") for k, v in e.items() if k.startswith("supports_") and v in (1, "1")]
    out = [f"{e['name']}  (table engine)"]
    if e.get("description", "").strip():
        out.append("\nDescription:\n" + clip(e["description"], 1200))
    if e.get("syntax", "").strip():
        out.append("\nSyntax:\n" + clip(e["syntax"], 800))
    if e.get("examples", "").strip():
        out.append("\nExamples:\n" + clip(e["examples"], 800))
    out.append("\nSupports: " + (", ".join(flags) if flags else "nothing extra"))
    return "\n".join(out)


def setting_help(run, name: str) -> str | None:
    found = rows(run, "SELECT name, type, value, description FROM system.settings "
                      f"WHERE lower(name) = lower({sql_str(name)}) LIMIT 1")
    if not found:
        return None
    s = found[0]
    return (f"{s['name']}  (setting, {s['type']}, current value: {s['value']})\n\n"
            + clip(re.sub(r"\]\(/[^)]*\)", "]", s["description"]), 1500))


def suggestions(run, name: str) -> list[str]:
    like = sql_str("%" + name.replace("%", "").replace("_", "\\_") + "%")
    found = rows(run, f"SELECT name FROM system.functions WHERE name ILIKE {like} ORDER BY length(name), name LIMIT 15")
    return [r["name"] for r in found]


def help_text(query: str, run) -> str:
    """Text for `help <query>`. `run(sql, fmt)` queries the ClickHouse server."""
    query = query.strip().rstrip(";").strip()
    if not query:
        return overview()
    key = re.sub(r"\s+", " ", query.lower())
    if key == "topics":
        return "Topics:\n  " + "\n  ".join(f"{k:<18}{TOPICS[k][0]}" for k in CANONICAL)
    for candidate in (key, key.replace(" ", "")):
        if candidate in TOPICS:
            title, text = TOPICS[candidate]
            return f"{title}\n{'-' * len(title)}\n{text}"
    for lookup in (function_help, combinator_help, engine_help, setting_help):
        text = lookup(run, query)
        if text:
            return text
    out = [f"No help for '{query}'. Type help topics to list the topics."]
    similar = suggestions(run, query)
    if similar:
        out.append("Functions containing it: " + ", ".join(similar))
    return "\n".join(out)
