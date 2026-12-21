export function isAddressSelected(place) {
  return typeof place.searchText === 'string' && !!place.selectedText
    && place.searchText.trim() === place.selectedText
    && typeof place.name === 'string' && !!place.name.trim()
    && Number.isFinite(place.latitude) && Math.abs(place.latitude) <= 90
    && Number.isFinite(place.longitude) && Math.abs(place.longitude) <= 180
}

export function editAddress(place, searchText) {
  return { ...place, searchText, selectedText: '', name: '', addressName: '', address: '', latitude: '', longitude: '',
    externalId: '', tagoProvider: '', timetableMode: '', stationAddress: '' }
}

export function selectAddress(place, result) {
  const { latitude, longitude } = result.coordinate ?? {}
  if (!result.name || !Number.isFinite(latitude) || Math.abs(latitude) > 90
    || !Number.isFinite(longitude) || Math.abs(longitude) > 180) {
    throw new Error('선택한 주소의 위치를 확인하지 못했어요. 다시 검색해 주세요.')
  }
  const address = result.address || result.name
  return { ...place, name: result.name, addressName: result.name, address, latitude, longitude, externalId: '',
    tagoProvider: '', timetableMode: '', stationAddress: '',
    searchText: address, selectedText: address }
}

export function selectTimetableStop(place, stop, mode) {
  const allowed = { RAIL: ['TAGO_TRAIN'], BUS: ['TAGO_EXPRESS_BUS', 'TAGO_INTERCITY_BUS'], FLIGHT: ['TAGO_DOMESTIC_FLIGHT'] }
  if (!isAddressSelected(place) || !allowed[mode]?.includes(stop.service_provider)
    || typeof stop.name !== 'string' || !stop.name.trim() || !/^[A-Za-z0-9_-]{1,50}$/.test(stop.external_id)) {
    throw new Error('주소와 연결할 역·터미널·공항을 다시 선택해 주세요.')
  }
  return { ...place, name: stop.name, externalId: stop.external_id, tagoProvider: stop.service_provider,
    timetableMode: mode, stationAddress: stop.address || '' }
}
