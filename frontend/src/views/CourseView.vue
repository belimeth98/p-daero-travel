<script setup>
import TripBreadcrumb from '../components/TripBreadcrumb.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, initializeCsrf } from '../api/client'
import { issue } from '../api/community'
import { communityQuery } from '../api/communityRoute'
import { useAuthStore } from '../stores/auth'
import ApiNotice from '../components/ApiNotice.vue'
import AppIcon from '../components/AppIcon.vue'
import MemberAvatar from '../components/MemberAvatar.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const sharing = computed(() => route.name === 'course-share')
const course = ref(null)
const selected = ref([])
const title = ref('')
const body = ref('')
const date = ref('')
const party = ref(1)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const problem = ref('')
const review = ref(false)
let key
let generation = 0
const own = computed(() => !sharing.value && !!auth.account && course.value?.author_id === auth.account.id)
const visible = computed(() => course.value?.items.filter(row =>
  !sharing.value || !review.value || selected.value.includes(row.itinerary_id)) || [])

async function load() {
  const current = ++generation
  loading.value = true
  course.value = null
  review.value = false
  error.value = problem.value = title.value = body.value = date.value = ''
  party.value = 1
  key = null
  const id = route.params.id
  try {
    const { data } = await api.get(sharing.value ? 'trips/' + id + '/course-preview/' : 'courses/' + id + '/')
    if (current !== generation) return
    course.value = data
    if (sharing.value) selected.value = data.items.map(row => row.itinerary_id)
    else title.value = data.title.slice(0, 150)
  } catch (e) {
    if (current === generation) error.value = issue(e)
  } finally {
    if (current === generation) loading.value = false
  }
}
watch(() => route.path, load, { immediate: true })
watch([title, date, party], () => { key = null })

