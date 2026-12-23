#!/usr/bin/env python3
"""ClickHouse exam simulator, laid out like the HackerRank environment:
questions on the left, a ClickHouse terminal on the right, a countdown and Save & Proceed.

    python3 server.py        then open http://localhost:8000

Needs the ClickHouse server from the Docker container on localhost:8123.
Standard library only.
"""
from __future__ import annotations

import datetime as dt
import difflib
import fnmatch
import json
import os
import random
import re
import shutil
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import help_topics  # noqa: E402
import grading  # noqa: E402
BANK = HERE / "bank"
DOMAINS = sorted(p.name for p in BANK.iterdir() if (p / "questions.json").exists())


def load_params(domain: str) -> dict:
    path = BANK / domain / "params.json"
    return json.loads(path.read_text()) if path.exists() else {}


def pick_params(domain: str) -> dict:
    """Choose one value per parameter for this attempt, so the questions change between retakes."""
    return {name: random.choice(values) for name, values in load_params(domain).items()}


def subst(text: str, params: dict) -> str:
    for name, value in params.items():
        text = text.replace("{" + name + "}", str(value))
    return text


EXAM_QUESTIONS = 12


def bank_questions(domain: str, params: dict) -> list:
    return json.loads(subst((BANK / domain / "questions.json").read_text(), params))


# Questions that test the same skill with only the file format changed. An exam draws at most one of each group.
SIMILAR_GROUPS = [{17, 18, 19}]
def pick_order(domain: str) -> list:
    """Choose which bank questions appear in this exam, and in what order.
    Each of the five exam areas (grading.AREAS) gets at least two questions; the rest are random."""
    ids = [q["id"] for q in bank_questions(domain, {})]
    random.shuffle(ids)
    chosen, used = [], set()
    def take(qid: int) -> bool:
        group = next((i for i, g in enumerate(SIMILAR_GROUPS) if qid in g), None)
        if qid in chosen or (group is not None and group in used):
            return False
        if group is not None:
            used.add(group)
        chosen.append(qid)
        return True
    for area_ids in grading.AREAS.values():
        taken = 0
        for qid in (i for i in ids if i in area_ids):
            if taken == 2:
                break
            taken += take(qid)
    for qid in ids:
        if len(chosen) == EXAM_QUESTIONS:
            break
        take(qid)
    random.shuffle(chosen)
    return chosen[:EXAM_QUESTIONS]
def exam_questions(state: dict) -> list:
    """The questions for this attempt, numbered 1..N in the chosen order.
    Each keeps 'src', the bank question it came from, which the checks use."""
    by_id = {q["id"]: q for q in bank_questions(state["domain"], state["params"])}
    exam = []
    for number, src in enumerate(state["order"], start=1):
        q = dict(by_id[src])
        q.update({"id": number, "title": f"Question {number}", "src": src})
        exam.append(q)
    return exam
ANSWERS = HERE / "answers"
STATE_FILE = HERE / "exam_state.json"
INDEX_FILE = HERE / "index.html"
PORT = int(os.environ.get("PORT", "8000"))
CH_URL = os.environ.get("CH_URL", "http://localhost:8123")
EXAM_MINUTES = int(os.environ.get("EXAM_MINUTES", "120"))
BACKEND = os.environ.get("CH_BACKEND", "http")

LOCK = threading.Lock()  # one ClickHouse call at a time keeps the embedded engine safe


class ChError(Exception):
    """ClickHouse rejected the SQL."""


class ConnError(Exception):
    """The ClickHouse server can't be reached."""


# ---------------------------------------------------------------- SQL text

def code_of(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"--[^\n]*", "", text).strip()


def split_statements(text: str) -> list[str]:
    statements, buf, quote, i = [], [], None, 0

    def keep(piece: str) -> None:
        piece = piece.strip()
        if code_of(piece):
            statements.append(piece)

    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == "\\" and i + 1 < len(text):
                buf.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in "'\"`":
            quote = ch
            buf.append(ch)
        elif text.startswith("--", i):
            end = text.find("\n", i)
            end = len(text) if end < 0 else end
            buf.append(text[i:end])
            i = end
            continue
        elif ch == ";":
            keep("".join(buf))
            buf = []
        else:
            buf.append(ch)
        i += 1
    keep("".join(buf))
    return statements


RESULT_KEYWORDS = re.compile(r"\s*\(*\s*(SELECT|WITH|SHOW|DESCRIBE|DESC|EXPLAIN|EXISTS|VALUES)\b", re.I)


# clickhouse-client style help: "help", "help mergetree", "\\h sumIf", "? join"
HELP_RE = re.compile(r"^\s*(?:help|\\h|\\\?|\?)(?:\s+(?P<topic>.*?))?\s*;?\s*$", re.I | re.S)
# SHOW CREATE prints with real line breaks, as clickhouse-client does, not as one escaped line.
RAW_TEXT_RE = re.compile(r"\s*SHOW\s+CREATE\b", re.I)
def is_help(statement: str) -> bool:
    return bool(HELP_RE.match(code_of(statement)))
