"""Only local Connect targets; never accept arbitrary redirect URLs."""
TARGETS=frozenset(("/connect","/connect-quickbooks","/connect-desktop","/connect-online",
    "/connect-masters","/connect-master-sync","/connect-document-review",
    "/connect-accounting-approvals","/connect-sharefile","/connect-customers","/connect-client","/connect-communications"))


def target(value):
    return value if isinstance(value,str) and value in TARGETS else "/connect"
