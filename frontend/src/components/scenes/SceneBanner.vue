<script setup>
defineProps({ variant: { type: String, required: true } })
</script>
<template>
<svg v-if="variant === 'explore'" class="pd-banner" aria-hidden="true" viewBox="0 0 620 150" >
<g filter="url(#pd-sketch)">
<path filter="url(#pd-farfar)" stroke-opacity=".6" d="M0 112L90 48L160 92L270 24L380 100L470 60L620 112V146H0Z" fill="#D5DDEC" stroke="#2F3B47" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
</path>
<path filter="url(#pd-farfar)" stroke-opacity=".65" d="M270 34l8 22M280 37l8 20M290 40l8 18M90 58l8 18M100 62l8 16M470 70l8 16" stroke="#44525F" stroke-width="1.2" stroke-linecap="round" fill="none">
</path>
<path d="M0 124Q160 84 320 120T620 112V146H0Z" fill="#C2D8B9" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M34 146V101M30 116L34 106L38 117M26 125L34 115L42 126M23 134L34 124L45 135M19 143L34 133L49 144M58 146V88M53 106L58 96L63 107M48 117L58 107L68 118M43 129L58 119L73 130M38 140L58 130L78 141M86 146V102M82 117L86 107L90 118M79 126L86 116L93 127M75 134L86 124L97 135M71 143L86 133L101 144M548 146V108M545 122L548 112L551 123M542 129L548 119L554 130M538 137L548 127L558 138M535 144L548 134L561 145M576 146V104M572 118L576 108L580 119M569 127L576 117L583 128M565 135L576 125L587 136M562 144L576 134L590 145M600 146V84M595 102L600 92L605 103M589 115L600 105L611 116M584 127L600 117L616 128M579 140L600 130L621 141" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M180 146V70H214V146M197 70V46" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M172 70L197 50L222 70Z" fill="#A1B5D8" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<g transform="translate(392 92)">
<circle cx="0" cy="6" r="7" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</circle>
<path d="M-7 15Q0 11 7 15L11 38H-10Z" fill="#A1B5D8" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M-4 38L-8 54M4 38L8 54M-7 19L-13 33M7 19L14 31" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<g transform="translate(430 92)">
<circle cx="0" cy="6" r="7" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</circle>
<path d="M-7 15Q0 11 7 15L11 38H-10Z" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M-4 38L-8 54M4 38L8 54M-7 19L-13 33M7 19L14 31" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<path d="M0 146H620" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
</svg>
<svg v-else-if="variant === 'trips'" class="pd-banner" aria-hidden="true" viewBox="0 0 620 150" >
<g filter="url(#pd-sketch)">
<path filter="url(#pd-farfar)" stroke-opacity=".6" d="M0 112L90 48L160 92L270 24L380 100L470 60L620 112V146H0Z" fill="#D5DDEC" stroke="#2F3B47" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
</path>
<path filter="url(#pd-farfar)" stroke-opacity=".65" d="M270 34l8 22M280 37l8 20M290 40l8 18M90 58l8 18M100 62l8 16M470 70l8 16" stroke="#44525F" stroke-width="1.2" stroke-linecap="round" fill="none">
</path>
<path d="M0 124Q160 84 320 120T620 112V146H0Z" fill="#C2D8B9" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M34 146V99M30 114L34 104L38 115M26 124L34 114L42 125M22 133L34 123L46 134M18 143L34 133L50 144M58 146V101M54 116L58 106L62 117M50 125L58 115L66 126M47 134L58 124L69 135M43 143L58 133L73 144M86 146V100M82 115L86 105L90 116M78 124L86 114L94 125M74 134L86 124L98 135M70 143L86 133L102 144M548 146V88M543 106L548 96L553 107M538 117L548 107L558 118M533 129L548 119L563 130M528 140L548 130L568 141M576 146V93M571 110L576 100L581 111M567 120L576 110L585 121M562 131L576 121L590 132M558 141L576 131L594 142M600 146V111M597 124L600 114L603 125M594 131L600 121L606 132M591 138L600 128L609 139M588 145L600 135L612 146" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<g transform="translate(330 108)">
<path d="M0 28V16L14 12L28 0H66L80 14L98 18V28Z" fill="#E4F0D0" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M30 4H44V13H21ZM50 4H64L73 13H50Z" fill="#A1B5D8" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<circle cx="22" cy="30" r="9" fill="#2F3B47">
</circle>
<circle cx="76" cy="30" r="9" fill="#2F3B47">
</circle>
</g>
<path d="M230 146V88" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M212 90h40l10 9l-10 9h-40Z" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M0 146H620" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
</svg>
<svg v-else-if="variant === 'community'" class="pd-banner" aria-hidden="true" viewBox="0 0 620 150" >
<g filter="url(#pd-sketch)">
<path filter="url(#pd-farfar)" stroke-opacity=".6" d="M0 112L90 48L160 92L270 24L380 100L470 60L620 112V146H0Z" fill="#D5DDEC" stroke="#2F3B47" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
</path>
<path filter="url(#pd-farfar)" stroke-opacity=".65" d="M270 34l8 22M280 37l8 20M290 40l8 18M90 58l8 18M100 62l8 16M470 70l8 16" stroke="#44525F" stroke-width="1.2" stroke-linecap="round" fill="none">
</path>
<path d="M0 124Q160 84 320 120T620 112V146H0Z" fill="#C2D8B9" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M34 146V89M29 106L34 96L39 107M24 118L34 108L44 119M19 129L34 119L49 130M15 141L34 131L53 142M58 146V86M53 104L58 94L63 105M48 116L58 106L68 117M43 128L58 118L73 129M38 140L58 130L78 141M86 146V102M82 117L86 107L90 118M79 126L86 116L93 127M75 134L86 124L97 135M71 143L86 133L101 144M548 146V103M544 118L548 108L552 119M541 126L548 116L555 127M537 135L548 125L559 136M533 143L548 133L563 144M576 146V96M572 112L576 102L580 113M568 122L576 112L584 123M563 132L576 122L589 133M559 142L576 132L593 143M600 146V108M597 122L600 112L603 123M594 129L600 119L606 130M590 137L600 127L610 138M587 144L600 134L613 145" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<g transform="translate(250 92)">
<circle cx="0" cy="6" r="7" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</circle>
<path d="M-7 15Q0 11 7 15L11 38H-10Z" fill="#C2D8B9" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M-4 38L-8 54M4 38L8 54M-7 19L-13 33M7 19L14 31" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<g transform="translate(292 92)">
<circle cx="0" cy="6" r="7" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</circle>
<path d="M-7 15Q0 11 7 15L11 38H-10Z" fill="#A1B5D8" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M-4 38L-8 54M4 38L8 54M-7 19L-13 33M7 19L14 31" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<g transform="translate(350 92)">
<circle cx="0" cy="6" r="7" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</circle>
<path d="M-7 15Q0 11 7 15L11 38H-10Z" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M-4 38L-8 54M4 38L8 54M-7 19L-13 33M7 19L14 31" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<path d="M262 56h34v22h-18l-8 8v-8h-8ZM316 44h36v22h-8v8l-8-8h-20Z" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M0 146H620" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
</svg>
<svg v-else-if="variant === 'profile'" class="pd-banner" aria-hidden="true" viewBox="0 0 620 150" >
<g filter="url(#pd-sketch)">
<path filter="url(#pd-farfar)" stroke-opacity=".6" d="M0 112L90 48L160 92L270 24L380 100L470 60L620 112V146H0Z" fill="#D5DDEC" stroke="#2F3B47" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
</path>
<path filter="url(#pd-farfar)" stroke-opacity=".65" d="M270 34l8 22M280 37l8 20M290 40l8 18M90 58l8 18M100 62l8 16M470 70l8 16" stroke="#44525F" stroke-width="1.2" stroke-linecap="round" fill="none">
</path>
<path d="M0 124Q160 84 320 120T620 112V146H0Z" fill="#C2D8B9" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M34 146V91M29 108L34 98L39 109M25 119L34 109L43 120M20 130L34 120L48 131M15 141L34 131L53 142M58 146V93M53 110L58 100L63 111M49 120L58 110L67 121M44 131L58 121L72 132M40 141L58 131L76 142M86 146V112M83 125L86 115L89 126M80 132L86 122L92 133M77 138L86 128L95 139M74 145L86 135L98 146M548 146V91M543 108L548 98L553 109M539 119L548 109L557 120M534 130L548 120L562 131M529 141L548 131L567 142M576 146V108M573 122L576 112L579 123M570 129L576 119L582 130M566 137L576 127L586 138M563 144L576 134L589 145M600 146V93M595 110L600 100L605 111M591 120L600 110L609 121M586 131L600 121L614 132M582 141L600 131L618 142" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M330 146L378 92L426 146Z" fill="#A1B5D8" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M364 146L378 114L392 146Z" fill="#E4F0D0" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<g transform="translate(298 92)">
<circle cx="0" cy="6" r="7" fill="#FFFFFF" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</circle>
<path d="M-7 15Q0 11 7 15L11 38H-10Z" fill="#738290" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
<path d="M-4 38L-8 54M4 38L8 54M-7 19L-13 33M7 19L14 31" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
<path d="M0 146H620" fill="none" stroke="#2F3B47" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
</path>
</g>
</svg>
</template>
