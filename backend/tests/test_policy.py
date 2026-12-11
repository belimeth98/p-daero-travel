from unittest import TestCase

from integrations.policies import DENY_ALL, DataUse, ProviderPolicy


class ProviderPolicyTests(TestCase):
    def test_default_policy_denies_all_uses(self):
        for use in DataUse:
            with self.subTest(use=use):
                self.assertFalse(DENY_ALL.allows("external_id", use, ttl_seconds=1))

    def test_field_permission_is_specific_to_use(self):
        policy = ProviderPolicy(persist_fields=frozenset({"external_id"}))
        self.assertTrue(policy.allows("external_id", DataUse.PERSIST))
        self.assertFalse(policy.allows("external_id", DataUse.AI_EXPORT))
        self.assertFalse(policy.allows("address", DataUse.PERSIST))

    def test_cache_requires_whitelisted_field_and_valid_ttl(self):
        policy = ProviderPolicy(cache_fields=frozenset({"duration_sec"}), cache_ttl_seconds=60)
        self.assertTrue(policy.allows("duration_sec", DataUse.CACHE, ttl_seconds=60))
        self.assertFalse(policy.allows("duration_sec", DataUse.CACHE, ttl_seconds=61))
        self.assertFalse(policy.allows("duration_sec", DataUse.CACHE, ttl_seconds=0))
        self.assertFalse(policy.allows("duration_sec", DataUse.CACHE))
        self.assertFalse(policy.allows("geometry", DataUse.CACHE, ttl_seconds=60))
