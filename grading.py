"""Per-question advice shown on the score page. Keys are bank question ids, shared by every dataset.
`topic` is the `help` topic to read; `tip` is the thing to remember or improve."""
from __future__ import annotations

NAMES: dict[int, str] = {1: 'Create a MergeTree table for sensor readings', 2: 'Dictionary', 3: 'Copy rows between tables', 4: 'Load typed data from a string table', 5: 'ReplacingMergeTree upsert', 6: 'CollapsingMergeTree balances', 7: 'Lightweight delete and update on a copy', 8: 'Top N paid rows query', 9: 'Search and weekly count functions', 10: 'Aggregate functions', 11: 'Materialized view with a filter', 12: 'AggregatingMergeTree materialized view', 13: 'Projection', 14: 'Skipping indexes', 15: 'Top N per group', 16: 'SummingMergeTree materialized view', 17: 'Load a CSV file', 18: 'Load a TSV file', 19: 'Load a Parquet file', 20: 'Anti join', 21: 'Running total with a window function', 22: 'Distinct values as an array', 23: 'Load a semicolon CSV with day/month/year dates', 24: 'Partitioning and TTL', 25: 'Compression codecs', 26: 'ReplacingMergeTree with deleted rows', 27: 'Drop a partition', 28: 'Choose a sorting key for a query pattern', 29: 'Refreshable materialized view', 30: 'JSON functions', 31: 'Sorting key from several queries', 32: 'Compact types from raw text', 33: 'Transform on insert with file() and a pattern', 34: 'argMax per group', 35: 'Latest row per key with argMax', 36: 'Combined filters', 37: 'Above-average groups with a CTE', 38: 'Float64 to Decimal without losing precision'}

TIPS: dict[int, dict[str, str]] = {
    1: {"topic": "mergetree",
        "tip": "Use the smallest type that fits each column: LowCardinality(String) for a column with few distinct "
               "values, UInt8 for 0 to 100, Float32 for a 32-bit float. PARTITION BY toYYYYMM(ts) partitions by month. "
               "Put sensor_id before ts in ORDER BY so a query on one sensor over a time range reads few granules."},
    2: {"topic": "dictionary",
        "tip": "CREATE DICTIONARY needs PRIMARY KEY, SOURCE(CLICKHOUSE(TABLE ... DB ...)), LAYOUT(HASHED()) and LIFETIME(0). "
               "Read it with dictGet('db.dict', 'attribute', key). SHOW CREATE DICTIONARY and system.dictionaries show what you built."},
    3: {"topic": "insert",
        "tip": "CREATE TABLE new AS old copies the structure and engine, then INSERT INTO new SELECT * FROM old WHERE ... "
               "copies the rows. Compare dates with the same type as the column."},
    4: {"topic": "types",
        "tip": "Convert strings with the OrNull functions (toUInt64OrNull, toDateOrNull, toDecimal64OrNull(x, 2)) and filter "
               "out the NULLs, so one bad value doesn't fail the whole INSERT. Test the conversion with a SELECT first."},
    5: {"topic": "mergetree",
        "tip": "ReplacingMergeTree(version_column) keeps the newest row per sorting key, but only after a merge. SELECT ... FINAL "
               "(or argMax(col, version) with GROUP BY) gives the merged result. FINAL is slower on large tables."},
    6: {"topic": "mergetree",
        "tip": "CollapsingMergeTree(sign) cancels a row with sign = 1 by inserting the same row with sign = -1. Read with "
               "sum(balance * sign) and GROUP BY, because pairs may not have merged yet."},
    7: {"topic": "alter",
        "tip": "DELETE FROM t WHERE ... is a lightweight delete. ALTER TABLE t UPDATE col = value WHERE ... is a mutation that runs in "
               "the background: add SETTINGS mutations_sync = 2 or check system.mutations before you query."},
    8: {"topic": "select",
        "tip": "Filter in WHERE, sort with ORDER BY ... DESC and cap with LIMIT n. Return only the columns asked for."},
    9: {"topic": "functions",
        "tip": "positionCaseInsensitive(col, 'x') > 0 or col ILIKE '%x%' searches inside a String. toStartOfInterval(date, "
               "INTERVAL 1 WEEK) groups by week. Use help <function> to see the argument order."},
    10: {"topic": "aggregate",
         "tip": "quantile(level)(column), uniqExact(column), min, max and round(avg(column), 2) fit in one SELECT. "
                "uniq is approximate; uniqExact is the exact count."},
    11: {"topic": "materialized view",
         "tip": "A materialized view only sees rows inserted after it exists. Back-fill old rows with INSERT INTO target SELECT ... "
                "using the same filter as the view. CREATE MATERIALIZED VIEW mv TO target AS SELECT ... keeps the target table explicit."},
    12: {"topic": "aggregate",
         "tip": "Store uniqState(x) and sumState(y) in AggregateFunction columns of an AggregatingMergeTree table, with GROUP BY the key. "
                "Read the final values with uniqMerge and sumMerge. Back-fill with the same -State query."},
    13: {"topic": "projection",
         "tip": "ALTER TABLE t ADD PROJECTION name (SELECT * ORDER BY col) only applies to new parts. ALTER TABLE t MATERIALIZE "
                "PROJECTION name builds it for existing rows. EXPLAIN shows whether a query uses it."},
    14: {"topic": "index",
         "tip": "ADD INDEX name expr TYPE minmax GRANULARITY 4 and ADD INDEX name expr TYPE set(10) GRANULARITY 4, then MATERIALIZE INDEX "
                "name for existing rows. EXPLAIN indexes = 1 shows how many granules each index skipped."},
    15: {"topic": "select",
         "tip": "ORDER BY country, revenue DESC followed by LIMIT n BY country returns the top n per group. A window function "
                "(row_number() OVER (PARTITION BY country ORDER BY revenue DESC)) in a subquery does the same."},
    16: {"topic": "materialized view",
         "tip": "SummingMergeTree adds numeric columns of rows with the same sorting key, but only when parts merge, so read with sum(...) "
                "and GROUP BY. Back-fill existing rows with the same query the view uses."},
    17: {"topic": "infile",
         "tip": "INSERT INTO table FROM INFILE 'file' FORMAT CSVWithNames skips the header row; plain CSV would load it as data. "
                "Create the table first with the same columns as the source table."},
    18: {"topic": "infile",
         "tip": "TabSeparatedWithNames is the TSV format with a header row. TabSeparated (or TSV) without WithNames loads the header as data."},
    19: {"topic": "infile",
         "tip": "FORMAT Parquet reads the column names and types from the file, so the table columns must match them."},
}


