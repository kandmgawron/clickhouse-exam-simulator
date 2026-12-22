"""Per-question advice shown on the score page. Keys are bank question ids, shared by every dataset.
`topic` is the `help` topic to read; `tip` is the thing to remember or improve."""
from __future__ import annotations

NAMES: dict[int, str] = {1: 'Create a MergeTree table for sensor readings', 2: 'Dictionary', 3: 'Copy rows between tables', 4: 'Load typed data from a string table', 5: 'ReplacingMergeTree upsert', 6: 'CollapsingMergeTree balances', 7: 'Lightweight delete and update on a copy', 8: 'Top N paid rows query', 9: 'Search and weekly count functions', 10: 'Aggregate functions', 11: 'Materialized view with a filter', 12: 'AggregatingMergeTree materialized view', 13: 'Projection', 14: 'Skipping indexes', 15: 'Top N per group', 16: 'SummingMergeTree materialized view', 17: 'Load a CSV file', 18: 'Load a TSV file', 19: 'Load a Parquet file'}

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
