<template>
  <svg aria-hidden="true" width="0" height="0" style="position:absolute">
<filter id="pd-sketch" x="-5%" y="-5%" width="110%" height="110%">
<feTurbulence type="fractalNoise" baseFrequency="0.035" numOctaves="2" seed="4" result="n">
</feTurbulence>
<feDisplacementMap in="SourceGraphic" in2="n" scale="4" xChannelSelector="R" yChannelSelector="G">
</feDisplacementMap>
</filter>
<filter id="pd-farfar" x="-5%" y="-30%" width="110%" height="160%">
<feTurbulence type="fractalNoise" baseFrequency="0.06" numOctaves="2" seed="9" result="n">
</feTurbulence>
<feDisplacementMap in="SourceGraphic" in2="n" scale="5" xChannelSelector="R" yChannelSelector="G" result="d">
</feDisplacementMap>
<feGaussianBlur in="d" stdDeviation="0.8">
</feGaussianBlur>
</filter>
<filter id="pd-farmid" x="-5%" y="-30%" width="110%" height="160%">
<feTurbulence type="fractalNoise" baseFrequency="0.06" numOctaves="2" seed="9" result="n">
</feTurbulence>
<feDisplacementMap in="SourceGraphic" in2="n" scale="4" xChannelSelector="R" yChannelSelector="G" result="d">
</feDisplacementMap>
<feGaussianBlur in="d" stdDeviation="0.4">
</feGaussianBlur>
</filter>
</svg>
</template>
