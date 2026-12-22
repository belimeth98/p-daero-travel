import 'bootstrap/dist/css/bootstrap.min.css'
import './assets/pdaero.css'
import './assets/auth.css'
import './assets/scenes.css'
import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router/index.js'

createApp(App).use(createPinia()).use(router).mount('#app')
