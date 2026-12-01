import unittest

from abenext_connect.finance.configuration import configuration_key, normalize, readiness


def draft(**changes):
    values = dict(business_name="Example", provider="Desktop", company_hint="Books",
                  frequency="Manual", sync_customers=1, sync_vendors=1,
                  sync_accounts=1, sync_items=1)
    values.update(changes)
    return values


class ConfigurationTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize(draft(business_name=" Example "))["business_name"], "Example")

    def test_duplicate_identity_key(self):
        self.assertEqual(configuration_key(draft()), configuration_key(draft(business_name="example", frequency="Daily")))
        self.assertNotEqual(configuration_key(draft()), configuration_key(draft(provider="Online")))

    def test_invalid_input(self):
        for changes in ({"provider": "Other"}, {"frequency": "1 second"},
                        {"company_hint": ""}, {"sync_items": "1"},
                        {"business_name": "x\nY"}, {"secret": "not accepted"},
                        {"sync_customers": 0, "sync_vendors": 0, "sync_accounts": 0, "sync_items": 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                normalize(draft(**changes))

    def test_provider_never_claims_connection(self):
        for provider in ("Desktop", "Online"):
            result = readiness(draft(provider=provider))
            self.assertTrue(result["configuration_valid"])
            self.assertFalse(result["connection_verified"])
            self.assertFalse(result["financial_posting_enabled"])
            self.assertFalse(result["scheduled_sync_enabled"])
            self.assertTrue(result["blockers"])