def returns_rows(statement: str) -> bool:
    return bool(RESULT_KEYWORDS.match(code_of(statement)))


# ---------------------------------------------------------------- backends

class HttpCH:
    def run(self, sql: str, fmt: str | None) -> str:
        body = sql + (f"\nFORMAT {fmt}" if fmt else "")
        req = urllib.request.Request(CH_URL.rstrip("/") + "/", data=body.encode("utf-8"), method="POST")
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                return resp.read().decode("utf-8", "replace")  # aggregate states are binary
        except urllib.error.HTTPError as e:
            message = e.read().decode("utf-8", "replace").strip()
            raise ChError(message.splitlines()[0] if message else f"HTTP {e.code}")
        except urllib.error.URLError as e:
            raise ConnError(str(e.reason))


    def insert_bytes(self, table: str, fmt: str, data: bytes, cols: str = "", settings: dict | None = None) -> None:
        params = {"query": f"INSERT INTO {table} {cols} FORMAT {fmt}".replace("  ", " "), **(settings or {})}
        req = urllib.request.Request(CH_URL.rstrip("/") + "/?" + urllib.parse.urlencode(params), data=data, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=300):
                return
        except urllib.error.HTTPError as e:
            message = e.read().decode("utf-8", "replace").strip()
            raise ChError(message.splitlines()[0] if message else f"HTTP {e.code}")
        except urllib.error.URLError as e:
            raise ConnError(str(e.reason))


class ChdbCH:
    """Embedded ClickHouse, used to test this app without Docker."""

    def __init__(self):
        import chdb.session as chdb_session  # type: ignore
        self.session = chdb_session.Session(str(HERE / "chdb_data"))

    def insert_file(self, table: str, fmt: str, path: str) -> None:
        self.run(f"INSERT INTO {table} SELECT * FROM file('{path}', '{fmt}')", None)

    def run(self, sql: str, fmt: str | None) -> str:
        try:
            if fmt:
                return str(self.session.query(sql, fmt))
            self.session.query(sql)
            return ""
        except Exception as e:
            raise ChError(str(e).strip().splitlines()[0])


_backend = None


def backend():
    global _backend
    if _backend is None:
        _backend = ChdbCH() if BACKEND == "chdb" else HttpCH()
    return _backend



def completion_names() -> list[str]:
    """Names offered by Tab completion: databases, tables, columns and functions.
    Aggregate combinators (-If, -State, -Merge) are added to each aggregate function."""
    system = "('system', 'INFORMATION_SCHEMA', 'information_schema')"
    names: set[str] = set()
    for line in backend().run("SELECT name FROM system.databases", "TabSeparated").splitlines():
        names.add(line.strip())
    for line in backend().run("SELECT name, is_aggregate FROM system.functions", "TabSeparated").splitlines():
        name, _, aggregate = line.partition("\t")
        names.add(name.strip())
        if aggregate.strip() == "1":
            names.update(name.strip() + suffix for suffix in ("If", "State", "Merge"))
    for line in backend().run(
            f"SELECT concat(database, '.', name) FROM system.tables WHERE database NOT IN {system} "
            f"UNION ALL SELECT name FROM system.tables WHERE database NOT IN {system} "
            f"UNION ALL SELECT name FROM system.columns WHERE database NOT IN {system}",
            "TabSeparated").splitlines():
        names.add(line.strip())
    return sorted(n for n in names if n)


# clickhouse-client syntax: INSERT INTO t [(cols)] FROM INFILE 'file' [SETTINGS a = b, ...] FORMAT csv
INFILE_RE = re.compile(
    r"^\s*INSERT\s+INTO\s+(?P<table>[\w.]+)\s*(?P<cols>\([^)]*\))?\s*FROM\s+INFILE\s+'(?P<file>[^']+)'"
    r"(?:\s+SETTINGS\s+(?P<settings>.+?))?\s+FORMAT\s+(?P<fmt>\w+)\s*$",
    re.I | re.S)
def parse_settings(text: str | None) -> dict:
    """`a = 1, b = 'x'` as a dict of strings, for the settings an INFILE insert passes to the server."""
    out = {}
    for part in re.findall(r"(\w+)\s*=\s*('(?:[^'\\]|\\.)*'|[^,\s]+)", text or ""):
        key, value = part
        out[key] = value[1:-1].replace("\\'", "'") if value.startswith("'") else value
    return out
