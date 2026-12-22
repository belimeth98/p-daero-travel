<script setup>
import { computed } from 'vue'
const props = defineProps({ name: { type: String, required: true } })
const scenes = {
  제주: { sky: '#EDF1F8', sun: '210', ground: '#C2D8B9', back: 'M20 170L135 60L250 170Z', front: 'M0 140Q70 110 140 138T270 128V194H0Z', trees: 'M1 184L6 172H4L8 153L12 172H10L15 184ZM20 186L26 170H23L29 144L35 170H32L38 186ZM40 184L45 171H42L47 151L52 171H49L54 184ZM55 192L61 178H58L63 155L68 178H65L71 192ZM72 189L79 172H76L82 146L88 172H85L92 189Z', doodle: 'M118 150q6 -10 12 0M150 160q6 -10 12 0M190 148q6 -10 12 0M222 166q6 -10 12 0' },
  부산: { sky: '#E4F0D0', sun: '52', ground: '#BCC9E0', back: 'M30 170V90h34v30h30V70h38v60h34V100h40v70Z', front: 'M0 138Q40 122 80 138T160 138T240 138T270 134V194H0Z', trees: 'M206 184L212 170H209L214 148L219 170H216L222 184ZM228 190L233 178H230L235 158L240 178H237L242 190ZM248 185L253 173H250L255 153L260 173H257L262 185Z', doodle: 'M14 162q10 -7 20 0t20 0M96 176q10 -7 20 0t20 0M176 160q10 -7 20 0t20 0M40 100h10M40 112h10M106 82h12M106 96h12M106 110h12M180 112h14M180 124h14' },
  강릉: { sky: '#EDF1F8', sun: '60', ground: '#A1B5D8', back: 'M0 170L80 82L150 140L200 100L270 170Z', front: 'M0 132Q70 150 140 134T270 140V194H0Z', trees: 'M-7 190L1 170H-3L4 140L11 170H7L15 190ZM8 185L14 171H11L16 149L21 171H18L24 185ZM21 186L28 169H25L31 142L37 169H34L41 186ZM35 184L41 168H38L44 144L50 168H47L53 184ZM50 186L55 174H53L57 156L61 174H59L64 186ZM70 189L75 176H72L77 156L82 176H79L84 189ZM91 185L96 173H94L98 155L102 173H100L105 185ZM102 190L110 171H106L113 141L120 171H116L124 190ZM116 188L124 168H120L127 138L134 168H130L138 188Z', doodle: 'M14 162q10 -7 20 0t20 0M96 176q10 -7 20 0t20 0M176 160q10 -7 20 0t20 0' },
  도쿄: { sky: '#E4F0D0', sun: '216', ground: '#C2D8B9', back: 'M112 170L135 34L158 170Z M40 170V104h40v66Z M190 170V94h36v76Z', front: 'M0 150Q135 126 270 150V194H0Z', trees: 'M0 189L4 178H2L6 160L10 178H8L12 189ZM20 185L24 177H22L25 164L28 177H26L30 185ZM38 191L42 181H40L44 164L48 181H46L50 191ZM213 185L217 176H215L218 161L221 176H219L223 185ZM227 189L231 181H229L232 168L235 181H233L237 189ZM242 186L246 176H244L248 159L252 176H250L254 186Z', doodle: 'M50 116h12M50 128h12M200 106h12M200 118h12M128 92h14M126 116h18M100 170l-8 10M150 168l-8 10M190 172l-8 10' },
}
const art = computed(() => scenes[props.name] || scenes['제주'])
</script>
<template>
<svg aria-hidden="true" viewBox="0 0 270 190" class="pd-city-art">
<rect width="270" height="190" :fill="art.sky">
</rect>
<circle :cx="art.sun" cy="44" r="18" fill="#FFFFFF">
</circle>
<g filter="url(#pd-sketch)">
<path d="M-4 120L60 74L104 108L168 56L226 112L274 90V194H-4Z" fill="#D5DDEC" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M168 66l12 22M180 72l10 18M60 84l10 18M20 140l-9 16M32 138l-9 16M236 134l-9 16M248 132l-9 16" stroke="#44525F" stroke-width="1.2" stroke-linecap="round" fill="none">
</path>
<path :d="art.back" fill="#A1B5D8" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path :d="art.front" :fill="art.ground" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path :d="art.trees" fill="#738290" fill-opacity=".55" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path :d="art.doodle" stroke="#44525F" stroke-width="1.2" stroke-linecap="round" fill="none">
</path>
</g>
</svg>
</template>
