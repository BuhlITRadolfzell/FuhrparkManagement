<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import Kopf from '../components/Kopf.vue'
import FahrzeugWahl from '../components/FahrzeugWahl.vue'
import FotoAufnahme from '../components/FotoAufnahme.vue'

const route = useRoute()
const router = useRouter()

const POSITIONEN = [
  ['vl', 'Vorne links'], ['vr', 'Vorne rechts'], ['hl', 'Hinten links'], ['hr', 'Hinten rechts'],
  ['vorne', 'Vorne'], ['hinten', 'Hinten'], ['links', 'Links'], ['rechts', 'Rechts'],
]
const FAHRBEREIT = [
  ['ja', 'Ja, fahrbereit', '✅'],
  ['eingeschraenkt', 'Eingeschränkt', '⚠️'],
  ['nein', 'Nein, nicht fahrbereit', '⛔'],
]

const schritt = ref('typ')
const verlauf = []
const typ = ref('')
const fahrzeug = ref(null)
const gruppen = ref([])
const gruppe = ref(null)
const defekt = ref(null)
const position = ref('')
const fahrbereit = ref('')
const fotos = ref([])
const bemerkung = ref('')
const kmStand = ref('')
const fehler = ref('')
const sendet = ref(false)
const ergebnis = ref(null)

const SCHRITTE = ['typ', 'fahrzeug', 'gruppe', 'defekt', 'position', 'fahrbereit', 'fotos', 'bemerkung', 'pruefen']
const fortschritt = computed(() => Math.round(((SCHRITTE.indexOf(schritt.value) + 1) / SCHRITTE.length) * 100))
const positionText = computed(() => POSITIONEN.find((p) => p[0] === position.value)?.[1] || '')
const fahrbereitText = computed(() => FAHRBEREIT.find((p) => p[0] === fahrbereit.value)?.[1] || '')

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

async function typWaehlen(t) {
  typ.value = t
  gruppen.value = await api(`defektgruppen?typ=${t}`)
  if (fahrzeug.value) gehe('gruppe')
  else gehe('fahrzeug')
}

function fahrzeugWaehlen(f) {
  fahrzeug.value = f
  gehe('gruppe')
}

function gruppeWaehlen(g) {
  gruppe.value = g
  gehe('defekt')
}

function defektWaehlen(d) {
  defekt.value = d
  position.value = ''
  gehe(d.position_abfragen ? 'position' : 'fahrbereit')
}

function positionWaehlen(p) {
  position.value = p
  gehe('fahrbereit')
}

function fahrbereitWaehlen(f) {
  fahrbereit.value = f
  gehe('fotos')
}

function bemerkungWeiter() {
  if (defekt.value.bemerkung_pflicht && !bemerkung.value.trim()) {
    fehler.value = 'Bitte den Defekt kurz beschreiben.'
    return
  }
  gehe('pruefen')
}

async function senden() {
  sendet.value = true
  fehler.value = ''
  const formular = new FormData()
  formular.append('art', 'mangel')
  formular.append('fahrzeug', fahrzeug.value.id)
  formular.append('defekt', defekt.value.id)
  if (position.value) formular.append('position', position.value)
  formular.append('fahrbereit', fahrbereit.value)
  formular.append('bemerkung', bemerkung.value)
  if (kmStand.value) formular.append('km_stand', kmStand.value)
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
  // Aufruf mit vorausgewähltem Fahrzeug (Startseite, NFC, Fahrzeugakte)
  if (route.query.fahrzeug) {
    const f = await api(`fahrzeuge/${route.query.fahrzeug}`)
    fahrzeug.value = f
    await typWaehlen(f.typ)
    verlauf.length = 0
  }
})
</script>

