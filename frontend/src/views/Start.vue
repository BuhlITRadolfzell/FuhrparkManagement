<script setup>
import { ref, onMounted } from 'vue'
import { api, sitzung, datum, uhrzeit } from '../api'
import Kopf from '../components/Kopf.vue'

const meldungen = ref([])
const fehler = ref('')

async function laden() {
  try {
    await sitzung.laden(true)
    meldungen.value = await api('auftraege')
  } catch (e) {
    fehler.value = e.message
  }
}

async function zurueckgeben(f) {
  try {
    await api(`fahrzeuge/${f.id}/zurueckgeben`, { methode: 'POST' })
    await laden()
  } catch (e) {
    fehler.value = e.message
  }
}

function markenKlasse(status) {
  return status === 'erledigt' ? 'gruen' : ''
}

onMounted(laden)
</script>

<template>
  <Kopf :titel="`Hallo ${sitzung.ich?.vorname || ''}`" ohne-pfeil />
  <main>
    <div v-for="f in sitzung.ich?.fahrzeuge || []" :key="f.id" class="karte">
      <div class="zeile">
        <h3>🔑 {{ f.kennzeichen }}</h3>
        <span class="leise">seit {{ uhrzeit(f.seit) }} Uhr</span>
      </div>
      <p class="leise" style="margin: 2px 0 10px">Dir zugeordnet bis {{ sitzung.ich.aufloesung }} Uhr</p>
      <div class="kacheln" style="grid-template-columns: 1fr 1fr">
        <router-link class="knopf zweit" :to="`/mangel?fahrzeug=${f.id}&typ=${f.typ}`">Mangel melden</router-link>
        <button class="knopf zweit" @click="zurueckgeben(f)">Zurückgeben</button>
      </div>
    </div>

    <div class="kacheln">
      <router-link to="/mangel" class="kachel gross"><span class="icon">⚠️</span><span>KFZ-Mängelmeldung<small>KFZ oder Anhänger</small></span></router-link>
      <router-link to="/kundendienst" class="kachel gross"><span class="icon">🔧</span><span>Kundendienst-Anforderung<small>KM-Stand und Wünsche</small></span></router-link>
      <router-link to="/fahrzeuge" class="kachel"><span class="icon">📄</span><span>Fahrzeugakte<small>Fahrzeugschein, Anhängelast, Sitzplätze</small></span></router-link>
    </div>

    <div v-if="fehler" class="fehler">{{ fehler }}</div>

    <template v-if="meldungen.length">
      <h2 style="margin-top: 24px">Meine Meldungen</h2>
      <div v-for="m in meldungen" :key="m.id" class="karte">
        <div class="zeile">
          <strong>{{ m.kennzeichen }}</strong>
          <span class="marke" :class="markenKlasse(m.status)">{{ m.status_text }}</span>
        </div>
        <div>{{ m.text }}</div>
        <div class="leise">{{ m.nummer }} · {{ datum(m.erstellt_am) }}</div>
      </div>
    </template>
  </main>
</template>