TIPS.update({
    20: {"topic": "join",
         "tip": "LEFT ANTI JOIN keeps the left rows with no match on the right. Filter the right side in a subquery first, "
                "or use NOT IN (SELECT ...). Join on the key columns."},
    21: {"topic": "window",
         "tip": "Aggregate to one row per day in a subquery, then sum(daily) OVER (ORDER BY day) gives the running total. "
                "The default frame runs from the first row to the current row. Apply LIMIT after the window."},
    22: {"topic": "array join",
         "tip": "groupUniqArray(x) collects distinct values per group; wrap it in arraySort() for a stable order. "
                "Alias the result as the question names it."},
    23: {"topic": "infile",
         "tip": "Add SETTINGS format_csv_delimiter = ';' to the INSERT ... FROM INFILE. A Date column can't read 31/01/2025, so load the "
                "dates as String into a staging table, then INSERT ... SELECT with parseDateTime(col, '%d/%m/%Y') or parseDateTimeBestEffort(col)."},
    24: {"topic": "ttl",
         "tip": "PARTITION BY toYYYYMM(col), ORDER BY ..., and TTL col + INTERVAL n MONTH go on the CREATE TABLE after the engine. "
                "SHOW CREATE TABLE confirms them. Expired rows are removed during merges, not instantly."},
    25: {"topic": "codec",
         "tip": "Write codecs per column: col Type CODEC(DoubleDelta, ZSTD(3)). Specialised codecs (Delta, DoubleDelta, Gorilla, T64) go "
                "first, then a general one (LZ4, ZSTD). system.columns.compression_codec shows what is set."},
    26: {"topic": "mergetree",
         "tip": "ReplacingMergeTree(version, is_deleted) takes the version column first and a UInt8 deleted flag second. "
                "SELECT ... FINAL hides rows whose newest version is marked deleted, even before a merge."},
    27: {"topic": "partition",
         "tip": "ALTER TABLE t DROP PARTITION 'YYYYMM' removes a whole partition instantly, unlike DELETE, which rewrites data. "
                "The partition id comes from the PARTITION BY expression; system.parts lists them."},
    28: {"topic": "index",
         "tip": "Put the column you filter by equality first in ORDER BY, then the range column: ORDER BY (customer_id, order_date). "
                "A key that starts with the date can't skip data for a single-customer query. Check with EXPLAIN indexes = 1."},
    29: {"topic": "materialized view",
         "tip": "CREATE MATERIALIZED VIEW v REFRESH EVERY 1 HOUR TO target AS SELECT ... re-runs the query on a schedule. "
                "SYSTEM REFRESH VIEW v starts one now and SYSTEM WAIT VIEW v waits for it. system.view_refreshes shows the status."},
    31: {"topic": "index",
         "tip": "Count the distinct values first (SELECT uniq(service), uniq(level)): service has 4 and level has 6, so service goes first. "
                "Query 3 filters on service but not level, so only a key that starts with service can skip data for it. "
                "ORDER BY (service, level, toStartOfHour(ts), ts). A high-cardinality column first makes the key nearly useless."},
    32: {"topic": "types",
         "tip": "Look at min and max of each column (SELECT min(toInt64(col)), max(toInt64(col))) to choose the smallest integer type, "
                "LowCardinality(String) for repeated text, DateTime for timestamps. Convert with toUInt16(col), toDateTime(col) in INSERT ... SELECT."},
    33: {"topic": "file",
         "tip": "INSERT INTO t SELECT ... FROM file('pattern*.csv', 'CSVWithNames') reads every matching file in one statement and lets you "
                "transform columns (here amount_cents / 100) on the way in. DESCRIBE file('...') shows the columns ClickHouse infers first."},
    34: {"topic": "aggregate",
         "tip": "argMax(value, by) returns the value from the row where `by` is largest, so max(amount) and argMax(id, amount) in one "
                "GROUP BY give the largest amount and its row. argMin is the opposite. Filter with WHERE before grouping."},
    35: {"topic": "aggregate",
         "tip": "argMax(status, (date, id)) uses a tuple as the ordering: later date wins and the higher id breaks ties. "
                "This is the usual way to read the latest state per key without a window function or FINAL."},
    36: {"topic": "select",
         "tip": "BETWEEN includes both ends. country IN ('UK', 'DE') is shorter than two ORs. LIKE '%a%' matches anywhere (ILIKE ignores case). "
                "Write dates as 'YYYY-MM-DD' literals and put every condition in one WHERE joined with AND."},
    37: {"topic": "select",
         "tip": "A WITH clause names the per-country totals once so you can use them twice: in the outer query and in a scalar subquery "
                "(SELECT avg(total) FROM totals). Sort with ORDER BY total DESC."},
    38: {"topic": "types",
         "tip": "Casting a Float64 to Decimal truncates: 19.99 is stored as 19.989999... so toDecimal64(x, 2) can give 19.98. "
                "Go through text (toDecimal64(toString(x), 2)), or add half a cent before the cast (toDecimal64(x + 0.005, 2)). "
                "round(x, 2) before the cast does not help, because the rounded Float64 is still not exact. Compare sums with the source."},
    30: {"topic": "functions",
         "tip": "JSONExtractString(col, 'field') and JSONExtractFloat(col, 'field') read fields from JSON text. Group by the extracted "
                "alias and sum the numeric field. Look up each function with help JSONExtractString."},
})

