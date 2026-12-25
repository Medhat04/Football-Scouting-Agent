"""Scoped, pool-aware access to the StatsBomb data."""

from scoutai.data.pools import (
    DEFAULT_POOLS_PATH,
    Competition,
    Pool,
    PoolConfigError,
    PoolSet,
    load_pools,
)
from scoutai.data.roles import (
    DEFAULT_ROLES_PATH,
    Role,
    RoleConfigError,
    RoleSet,
    load_roles,
)
from scoutai.data.source import (
    DEFAULT_SOURCE_PATH,
    SourceConfigError,
    SourcePin,
    load_source,
)

__all__ = [
    "DEFAULT_POOLS_PATH",
    "DEFAULT_ROLES_PATH",
    "DEFAULT_SOURCE_PATH",
    "Competition",
    "Pool",
    "PoolConfigError",
    "PoolSet",
    "Role",
    "RoleConfigError",
    "RoleSet",
    "SourceConfigError",
    "SourcePin",
    "load_pools",
    "load_roles",
    "load_source",
]
