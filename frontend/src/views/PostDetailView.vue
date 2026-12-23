<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { communityQuery } from '../api/communityRoute'
import {
  boards,
  comments,
  dateLabel,
  issue,
  post,
  write,
} from '../api/community'
import { useAuthStore } from '../stores/auth'
import ApiNotice from '../components/ApiNotice.vue'
import AppIcon from '../components/AppIcon.vue'
import PostCarousel from '../components/PostCarousel.vue'
import MemberAvatar from '../components/MemberAvatar.vue'
import { confirmAction } from '../api/confirm'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const id = computed(() => route.params.id)
const backToList = computed(() => ({ path: '/community', query: communityQuery(route.query) }))
const item = ref(null)
const list = ref(null)
const page = ref(1)
const loading = ref(false)
const error = ref('')
const problem = ref('')
const busy = ref(false)
const draft = ref('')
const editing = ref(null)
const revision = ref('')
let version = 0

async function loadComments(target, ticket = version) {
  const result = await comments(id.value, target)
  if (ticket !== version) return
  list.value = result.data
  page.value = target
  editing.value = null
}

async function load() {
  const ticket = ++version
  loading.value = true
  error.value = problem.value = draft.value = ''
  item.value = list.value = editing.value = null
  try {
    const { data } = await post(id.value)
    if (ticket !== version) return
    item.value = data
    if (data.visibility === 'PUBLIC') await loadComments(1, ticket)
  } catch (e) {
    if (ticket === version) error.value = issue(e)
  } finally {
    if (ticket === version) loading.value = false
  }
}
watch(id, load, { immediate: true })

async function action(operation) {
  if (busy.value) return
  busy.value = true
  problem.value = ''
  const ticket = version
  try {
    await operation(ticket)
  } catch (e) {
    if (ticket === version) problem.value = issue(e)
  } finally {
    busy.value = false
  }
}

function like() {
  const current = item.value
  action(async (ticket) => {
    const result = await write(current.liked ? 'delete' : 'put', current.id + '/like/')
    if (ticket !== version) return
    if (current.liked) {
      current.liked = false
      current.like_count = Math.max(0, current.like_count - 1)
    } else Object.assign(current, result.data)
  })
}

async function removePost() {
  if (!(await confirmAction('게시글과 댓글을 모두 삭제할까요?'))) return
  action(async (ticket) => {
    await write('delete', id.value + '/')
    if (ticket === version) await router.replace(backToList.value)
  })
}

async function changeComment(method, comment) {
  if (method === 'delete' && !(await confirmAction('이 댓글을 삭제할까요?'))) return
  const path = id.value + '/comments/' + (comment ? comment.id + '/' : '')
  const body = method === 'patch' ? revision.value.trim() : draft.value.trim()
  action(async (ticket) => {
    const result = await write(
      method,
      path,
      method === 'delete' ? undefined : { body },
    )
    if (ticket !== version) return
    if (method === 'patch') {
      Object.assign(comment, result.data)
      editing.value = null
      return
    }
    let target = page.value
    if (method === 'post') {
      draft.value = ''
      target = Math.ceil((list.value.count + 1) / 20)
    } else if (list.value.results.length === 1 && page.value > 1) target--
    await loadComments(target, ticket)
  })
}
function startEditing(comment) {
  editing.value = comment.id
  revision.value = comment.body
}
</script>

