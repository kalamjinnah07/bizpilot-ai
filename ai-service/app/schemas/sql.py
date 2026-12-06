from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class SQLQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query_id: str = Field(min_length=1, max_length=64, pattern=r"^[a-z][a-z0-9_]*$")


class SQLQueryResponse(BaseModel):
    query_id: str
    data: dict[str, int | str]
    execution_status: Literal["success"]
