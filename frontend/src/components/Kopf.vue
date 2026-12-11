<script setup>
import { useRouter } from 'vue-router'

// "zurueck": eigene Funktion für den Pfeil (z. B. im Dialog einen Schritt zurück), sonst Browser-Zurück
const props = defineProps({ titel: String, ohnePfeil: Boolean, zurueck: Function })
const router = useRouter()

function klick() {
  if (props.zurueck) return props.zurueck()
  if (window.history.length > 1) router.back()
  else router.push('/')
}
</script>

<template>
  <header class="kopf">
    <button v-if="!ohnePfeil" @click="klick" aria-label="Zurück">‹</button>
    <h1>{{ titel }}</h1>
    <slot />
  </header>
</template>
