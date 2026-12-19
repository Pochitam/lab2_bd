from pathlib import Path
from typing import Literal, Protocol


class PlanCursor(Protocol):
    def execute(
        self,
        query: str,
        params: tuple[object, ...] | dict[str, object],
    ) -> object: ...

    def fetchall(self) -> list[tuple[object, ...]]: ...


def save_query_plan(
    cursor: PlanCursor,
    engine: Literal["pg", "sqlite"],
    sql: str,
    params: tuple[object, ...] | dict[str, object],
    destination: Path,
) -> str:
    if engine == "pg":
        explain_sql = f"EXPLAIN (ANALYZE, BUFFERS) {sql}"
    elif engine == "sqlite":
        explain_sql = f"EXPLAIN QUERY PLAN {sql}"
    else:
        raise ValueError(f"Unsupported database engine: {engine}")

    cursor.execute(explain_sql, params)
    rows = cursor.fetchall()
    if not rows:
        raise RuntimeError(f"No query plan returned for {destination}")

    plan_text = "\n".join(
        str(row[0]) if engine == "pg" else " | ".join(str(value) for value in row)
        for row in rows
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(plan_text + "\n", encoding="utf-8")
    return plan_text
