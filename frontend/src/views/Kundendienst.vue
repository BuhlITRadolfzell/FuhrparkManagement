<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import Kopf from '../components/Kopf.vue'
import FahrzeugWahl from '../components/FahrzeugWahl.vue'
import FotoAufnahme from '../components/FotoAufnahme.vue'

const route = useRoute()
const router = useRouter()
const schritt = ref('fahrzeug')
const verlauf = []
const fahrzeug = ref(null)
const kmStand = ref('')
const alleWuensche = ref([])
const wuensche = ref([])
const bemerkung = ref('')
const fotos = ref([])
const fehler = ref('')
const sendet = ref(false)
const ergebnis = ref(null)

const SCHRITTE = ['fahrzeug', 'km', 'wuensche', 'pruefen']
const fortschritt = computed(() => Math.round(((SCHRITTE.indexOf(schritt.value) + 1) / SCHRITTE.length) * 100))
const kmZuNiedrig = computed(() => fahrzeug.value?.km_stand && Number(kmStand.value) < fahrzeug.value.km_stand)

function gehe(neu) {
  verlauf.push(schritt.value)
  schritt.value = neu
  fehler.value = ''
  window.scrollTo(0, 0)
}

function zurueck() {
  if (verlauf.length && !ergebnis.value) schritt.value = verlauf.pop()
  else router.push('/')
}

async function fahrzeugWaehlen(f) {
  fahrzeug.value = await api(`fahrzeuge/${f.id}`)
  gehe('km')
}

function kmWeiter() {
  if (!/^\d+$/.test(kmStand.value)) {
    fehler.value = 'Bitte den KM-Stand als Zahl eingeben.'
    return
  }
  gehe('wuensche')
}

function umschalten(w) {
  wuensche.value = wuensche.value.includes(w) ? wuensche.value.filter((x) => x !== w) : [...wuensche.value, w]
}

async function senden() {
  sendet.value = true
  fehler.value = ''
  const formular = new FormData()
  formular.append('art', 'kundendienst')
  formular.append('fahrzeug', fahrzeug.value.id)
  formular.append('km_stand', kmStand.value)
  wuensche.value.forEach((w) => formular.append('kd_wuensche', w))
  formular.append('bemerkung', bemerkung.value)
  fotos.value.forEach((f, i) => formular.append('fotos', f.blob, `foto${i + 1}.jpg`))
  try {
    ergebnis.value = await api('auftraege', { methode: 'POST', formular })
    schritt.value = 'fertig'
  } catch (e) {
    fehler.value = e.message
  } finally {
    sendet.value = false
  }
}

onMounted(async () => {
  alleWuensche.value = await api('kd-wuensche')
  if (route.query.fahrzeug) {
    await fahrzeugWaehlen({ id: route.query.fahrzeug })
    verlauf.length = 0
  }
})
</script>

<template>
  <Kopf titel="Kundendienst anfordern" :zurueck="zurueck" />
  <main>
    <div v-if="schritt !== 'fertig'" class="fortschritt"><div :style="{ width: fortschritt + '%' }" /></div>
    <p v-if="fahrzeug && schritt !== 'fertig'" class="leise" style="margin-top: 0">{{ fahrzeug.kennzeichen }}</p>

    <template v-if="schritt === 'fahrzeug'">
      <h2>Welches Fahrzeug?</h2>
      <FahrzeugWahl typ="kfz" @gewaehlt="fahrzeugWaehlen" />
    </template>

    <template v-else-if="schritt === 'km'">
      <h2>Aktueller KM-Stand</h2>
      <input v-model="kmStand" class="feld gross-zahl" inputmode="numeric" pattern="[0-9]*" placeholder="z. B. 61250" autofocus />
      <p v-if="fahrzeug.km_stand" class="hinweis">Zuletzt gespeichert: {{ fahrzeug.km_stand.toLocaleString('de-DE') }} km</p>
      <div v-if="kmStand && kmZuNiedrig" class="fehler">Der Wert ist kleiner als der zuletzt gespeicherte. Bitte prüfen.</div>
      <div class="unten"><button class="knopf" :disabled="!kmStand" @click="kmWeiter">Weiter</button></div>
    </template>

    <template v-else-if="schritt === 'wuensche'">
      <h2>Soll noch etwas gemacht werden?</h2>
      <div class="liste">
        <label v-for="w in alleWuensche" :key="w" class="check" :class="{ an: wuensche.includes(w) }">
          <input type="checkbox" :checked="wuensche.includes(w)" @change="umschalten(w)" />{{ w }}
        </label>
      </div>
      <textarea v-model="bemerkung" class="feld" style="margin-top: 12px" placeholder="Sonstiges (optional)" />
      <p class="hinweis">Optional: Foto, z. B. von der Serviceanzeige im Tacho.</p>
      <FotoAufnahme v-model="fotos" :max="3" />
      <div class="unten"><button class="knopf" @click="gehe('pruefen')">Weiter</button></div>
    </template>

    <template v-else-if="schritt === 'pruefen'">
      <h2>Alles richtig?</h2>
      <div class="karte">
        <table class="tabelle">
          <tr><td>Fahrzeug</td><td><strong>{{ fahrzeug.kennzeichen }}</strong></td></tr>
          <tr><td>KM-Stand</td><td>{{ Number(kmStand).toLocaleString('de-DE') }} km</td></tr>
          <tr><td>Wünsche</td><td>{{ wuensche.join(', ') || 'keine' }}</td></tr>
          <tr v-if="bemerkung"><td>Sonstiges</td><td>{{ bemerkung }}</td></tr>
          <tr v-if="fotos.length"><td>Fotos</td><td>{{ fotos.length }}</td></tr>
        </table>
      </div>
      <div class="unten">
        <button class="knopf" :disabled="sendet" @click="senden">{{ sendet ? 'Wird gesendet …' : 'Anforderung absenden' }}</button>
      </div>
    </template>

    <template v-else-if="schritt === 'fertig'">
      <h2>Danke, Anforderung ist raus!</h2>
      <div class="ok">Auftragsnummer <strong>{{ ergebnis.nummer }}</strong>.</div>
      <div class="unten"><router-link class="knopf" to="/">Zur Startseite</router-link></div>
    </template>

    <div v-if="fehler" class="fehler">{{ fehler }}</div>
  </main>
</template>
