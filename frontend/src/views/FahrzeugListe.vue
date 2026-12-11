<script setup>
import { useRouter } from 'vue-router'
import Kopf from '../components/Kopf.vue'
import FahrzeugWahl from '../components/FahrzeugWahl.vue'

const router = useRouter()
</script>

<template>
  <Kopf titel="Fahrzeugakte" />
  <main>
    <h2>Welches Fahrzeug?</h2>
    <FahrzeugWahl @gewaehlt="(f) => router.push(`/fahrzeuge/${f.id}`)" />
  </main>
</template>
