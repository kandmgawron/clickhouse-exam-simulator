# ClickHouse exam simulator

A local practice exam laid out like the HackerRank environment: question panel on the left,
numbered tabs, a ClickHouse terminal on the right, a countdown timer and a "Save & Proceed" button.

## Quick start
    git clone https://github.com/kandmgawron/clickhouse-exam-simulator.git
    cd clickhouse-exam-simulator
    docker run -d --name ch -p 8123:8123 -e CLICKHOUSE_SKIP_USER_SETUP=1 clickhouse/clickhouse-server
    python3 server.py
Then open http://localhost:8000. Your saved answers go to `answers/` and the current attempt is kept in `exam_state.json`. Both are git-ignored.

Port note: this uses port 8123 on your machine. If something else already uses it, map a different port (for example `-p 8124:8123`) and start the app with `CH_URL=http://localhost:8124 python3 server.py`.

## Requirements

- Python 3 (no packages to install)
- Docker Desktop, running
- A ClickHouse server in Docker

## Set up (once)

    docker run -d --name ch -p 8123:8123 -e CLICKHOUSE_SKIP_USER_SETUP=1 clickhouse/clickhouse-server

## Run

    docker start ch
    python3 server.py

Open http://localhost:8000.

## Using the terminal

- Type SQL and press Enter. Until the statement ends with `;`, Enter adds a new line inside the box, which grows to show every line and stays editable. Once it ends with `;`, Enter runs it. Several statements on one line are fine. `help` commands run without a `;`.
- Up and Down recall earlier queries. Multi-line queries come back as one line.
- Tab completes database, table, column and function names, and SQL keywords. One match completes in full. Several matches complete the shared part, or list the options when nothing is shared.
- "Save & Proceed" saves the last query you ran for that question to `answers/taskN.sql` and moves on.

## Help
Type these in the terminal (no semicolon needed):
- `help` lists the topics. `help mergetree`, `help join`, `help window`, `help alter`, `help ttl` and others show a syntax reference. `help topics` lists them all.
- `help <name>` looks up a function, table engine or setting on the ClickHouse server, for example `help sumIf`, `help dateDiff`, `help Memory` or `help max_threads`.
- `SHOW CREATE TABLE exam.orders;` prints the table definition with line breaks. `SHOW CREATE VIEW`, `DATABASE` and `DICTIONARY` work the same way.
Help lookups are never saved as your answer.

## Datasets and retakes

Each attempt uses one of the datasets in `bank/` (currently `shop`, `clinic` and `logistics`). Each one has its own tables and a bank of 33 questions. Each attempt draws 12 of them in random order, the same as the real exam. The bank follows the five areas of the ClickHouse Certified Developer objectives, and every attempt has at least two questions from each: modelling data (engines, types, partitions, TTL, codecs, sorting keys, dictionaries), inserting data (INSERT ... SELECT, the file() table function with patterns, CSV, TSV, Parquet, delimiters and date formats), analysing data (joins, window functions, arrays, JSON, aggregates), optimising query performance (materialized views, projections, skipping indexes, refreshable views) and deduplication and mutations (ReplacingMergeTree, CollapsingMergeTree, deletes, updates, dropping partitions). At most one of the three file-loading questions (CSV, TSV, Parquet) is drawn per attempt, so near-identical questions don't appear together. and the data is generated again on every reset.

Every question is independent. It only uses the tables that the setup provides, and it never needs a database, table, view or index created by another question. A question that changes a shared table works on its own copy instead.

- "Reset current exam" (bottom right) restarts the attempt you are on: the same dataset and questions in the same order, with the tables rebuilt, the clock restarted and saved answers deleted.
- "New practice exam" starts a new attempt on a different dataset from the last one.
- To keep one dataset, start with `EXAM_DOMAIN=clinic python3 server.py` (use `shop` or `logistics` for the others).

## Submitting and scoring
Press "Submit & Score" in the header at any time. After you save the last question, the app offers to submit for you. It warns you about questions with no saved answer.
Each question is checked against the tables as they are when you submit, plus the final query saved in `answers/`. The result page shows your score, a breakdown by exam area, a pass or fail for every question, and advice for each one: what was wrong, how to improve a correct answer, and which `help` topic to read. Click a question to see its feedback beside the question text.
After submitting you can't save more answers. "Reset current exam" or "New practice exam" clears the result and starts again.

## Practice mode

Tick "Practice mode" in the header. A "Check answer" button appears. It compares your tables and your result with the expected ones and shows advice in the terminal: wrong column names, types, row counts, values or order. Pass or fail, you can edit your SQL and check again. A correct answer is saved automatically.

The checks compare against the reference answers in `bank/<dataset>/reference.sql`, built fresh on each reset from the same random data, and the queries in `checks.json`. Delete `reference.sql` to keep the app exam-only; practice checks are then turned off.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `8000` | Port for the page |
| `CH_URL` | `http://localhost:8123` | ClickHouse HTTP endpoint |
| `CH_BACKEND` | `http` | `http` for the Docker server; `chdb` for the embedded engine |
| `EXAM_MINUTES` | `120` | Exam clock length |
| `EXAM_DOMAIN` | random | Fixes the dataset: `shop`, `clinic` or `logistics` |

## Loading files
This is not a setup step. Nothing needs loading before you start. Loading files is an exam topic: questions 17 to 19 of each dataset's bank ask you to create a table and load one of the bundled files into it. The examples below show the syntax those questions use.

Each dataset has bundled files in its `data/` folder: a CSV with a header, a TSV with a header, and a Parquet file. Load them the same way as clickhouse-client, with the file name relative to that folder. `SETTINGS` (for example `format_csv_delimiter = ';'`) and a column list are accepted too:

    INSERT INTO exam.orders_import_csv FROM INFILE 'orders_part1.csv' FORMAT CSVWithNames;
    INSERT INTO exam.orders_import_tsv FROM INFILE 'orders_part2.tsv' FORMAT TabSeparatedWithNames;
    INSERT INTO exam.orders_import_parquet FROM INFILE 'orders_part3.parquet' FORMAT Parquet;

The app reads the file and sends it to ClickHouse, so the server doesn't need access to your files. Only files in the current dataset's `data/` folder can be loaded.

## The file() table function
`SELECT ... FROM file('orders_m*.csv', 'CSVWithNames')` and `DESCRIBE file('orders_part1.csv')` read the dataset's bundled text files (CSV, TSV, JSON lines). A pattern with `*` or `?` reads every matching file in name order. `INSERT INTO t SELECT ... FROM file(...)` transforms data while loading. Parquet files only load with `INSERT ... FROM INFILE`. Type `help file` for the syntax.

## Behaviour checks
Practice checks and Submit & Score do more than compare tables. For the materialized view questions they insert three test rows into the source table, read what reached your target table, and delete the test rows again. They also check that projections and skipping indexes are built for the rows already in the table.

## Not covered here

- inserting from cloud storage (S3)

The app doesn't grade answers. Check your results against the expected output yourself.
