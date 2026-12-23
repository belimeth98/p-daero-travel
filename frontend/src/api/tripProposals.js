import { api } from './client.js'
import { tripError, writeTrip } from './trips.js'
import { allRows } from './viewHelpers.js'

const collection = (id) => `trips/${id}/ai-proposals/`

export const proposalTypes = {
  GENERATE: '일정 생성', REPLAN: '일정 재계획', PERSONALIZE: '가져온 코스 개인화',
}
export const proposalStatuses = {
  VALIDATED: '승인 대기', REJECTED: '승인 가능한 후보 없음', EXPIRED: '만료', APPROVED: '반영 완료', CANCELLED: '취소됨',
}
export const proposalMessages = {
  INSUFFICIENT_AIRPORT_BUFFER: '공항 이동·수속 여유 시간이 부족해요. 관광 시간이나 공항 여유 시간 설정을 바꿔 주세요.',
  OUTSIDE_FLIGHT_STAY: '항공편의 현지 도착 전이나 출발 후에는 관광할 수 없어요. 일차와 시간을 바꿔 주세요.',
  FLIGHT_TIME_REQUIRED: '항공편이 있는 날은 관광 시작·종료 시각을 정해 주세요.',
  UNVERIFIED_PLACE: 'AI 제안 장소의 위치와 운영 여부는 지도 등에서 직접 확인해 주세요.',
  REQUIRED_MANUAL_PLACE_MISSING: '선택한 AI 장소 후보가 일정에서 빠져 있어요.',
  CHAT_SCHEDULE_UNAVAILABLE: '남은 여행 기간에 장소를 배치할 수 없어요. 날짜나 기존 일정을 확인해 주세요.',
  CHAT_NO_NEW_PLACES: '더 추가할 상담 장소가 없어요. 저장된 일정과 제외한 추천을 확인해 주세요.',
  BEFORE_ALLOWED_TIME: '이미 지난 시각 또는 조정 가능한 시작 시각 이전의 일정이에요.',
  PACE_LIMIT_EXCEEDED: '선택한 여행 속도에 비해 하루에 추가되는 장소가 많아요.',
  UNKNOWN_REFERENCE: '참조한 장소나 일정을 확인할 수 없어요.',
  ITINERARY_PROTECTED: '보호된 일정 또는 수정할 수 없는 일정이 포함됐어요.',
  ITINERARY_HAS_RECORDS: '방문 또는 이전 기록이 있는 일정은 삭제할 수 없어요.',
  DAY_OUTSIDE_REQUEST: '변경할 일차가 요청 범위를 벗어났어요.',
  DESTINATION_UNAVAILABLE: '현재 이용할 수 없는 관광지가 포함됐어요.',
  INVALID_ITINERARY_TIME_OR_LOCATION: '시간 또는 장소가 일정 조건에 맞지 않아요.',
  NO_CHANGE: '기존 일정과 같은 변경이 포함됐어요.',
  DUPLICATE_SLOT: '같은 일차의 일정 순서가 겹쳐요.',
  REQUIRED_DESTINATION_MISSING: '필수 방문지가 빠져 있어요.',
  TIME_OVERLAP: '다른 일정과 시간이 겹쳐요.',
  TIME_UNVERIFIED: '시간이 정해지지 않은 일정이 있어요.',
  OPENING_HOURS_UNVERIFIED: '관광지 운영 시간을 확인하지 못했어요.',
  TRAVEL_TIME_INFEASIBLE: '다음 일정까지 이동할 시간이 부족해요.',
  TRAVEL_TIME_LOOKUP_FAILED: '교통편 조회에 실패했어요. 다시 확인해 주세요.',
  TRAVEL_TIME_UNVERIFIED: '일부 구간의 이동 시간을 확인하지 못했어요.',
  DAY_HINT_NOT_MET: '요청한 일차에 배치되지 않은 장소가 있어요.',
  BREAKFAST_NOT_INCLUDED: '아침 식사 장소를 넣지 못한 날이 있어요. 필요하면 직접 추가해 주세요.',
  LUNCH_NOT_INCLUDED: '점심 식사 장소를 넣지 못한 날이 있어요. 필요하면 직접 추가해 주세요.',
  DINNER_NOT_INCLUDED: '저녁 식사 장소를 넣지 못한 날이 있어요. 필요하면 직접 추가해 주세요.',
  EARLY_END_NOT_MET: '일찍 마무리하기로 한 날에 마무리 시각을 넘기는 일정이 있어요. 시간을 고치거나 일정을 빼 주세요.',
  FAR_APART_SAME_DAY: '하루에 서로 멀리 떨어진 장소가 함께 있어요. 이동 시간을 확인해 주세요.',
  TOTAL_COST_UNVERIFIED: '전체 비용을 확인할 수 없어 확인된 부분합만 표시해요.',
}