async function submit() {
  if (saving.value || own.value || course.value?.can_copy === false) return
  if (sharing.value && !review.value) {
    review.value = true
    return
  }
  const current = generation
  const share = sharing.value
  const id = route.params.id
  saving.value = true
  problem.value = ''
  try {
    const payload = share ? {
      trip_id: Number(id), title: title.value.trim(), body: body.value.trim(),
      visibility: 'PUBLIC', expected_plan_version: course.value.plan_version, itinerary_ids: selected.value,
    } : {
      title: title.value.trim(), start_date: date.value || null, party_size: party.value,
      copy_request_key: key ||= crypto.randomUUID(),
    }
    await initializeCsrf()
    if (current !== generation) return
    const { data } = await api.post(share ? 'courses/' : 'courses/' + id + '/copies/', payload)
    if (current === generation) await router.replace((share ? '/courses/' : '/trips/') + data.id)
  } catch (e) {
    if (current === generation) problem.value = e.response?.status === 409
      ? '내용이 변경됐어요. 새로고침 후 다시 확인해 주세요.' : issue(e)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <section class="shell py-4 course">
    <TripBreadcrumb v-if="sharing" :trip-id="route.params.id" current="코스 공유" />
    <RouterLink v-else class="text-link" :to="sharing ? '/trips/' + route.params.id : { path: '/courses', query: communityQuery(route.query, true) }">
      ← {{ sharing ? '여행 상세' : '공유 코스 목록' }}
    </RouterLink>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <form v-if="course" class="mt-4" @submit.prevent="submit">
      <header class="page-heading">
        <div>
          <h1>{{ sharing ? (review ? '공개 미리보기' : '여행 코스 공유') : course.title }}</h1>
          <p v-if="sharing">방문과 활동만 공유해요. 메모, 예약, 항공편과 방문 상태는 제외돼요.</p>
          <p v-else><MemberAvatar :src="course.author_avatar_url" :size="32" class="me-2 align-middle" /><RouterLink :to="'/users/' + course.author_id">{{ course.author_nickname }}</RouterLink> 님의 여행 코스</p>
        </div>
        <span class="status-tag">{{ course.duration_days }}일 · {{ sharing ? selected.length : visible.length }}개 일정</span>
      </header>
      <div class="course-grid">
        <article class="panel">
          <template v-if="sharing && !review">
            <h2 class="h4">공개할 일정 선택</h2>
            <p>연결된 관광지가 없으면 일정 이름 대신 활동 유형만 공개돼요.</p>
          </template>
          <template v-else>
            <h2 v-if="sharing" class="h4">{{ title }}</h2>
            <p class="description">{{ sharing ? body : course.body }}</p>
            <RouterLink v-if="course.source_course_id" :to="'/courses/' + course.source_course_id">원본 코스 보기</RouterLink>
          </template>
          <p v-if="!visible.length" class="notice-panel">공유할 방문·활동 일정이 없어요. 여행 상세에서 일정을 먼저 추가해 주세요.</p>
          <template v-for="(row, index) in visible" :key="row.day_index + '-' + row.sort_order">
            <h3 v-if="row.day_index !== visible[index-1]?.day_index" class="h5 day">{{ row.day_index }}일차</h3>
            <div class="stop">
              <input v-if="sharing && !review" v-model="selected" class="form-check-input" type="checkbox"
                :value="row.itinerary_id" :aria-label="row.title + ' 공개'">
              <AppIcon v-else name="pin" />
              <div>
                <RouterLink v-if="!sharing && row.destination_id" :to="'/destinations/' + row.destination_id">{{ row.title }}</RouterLink>
                <strong v-else>{{ row.title }}</strong>
                <small class="d-block text-secondary">{{ row.city_name }} · {{ row.timezone }}</small>
              </div>
              <span class="ms-auto">{{ row.local_start_time?.slice(0,5) || '시간 미정' }}
                <template v-if="row.end_day_index !== row.day_index"> ~ {{ row.end_day_index }}일차</template>
                {{ row.local_end_time ? ' – ' + row.local_end_time.slice(0,5) : '' }}
              </span>
            </div>
          </template>
        </article>
        <aside class="panel d-grid gap-3">
          <RouterLink v-if="!sharing" :to="'/community/' + course.post_id">게시글과 댓글 보기 →</RouterLink>
          <p v-if="own" class="mb-0">내가 공유한 코스예요.</p>
          <template v-else>
            <h2 class="h4 mb-0">{{ sharing ? (review ? '공개 전 확인' : '코스 소개') : '내 여행으로 가져오기' }}</h2>
            <template v-if="sharing && review">
              <p>선택한 일정과 소개가 커뮤니티에 공개돼요. 개인정보가 없는지 확인해 주세요.</p>
              <button type="button" class="btn btn-outline-secondary" :disabled="saving" @click="review = false">다시 수정</button>
            </template>
            <p v-else-if="course.can_copy === false" class="notice-panel">현재 이용할 수 없는 도시나 관광지가 있어 이 코스를 가져올 수 없어요.</p>
            <template v-else-if="sharing || auth.account">
              <label>{{ sharing ? '공개 제목' : '새 여행 이름' }}
                <input v-model="title" class="form-control mt-1" required maxlength="150">
              </label>
              <label v-if="sharing">코스 설명
                <textarea v-model="body" rows="5" class="form-control mt-1" maxlength="5000" required></textarea>
              </label>
              <template v-else>
                <label>출발일 (선택)<input v-model="date" class="form-control mt-1" type="date"></label>
                <label>인원<input v-model.number="party" class="form-control mt-1" type="number" min="1" required></label>
                <p class="small mb-0">내 여행에 독립된 초안으로 저장해요. 출발지와 교통수단은 여행 수정에서 설정하세요.</p>
              </template>
            </template>
            <p v-if="problem" role="alert" class="notice-panel">{{ problem }}</p>
            <RouterLink v-if="!sharing && course.can_copy !== false && !auth.account" class="btn btn-primary" :to="{ name:'login', query:{next: route.path} }">로그인하고 가져오기</RouterLink>
            <button v-else-if="course.can_copy !== false" class="btn btn-primary" :disabled="saving || !title.trim() || (sharing && (!selected.length || !body.trim()))">
              {{ saving ? '저장 중…' : sharing ? (review ? '커뮤니티에 공개' : '공개 미리보기') : '내 여행에 저장' }}
            </button>
          </template>
        </aside>
      </div>
    </form>
  </section>
</template>
<style scoped>
.course { max-width: 1120px; overflow-wrap: anywhere }
.course-grid { display:grid; grid-template-columns:minmax(0, 1fr) 340px; align-items:start; gap:24px }
.description { white-space: pre-wrap; line-height:1.8 }
.day { background: var(--accent); border-radius:10px; padding:12px 16px; margin:24px 0 0 }
.stop { display:flex; align-items:center; gap:14px; padding:18px 10px; border-bottom:1px solid var(--line); flex-wrap:wrap }
@media(max-width:800px){ .course-grid { grid-template-columns:minmax(0,1fr) } }
</style>