def insert_from_file(domain: str, table: str, file_name: str, fmt: str, cols: str = "", settings: dict | None = None) -> None:
    """Read a bundled file from this dataset's data folder and insert it, as clickhouse-client would."""
    data_dir = (BANK / domain / "data").resolve()
    path = (data_dir / file_name).resolve()
    if path.parent != data_dir or not path.is_file():
        raise ChError(f"Code: 107. Cannot open file '{file_name}'. Bundled files for this dataset: "
                      + ", ".join(sorted(p.name for p in data_dir.iterdir())))
    backend_ = backend()
    if isinstance(backend_, ChdbCH):
        backend_.insert_file(table, fmt, str(path))
    else:
        backend_.insert_bytes(table, fmt, path.read_bytes(), cols, settings)


# file('name or glob', 'Format'[, 'structure']) reads the dataset's bundled text files, as clickhouse-client's server would.
FILE_FN_RE = re.compile(r"\bfile\s*\(\s*'(?P<name>[^']+)'\s*(?:,\s*'(?P<fmt>[^']*)'\s*(?:,\s*'(?P<struct>[^']*)'\s*)?)?\)", re.I)
TEXT_FORMATS = {"csv", "csvwithnames", "csvwithnamesandtypes", "tsv", "tabseparated", "tabseparatedwithnames",
                "tabseparatedwithnamesandtypes", "tsvwithnames", "tsvwithnamesandtypes", "tsvraw", "jsoneachrow",
                "jsoncompacteachrow", "custom", "values", "lineasstring", "tskv"}
EXT_FORMATS = {".csv": "CSV", ".tsv": "TSV", ".txt": "TSV", ".json": "JSONEachRow", ".ndjson": "JSONEachRow", ".jsonl": "JSONEachRow"}
def expand_files(statement: str, domain: str | None) -> str:
    """Replace each file(...) call with the file contents passed to the format() function, so the server
    doesn't need access to your files. Globs (*, ?) read every matching file, in name order."""
    if not re.search(r"\bfile\s*\(", statement, re.I):
        return statement
    data_dir = (BANK / (domain or "shop") / "data").resolve()
    def one(m: re.Match) -> str:
        names = sorted(p.name for p in data_dir.iterdir() if p.is_file() and fnmatch.fnmatchcase(p.name, m["name"]))
        if not names:
            raise ChError(f"Code: 107. No files match '{m['name']}'. Bundled files for this dataset: "
                          + ", ".join(sorted(p.name for p in data_dir.iterdir())))
        parts = []
        for name in names:
            fmt = m["fmt"] or EXT_FORMATS.get(Path(name).suffix.lower())
            if not fmt:
                raise ChError(f"Code: 36. Cannot determine the format of '{name}'. Pass it as the second argument of file().")
            if fmt.lower() not in TEXT_FORMATS:
                raise ChError(f"Code: 36. In this app file() reads text formats only (CSV, TSV, JSONEachRow). "
                              f"Load '{name}' with INSERT ... FROM INFILE instead.")
            text = (data_dir / name).read_text(encoding="utf-8")
            tag = "chdata"
            while f"${tag}$" in text:
                tag += "x"
            structure = f"'{m['struct']}', " if m["struct"] else ""
            parts.append(f"format({fmt}, {structure}${tag}${text}${tag}$)")
        return parts[0] if len(parts) == 1 else "(" + " UNION ALL ".join(f"SELECT * FROM {p}" for p in parts) + ")"
    return FILE_FN_RE.sub(one, statement)
def execute(sql: str, domain: str | None = None) -> dict:
    """Run every statement like clickhouse-client does: one output per statement."""
    outputs = []
    for statement in split_statements(sql):
        started = time.perf_counter()
        helped = HELP_RE.match(code_of(statement))
        if helped:
            outputs.append({"text": help_topics.help_text(helped["topic"] or "", backend().run), "summary": ""})
            continue
        if RAW_TEXT_RE.match(code_of(statement)):
            text = backend().run(statement, "TSVRaw")
            elapsed = time.perf_counter() - started
            outputs.append({"text": text.rstrip("\n"), "summary": f"Elapsed: {elapsed:.3f} sec."})
            continue
        infile = INFILE_RE.match(statement.strip().rstrip(";"))
        if infile:
            insert_from_file(domain or "shop", infile["table"], infile["file"], infile["fmt"],
                             infile["cols"] or "", parse_settings(infile["settings"]))
            elapsed = time.perf_counter() - started
            outputs.append({"text": "", "summary": f"Ok. Elapsed: {elapsed:.3f} sec."})
            continue
        run_sql = expand_files(statement, domain)
        if returns_rows(statement):
            text = backend().run(run_sql, "PrettyCompact")
            # The JSON form reports the exact row count; the table form doesn't reliably.
            try:
                rows = json.loads(backend().run(run_sql, "JSONCompact")).get("rows", 0)
            except json.JSONDecodeError:
                rows = max(0, len([ln for ln in text.splitlines() if re.match(r"\s*\d+\. ", ln)]))
            elapsed = time.perf_counter() - started
            outputs.append({"text": text.rstrip("\n"),
                            "summary": f"{rows} row{'' if rows == 1 else 's'} in set. Elapsed: {elapsed:.3f} sec."})
        else:
            backend().run(run_sql, None)
            elapsed = time.perf_counter() - started
            outputs.append({"text": "", "summary": f"Ok. Elapsed: {elapsed:.3f} sec."})
    return {"ok": True, "outputs": outputs}