export function listTripProposals(id, signal) {
  return allRows(collection(id), { signal })
}

export async function getReplanHistory(id, page, signal) {
  const { data } = await api.get(`trips/${id}/replan-history/`, { params: { page }, signal })
  return data
}

export async function getTripProposal(id, proposalId, signal) {
  const { data } = await api.get(`${collection(id)}${proposalId}/`, { signal })
  return data
}

export async function generateTripProposal(id, version, data) {
  const response = await writeTrip('post', collection(id), { version, data })
  return response.data
}

export async function approveTripProposal(id, proposalId, version, key, edits = []) {
  const { data } = await writeTrip('post', `${collection(id)}${proposalId}/approval/`, {
    version, data: { selected_key: key, ...(edits.length ? { edits } : {}) },
  })
  return data
}

export async function cancelTripProposal(id, proposalId) {
  const { data } = await writeTrip('post', `${collection(id)}${proposalId}/cancellation/`, { data: {} })
  return data
}

export function effectiveProposalStatus(proposal, now = Date.now()) {
  if (['VALIDATED', 'REJECTED'].includes(proposal.status) && Date.parse(proposal.expires_at) <= now) return 'EXPIRED'
  return proposal.status
}

export function canApproveProposal(proposal, version, key, now = Date.now()) {
  return Boolean(proposal && effectiveProposalStatus(proposal, now) === 'VALIDATED'
    && proposal.base_plan_version === version && proposal.candidates.some((candidate) => candidate.key === key && candidate.selectable))
}

export function proposalError(error) {
  const { status, data } = error.response ?? {}
  const code = data?.error?.code
  if (status === 404) return '여행 또는 제안을 찾을 수 없거나 접근 권한이 없어요.'
  if (status === 403 && code === 'CSRF_FAILED') return '요청 인증이 만료됐어요. 잠시 후 다시 시도해 주세요.'
  if (code === 'SCHEDULE_VALIDATION_FAILED') return '일정 간 이동시간이 부족해요. 시간을 수정한 뒤 다시 확정해 주세요.'
  if (code === 'PROPOSAL_CONFLICT') return '제안 상태나 여행 조건이 바뀌었어요. 최신 상태를 확인해 주세요.'
  if (status === 504) return 'AI 일정 제안 요청 시간이 초과됐어요. 잠시 후 다시 시도해 주세요.'
  if ([429, 502, 503].includes(status)) return 'AI 일정 제안을 처리하지 못했어요. 잠시 후 다시 시도해 주세요.'
  return tripError(error)
}

export function scheduleSlot(day, start, end, order, endDay = day) {
  const days = day === endDay ? `${day}일차` : `${day}~${endDay}일차`
  const time = start && end ? `${start.slice(0, 5)}~${end.slice(0, 5)}` : '시간 미정'
  return `${days} · ${time} · ${order}번째`
}

// 운영 시간과 이동 시간은 어느 초안에나 확인되지 않아 같은 경고가 두 줄로 반복됐다. 한 줄로 합쳐 보여 준다.
export function proposalNotes(codes) {
  const unique = [...new Set(codes)]
  const merged = unique.includes('OPENING_HOURS_UNVERIFIED') && unique.includes('TRAVEL_TIME_UNVERIFIED')
  return unique.filter((code) => !(merged && code === 'TRAVEL_TIME_UNVERIFIED')).map((code) => (
    merged && code === 'OPENING_HOURS_UNVERIFIED'
      ? '관광지 운영 시간과 일부 구간의 이동 시간을 확인하지 못했어요. 가기 전에 직접 확인해 주세요.'
      : proposalMessages[code] ?? '일부 일정 조건을 확인하지 못했어요.'))
}