# The five areas of the ClickHouse Certified Developer exam objectives, and the bank questions that practise each.
AREAS: dict[str, list[int]] = {
    "Modelling data": [1, 2, 24, 25, 28, 31, 32],
    "Inserting data": [3, 4, 17, 18, 19, 23, 33, 38],
    "Analysing data": [8, 9, 10, 15, 20, 21, 22, 30, 34, 35, 36, 37],
    "Optimising query performance": [11, 12, 13, 14, 16, 29],
    "Deduplication and mutations": [5, 6, 7, 26, 27],
}


def area_of(question_id: int) -> str:
    return next((a for a, ids in AREAS.items() if question_id in ids), "Other")


def title_of(question: dict) -> str:
    """A short name for a question in the score list."""
    if question.get("src") in NAMES:
        return NAMES[question["src"]]
    for block in question.get("blocks", []):
        if block.get("p"):
            text = block["p"].strip().rstrip(":").strip()
            return text if len(text) <= 110 else text[:107].rsplit(" ", 1)[0] + "..."
    return question.get("title", "")


def study_list(results: list[dict]) -> list[str]:
    """`help` topics to review, for the questions that were not fully correct, without repeats."""
    topics: list[str] = []
    for r in results:
        if not r["passed"] and r.get("topic") and r["topic"] not in topics:
            topics.append(r["topic"])
    return topics