<template>
  <Kopf titel="Mängelmeldung" :zurueck="zurueck" />
  <main>
    <div v-if="schritt !== 'fertig'" class="fortschritt"><div :style="{ width: fortschritt + '%' }" /></div>
    <p v-if="fahrzeug && schritt !== 'fertig'" class="leise" style="margin-top: 0">{{ fahrzeug.kennzeichen }}<template v-if="gruppe"> · {{ gruppe.name }}</template><template v-if="defekt && schritt !== 'defekt'"> · {{ defekt.name }}</template></p>

    <template v-if="schritt === 'typ'">
      <h2>Was ist defekt?</h2>
      <div class="kacheln">
        <button class="kachel gross" @click="typWaehlen('kfz')"><span class="icon">🚐</span>KFZ</button>
        <button class="kachel gross" @click="typWaehlen('anhaenger')"><span class="icon">🛞</span>Anhänger</button>
      </div>
    </template>

    <template v-else-if="schritt === 'fahrzeug'">
      <h2>Welches {{ typ === 'kfz' ? 'Fahrzeug' : 'Anhänger' }}?</h2>
      <FahrzeugWahl :typ="typ" @gewaehlt="fahrzeugWaehlen" />
    </template>

    <template v-else-if="schritt === 'gruppe'">
      <h2>Welcher Bereich?</h2>
      <div class="liste">
        <button v-for="g in gruppen" :key="g.id" class="kachel" @click="gruppeWaehlen(g)">{{ g.name }}</button>
      </div>
    </template>

    <template v-else-if="schritt === 'defekt'">
      <h2>{{ gruppe.name }}: Was genau?</h2>
      <div class="liste">
        <button v-for="d in gruppe.defekte" :key="d.id" class="kachel" @click="defektWaehlen(d)">{{ d.name }}</button>
      </div>
    </template>

    <template v-else-if="schritt === 'position'">
      <h2>Wo am Fahrzeug?</h2>
      <div class="kacheln" style="grid-template-columns: 1fr 1fr">
        <button v-for="p in POSITIONEN" :key="p[0]" class="kachel" @click="positionWaehlen(p[0])">{{ p[1] }}</button>
      </div>
    </template>

    <template v-else-if="schritt === 'fahrbereit'">
      <h2>Ist das Fahrzeug noch fahrbereit?</h2>
      <div class="liste">
        <button v-for="f in FAHRBEREIT" :key="f[0]" class="kachel" @click="fahrbereitWaehlen(f[0])"><span class="icon">{{ f[2] }}</span>{{ f[1] }}</button>
      </div>
      <p class="hinweis">„Nein“ sperrt das Fahrzeug, bis der Mangel erledigt ist.</p>
    </template>

    <template v-else-if="schritt === 'fotos'">
      <h2>Foto vom Defekt</h2>
      <p class="hinweis">Pflicht: mindestens 1 Foto, höchstens 5.</p>
      <FotoAufnahme v-model="fotos" :max="5" />
      <div class="unten">
        <button class="knopf" :disabled="!fotos.length" @click="gehe('bemerkung')">Weiter</button>
      </div>
    </template>

    <template v-else-if="schritt === 'bemerkung'">
      <h2>Noch etwas dazu?</h2>
      <textarea v-model="bemerkung" class="feld" :placeholder="defekt.bemerkung_pflicht ? 'Bitte beschreiben (Pflicht)' : 'Bemerkung (optional)'" />
      <input v-if="typ === 'kfz'" v-model="kmStand" class="feld" style="margin-top: 10px" inputmode="numeric" pattern="[0-9]*" placeholder="KM-Stand (optional)" />
      <div class="unten">
        <button class="knopf" @click="bemerkungWeiter">Weiter</button>
      </div>
    </template>

    <template v-else-if="schritt === 'pruefen'">
      <h2>Alles richtig?</h2>
      <div class="karte">
        <table class="tabelle">
          <tr><td>Fahrzeug</td><td><strong>{{ fahrzeug.kennzeichen }}</strong></td></tr>
          <tr><td>Bereich</td><td>{{ gruppe.name }}</td></tr>
          <tr><td>Defekt</td><td>{{ defekt.name }}<template v-if="position"> ({{ positionText }})</template></td></tr>
          <tr><td>Fahrbereit</td><td>{{ fahrbereitText }}</td></tr>
          <tr v-if="bemerkung"><td>Bemerkung</td><td>{{ bemerkung }}</td></tr>
          <tr v-if="kmStand"><td>KM-Stand</td><td>{{ kmStand }}</td></tr>
        </table>
        <div class="fotos"><div v-for="f in fotos" :key="f.url" class="foto"><img :src="f.url" alt="" /></div></div>
      </div>
      <div class="unten">
        <button class="knopf" :disabled="sendet" @click="senden">{{ sendet ? 'Wird gesendet …' : 'Meldung absenden' }}</button>
      </div>
    </template>

    <template v-else-if="schritt === 'fertig'">
      <h2>Danke, Meldung ist raus!</h2>
      <div class="ok">Auftragsnummer <strong>{{ ergebnis.nummer }}</strong>. Der Bericht geht per E-Mail an den Fuhrpark.</div>
      <div class="unten">
        <router-link class="knopf" to="/">Zur Startseite</router-link>
      </div>
    </template>

    <div v-if="fehler" class="fehler">{{ fehler }}</div>
  </main>
</template>
