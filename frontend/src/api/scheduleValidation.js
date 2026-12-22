export const conflictLabels = {
  TIME_OVERLAP: '시간 겹침',
  TRAVEL_TIME_INFEASIBLE: '이동시간 부족',
}
export const scheduleWarningLabels = {
  TIME_UNVERIFIED: '시각 미정',
  OPENING_HOURS_UNVERIFIED: '영업시간 미확인',
  TRAVEL_TIME_UNVERIFIED: '일부 구간의 이동시간 미확인',
  TRAVEL_TIME_LOOKUP_FAILED: '교통편 조회 실패 · 다시 조회해 주세요.',
}
export function travelValidationMessage(row) {
  if (row.status === 'FEASIBLE') return '조회 기준 이동 가능'
  if (row.status === 'LOOKUP_FAILED') return '교통편 조회 실패 · 잠시 후 다시 확인해 주세요.'
  if (row.status === 'NOT_REQUIRED') return '지난 구간 · 검사 제외'
  if (row.status === 'INFEASIBLE') return row.reason === 'MISSED_DEPARTURE'
    ? '선택한 교통편의 출발 시각을 놓쳐요.' : '다음 일정까지 이동할 시간이 부족해요.'
  if (row.reason === 'ACCESS_TIME_UNVERIFIED') return '시간표 구간 확인 · 역·터미널까지의 이동시간은 별도 확인해 주세요.'
  if (row.reason === 'TIME_MISSING') return '이동시간 미확인 · 일정 시각을 정해 주세요.'
  if (row.reason === 'LOCATION_UNVERIFIED') return '이동시간 미확인 · 교통편에서 정확한 장소를 선택해 주세요.'
  if (row.reason === 'ROUTE_RESELECTION_REQUIRED') return '이동시간 미확인 · 교통편을 다시 선택해 주세요.'
  return '이동시간 미확인 · 교통편에서 이동시간을 확인해 주세요.'
}
