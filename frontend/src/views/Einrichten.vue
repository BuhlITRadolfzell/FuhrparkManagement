<script setup>
import { ref, watch, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { api, sitzung } from '../api'
import Kopf from '../components/Kopf.vue'

const router = useRouter()
const suche = ref('')
const treffer = ref([])
const gewaehlt = ref(null)
const gesendet = ref(false)
const fehler = ref('')
const laeuft = ref(false)
const istIphone = /iPhone|iPad/.test(navigator.userAgent)
const istHomescreen = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone
let zeitgeber = null

onMounted(async () => {
  await sitzung.laden(true)
  if (sitzung.ich) weiter()
})

function weiter() {
  const ziel = sessionStorage.getItem('fp_ziel') || '/'
  sessionStorage.removeItem('fp_ziel')
  router.replace(ziel)
}

watch(suche, (wert) => {
  gewaehlt.value = null
  clearTimeout(zeitgeber)
  if (wert.trim().length < 2) {
    treffer.value = []
    return
  }
  zeitgeber = setTimeout(async () => {
    try {
      treffer.value = await api(`einrichtung/namen?q=${encodeURIComponent(wert.trim())}`)
    } catch (e) {
      fehler.value = e.message
    }
  }, 250)
})

function waehlen(m) {
  gewaehlt.value = m
  treffer.value = []
}

async function anfordern() {
  laeuft.value = true
  fehler.value = ''
  try {
    await api('einrichtung/anfordern', {
      methode: 'POST',
      json: { mitarbeiter_id: gewaehlt.value.id, beschreibung: istIphone ? 'iPhone' : /Android/.test(navigator.userAgent) ? 'Android' : '' },
    })
    gesendet.value = true
  } catch (e) {
    fehler.value = e.status === 429 ? 'Zu viele Versuche. Bitte in einer Stunde erneut probieren.' : e.message
  } finally {
    laeuft.value = false
  }
}

async function pruefen() {
  await sitzung.laden(true)
  if (sitzung.ich) weiter()
  else fehler.value = 'Das Handy ist noch nicht bestätigt. Bitte zuerst den Link in der Mail öffnen.'
}
</script>

<template>
  <Kopf titel="Fuhrpark-App einrichten" ohne-pfeil />
  <main>
    <template v-if="!gesendet">
      <h2>Wer bist du?</h2>
      <p class="hinweis">Einmal deinen Namen wählen. Danach erkennt die App dein Handy automatisch.</p>
      <input v-if="!gewaehlt" v-model="suche" class="feld" placeholder="Vor- oder Nachname" autocomplete="off" autofocus />
      <div v-if="!gewaehlt" class="liste" style="margin-top: 10px">
        <button v-for="m in treffer" :key="m.id" class="kachel" @click="waehlen(m)">{{ m.name }}</button>
      </div>
      <template v-if="gewaehlt">
        <div class="karte">
          <h3>{{ gewaehlt.name }}</h3>
          <p class="leise" style="margin: 0">Wir schicken dir einen Bestätigungslink an deine Firmen-E-Mail.</p>
        </div>
        <div class="unten">
          <button class="knopf" :disabled="laeuft" @click="anfordern">Link per E-Mail schicken</button>
          <button class="knopf zweit" @click="gewaehlt = null; suche = ''">Anderer Name</button>
        </div>
      </template>
    </template>
    <template v-else>
      <h2>Mail ist unterwegs</h2>
      <div class="ok">Öffne die Mail „Fuhrpark-App: Handy bestätigen“ <strong>auf diesem Handy</strong> und tippe auf den Link.</div>
      <p v-if="istIphone && istHomescreen" class="hinweis">
        Hinweis fürs iPhone: Der Link öffnet sich in Safari. Richte die App dort ein und nutze sie über Safari bzw. die NFC-Tags.
      </p>
      <p class="hinweis">Keine Mail bekommen? Prüfe den Spam-Ordner oder fordere nach ein paar Minuten einen neuen Link an.</p>
      <div class="unten">
        <button class="knopf" @click="pruefen">Ich habe den Link geöffnet</button>
        <button class="knopf zweit" @click="gesendet = false">Zurück</button>
      </div>
    </template>
    <div v-if="fehler" class="fehler">{{ fehler }}</div>
  </main>
</template>
