<script setup lang="ts">
defineProps<{ name: string; size?: number }>()
const paths: Record<string, string> = {
  plan: 'M4 4v16h17M8 6h7M11 11h9M8 16h5',
  work: 'M4 6h12l-3-3m3 3-3 3M20 18H8l3-3m-3 3 3 3M4 6v7m16-2v7',
  chat: 'M20.5 13.5a5 5 0 0 1-5 5h-6l-6 3v-13a5 5 0 0 1 5-5h7a5 5 0 0 1 5 5zM8 10h8m-8 4h4',
  history: 'M3 11a9 9 0 1 1 2.4 7M3 5v6h6m3-4v5l3.5 2',
  lab: 'M9 3h6m-5 0v6L3.5 19a1.4 1.4 0 0 0 1.3 2h14.4a1.4 1.4 0 0 0 1.3-2L14 9V3M7 14h10',
  box: 'm12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M7.5 4.5l9 5',
  tasks: 'M8 5H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-2M9 3h6v4H9zM8 14l2.5 2.5L16 11',
  upload: 'M12 15V3M7 8l5-5 5 5M4 14v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  sim: 'M4 4h16a1 1 0 0 1 1 1v11a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1ZM8 21h8m-4-4v4M10 7.5l5 3-5 3z',
  side: 'M4 3.5h16q1 0 1 1v15q0 1-1 1H4q-1 0-1-1v-15q0-1 1-1ZM9 4v16',
  help: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM9.5 9a2.5 2.5 0 1 1 4 2c-1.1.8-1.5 1-1.5 2m0 3v.1',
  user: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 20a8 6 0 0 1 16 0',
  check: 'm5 12 5 5L20 7',
  down: 'm6 9 6 6 6-6',
  right: 'm9 6 6 6-6 6',
  back: 'm15 6-6 6 6 6',
  arrow: 'M4 12h16m-6-6 6 6-6 6',
  signout: 'M10 4H5a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h5M10 12h11m-4-4 4 4-4 4',
  refresh: 'M4 11a8 8 0 0 1 14-4l2 3m0-6v6h-6M20 13a8 8 0 0 1-14 4l-2-3m0 6v-6h6',
  timer: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3.5 2',
  play: 'M7.5 4.5v15l12-7.5Z',
  pause: 'M7 5h2v14H7zM15 5h2v14h-2z',
  list: 'M8 6h13M8 12h13M8 18h13M3 6h.5M3 12h.5M3 18h.5',
  bars: 'M3 5h9v2H3zM10 11h11v2H10zM5 17h8v2H5z',
  full: 'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',
  small: 'M4 9h5V4m6 0v5h5M4 15h5v5m6 0v-5h5',
  plus: 'M5 12h14M12 5v14',
  minus: 'M5 12h14',
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5',
  close: 'M5 5l14 14M5 19 19 5',
  devices: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  calendar: 'M4 5h16q1 0 1 1v14H3V6q0-1 1-1ZM7 3v4m10-4v4M3 10h18',
  pulse: 'M2 12h5l3-8 4 16 3-8h5',
  reset: 'M4 11a8 8 0 1 1 2 6M4 5v6h6',
  filter: 'M3 7h4m4 0h10M7 5h4v4H7zM3 17h10m4 0h4m-8-2h4v4h-4z',
}
</script>
<template>
  <svg :width="size || 18" :height="size || 18" viewBox="0 0 24 24" aria-hidden="true"
    :fill="['play', 'pause', 'bars'].includes(name) ? 'currentColor' : 'none'"
    stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
    <path :d="paths[name]" />
  </svg>
</template>
