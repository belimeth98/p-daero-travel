from rest_framework.test import APIClient

from .test_trips import TripApiTestCase


class PrivateAccessTests(TripApiTestCase):
    def setUp(self):
        super().setUp()
        self.trip = self.create_trip()
        self.root = f"/api/v1/trips/{self.trip['id']}/"

    def test_personal_api_collections_require_login(self):
        client = APIClient()
        for path in ('accounts/me/', 'accounts/me/travel-profile/', 'accounts/me/favorites/',
                     'accounts/me/travel-analysis/', 'trips/'):
            with self.subTest(path=path):
                self.assertEqual(client.get('/api/v1/' + path).status_code, 401)

    def test_all_trip_subcollections_require_login_and_scope_the_owner(self):
        suffixes = ('', 'itineraries/', 'visits/', 'expenses/', 'analysis/',
                    'checklist/', 'checklist-summary/', 'expense-summary/', 'ai-proposals/', 'map/')
        anonymous = APIClient()
        self.client.force_login(self.other)
        for suffix in suffixes:
            with self.subTest(path=suffix):
                self.assertEqual(anonymous.get(self.root + suffix).status_code, 401)
                self.assertEqual(self.client.get(self.root + suffix).status_code, 404)

        self.assertEqual(anonymous.post(self.root + 'flights/', {}, format='json').status_code, 401)
        self.assertEqual(self.client.post(self.root + 'flights/', {}, format='json').status_code, 404)
