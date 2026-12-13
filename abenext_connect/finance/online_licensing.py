"""Central authorization for explicitly requested Online provider lookups."""
import secrets
from abenext_connect.licensing_v2 import usage


def lookup(*,customer,company_scope,connection,purpose,details,invoke):
    """Read-only provider operation, not a local database read.

    Every explicitly requested lookup has a new identity. No internal
    automatic retry; the usage journal holds uncertain attempts.
    Call with validated business scope and no pending local mutations.
    """
    return usage.execute(customer=customer,company_scope=company_scope,
        feature="connect.finance",action="sync",operation_id=secrets.token_hex(32),
        payload={"purpose":purpose,"realm":connection.realm_id,
                 "environment":connection.environment,
                 "generation":connection.connection_generation,"details":details},
        invoke=invoke)
