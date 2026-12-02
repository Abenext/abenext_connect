# Connect website controller resolution

Frappe v15 TemplatePage.set_pymodule normalizes hyphens in a template basename
to underscores for its companion Python module. All eleven hyphenated
Connect Python controllers are renamed to underscore filenames; HTML routes
are unchanged. The previous names meant the request context was not loaded,
including the access flag, user ID and CSRF token. Access checks and licensing
remain unchanged. The login script now refuses unresolved context rather
than sending a request with a missing or literal template CSRF token.
A static regression test checks the controller naming rule for every
Connect route. Build/cache refresh/restart and browser verification required.
No schema change.
