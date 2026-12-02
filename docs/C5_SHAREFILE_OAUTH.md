# C5 ShareFile authorization and folder mapping checkpoint

Reuses legacy OAuth authorization-code/HMAC design, without modifying legacy
app. References: https://api.sharefile.com/gettingstarted/oauth2 and
https://api.sharefile.com/docs/resource?name=Items. Commercial ShareFile
domains only, state single-use and company/configuration revision bound.
Frappe Password fields hold OAuth credentials and tokens; no plaintext
returned. HTTPS, fixed origins, bounded JSON and no redirect following.
Administrator-only frontend to configure, authorize, verify normal folder ID,
preview up to 100 child metadata records, disconnect locally. Token refresh
on read; provider consent revocation is separate. No scheduled jobs, file
transfers, remote mutation, portal sharing or commercial entitlement grant.
Folder listing is a preview, not a complete inventory. Real callback,
encryption, token refresh and provider metadata validation require live
authorized testing. No site changes. Old bank approval test corrected to
test Other Documents; bank statement arithmetic gate remains strict.
