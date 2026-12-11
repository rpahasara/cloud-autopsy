"""Tenant context and tenant-scoped platform records (CA-MS-03, FND-009). Synthetic data only.

Every statement against schema ``ca_platform`` runs inside ``tenant_transaction``: one explicit transaction
whose first statement sets the transaction-local ``ca.tenant_id`` (``set_config(..., true)``), so the
setting ends with the transaction and never leaks to the next use of a pooled connection. Row-level
security in migration 0011 keys every read and write on that setting and fails closed without it.

Before setting it, ``tenant_transaction`` refuses a connection that already carries a tenant setting (CA-MS-04,
AT-03). Before commit, ``tenant_transaction`` re-reads the setting and rolls the transaction back if anything
changed it: a code path that switches tenants mid-transaction cannot commit. This is defence in depth
against application mistakes, not a control against a compromised database role (S-03-01).

This module never imports the driver; it uses the ``Database`` object it is given.
"""

from contextlib import contextmanager

from ..contracts import canonical
from ..core import identity as I


class TenantContextError(RuntimeError):
    """The tenant context was missing, invalid or changed inside a tenant transaction."""


def _text(value):
    return None if value is None else str(value)


@contextmanager
def tenant_transaction(db, tenant_id, isolation="READ COMMITTED"):
    """Run the body in one transaction bound to ``tenant_id``; refuse to commit if the binding changed."""
    try:
        I.validate_tenant(tenant_id)
    except I.IdentityError:
        raise TenantContextError("tenant_id must be a lowercase UUID") from None
    with db.transaction(isolation):
        # CA-MS-04 P1 (RLS-02, AT-03): a connection that already carries a tenant setting (a session-level SET,
        # or state left by a pooler) is refused before any statement runs under it.
        leftover = db.one("SELECT current_setting('ca.tenant_id', true)")[0]
        if leftover not in (None, ""):
            raise TenantContextError("connection already carries a tenant context; refused")
        db.run("SELECT set_config('ca.tenant_id', :t, true)", t=tenant_id)
        yield db
        current = db.one("SELECT current_setting('ca.tenant_id', true)")[0]
        if current != tenant_id:
            raise TenantContextError("tenant context changed inside the transaction; rolled back")


def create_tenant(admin_db, tenant_id, slug):
    """Register a synthetic tenant (as ``ca_platform_admin``)."""
    with tenant_transaction(admin_db, tenant_id):
        admin_db.run("INSERT INTO ca_platform.tenant (tenant_id, slug) VALUES (CAST(:t AS uuid), :s)",
                     t=tenant_id, s=slug)


def create_binding(admin_db, binding):
    """Register a trusted ``core.identity.Binding`` for its tenant (as ``ca_platform_admin``)."""
    if not isinstance(binding, I.Binding):
        raise TypeError("a core.identity.Binding is required")
    digest = canonical.digest(binding.to_record())
    with tenant_transaction(admin_db, binding.tenant_id):
        admin_db.run(
            "INSERT INTO ca_platform.provider_binding (tenant_id, binding_id, provider, partition_name, scope, "
            "sub_scopes, record_digest) VALUES (CAST(:t AS uuid), CAST(:b AS uuid), :p, :n, CAST(:sc AS text[]), "
            "CAST(:ss AS text[]), :d)",
            t=binding.tenant_id, b=binding.binding_id, p=binding.provider, n=binding.partition,
            sc=list(binding.scope), ss=sorted(binding.sub_scopes), d=digest)
    return digest


def load_binding(db, tenant_id, binding_id):
    """The trusted binding as stored, read inside the tenant's context, with its digest re-verified."""
    with tenant_transaction(db, tenant_id):
        row = db.one("SELECT tenant_id, binding_id, provider, partition_name, scope, sub_scopes, record_digest "
                     "FROM ca_platform.provider_binding WHERE binding_id = CAST(:b AS uuid)", b=binding_id)
    if row is None:
        raise LookupError("binding not found for this tenant")
    binding = I.Binding(_text(row[0]), _text(row[1]), row[2], row[3], tuple(row[4]), frozenset(row[5]))
    if canonical.digest(binding.to_record()) != row[6]:
        raise TenantContextError("stored binding does not match its recorded digest")
    return binding


def record_identities(db, identities):
    """Insert resource identities inside the caller's tenant transaction; existing ones are kept.

    Returns the number newly recorded. Every identity must belong to the transaction's tenant: row-level
    security rejects any other tenant, and the composite foreign key rejects another tenant's binding.
    """
    added = 0
    for ident in identities:
        rows = db.run(
            "INSERT INTO ca_platform.resource_identity (tenant_id, car, generation, binding_id, resource_type, "
            "identity_version) VALUES (CAST(:t AS uuid), :c, :g, CAST(:b AS uuid), :y, :v) "
            "ON CONFLICT (tenant_id, car, generation) DO NOTHING RETURNING 1",
            t=ident.tenant_id, c=ident.car, g=ident.generation or "", b=ident.binding_id, y=ident.type_key,
            v=I.IDENTITY_VERSION)
        added += len(rows)
    return added