# ---------------------------------------------------------------- practice data

def pick_domain(avoid: str | None = None) -> str:
    """EXAM_DOMAIN fixes the dataset; otherwise pick one at random, avoiding the last one."""
    forced = os.environ.get("EXAM_DOMAIN")
    if forced:
        if forced not in DOMAINS:
            raise SystemExit(f"EXAM_DOMAIN must be one of: {', '.join(DOMAINS)}")
        return forced
    choices = [d for d in DOMAINS if d != avoid] or DOMAINS
    return random.choice(choices)


def to_ref(sql: str) -> str:
    """Point a statement at the reference copy of the dataset (exam -> exam_ref)."""
    sql = re.sub(r"\bexam\.", "exam_ref.", sql)
    sql = re.sub(r"'exam'", "'exam_ref'", sql)
    return re.sub(r"\b(shop_exam|clinic_exam|logistics_exam)\b", r"\1_ref", sql)


def reset_environment(domain: str, params: dict) -> None:
    """Rebuild the candidate's database from setup.sql, then a reference copy with the same data."""
    for db in ["exam", "exam_ref", "shop_exam", "shop_exam_ref", "clinic_exam", "clinic_exam_ref",
               "logistics_exam", "logistics_exam_ref"]:
        backend().run(f"DROP DATABASE IF EXISTS {db}", None)
    backend().run("CREATE DATABASE exam", None)
    for statement in split_statements((BANK / domain / "setup.sql").read_text()):
        backend().run(statement, None)
    backend().run("CREATE DATABASE exam_ref", None)
    for table in backend().run("SELECT name FROM system.tables WHERE database = 'exam' ORDER BY name",
                               "TabSeparated").split():
        backend().run(f"CREATE TABLE exam_ref.{table} AS exam.{table}", None)
        backend().run(f"INSERT INTO exam_ref.{table} SELECT * FROM exam.{table}", None)
    reference = BANK / domain / "reference.sql"
    if reference.exists():
        for statement in split_statements(subst(reference.read_text(), params)):
            execute(to_ref(statement), domain)


# ---------------------------------------------------------------- practice checks

def load_checks(domain: str, params: dict) -> dict:
    path = BANK / domain / "checks.json"
    return json.loads(subst(path.read_text(), params)) if path.exists() else {}


def run_json(sql: str) -> dict:
    return json.loads(backend().run(sql, "JSONCompact"))


def normalise(value):
    return round(value, 4) if isinstance(value, float) else value


