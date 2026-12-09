import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

DB_PATH = Path("data/recipes.db")
ROWS_COUNT = 20_000
REPEATS = 100


def measure_query(
    connection: sqlite3.Connection,
    query: str,
    value: str,
) -> float:
    connection.execute(query, (value,)).fetchall()

    start = perf_counter()

    for _ in range(REPEATS):
        connection.execute(query, (value,)).fetchall()

    return (perf_counter() - start) * 1000 / REPEATS


def benchmark_indexes(path: Path) -> None:
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")

    print("=== Experiment 1: indexes ===")

    with (
        closing(sqlite3.connect(DB_PATH)) as source,
        closing(sqlite3.connect(path)) as db,
    ):
        source.backup(db)

        db.execute("CREATE TABLE benchmark AS SELECT * FROM recipes")
        db.commit()

        for column in ("title", "category"):
            value = db.execute(f"SELECT {column} FROM benchmark LIMIT 1").fetchone()[0]

            query = f"SELECT * FROM benchmark WHERE {column} = ? LIMIT 20"

            plan_before = db.execute(
                f"EXPLAIN QUERY PLAN {query}",
                (value,),
            ).fetchall()

            before = measure_query(db, query, value)

            index = f"ix_benchmark_{column}"

            db.execute(f"CREATE INDEX {index} ON benchmark ({column})")
            db.commit()

            plan_after = db.execute(
                f"EXPLAIN QUERY PLAN {query}",
                (value,),
            ).fetchall()

            after = measure_query(db, query, value)

            print(f"\nColumn: {column}")
            print(f"Without index: {before:.4f} ms")
            print(f"With index:    {after:.4f} ms")
            print(f"Speedup:       {before / after:.2f}x")
            print(f"Plan before: {plan_before[0][3]}")
            print(f"Plan after:  {plan_after[0][3]}")

            db.execute(f"DROP INDEX {index}")
            db.commit()


def measure_insert(
    path: Path,
    commit_each: bool,
) -> float:
    with closing(sqlite3.connect(path)) as db:
        db.execute("CREATE TABLE recipes (id INTEGER PRIMARY KEY, title TEXT)")
        db.commit()

        start = perf_counter()

        for i in range(ROWS_COUNT):
            db.execute(
                "INSERT INTO recipes (title) VALUES (?)",
                (f"Recipe {i}",),
            )

            if commit_each:
                db.commit()

        db.commit()

        return perf_counter() - start


def benchmark_transactions(directory: Path) -> None:
    print("\n=== Experiment 2: transactions ===")

    each = measure_insert(
        directory / "each.db",
        commit_each=True,
    )
    single = measure_insert(
        directory / "single.db",
        commit_each=False,
    )

    print(f"Rows: {ROWS_COUNT}")
    print(f"Commit each row: {each:.4f} s")
    print(f"One transaction: {single:.4f} s")
    print(f"Speedup: {each / single:.2f}x")
    print(f"Rows/sec (each): {ROWS_COUNT / each:.0f}")
    print(f"Rows/sec (single): {ROWS_COUNT / single:.0f}")


def main() -> None:
    with TemporaryDirectory() as directory:
        path = Path(directory)

        benchmark_indexes(path / "indexes.db")
        benchmark_transactions(path)


if __name__ == "__main__":
    main()
