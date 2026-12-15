<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { boards, issue, post, write } from '../api/community'
import { api } from '../api/client'
import { communityQuery } from '../api/communityRoute'
import { useAuthStore } from '../stores/auth'
import ApiNotice from '../components/ApiNotice.vue'
const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const id = computed(() => route.params.id)
const isCourse = ref(false)
const originalPlace = ref(null)
const emptyDraft = () => ({
  board_type: 'REVIEW',
  title: '',
  body: '',
  visibility: 'PUBLIC',
  destination_id: null,
})
const draft = reactive(emptyDraft())
const loading = ref(true),
  error = ref(''),
  problem = ref(''),
  saving = ref(false)
const keyword = ref(''),
  choices = ref([]),
  selectedName = ref(''),
  searchStatus = ref('')
let lookup = 0
let version = 0
function selectPlace(place) {
  draft.destination_id = place.id
  selectedName.value = place.name
}
async function load() {
  const request = ++version
  lookup++
  Object.assign(draft, emptyDraft())
  isCourse.value = false
  originalPlace.value = null
  choices.value = []
  keyword.value = selectedName.value = searchStatus.value = problem.value = ''
  loading.value = true
  error.value = ''
  try {
    await auth.restoreSession()
    if (request !== version) return
    if (!auth.account)
      return router.replace({ name: 'login', query: { next: route.path } })
    if (id.value) {
      const { data } = await post(id.value)
      if (request !== version) return
      if (!data.is_author) {
        error.value = '작성자만 글을 수정할 수 있어요.'
        return
      }
      isCourse.value = Boolean(data.course_id)
      originalPlace.value = data.destination_id
      for (const field of Object.keys(draft)) draft[field] = data[field]
    }
  } catch (e) {
    if (request === version) error.value = issue(e)
  } finally {
    if (request === version) loading.value = false
  }
}
watch(id, load, { immediate: true })
async function findPlace() {
  const version = ++lookup
  choices.value = []
  searchStatus.value = '검색 중…'
  try {
    const { data } = await api.get('destinations/', {
      params: { search: keyword.value.trim(), page_size: 8 },
    })
    if (version !== lookup) return
    choices.value = data.results
    searchStatus.value = data.count ? '' : '일치하는 관광지가 없어요.'
  } catch (e) {
    if (version === lookup) searchStatus.value = issue(e)
  }
}
async function submit() {
  if (saving.value) return
  const request = version
  saving.value = true
  problem.value = ''
  try {
    const payload = {
      ...draft,
      destination_id:
        draft.board_type === 'REVIEW' ? draft.destination_id : null,
    }
    // A hidden, unavailable link must survive unrelated edits.
    if (id.value && draft.board_type === 'REVIEW' && payload.destination_id === originalPlace.value) {
      delete payload.destination_id
    }
    const { data } = await write(
      id.value ? 'patch' : 'post',
      id.value ? id.value + '/' : '',
      payload,
    )
    if (request === version) await router.replace({ path: '/community/' + data.id, query: communityQuery(route.query) })
  } catch (e) {
    if (request === version) problem.value = issue(e)
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <section class="shell py-5 editor">
    <header class="page-heading">
      <h1>{{ id ? '게시글 수정' : '새 글 쓰기' }}</h1>
    </header>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <form
      v-if="!loading && !error && auth.account"
      class="panel d-grid gap-4"
      @submit.prevent="submit"
    >
      <div class="row g-3">
        <label class="col-sm-6"
          >게시판<select v-model="draft.board_type" :disabled="isCourse" class="form-select mt-2">
            <option v-for="(name, code) in boards" :key="code" :value="code">
              {{ name }}
            </option>
          </select></label
        >
        <label class="col-sm-6"
          >공개 범위<select v-model="draft.visibility" class="form-select mt-2">
            <option value="PUBLIC">전체 공개</option>
            <option value="PRIVATE">나만 보기</option>
          </select></label
        >
      </div>
      <label
        >제목<input
          v-model.trim="draft.title"
          class="form-control mt-2"
          required
          maxlength="200"
          placeholder="여행 이야기의 제목을 입력하세요"
      /></label>
      <div v-if="draft.board_type === 'REVIEW' && !isCourse">
        <label for="place-keyword">관광지 연결 (선택)</label>
        <div v-if="draft.destination_id" class="mt-2">
          {{ selectedName || '연결된 관광지' }}
          <button
            type="button"
            class="btn btn-outline-secondary btn-sm"
            @click="draft.destination_id = null"
          >
            연결 해제
          </button>
        </div>
        <template v-else
          ><div class="input-group mt-2">
            <input
              id="place-keyword"
              v-model="keyword"
              class="form-control"
              placeholder="관광지 이름 또는 주소"
              maxlength="200"
              @keydown.enter.prevent="findPlace"
            /><button
              type="button"
              class="btn btn-secondary"
              @click="findPlace"
            >
              관광지 찾기
            </button>
          </div>
          <span role="status">{{ searchStatus }}</span>
          <button
            v-for="place in choices"
            :key="place.id"
            type="button"
            class="btn btn-outline-secondary mt-2 me-2"
            @click="selectPlace(place)"
          >
            {{ place.name }} · {{ place.city_name }}
          </button></template
        >
      </div>
      <label
        >내용<textarea
          v-model="draft.body"
          class="form-control mt-2"
          required
          rows="10"
          placeholder="여행에서 경험한 이야기를 들려주세요."
        ></textarea>
      </label>
      <p v-if="draft.visibility === 'PUBLIC'" class="text-secondary m-0">
        공개하기 전에 연락처나 예약 번호 등 개인정보가 없는지 확인해 주세요.
      </p>
      <p v-if="problem" class="notice-panel" role="alert">{{ problem }}</p>
      <div class="d-flex justify-content-end gap-2">
        <RouterLink
          class="btn btn-outline-secondary"
          :to="{ path: id ? '/community/' + id : '/community', query: communityQuery(route.query) }"
          >취소</RouterLink
        ><button
          class="btn btn-primary"
          :disabled="saving || !draft.title.trim() || !draft.body.trim()"
        >
          {{ saving ? '저장 중…' : id ? '수정 완료' : '등록하기' }}
        </button>
      </div>
    </form>
  </section>
</template>
<style scoped>
.editor {
  max-width: 900px;
}
.editor label {
  font-weight: 600;
}
</style>