HINTS = {
    "total_amount": "The amounts don't add up to the expected total, so some values lost precision. Converting through Float64 can turn "
                    "19.99 into 19.98 because ClickHouse truncates when it casts a Float64 to a Decimal. Convert from text instead "
                    "(toDecimal64(toString(x), 2)), or add half a cent before the cast. Rounding first does not help.",
    "uses_projection": "The projection exists, but a query filtering on that column doesn't read from it. Check it is built for the "
                       "existing rows (MATERIALIZE PROJECTION), then look at EXPLAIN for ReadFromMergeTree (by_customer).",
    "built": "An index exists but isn't built for the rows already in the table. Use ALTER TABLE ... MATERIALIZE INDEX.",
    "materialized_rows": "The projection exists but isn't built for the rows already in the table. Use ALTER TABLE ... MATERIALIZE PROJECTION.",
}
def compare_results(cand: dict, ref: dict, ref_sql: str, compare_names: bool = True) -> list[str]:
    """Return advice for the candidate's result. An empty list means the result matches."""
    cand_names = [c["name"] for c in cand["meta"]]
    ref_names = [c["name"] for c in ref["meta"]]
    cand_types = [c["type"] for c in cand["meta"]]
    ref_types = [c["type"] for c in ref["meta"]]
    if len(cand_names) == len(ref_names) and not compare_names:
        cand_names = ref_names  # the question doesn't name these columns, so only values and types count
    if len(cand_names) != len(ref_names):
        return [f"Your result has {len(cand_names)} columns; the question asks for {len(ref_names)}."]
    if cand_names != ref_names:
        # Without aliases a column is named after its expression, so a different name can mean
        # a different expression (for example another quantile level), not just a wrong alias.
        wrong = [n for n, r in zip(cand_names, ref_names) if n != r]
        key = lambda row: json.dumps([normalise(v) for v in row], sort_keys=True, default=str)
        same_values = sorted(map(key, cand["data"])) == sorted(map(key, ref["data"]))
        if same_values:
            return [f"The values are right, but the column names ({', '.join(wrong)}) are not what the question asks for. "
                    "Check the AS aliases and the column order."]
        return [f"Column names don't match what the question asks for (check {', '.join(wrong)}). "
                "If you didn't use an alias, a column is named after its expression, "
                "so an expression differs from the question: check the function and its parameters. "
                "Also check the AS aliases and the column order."]
    same_type = lambda c, r: c == r or c == f"LowCardinality({r})"   # same values, stored more compactly
    if not all(same_type(c, r) for c, r in zip(cand_types, ref_types)):
        diff = [(n, c, r) for n, c, r in zip(cand_names, cand_types, ref_types) if not same_type(c, r)]
        states = [n for n, c, r in diff if c.startswith("AggregateFunction(") and not r.startswith("AggregateFunction(")]
        if states:
            return [f"Column {', '.join(states)} still holds aggregate states, not final values. "
                    "Read them with the matching -Merge function (for example uniqMerge or sumMerge) and GROUP BY the key."]
        return [f"Column {n} has type {c}; the question expects {r}. Check the function or cast that produces it."
                for n, c, r in diff]
    if cand_names == ["name", "type"] and not cand["data"]:
        return ["The table wasn't found. Check the database and table names in the question."]
    if len(cand["data"]) != len(ref["data"]):
        return [f"Your query returns {len(cand['data'])} rows; the question asks for {len(ref['data'])}."]
    if cand_names == ["engine", "sorting_key", "engine_args"] and ref["data"]:
        # Engine check: one row of (engine, ORDER BY key, engine with its parameters).
        labels = {"engine": "the table engine", "sorting_key": "the ORDER BY key",
                  "engine_args": "the engine parameters (for example the version or sign column)"}
        wrong = [labels[n] for n, c, r in zip(cand_names, cand["data"][0], ref["data"][0]) if c != r]
        return [f"Check {', '.join(wrong)}."] if wrong else []
    if cand_names == ["name", "type"]:
        # Schema check: each row is (column name, data type).
        cand_cols = {row[0]: row[1] for row in cand["data"]}
        ref_cols = {row[0]: row[1] for row in ref["data"]}
        missing = [n for n in ref_cols if n not in cand_cols]
        extra = [n for n in cand_cols if n not in ref_cols]
        # LowCardinality(T) holds the same values as T, so it is accepted where the question says T.
        wrong = [n for n in ref_cols if n in cand_cols and not same_type(cand_cols[n], ref_cols[n])]
        advice = []
        if missing:
            advice.append(f"Missing column(s): {', '.join(missing)}.")
        if extra:
            advice.append(f"Unexpected column(s): {', '.join(extra)}.")
        if wrong:
            advice.append(f"Column(s) with the wrong data type: {', '.join(wrong)}. Check the types in your CREATE TABLE.")
        if not advice and [r[0] for r in cand["data"]] != [r[0] for r in ref["data"]]:
            advice.append("The columns are in a different order from the question. Check the column order in your CREATE TABLE.")
        return advice
    if cand_names == ["name", "compression_codec"]:
        cand_codec = {row[0]: row[1] for row in cand["data"]}
        wrong = [r[0] for r in ref["data"] if cand_codec.get(r[0]) != r[1]]
        return [f"Compression codec of column(s) {', '.join(wrong)} is not what the question asks for. "
                "Check the codec names, their order and any level."] if wrong else []
    if len(ref["data"]) == 1 and len(cand["data"]) == 1 and len(ref_names) > 1:
        # One row of settings or totals: say which ones differ.
        def label(n: str) -> str:
            if n.startswith("key_starts_with_"):
                return "the ORDER BY key should start with " + n[len("key_starts_with_"):].replace("_then_", ", then ")
            if n.startswith("sorted_by_"):
                return f"the projection should sort by {n[len('sorted_by_'):]}"
            if n == "name":
                return "the name"
            if n.startswith("key_has_"):
                return f"the ORDER BY key should include {n[len('key_has_'):]}"
            return {"engine": "the table engine", "partition_key": "the partition key", "sorting_key": "the ORDER BY key",
                    "ttl_column": "the column the TTL is based on", "ttl_months": "the TTL length in months"}.get(n, n)
        differing = [n for n, c, r in zip(cand_names, cand["data"][0], ref["data"][0]) if normalise(c) != normalise(r)]
        hinted = [HINTS[n] for n in differing if n in HINTS]
        if hinted:
            return hinted
        wrong = [label(n) for n in differing]
        if wrong:
            return ["These differ from what the question asks for: " + "; ".join(wrong) + "."]
        return []
    cand_rows = [[normalise(v) for v in row] for row in cand["data"]]
    ref_rows = [[normalise(v) for v in row] for row in ref["data"]]
    ordered = "ORDER BY" in ref_sql.upper()
    if ordered:
        key_fn = lambda row: json.dumps(row, sort_keys=True, default=str)
        if cand_rows != ref_rows and sorted(map(key_fn, cand_rows)) == sorted(map(key_fn, ref_rows)):
            return ["Same rows, wrong order. Check the ORDER BY columns and their direction (ASC or DESC)."]
        for i, (c, r) in enumerate(zip(cand_rows, ref_rows)):
            if c != r:
                j = next(k for k, (x, y) in enumerate(zip(c, r)) if x != y)
                return [HINTS.get(cand_names[j]) or f"Values differ from row {i + 1}, column {cand_names[j]}. Check the logic for that column."]
        return []
    key = lambda row: json.dumps(row, sort_keys=True, default=str)
    if sorted(map(key, cand_rows)) == sorted(map(key, ref_rows)):
        return []
    if len(cand_names) == 1 and len(cand_rows) == 1:
        if cand_names[0] in HINTS:
            return [HINTS[cand_names[0]]]
        return ["The number is wrong. Check the filter, the aggregate and the table it reads from."]
    return ["The values are not right. Check the filters, GROUP BY and the expressions for each column."]


