from .test_ai_proposals import ProposalApiTestCase


class DayOrderTests(ProposalApiTestCase):
    """A day reads in clock order however its entries were added."""

    def add(self, order, start=None, **extra):
        trip = self.client.get(f'/api/v1/trips/{self.tid}/').json()
        data = {'city_id': self.seoul.pk, 'title': f'합성 {start or order}', 'day_index': 1, 'sort_order': order,
                'local_start_time': start, 'expected_plan_version': trip['plan_version'], **extra}
        response = self.client.post(f'/api/v1/trips/{self.tid}/itineraries/', data, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()

    def titles(self):
        rows = self.client.get(f'/api/v1/trips/{self.tid}/itineraries/').json()['results']
        return [row['title'] for row in rows]

    def test_an_earlier_time_added_later_is_listed_first(self):
        self.add(1, '12:50')
        saved = self.add(2, '09:30')
        self.assertEqual(saved['sort_order'], 1)
        self.assertEqual(self.titles(), ['합성 09:30', '합성 12:50'])

    def test_untimed_entries_keep_their_places(self):
        self.add(1)
        self.add(2, '13:30')
        self.add(3, '09:00')
        self.assertEqual(self.titles(), ['합성 1', '합성 09:00', '합성 13:30'])

    def test_changing_a_time_reorders_the_day(self):
        first = self.add(1, '09:00')
        self.add(2, '11:00')
        trip = self.client.get(f'/api/v1/trips/{self.tid}/').json()
        response = self.client.patch(f'/api/v1/trips/{self.tid}/itineraries/{first["id"]}/',
                                     {'local_start_time': '15:00', 'local_end_time': '16:00',
                                      'expected_plan_version': trip['plan_version']}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['sort_order'], 2)
        self.assertEqual(self.titles(), ['합성 11:00', '합성 09:00'])
