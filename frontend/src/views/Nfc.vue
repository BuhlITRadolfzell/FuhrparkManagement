<script setup>
import { ref, onMounted } from 'vue'
import { api, sitzung } from '../api'
import Kopf from '../components/Kopf.vue'

// Wird über den NFC-Tag am Schlüssel aufgerufen: /f/<code>
const props = defineProps({ code: String })
const ergebnis = ref(null)
const fehler = ref('')

onMounted(async () => {
  try {
    ergebnis.value = await api(`nfc/${encodeURIComponent(props.code)}/uebernehmen`, { methode: 'POST' })
    await sitzung.laden(true)
  } catch (e) {
    fehler.value = e.status === 404 ? 'Dieser Schlüssel-Tag ist keinem Fahrzeug zugeordnet. Bitte beim Fuhrpark melden.' : e.message
  }
})
</script>

<template>
  <Kopf titel="Fahrzeug übernehmen" ohne-pfeil />
  <main>
    <template v-if="ergebnis">
      <div class="ok" style="font-size: 1.1rem">
        ✅ <strong>{{ ergebnis.fahrzeug.kennzeichen }}</strong> ist dir jetzt zugeordnet (bis {{ ergebnis.aufloesung }} Uhr).
      </div>
      <p v-if="ergebnis.vorher" class="hinweis">Vorher war es {{ ergebnis.vorher }} zugeordnet.</p>
      <p class="leise">{{ ergebnis.fahrzeug.hersteller }} {{ ergebnis.fahrzeug.modell }}</p>
      <div class="kacheln" style="margin-top: 16px">
        <router-link class="kachel" :to="`/mangel?fahrzeug=${ergebnis.fahrzeug.id}`"><span class="icon">⚠️</span>Mangel melden</router-link>
        <router-link v-if="ergebnis.fahrzeug.typ === 'kfz'" class="kachel" :to="`/kundendienst?fahrzeug=${ergebnis.fahrzeug.id}`"><span class="icon">🔧</span>Kundendienst anfordern</router-link>
        <router-link class="kachel" :to="`/fahrzeuge/${ergebnis.fahrzeug.id}`"><span class="icon">📄</span>Fahrzeugakte</router-link>
        <router-link class="kachel" to="/"><span class="icon">🏠</span>Startseite</router-link>
      </div>
    </template>
    <p v-else-if="!fehler" class="hinweis">Einen Moment …</p>
    <div v-if="fehler" class="fehler">{{ fehler }}</div>
  </main>
</template>
