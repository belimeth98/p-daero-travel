import unittest
from decimal import Decimal
from pydantic import ValidationError
from common.dto import *
T='2026-12-11T09:00:00+09:00'
L=dict(name='합성 테스트 장소',location_type='PLACE',provider='MANUAL')
class TestDTO(unittest.TestCase):
    def test_zero_and_null(self):
        self.assertIsNone(CostDTO(cost_type='FARE').amount)
        c=CostDTO(cost_type='TOLL',amount=0,currency_code='KRW',amount_status='PROVIDED')
        self.assertEqual(c.model_dump(mode='json')['amount'],'0')
    def test_negative(self):
        with self.assertRaises(ValidationError): CostDTO(cost_type='FARE',amount=-1)
    def test_unknown_amount(self):
        with self.assertRaises(ValidationError): CostDTO(cost_type='FARE',amount=0,currency_code='KRW')
    def test_coordinate(self):
        with self.assertRaises(ValidationError): CoordinateDTO(latitude=91,longitude=0)
    def test_schedule(self):
        s=ScheduleDTO(departure_location=L,arrival_location=L,departure_at=T,arrival_at='2026-12-11T01:00:00+00:00')
        self.assertEqual(s.arrival_at.hour,1)
        with self.assertRaises(ValidationError): ScheduleDTO(departure_location=L,arrival_location=L,departure_at=T,arrival_at='2026-12-10T23:00:00+00:00')
    def test_naive(self):
        with self.assertRaises(ValidationError): RouteQueryDTO(origin=L,destination=L,departure_at='2026-12-11T09:00:00')
    def test_result(self):
        r=ApiResultDTO[list[PlaceDTO]](ok=True,provider='TEST',data=[],fetched_at=T)
        self.assertEqual(r.data,[])
        with self.assertRaises(ValidationError): ApiResultDTO[list[PlaceDTO]](ok=False,provider='TEST',data=[],fetched_at=T)
    def test_option_roundtrip(self):
        o=TransportOptionDTO(option_id='test',provider='TEST',mode='BUS',requested_mode='BUS',transport_service_type='INTERCITY_BUS',origin=L,destination=L,fetched_at=T)
        self.assertEqual(TransportOptionDTO.model_validate_json(o.model_dump_json()),o)
    def test_mode_mismatch(self):
        with self.assertRaises(ValidationError): TransportOptionDTO(option_id='test',provider='TEST',mode='CAR',requested_mode='CAR',transport_service_type='CITY_BUS',origin=L,destination=L,fetched_at=T)
    def test_walk_only(self):
        with self.assertRaises(ValidationError): TransportOptionDTO(option_id='test',provider='TEST',mode='WALK',requested_mode='TRANSIT',origin=L,destination=L,fetched_at=T)
    def test_sequence(self):
        with self.assertRaises(ValidationError): TransportOptionDTO(option_id='test',provider='TEST',mode='WALK',requested_mode='WALK',origin=L,destination=L,fetched_at=T,legs=[dict(sequence=1,mode='WALK',origin=L,destination=L)])
    def test_fuel(self):
        self.assertEqual(FuelEstimateDTO().efficiency_km_per_l,Decimal('12'))
        with self.assertRaises(ValidationError): FuelEstimateDTO(efficiency_km_per_l=0)
    def test_rate(self):
        with self.assertRaises(ValidationError): ExchangeRateDTO(provider='MANUAL',from_currency='KRW',to_currency='KRW',rate=2,fetched_at=T)
    def test_budget(self):
        with self.assertRaises(ValidationError): RouteQueryDTO(origin=L,destination=L,budget_is_hard_limit=True)
if __name__=='__main__': unittest.main()