<template>
  <section class="shell py-5 discussion">
    <RouterLink :to="backToList" class="text-link">← 커뮤니티 목록</RouterLink>
    <header v-if="loading || error" class="page-heading mt-4"><h1>게시글 상세</h1></header>
    <ApiNotice :loading="loading" :error="error" @retry="load" />
    <template v-if="item && !loading && !error">
      <article class="panel mt-4">
        <div class="d-flex gap-2 align-items-center flex-wrap">
          <span class="status-tag">{{ boards[item.board_type] }}</span>
          <span v-if="item.visibility === 'PRIVATE'"
            ><AppIcon name="lock" :size="16" /> 나만 보기</span
          >
          <div v-if="item.is_author" class="ms-auto d-flex gap-2">
            <RouterLink
              :to="{ path: '/community/' + item.id + '/edit', query: backToList.query }"
              class="btn btn-outline-secondary btn-sm"
              >글 수정</RouterLink
            >
            <button
              class="btn btn-outline-secondary btn-sm"
              :disabled="busy"
              @click="removePost"
            >
              글 삭제
            </button>
          </div>
        </div>
        <header class="mt-4">
          <h1>{{ item.title }}</h1>
          <p class="text-secondary">
            <MemberAvatar :src="item.author_avatar_url" :size="32" class="me-2 align-middle" /><RouterLink class="fw-bold" :to="'/users/' + item.author_id">{{ item.author_nickname }}</RouterLink>
            · {{ dateLabel(item.created_at) }}
          </p>
        </header>
        <hr />
        <PostCarousel v-if="item.images.length" :key="item.id" :images="item.images" :title="item.title" />
        <p class="post-body">{{ item.body }}</p>
        <div v-if="item.visibility === 'PUBLIC'" class="mb-3">
          <span v-if="item.is_author" class="text-secondary">
            <AppIcon name="heart" :size="18" /> 좋아요 {{ item.like_count }}
            <small class="ms-2">내 글에는 좋아요를 누를 수 없어요.</small>
          </span>
          <button v-else-if="auth.account" class="btn" :class="item.liked ? 'btn-accent' : 'btn-outline-secondary'"
            :disabled="busy" :aria-pressed="item.liked" @click="like">
            <AppIcon name="heart" :size="19" />{{ item.liked ? '좋아요 취소' : '좋아요' }} {{ item.like_count }}
          </button>
          <RouterLink v-else :to="{name:'login',query:{next:route.path}}" class="text-link">
            <AppIcon name="heart" :size="18" /> 좋아요 {{ item.like_count }} · 로그인하고 좋아요 누르기
          </RouterLink>
        </div>
        <RouterLink v-if="item.course_id && item.visibility === 'PUBLIC'" class="btn btn-accent"
          :to="'/courses/' + item.course_id"><AppIcon name="route" />{{ item.is_author ? '코스 보기' : '코스 보기 · 내 여행으로 가져오기' }}</RouterLink>
        <RouterLink
          v-if="item.destination_id"
          class="btn btn-accent"
          :to="'/destinations/' + item.destination_id"
          ><AppIcon name="pin" />관광지 보기</RouterLink
        >
      </article>
      <p v-if="problem" role="alert" class="notice-panel mt-3">{{ problem }}</p>
      <section v-if="list" class="panel mt-4">
        <h2 class="h4">댓글 {{ list.count }}개</h2>
        <form
          v-if="auth.account"
          class="d-grid gap-2 my-3"
          @submit.prevent="changeComment('post')"
        >
          <textarea
            v-model="draft"
            aria-label="댓글 내용"
            placeholder="여행 이야기에 댓글을 남겨 보세요."
            rows="3"
            class="form-control"
            required
          ></textarea>
          <button
            class="btn btn-primary justify-self-end"
            :disabled="busy || !draft.trim()"
          >
            댓글 등록
          </button>
        </form>
        <RouterLink
          v-else
          class="text-link"
          :to="{ name: 'login', query: { next: route.path } }"
          >로그인하고 댓글 쓰기</RouterLink
        >
        <article
          v-for="comment in list.results"
          :key="comment.id"
          class="reply"
        >
          <header class="d-flex gap-2 align-items-center flex-wrap">
            <MemberAvatar :src="comment.author_avatar_url" :size="28" /><RouterLink class="fw-bold" :to="'/users/' + comment.author_id">{{ comment.author_nickname }}</RouterLink><small
              class="text-secondary"
              >{{ dateLabel(comment.created_at) }}</small
            >
            <div
              v-if="comment.is_author && editing !== comment.id"
              class="ms-auto d-flex gap-2"
            >
              <button
                class="btn btn-outline-secondary btn-sm"
                :disabled="busy"
                @click="startEditing(comment)"
              >
                댓글 수정
              </button>
              <button
                class="btn btn-outline-secondary btn-sm"
                :disabled="busy"
                @click="changeComment('delete', comment)"
              >
                댓글 삭제
              </button>
            </div>
          </header>
          <form
            v-if="editing === comment.id"
            class="mt-3"
            @submit.prevent="changeComment('patch', comment)"
          >
            <textarea
              v-model="revision"
              aria-label="댓글 수정 내용"
              class="form-control"
              required
            ></textarea>
            <div class="d-flex gap-2 mt-2 justify-content-end">
              <button
                type="button"
                class="btn btn-outline-secondary btn-sm"
                @click="editing = null"
              >
                취소</button
              ><button
                class="btn btn-primary btn-sm"
                :disabled="busy || !revision.trim()"
              >
                수정 완료
              </button>
            </div>
          </form>
          <p v-else class="mt-2 mb-0">{{ comment.body }}</p>
        </article>
        <nav
          v-if="list.previous || list.next"
          class="d-flex gap-3 mt-4 align-items-center justify-content-center"
          aria-label="댓글 페이지"
        >
          <button
            class="btn btn-outline-secondary"
            :disabled="busy || !list.previous"
            @click="action(() => loadComments(page - 1))"
          >
            이전</button
          >{{ page }}
          <button
            class="btn btn-outline-secondary"
            :disabled="busy || !list.next"
            @click="action(() => loadComments(page + 1))"
          >
            다음
          </button>
        </nav>
      </section>
      <p v-else class="notice-panel mt-3">
        비공개 글에는 댓글을 남길 수 없어요.
      </p>
    </template>
  </section>
</template>
<style scoped>
.discussion {
  max-width: 950px;
  overflow-wrap: anywhere;
}
.discussion h1 {
  font-size: clamp(26px, 4vw, 36px);
}
.post-body,
.reply p {
  white-space: pre-wrap;
  line-height: 1.85;
}
.post-body {
  min-height: 130px;
  padding-block: 14px;
}
.reply {
  border-top: 1px solid var(--line);
  padding: 20px 0 4px;
  margin-top: 18px;
}
.justify-self-end {
  justify-self: end;
}
</style>
