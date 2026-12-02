"""Bounded customer intake; durable rows are the rate/queue ledger."""
MAX_MEMBER_HOURLY=5
MAX_CUSTOMER_DAILY=25
MAX_SITE_PENDING=20


def allowed(member_hourly,customer_daily,site_pending):
    return (all(type(v) is int and v>=0 for v in (member_hourly,customer_daily,site_pending))
            and member_hourly<MAX_MEMBER_HOURLY and customer_daily<MAX_CUSTOMER_DAILY
            and site_pending<MAX_SITE_PENDING)


def can_promote(state,token,expected_token,current_revision,expected_revision,screened_digest,expected_digest):
    return (state=="Screening" and bool(token) and token==expected_token
            and current_revision==expected_revision and screened_digest==expected_digest)
