<script setup>
defineProps({
  name: { type: String, default: 'pin' },
  size: { type: [Number, String], default: 24 },
})
const paths = {
  flag: ['M5 22V3', 'M5 4c5-5 9 4 15-1v11c-6 5-10-4-15 1'],
  home: ['M3 10 12 2l9 8', 'M5 9v12h5v-7h4v7h5V9'],
  calendar: [
    'M5 5h14a2 2 0 0 1 2 2v13H3V7a2 2 0 0 1 2-2Z',
    'M7 2v6M17 2v6M3 11h18M8 15h2M14 15h2',
  ],
  pin: [
    'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z',
    'M15 10a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  ],
  train: [
    'M7 2h10a3 3 0 0 1 3 3v13H4V5a3 3 0 0 1 3-3Z',
    'M4 7h16M4 13h16M8 18l-3 4M16 18l3 4M8 16h.01M16 16h.01',
  ],
  search: ['M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Z', 'm16 16 6 6'],
  plus: ['M12 4v16M4 12h16'],
  chevron: ['m9 5 7 7-7 7'],
  down: ['m5 9 7 7 7-7'],
  heart: ['M12 21S2 15 2 8a5 5 0 0 1 10-1A5 5 0 0 1 22 8c0 7-10 13-10 13Z'],
  user: ['M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z', 'M3 22v-3a9 9 0 0 1 18 0v3Z'],
  users: [
    'M15 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z',
    'M3 22v-3a8 8 0 0 1 16 0v3M19 3a5 5 0 0 1 0 9M21 15a7 7 0 0 1 2 7',
  ],
  wallet: ['M3 5h17v16H3V5Zm0 0 14-3v3', 'M15 11h7v6h-7Z M18 14h.01'],
  coins: [
    'M21 6c0 2-4 4-8 4S5 8 5 6s4-4 8-4 8 2 8 4Z',
    'M5 6v5c0 2 4 4 8 4s8-2 8-4V6M21 11v5c0 2-4 4-8 4M3 11v7c0 2 4 4 8 4',
  ],
  route: [
    'M7 5a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM23 19a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
    'M7 5h9a4 4 0 0 1 0 8H8a3 3 0 0 0 0 6h9',
  ],
  plane: ['m22 2-8 20-3-9L2 10 22 2ZM11 13 22 2'],
  edit: ['m15 3 6 6-11 11-7 1 1-7L15 3ZM12 6l6 6'],
  trash: ['M3 6h18M8 6V3h8v3', 'M5 6l1 15h12l1-15', 'M10 10v7M14 10v7'],
  camera: ['M3 6h4l2-3h6l2 3h4a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1Z', 'M16 13a4 4 0 1 1-8 0 4 4 0 0 1 8 0Z'],
  image: ['M3 4h18v16H3V4Z', 'm3 17 6-6 5 5 3-3 4 4', 'M16.5 8.5h.01'],
  note: ['M5 2h14v20H5V2Z', 'M8 6h8M8 10h8M8 14h5'],
  bot: ['M12 3v3', 'M7 7h10a3 3 0 0 1 3 3v6a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-6a3 3 0 0 1 3-3Z', 'M9 12.5v.5M15 12.5v.5', 'M9.5 16h5'],
  lock: ['M5 10h14v12H5V10ZM8 10V6a4 4 0 0 1 8 0v4', 'M12 15v3'],
  bell: ['M5 17V9a7 7 0 0 1 14 0v8l2 2H3l2-2ZM9 22h6'],
  settings: ['M3 6h18M3 12h18M3 18h18', 'M7 3v6M17 9v6M10 15v6'],
  compass: ['M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM16 7l-3 7-6 3 3-7 6-3Z'],
  info: ['M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM12 11v7M12 6v1'],
  chart: ['M12 2v10h10A10 10 0 0 0 12 2Z', 'M9 3a10 10 0 1 0 12 12H9V3Z'],
  percent: [
    'm5 20 14-16M8 6a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM22 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
  ],
  check: ['m3 12 6 6L21 5'],
  close: ['m5 5 14 14M19 5 5 19'],
  mountain: ['m1 21 8-17 6 10 3-6 5 13H1Z'],
  menu: ['M3 5h18M3 12h18M3 19h18'],
  external: ['M14 4h6v6M20 4 10 14', 'M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5'],
}
</script>
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.65"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path v-for="(d, i) in paths[name] || paths.pin" :key="i" :d="d" />
  </svg>
</template>