def check_label(sql: str) -> str:
    """Name a check in plain words, for the advice shown to the candidate."""
    if "system.columns" in sql:
        return "Column names and types"
    if "system.tables" in sql:
        return "Table engine and keys"
    if "system.projection_parts" in sql:
        return "Projection built for existing rows"
    if "system.projections" in sql:
        return "Projection"
    if "system.data_skipping_indices" in sql:
        return "Skip indexes"
    if "system.dictionaries" in sql:
        return "Dictionary"
    if "count()" in sql:
        return "Row count"
    return "Query result"


def last_query(statements_text: str) -> str | None:
    """The last statement in a saved query that returns rows, without its trailing semicolon."""
    rows = [st for st in split_statements(statements_text) if returns_rows(st)]
    return rows[-1].strip().rstrip(";") if rows else None


def run_probe(probe: dict, ref: bool) -> dict:
    """Insert test rows, run the probe's SELECT, then always remove the test rows."""
    fix = to_ref if ref else (lambda x: x)
    inserts = probe["insert"] if isinstance(probe["insert"], list) else [probe["insert"]]
    try:
        for statement in inserts:
            backend().run(fix(statement), None)
        return run_json(fix(probe["select"]))
    finally:
        for statement in probe.get("cleanup", []):
            try:
                backend().run(fix(statement), None)
            except ChError:
                pass
def missing_name_hint(ref_sql: str, cand: dict) -> list[str]:
    """When a check found nothing, say whether the table name the question asks for is misspelt."""
    if cand["data"]:
        return []
    m = re.search(r"\b(?:table|name)\s*=\s*'(\w+)'", ref_sql)
    if not m:
        return []
    wanted = m[1]
    have = [r[0] for r in run_json("SELECT name FROM system.tables WHERE database = 'exam' ORDER BY name")["data"]]
    if wanted in have:
        return []
    close = difflib.get_close_matches(wanted, have, n=2, cutoff=0.6)
    if close:
        return [f"There is no table named exam.{wanted}. You have {', '.join('exam.' + c for c in close)}. "
                "Use the exact name from the question."]
    return [f"There is no table named exam.{wanted}. Create it with exactly the name in the question."]
def check_question(domain: str, question: str, params: dict, last_sql: dict) -> dict:
    if not (BANK / domain / "reference.sql").exists():
        return {"ok": True, "passed": None, "messages": ["Practice checks aren't available for this dataset."]}
    entries = load_checks(domain, params).get(question, [])
    if not entries:
        return {"ok": True, "passed": None,
                "messages": ["No automatic check for this question. Compare your result with the question yourself."]}
    for entry in entries:
        if isinstance(entry, dict) and "probe" in entry:
            # Behaviour check: insert test rows into the source table, read the result, remove the test rows again.
            try:
                cand = run_probe(entry["probe"], ref=False)
                ref = run_probe(entry["probe"], ref=True)
            except ChError as e:
                return {"ok": True, "passed": False,
                        "messages": [f"Inserting new rows into the source table: your view or table failed: {e}"]}
            advice = compare_results(cand, ref, entry["probe"]["select"])
            if advice:
                return {"ok": True, "passed": False,
                        "messages": ["New rows inserted into the source table don't reach your target table as expected."] + advice}
            continue
        if isinstance(entry, dict):
            # A final query: compare the candidate's own last query for this question.
            ref_sql = entry["sql"]
            cand_sql = last_query(last_sql.get(question, ""))
            if cand_sql is None:
                return {"ok": True, "passed": False,
                        "messages": ["Run your final query for this question first, then check again."]}
            missing = [w for w in entry.get("require", []) if not re.search(rf"\b{w}\b", code_of(cand_sql), re.I)]
            if missing:
                return {"ok": True, "passed": False,
                        "messages": [f"Query result: the question asks you to use {', '.join(missing)}, "
                                     "and your final query doesn't."]}
        else:
            ref_sql = cand_sql = entry
        try:
            cand = run_json(cand_sql)
        except ChError as e:
            return {"ok": True, "passed": False, "messages": [f"Your query failed: {e}"]}
        ref = run_json(to_ref(ref_sql))
        advice = compare_results(cand, ref, ref_sql, entry.get("names", True) if isinstance(entry, dict) else True)
        if advice:
            advice = missing_name_hint(ref_sql, cand) or advice
        if advice:
            label = check_label(ref_sql)
            return {"ok": True, "passed": False,
                    "messages": [f"{label}: doesn't match the expected result."] + advice}
    return {"ok": True, "passed": True, "messages": ["All checks pass."]}


