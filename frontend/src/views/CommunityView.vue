<script setup>
import SceneBanner from '../components/scenes/SceneBanner.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { boards, dateLabel, issue, posts } from '../api/community'
import { api } from '../api/client'
import { communityQuery } from '../api/communityRoute'
import { useAuthStore } from '../stores/auth'
import AppIcon from '../components/AppIcon.vue'
import CommunitySidebar from '../components/CommunitySidebar.vue'
import ApiNotice from '../components/ApiNotice.vue'

const auth = useAuthStore()
const route = useRoute()
const courses = computed(() => route.name === 'courses')
const router = useRouter()
const filters = computed(() => communityQuery(route.query, courses.value))
const page = computed(() => Number(filters.value.page || 1))
const search = ref('')
const data = ref(null)
const loading = ref(false)
const error = ref('')
let request = 0
function filter(update) {
  const switchBoard = 'board_type' in update || 'mine' in update
  router.push({
    name: courses.value && !switchBoard ? 'courses' : 'community',
    query: { ...(switchBoard && courses.value ? {} : filters.value), page: undefined,
      ...(switchBoard ? { following: undefined, author_id: undefined } : {}), ...update },
  })
}
async function load() {
  const id = ++request
  loading.value = true
  error.value = ''
  data.value = null
  search.value = filters.value.search || ''
  try {
    const params = { ...filters.value, page: page.value, page_size: 10 }
    if (courses.value) {
      params.sort = params.ordering || 'recent'
      delete params.ordering
    }
    const result = courses.value ? await api.get('courses/', { params }) : await posts(params)
    if (id === request) data.value = result.data
  } catch (e) {
    if (id !== request) return
    if (e.response?.status === 404 && page.value > 1) {
      await router.replace({ path: route.path, query: { ...filters.value, page: undefined } })
    } else error.value = issue(e)
  } finally {
    if (id === request) loading.value = false
  }
}
watch(() => route.fullPath, load, { immediate: true })
</script>
<template>
  <div class="workspace shell">
    <CommunitySidebar />
    <section class="workspace-main">
      <header class="page-heading">
        <div>
          <h1>{{ courses ? '공유 코스' : '커뮤니티' }}</h1>
          <p>{{ courses ? '마음에 드는 코스를 내 여행에 담아 일정을 바꿔 보세요.' : '여행 후기와 자유로운 이야기를 나눠 보세요.' }}</p>
        </div>
        <RouterLink v-if="courses" to="/trips" class="btn btn-primary">내 여행에서 공유하기</RouterLink>
        <RouterLink v-else
          class="btn btn-primary"
          :to="
            auth.account
              ? { path: '/community/new', query: filters }
              : { name: 'login', query: { next: '/community/new', board_type: filters.board_type } }
          "
          ><AppIcon name="edit" />글쓰기</RouterLink
        >
        <SceneBanner variant="community" />
      </header>
      <form
        class="toolbar"
        role="search"
        @submit.prevent="filter({ search: search.trim() || undefined })"
      >
        <div class="input-group">
          <input
            v-model="search"
            class="form-control"
            aria-label="게시글 검색"
            :placeholder="courses ? '코스 제목, 내용, 도시 검색' : '제목 또는 내용 검색'"
            maxlength="200"
            type="search"
          /><button class="btn btn-secondary">
            <AppIcon name="search" :size="20" />검색
          </button>
        </div>
        <select
          class="form-select"
          aria-label="게시글 정렬"
          :value="filters.ordering || 'recent'"
          @change="filter({ ordering: $event.target.value })"
        >
          <option value="recent">최신순</option>
          <option value="oldest">오래된순</option>
          <option v-if="courses" value="popular">가져온 사람 많은 순</option>
        </select>
      </form>
      <ApiNotice :loading="loading" :error="error" @retry="load" />
      <div v-if="data" class="panel">
        <p class="text-secondary mb-2" role="status">
          {{
            courses ? '공유 코스' : filters.following ? '팔로잉 소식' : filters.mine
              ? '내가 쓴 글'
              : boards[filters.board_type] || '전체 글'
          }}
          {{ data.count }}개
        </p>
        <RouterLink
          v-for="item in data.results"
          :key="item.id"
          :to="{ path: (courses ? '/courses/' : '/community/') + item.id, query: filters }"
          class="post-row"
        >
          <span class="status-tag">{{ courses || item.course_id ? '공유 코스' : boards[item.board_type] }}</span>
          <strong
            ><AppIcon
              v-if="item.visibility === 'PRIVATE'"
              name="lock"
              :size="16"
            />
            {{ item.title }}
            <span v-if="!courses && item.board_type !== 'REVIEW' && item.images.length" class="attachment">
              <AppIcon name="image" :size="16" /><span class="visually-hidden">사진 첨부</span>
            </span>
            <img
              v-if="!courses && item.board_type === 'REVIEW' && item.images.length"
              class="cover"
              :src="item.images[0].url"
              alt="대표 사진"
              loading="lazy"
            /></strong
          >
          <small
            >{{ item.author_nickname }} ·
              {{ dateLabel(item.published_at || item.created_at) }}</small
          >
          <span v-if="courses" class="count">장소 {{ item.place_count }}곳 · {{ item.duration_days }}일 코스</span>
          <span v-else class="count"><AppIcon name="heart" :size="16" aria-label="좋아요" />
            {{ item.like_count }} · 댓글 {{ item.comment_count }}</span>
        </RouterLink>
        <div v-if="!data.count" class="text-center py-5">
          <AppIcon name="note" :size="42" />
          <h2 class="h4 mt-3">
            {{
              filters.search ? '검색 결과가 없어요' : courses ? '아직 공개된 코스가 없어요' : '아직 게시글이 없어요'
            }}
          </h2>
          <p>
            {{
              filters.search
                ? '다른 검색어를 입력해 보세요.'
                : courses ? '여행 상세에서 공유하기를 눌러 코스를 소개해 보세요.'
                  : filters.following ? '게시글에서 작성자 이름을 눌러 팔로우해 보세요.' : '첫 여행 이야기를 들려주세요.'
            }}
          </p>
        </div>
        <nav
          v-if="data.previous || data.next"
          class="d-flex align-items-center justify-content-center gap-3 mt-4"
          aria-label="게시글 페이지"
        >
          <button
            class="btn btn-outline-secondary"
            :disabled="!data.previous"
            @click="filter({ page: page - 1 })"
          >
            이전</button
          >{{ page }} / {{ Math.ceil(data.count / 10) }}
          <button
            class="btn btn-outline-secondary"
            :disabled="!data.next"
            @click="filter({ page: page + 1 })"
          >
            다음
          </button>
        </nav>
      </div>
      <RouterLink
        v-if="error || filters.search"
        class="d-inline-block mt-3"
        :to="courses ? '/courses' : '/community'"
        >{{ courses ? '전체 코스 보기' : '전체 글 보기' }}</RouterLink
      >
    </section>
  </div>
