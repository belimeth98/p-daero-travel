import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import DestinationListView from '../views/DestinationListView.vue'
import DestinationDetailView from '../views/DestinationDetailView.vue'
import SignupView from '../views/SignupView.vue'
import LoginView from '../views/LoginView.vue'
import MyProfileView from '../views/MyProfileView.vue'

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
import AssistantView from '../views/AssistantView.vue'

const AnalysisView = () => import('../views/AnalysisView.vue')
const TripProposalView = () => import('../views/TripProposalView.vue')

export default createRouter({
  history: createWebHistory(),
  scrollBehavior(to) {
    if (!to.hash) return { top: 0 }

    const el = document.getElementById(to.hash.slice(1))
    return el ? { el } : false
  },
  routes: [
    { path: '/users/:id(\\d+)', name: 'public-profile', component: PublicProfileView },
    { path: '/challenges', name: 'challenges', component: ChallengesView },
    { path: '/challenges/:id(\\d+)', name: 'challenge', component: ChallengesView },
    { path: '/trips/:id(\\d+)/share', name: 'course-share', component: CourseView },
    { path: '/trips/:id(\\d+)/checklist', name: 'checklist', component: ChecklistView },
    { path: '/courses', name: 'courses', component: CommunityView },
    { path: '/courses/:id(\\d+)', name: 'course', component: CourseView },
    { path: '/trips/:id(\\d+)/manage', name: 'trip-manual', component: TripDetailView, props: { manualPage: true } },
    { path: '/trips', name: 'trips', component: TripListView },
    { path: '/trips/new', name: 'trip-create', component: TripCreateView },
    { path: '/trips/:id(\\d+)/visits', name: 'visits', component: VisitsView },
    { path: '/trips/:id(\\d+)/analysis', name: 'trip-analysis', component: AnalysisView },
    { path: '/trips/:id(\\d+)/ai-proposals', name: 'trip-proposals', component: TripProposalView },
    { path: '/travel-analysis', name: 'travel-analysis', component: AnalysisView },
    {
      path: '/trips/:id(\\d+)/edit',
      name: 'trip-edit',
      component: TripCreateView,
    },
    {
      path: '/trips/:id(\\d+)',
      name: 'trip-detail',
      component: TripDetailView,
    },
    {
      path: '/trips/:id(\\d+)/expenses',
      name: 'expenses',
      component: ExpenseView,
    },
    {
      path: '/community',
      name: 'community',
      component: CommunityView,
    },
    { path: '/community/new', name: 'post-create', component: PostEditorView },
    { path: '/community/:id(\\d+)', name: 'post-detail', component: PostDetailView },
    { path: '/community/:id(\\d+)/edit', name: 'post-edit', component: PostEditorView },
    {
      path: '/transport',
      name: 'transport',
      component: TransportSearchView,
    },
    { path: '/assistant', name: 'assistant', component: AssistantView },
    { path: '/', name: 'home', component: HomeView },
    {
      path: '/destinations',
      name: 'destinations',
      component: DestinationListView,
      props: { mode: 'browse' },
    },
    {
      path: '/destinations/:id(\\d+)',
      name: 'destination-detail',
      component: DestinationDetailView,
    },
    {
      path: '/favorites',
      name: 'favorites',
      component: DestinationListView,
      props: { mode: 'favorites' },
    },
    {
      path: '/recommendations',
      name: 'recommendations',
      component: DestinationListView,
      props: { mode: 'recommendations' },
    },
    { path: '/signup', name: 'signup', component: SignupView },
    { path: '/login', name: 'login', component: LoginView },
    {
      path: '/mypage',
      alias: '/profile',
      name: 'profile',
      component: MyProfileView,
    },
  ],
})
