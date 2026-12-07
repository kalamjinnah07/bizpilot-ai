from dataclasses import dataclass


@dataclass(frozen=True)
class Principal:
    owner_id: str
    workspace_id: str


# PROTOTYPE ONLY: there is no authentication system yet. Every request is treated as
# this single demo identity, so there is NO per-user isolation and this must not be
# described as multi-user security. A later phase will receive a trusted principal
# from the Node gateway after real authentication exists.
DEMO_PRINCIPAL = Principal(owner_id="demo-user", workspace_id="demo-workspace")