</template>
<style scoped>
.sidebar-link {
  border: 0;
  background-color: transparent;
  width: 100%;
}
.sidebar-link.selected,
.sidebar-link:hover {
  background: var(--accent);
}
.toolbar {
  display: flex;
  gap: 12px;
  justify-content: space-between;
  margin-bottom: 20px;
  flex-wrap: wrap;
}
.toolbar .input-group {
  max-width: 480px;
  flex: 1 1 250px;
}
.toolbar select {
  width: auto;
}
.post-row {
  display: grid;
  grid-template-columns: 105px minmax(0, 1fr) minmax(0, auto) auto;
  align-items: center;
  gap: 14px;
  padding: 22px 0;
  border-top: 1px solid var(--line);
  text-decoration: none;
  color: var(--ink);
  overflow-wrap: anywhere;
}
.post-row strong .cover {
  float: left;
  width: 72px;
  height: 54px;
  margin-right: 12px;
  object-fit: cover;
  border-radius: 8px;
}
.attachment {
  margin-left: 4px;
  color: var(--muted);
}
.post-row:hover strong {
  text-decoration: underline;
}
.post-row small,
.count {
  color: var(--muted);
  font-size: 14px;
}
.status-tag {
  justify-self: start;
}
@media (max-width: 960px) {
  .sidebar-link {
    width: auto;
  }
  .post-row {
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 8px;
  }
  .post-row strong {
    grid-row: 2;
    grid-column: 1/-1;
  }
  .count {
    grid-row: 1;
    grid-column: 2;
  }
}
@media (max-width: 575px) {
  .app-sidebar nav {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 4px;
  }
  .sidebar-link {
    justify-content: center;
    gap: 5px;
    min-height: 44px;
    padding: 6px 2px;
    font-size: 14px;
    word-break: keep-all;
  }
  .sidebar-link :deep(svg) {
    width: 17px;
    height: 17px;
    flex-shrink: 0;
  }
  .page-heading {
    gap: 12px;
    margin-bottom: 18px;
  }
  .page-heading p {
    font-size: 16px;
  }
  .post-row small {
    grid-column: 1 / -1;
  }
}
@media (max-width: 359px) {
  .sidebar-link {
    flex-direction: column;
    gap: 2px;
  }
}
</style>
