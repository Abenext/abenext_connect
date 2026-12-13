"""Internal fenced execution primitive; no whitelisted entry point.

Transport and read-back are injected by a verified provider adapter. Caller
must supply a fresh, scoped authorization callback and a clean DB transaction.
There is deliberately no real provider binding while entitlement is denied.
"""
def execute(*,journal,operation,scope,authorize,preflight,transmit,read_back,reserve=None):
    # preflight must be read-only and return immutable evidence. Never claim
    # a write until authorization and preflight both succeed.
    authorize()
    evidence=preflight()
    authorize()
    op=journal.ensure(operation,scope)
    if op.state!="Pending":
        raise ValueError("Existing operation requires explicit recovery; no automatic retry")
    # A denied commercial reservation is not a provider dispatch.
    # The optional callback may commit its own durable grant; recheck
    # authorization and the business journal after that round trip.
    if reserve is not None:
        reserve(evidence)
        authorize()
        op=journal.ensure(operation,scope)
        if op.state!="Pending":raise ValueError("Existing operation requires reconciliation")
    op=journal.acquire(operation,scope,op.version)
    journal.commit()
    try:
        authorize()
    except Exception:
        journal.advance(operation,scope,op.lease,op.version,"cancel")
        journal.commit()
        raise
    op=journal.advance(operation,scope,op.lease,op.version,"dispatch")
    journal.commit()
    # A process crash after the commit leaves Dispatched. Recovery must
    # treat an expired lease as unknown, not retry the transport.
    try:
        ack=transmit(evidence)
        verified=read_back(evidence,ack)
        if verified is not True:
            raise ValueError("Provider acknowledgement not independently verified")
        authorize()
        journal.advance(operation,scope,op.lease,op.version,"acknowledge")
        journal.commit()
        return {"state":"Succeeded","verified":True}
    except Exception:
        journal.rollback()
        # If the lease expired, recovery must mark the persisted dispatch
        # unknown. Never claim success or perform another transmission.
        try:
            journal.advance(operation,scope,op.lease,op.version,"timeout")
            journal.commit()
        except Exception:
            journal.rollback()
        raise ValueError("Provider outcome requires reconciliation; no automatic retry") from None


class FrappeJournal:
    def ensure(self,*args):
        from . import store
        return store.ensure(*args)
    def acquire(self,*args):
        from . import store
        return store.acquire(*args)
    def advance(self,*args):
        from . import store
        return store.advance(*args)
    def commit(self):
        import frappe
        frappe.db.commit()
    def rollback(self):
        import frappe
        frappe.db.rollback()