def ensure_environment(state: dict) -> None:
    exists = backend().run("SELECT count() FROM system.databases WHERE name = 'exam'", "TabSeparated")
    if state.get("domain") not in DOMAINS or "params" not in state or "order" not in state or exists.strip() == "0":
        state["domain"] = pick_domain(avoid=state.get("domain"))
        state["params"] = pick_params(state["domain"])
        state["order"] = pick_order(state["domain"])
        reset_environment(state["domain"], state["params"])
        save_state(state)


# ---------------------------------------------------------------- exam state

def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            pass
    return {"started": None, "current": 0, "last_sql": {}, "saved": {}, "domain": None, "params": None, "order": None, "practice": False}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2))


def ends_at_ms(state: dict) -> int | None:
    if not state["started"]:
        return None
    started = dt.datetime.fromisoformat(state["started"])
    return int((started + dt.timedelta(minutes=EXAM_MINUTES)).timestamp() * 1000)


def grade_exam(state: dict) -> dict:
    """Score every question: the tables as they are now, plus the saved final query for each question."""
    results = []
    for q in exam_questions(state):
        number, src = str(q["id"]), str(q["src"])
        path = ANSWERS / question_file(q)
        saved_sql = path.read_text() if path.exists() else ""
        try:
            check = check_question(state["domain"], src, state["params"], {src: saved_sql})
        except ChError as e:
            check = {"passed": False, "messages": [f"The check failed to run: {e}"]}
        tip = grading.TIPS.get(int(src), {})
        results.append({
            "number": q["id"], "title": grading.title_of(q), "saved": number in state["saved"],
            "passed": check["passed"] is True, "graded": check["passed"] is not None,
            "messages": [] if check["passed"] else check["messages"],
            "topic": tip.get("topic"), "tip": tip.get("tip", ""), "area": grading.area_of(int(src)),
        })
    graded = [r for r in results if r["graded"]]
    score = sum(r["passed"] for r in graded)
    started = dt.datetime.fromisoformat(state["started"]) if state.get("started") else None
    minutes = round((dt.datetime.now() - started).total_seconds() / 60) if started else None
    areas: dict[str, list[int]] = {}
    for r in graded:
        got = areas.setdefault(r["area"], [0, 0])
        got[0] += r["passed"]
        got[1] += 1
    return {"score": score, "total": len(graded), "minutes": minutes, "results": results,
            "areas": [{"name": n, "score": g[0], "total": g[1]} for n, g in areas.items()],
            "study": grading.study_list(results),
            "submitted_at": dt.datetime.now().strftime("%H:%M:%S")}
def question_file(q: dict) -> str:
    return q.get("file") or f"task{q['id']}.sql"


def clear_answers() -> None:
    if ANSWERS.exists():
        shutil.rmtree(ANSWERS)
    ANSWERS.mkdir(exist_ok=True)


# ---------------------------------------------------------------- HTTP

