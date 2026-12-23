import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import DestinationListView from '../views/DestinationListView.vue'
import DestinationDetailView from '../views/DestinationDetailView.vue'
import SignupView from '../views/SignupView.vue'
import LoginView from '../views/LoginView.vue'
import MyProfileView from '../views/MyProfileView.vue'
import AccountSecurityView from '../views/AccountSecurityView.vue'
import TravelSettingsView from '../views/TravelSettingsView.vue'

import TripListView from '../views/TripListView.vue'
import TripCreateView from '../views/TripCreateView.vue'
import TripDetailView from '../views/TripDetailView.vue'
import ExpenseView from '../views/ExpenseView.vue'
import VisitsView from '../views/VisitsView.vue'
import CommunityView from '../views/CommunityView.vue'
import PublicProfileView from '../views/PublicProfileView.vue'
import ChallengesView from '../views/ChallengesView.vue'
import CourseView from '../views/CourseView.vue'
import ChecklistView from '../views/ChecklistView.vue'
import PostDetailView from '../views/PostDetailView.vue'
import PostEditorView from '../views/PostEditorView.vue'
import TransportSearchView from '../views/TransportSearchView.vue'
import NotFoundView from '../views/NotFoundView.vue'
import { assistantQuery } from '../api/assistant.js'
import { requireAccount } from '../api/authNavigation.js'
import { useAuthStore } from '../stores/auth.js'

const AnalysisView = () => import('../views/AnalysisView.vue')
const TripProposalView = () => import('../views/TripProposalView.vue')

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to) {
    if (!to.hash) return { top: 0 }

    const el = document.getElementById(to.hash.slice(1))
    return el ? { el } : false
  },
  routes: [
    { path: '/users/:id(\\d+)', name: 'public-profile', component: PublicProfileView, meta: { area: 'community', sidebar: 'community' } },
    { path: '/challenges', name: 'challenges', component: ChallengesView, meta: { area: 'community', sidebar: 'community' } },
    { path: '/challenges/:id(\\d+)', name: 'challenge', component: ChallengesView, meta: { area: 'community', sidebar: 'community' } },
    { path: '/trips/:id(\\d+)/share', name: 'course-share', component: CourseView, meta: { area: 'travel', sidebar: 'trip' } },
    { path: '/trips/:id(\\d+)/checklist', name: 'checklist', component: ChecklistView, meta: { area: 'travel', sidebar: 'trip' } },
    { path: '/courses', name: 'courses', component: CommunityView, meta: { area: 'community' } },
    { path: '/courses/:id(\\d+)', name: 'course', component: CourseView, meta: { area: 'community', sidebar: 'community' } },
    { path: '/trips/:id(\\d+)/manage', name: 'trip-manual', component: TripDetailView, props: { manualPage: true }, meta: { area: 'travel', sidebar: 'trip' } },
    { path: '/trips', name: 'trips', component: TripListView, meta: { area: 'travel' } },
    { path: '/trips/new', name: 'trip-create', component: TripCreateView, meta: { area: 'travel', sidebar: 'travel' } },
    { path: '/trips/:id(\\d+)/visits', name: 'visits', component: VisitsView, meta: { area: 'travel', sidebar: 'trip' } },
    { path: '/trips/:id(\\d+)/analysis', name: 'trip-analysis', component: AnalysisView, meta: { area: 'travel', sidebar: 'trip' } },
    { path: '/trips/:id(\\d+)/ai-proposals', name: 'trip-proposals', component: TripProposalView, meta: { area: 'travel', sidebar: 'trip' } },
    { path: '/travel-analysis', name: 'travel-analysis', component: AnalysisView, meta: { area: 'profile' } },
    {
      path: '/trips/:id(\\d+)/edit',
      name: 'trip-edit',
      component: TripCreateView,
      meta: { area: 'travel', sidebar: 'trip' },
    },
    {
      path: '/trips/:id(\\d+)',
      name: 'trip-detail',
      component: TripDetailView,
      meta: { area: 'travel', sidebar: 'trip' },
    },
    {
      path: '/trips/:id(\\d+)/expenses',
      name: 'expenses',
      component: ExpenseView,
      meta: { area: 'travel', sidebar: 'trip' },
    },
    {
      path: '/community',
      name: 'community',
      component: CommunityView,
      meta: { area: 'community' },
    },
    { path: '/community/new', name: 'post-create', component: PostEditorView, meta: { area: 'community', sidebar: 'community' } },
    { path: '/community/:id(\\d+)', name: 'post-detail', component: PostDetailView, meta: { area: 'community', sidebar: 'community' } },
    { path: '/community/:id(\\d+)/edit', name: 'post-edit', component: PostEditorView, meta: { area: 'community', sidebar: 'community' } },
    {
      path: '/transport',
      name: 'transport',
      component: TransportSearchView,
      // The button would cover part of the embedded Kakao Map, which may not be hidden.
      meta: { area: 'explore', sidebar: 'explore', hideBackToTop: true },
    },
    {
      // The stand-alone AI chat page is gone. Old links keep working: a trip id opens that trip's consultation,
      // anything else asks the user to pick a trip first. Saved conversations stay in the database.
      path: '/assistant',
      name: 'assistant',
      redirect: (to) => {
        const { trip, session } = assistantQuery(to.query)
        if (!trip) return { name: 'trips', query: { notice: 'assistant' } }
        return { name: 'trip-detail', params: { id: trip }, query: { phase: 'before', ...(session ? { session } : {}) }, hash: '#trip-consult' }
      },
    },
    { path: '/', name: 'home', component: HomeView, meta: { sidebar: 'home', sidebarDrawer: true } },
    {
      path: '/destinations',
      name: 'destinations',
      component: DestinationListView,
      props: { mode: 'browse' },
      meta: { area: 'explore' },
    },
    {
      path: '/destinations/:id(\\d+)',
      name: 'destination-detail',
      component: DestinationDetailView,
      meta: { area: 'explore', sidebar: 'explore' },
    },
    {
      path: '/favorites',
      name: 'favorites',
      component: DestinationListView,
      props: { mode: 'favorites' },
      meta: { area: 'explore' },
    },
    {
      path: '/recommendations',
      name: 'recommendations',
      component: DestinationListView,
      props: { mode: 'recommendations' },
      meta: { area: 'explore' },
    },
    { path: '/signup', name: 'signup', component: SignupView, meta: { sidebar: 'auth', sidebarDrawer: true } },
    { path: '/login', name: 'login', component: LoginView, meta: { sidebar: 'auth', sidebarDrawer: true } },
    {
      path: '/mypage',
      alias: '/profile',
      name: 'profile',
      component: MyProfileView,
      meta: { area: 'profile' },
    },
    { path: '/mypage/security', name: 'account-security', component: AccountSecurityView, meta: { area: 'profile' } },
    { path: '/mypage/travel-settings', name: 'travel-settings', component: TravelSettingsView, meta: { area: 'profile' } },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundView },
  ],
})

router.beforeEach(to => requireAccount(to, useAuthStore()))

export default router
