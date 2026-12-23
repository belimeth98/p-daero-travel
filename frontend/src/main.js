import 'bootstrap/dist/css/bootstrap.min.css'
import './assets/pdaero.css'
import './assets/auth.css'
import './assets/scenes.css'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import { api } from './api/client.js'
import { watchSessionExpiry } from './api/sessionExpiry.js'
import router from './router/index.js'
import { useAuthStore } from './stores/auth.js'

const pinia = createPinia()
const auth = useAuthStore(pinia)
watchSessionExpiry(api, auth, router)
// Public screens make no private request, so check the login again on each move.
router.afterEach(() => { if (auth.account) auth.restoreSession().catch(() => {}) })

createApp(App).use(pinia).use(router).mount('#app')
