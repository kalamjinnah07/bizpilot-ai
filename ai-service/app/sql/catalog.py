import re
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping


@dataclass(frozen=True)
class ApprovedQuery:
    statement: str
    parameters: Mapping[str, str]


class UnknownQueryIdentifier(ValueError):
    pass


class ReadOnlyQueryRejected(ValueError):
    pass


SQL_CATALOG: Mapping[str, ApprovedQuery] = MappingProxyType(
    {
        "total_customers": ApprovedQuery(
            statement="SELECT COUNT(*) AS total_customers FROM customers",
            parameters=MappingProxyType({}),
        ),
        "pending_invoices": ApprovedQuery(
            statement=(
                "SELECT COUNT(*) AS pending_invoice_count, "
                "CAST(COALESCE(SUM(amount), 0) AS CHAR) AS pending_invoice_amount "
                "FROM invoices WHERE status = :pending_status AND paid_at IS NULL"
            ),
            parameters=MappingProxyType({"pending_status": "pending"}),
        ),
        "overdue_invoices": ApprovedQuery(
            statement=(
                "SELECT COUNT(*) AS overdue_invoice_count, "
                "CAST(COALESCE(SUM(amount), 0) AS CHAR) AS overdue_invoice_amount "
                "FROM invoices "
                "WHERE status IN (:draft_status, :pending_status, :overdue_status) "
                "AND paid_at IS NULL AND due_date < CURRENT_DATE()"
            ),
            parameters=MappingProxyType(
                {
                    "draft_status": "draft",
                    "pending_status": "pending",
                    "overdue_status": "overdue",
                }
            ),
        ),
        "completed_tasks": ApprovedQuery(
            statement="SELECT COUNT(*) AS completed_task_count FROM tasks WHERE status = :completed_status",
            parameters=MappingProxyType({"completed_status": "completed"}),
        ),
        "pending_tasks": ApprovedQuery(
            statement=(
                "SELECT COUNT(*) AS pending_task_count FROM tasks "
                "WHERE status IN (:todo_status, :in_progress_status)"
            ),
            parameters=MappingProxyType(
                {"todo_status": "todo", "in_progress_status": "in_progress"}
            ),
        ),
    }
)

_SELECT_ONLY = re.compile(r"^\s*SELECT\b", re.IGNORECASE)
_FORBIDDEN_SQL = re.compile(
    r";|\bINTO\b|\bFOR\s+UPDATE\b|\bLOCK\s+TABLES?\b",
    re.IGNORECASE,
)


def validate_read_only_select(statement: str) -> None:
    if not _SELECT_ONLY.match(statement) or _FORBIDDEN_SQL.search(statement):
        raise ReadOnlyQueryRejected("Only a single read-only SELECT statement is allowed.")


def get_approved_query(query_id: str) -> ApprovedQuery:
    query = SQL_CATALOG.get(query_id)
    if query is None:
        raise UnknownQueryIdentifier(query_id)
    validate_read_only_select(query.statement)
    return query