class Handler(BaseHTTPRequestHandler):
    server_version = "ExamSim/1.0"

    def log_message(self, fmt, *args):  # keep the terminal quiet
        return

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(length) or b"{}")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            body = INDEX_FILE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/complete":
            with LOCK:
                try:
                    return self._json(200, {"ok": True, "names": completion_names()})
                except (ConnError, ChError):
                    return self._json(200, {"ok": True, "names": []})
        if self.path == "/api/state":
            with LOCK:
                state = load_state()
                if state["started"] is None:
                    state["started"] = dt.datetime.now().replace(microsecond=0).isoformat()
                    save_state(state)
                try:
                    ensure_environment(state)
                except ConnError:
                    return self._json(503, {"ok": False, "error": "ClickHouse is not reachable on localhost:8123. Start the Docker container with: docker start ch"})
                except ChError as e:
                    return self._json(500, {"ok": False, "error": str(e)})
            return self._json(200, {
                "ok": True, "questions": [{k: v for k, v in q.items() if k != "src"} for q in exam_questions(state)], "current": state["current"],
                "practice": state.get("practice", False),
                "ends_at": ends_at_ms(state), "minutes": EXAM_MINUTES,
                "saved": state["saved"], "last_sql": state["last_sql"], "result": state.get("result"),
            })
        self._json(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        try:
            self._post()
        except (BrokenPipeError, ConnectionResetError):
            raise
        except Exception as e:  # never leave the page waiting for a reply
            self._json(500, {"ok": False, "error": f"Internal error: {type(e).__name__}: {e}"})
    def _post(self):
        try:
            body = self._body()
        except json.JSONDecodeError:
            return self._json(400, {"ok": False, "error": "bad JSON"})
        with LOCK:
            state = load_state()
            if self.path == "/api/query":
                sql = (body.get("sql") or "").strip()
                question = str(body.get("question", state["current"] + 1))
                if not code_of(sql):
                    return self._json(200, {"ok": True, "outputs": []})
                if not all(is_help(st) for st in split_statements(sql)):
                    state["last_sql"][question] = sql   # help lookups never replace the saved answer
                    save_state(state)
                try:
                    return self._json(200, execute(sql, state["domain"]))
                except ConnError:
                    return self._json(503, {"ok": False, "error": "ClickHouse is not reachable on localhost:8123."})
                except ChError as e:
                    return self._json(200, {"ok": False, "error": str(e)})
            if self.path == "/api/mode":
                state["practice"] = bool(body.get("practice"))
                save_state(state)
                return self._json(200, {"ok": True, "practice": state["practice"]})
            if self.path == "/api/check":
                try:
                    number = str(body.get("question"))
                    src = str(state["order"][int(number) - 1])
                    return self._json(200, check_question(state["domain"], src, state["params"],
                                                          {src: state["last_sql"].get(number, "")}))
                except ConnError:
                    return self._json(503, {"ok": False, "error": "ClickHouse is not reachable on localhost:8123."})
                except ChError as e:
                    return self._json(200, {"ok": False, "error": str(e)})
            if self.path == "/api/select":
                index = int(body.get("index", 0))
                state["current"] = max(0, min(index, len(state["order"]) - 1))
                save_state(state)
                return self._json(200, {"ok": True, "current": state["current"]})
            if self.path == "/api/save":
                if state.get("result"):
                    return self._json(409, {"ok": False, "error": "The exam has been submitted. Use Reset current exam to try again."})
                question = str(body.get("question"))
                sql = state["last_sql"].get(question, "")
                q = next((x for x in exam_questions(state) if str(x["id"]) == question), None)
                if q is None:
                    return self._json(404, {"ok": False, "error": "no such question"})
                if not code_of(sql):
                    return self._json(400, {"ok": False, "error": "Run a query for this question first."})
                ANSWERS.mkdir(exist_ok=True)
                path = ANSWERS / question_file(q)
                path.write_text(sql.rstrip() + "\n")
                state["saved"][question] = dt.datetime.now().strftime("%H:%M:%S")
                save_state(state)
                return self._json(200, {"ok": True, "file": str(path.relative_to(HERE)), "at": state["saved"][question]})
            if self.path == "/api/grade":
                try:
                    state["result"] = grade_exam(state)
                except ConnError:
                    return self._json(503, {"ok": False, "error": "ClickHouse is not reachable on localhost:8123."})
                save_state(state)
                return self._json(200, {"ok": True, "result": state["result"]})
            if self.path == "/api/restart":
                # Same dataset, parameters and question order: rebuild the tables, restart the clock, clear answers.
                try:
                    reset_environment(state["domain"], state["params"])
                except ConnError:
                    return self._json(503, {"ok": False, "error": "ClickHouse is not reachable on localhost:8123."})
                except ChError as e:
                    return self._json(500, {"ok": False, "error": str(e)})
                clear_answers()
                state.update({"started": None, "current": 0, "last_sql": {}, "saved": {}, "result": None})
                save_state(state)
                return self._json(200, {"ok": True})
            if self.path == "/api/reset":
                try:
                    domain = pick_domain(avoid=state.get("domain"))
                    params = pick_params(domain)
                    order = pick_order(domain)
                    reset_environment(domain, params)
                except ConnError:
                    return self._json(503, {"ok": False, "error": "ClickHouse is not reachable on localhost:8123."})
                except ChError as e:
                    return self._json(500, {"ok": False, "error": str(e)})
                clear_answers()
                save_state({"started": None, "current": 0, "last_sql": {}, "saved": {}, "domain": domain,
                            "params": params, "order": order, "practice": state.get("practice", False)})
                return self._json(200, {"ok": True})
        self._json(404, {"ok": False, "error": "not found"})


def main() -> int:
    ANSWERS.mkdir(exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Exam simulator running at http://localhost:{PORT}")
    print("Stop it with Ctrl+C. ClickHouse must be running on", CH_URL)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
