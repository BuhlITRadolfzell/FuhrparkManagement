<script setup>
import { ref, onMounted } from 'vue'
import { api, datum } from '../api'
import Kopf from '../components/Kopf.vue'

const props = defineProps({ id: String })
const f = ref(null)
const fehler = ref('')
const gross = ref(null)

function kg(wert) {
  return wert == null ? '–' : `${wert.toLocaleString('de-DE')} kg`
}
function monat(wert) {
  return wert ? new Date(wert).toLocaleDateString('de-DE', { month: '2-digit', year: 'numeric' }) : '–'
}

onMounted(async () => {
  try {
    f.value = await api(`fahrzeuge/${props.id}`)
  } catch (e) {
    fehler.value = e.message
  }
})
</script>

<template>
  <Kopf :titel="f ? f.kennzeichen : 'Fahrzeugakte'" />
  <main v-if="f">
    <p class="leise" style="margin-top: 0">
      {{ f.hersteller }} {{ f.modell }} · {{ f.typ_text }}
      <span v-if="f.status !== 'aktiv'" class="marke rot">{{ f.status_text }}</span>
    </p>
    <p v-if="f.aktuell_bei" class="leise">Aktuell bei {{ f.aktuell_bei }}</p>

    <div class="karte">
      <h3>Wichtigste Daten</h3>
      <table class="tabelle">
        <template v-if="f.typ === 'kfz'">
          <tr><td>Sitzplätze</td><td><strong>{{ f.sitzplaetze ?? '–' }}</strong></td></tr>
          <tr><td>Anhängerkupplung</td><td><strong>{{ f.anhaengerkupplung ? 'Ja' : 'Nein' }}</strong></td></tr>
          <tr v-if="f.anhaengerkupplung"><td>Anhängelast gebremst</td><td><strong>{{ kg(f.anhaengelast_gebremst) }}</strong></td></tr>
          <tr v-if="f.anhaengerkupplung"><td>Anhängelast ungebremst</td><td><strong>{{ kg(f.anhaengelast_ungebremst) }}</strong></td></tr>
        </template>
        <template v-else>
          <tr><td>Bremse</td><td><strong>{{ f.bremsart_text || '–' }}</strong></td></tr>
          <tr><td>Nutzlast</td><td><strong>{{ f.leergewicht != null ? kg(f.zul_gesamtmasse - f.leergewicht) : '–' }}</strong></td></tr>
          <tr><td>Ladefläche</td><td>{{ f.ladeflaeche_laenge_cm }} × {{ f.ladeflaeche_breite_cm }} cm</td></tr>
        </template>
        <tr><td>Zul. Gesamtmasse</td><td>{{ kg(f.zul_gesamtmasse) }}</td></tr>
        <tr><td>Führerscheinklasse</td><td>{{ f.fs_klasse || '–' }}</td></tr>
        <tr><td>Nächste HU</td><td>{{ monat(f.naechste_hu) }}</td></tr>
        <tr v-if="f.typ === 'kfz'"><td>Nächster Kundendienst</td><td>{{ f.naechster_kd_km ? f.naechster_kd_km.toLocaleString('de-DE') + ' km' : '' }}{{ f.naechster_kd_km && f.naechster_kd_datum ? ' / ' : '' }}{{ f.naechster_kd_datum ? datum(f.naechster_kd_datum) : '' }}</td></tr>
        <tr v-if="f.reifengroesse"><td>Reifengröße</td><td>{{ f.reifengroesse }}</td></tr>
      </table>
    </div>

    <div class="karte">
      <h3>Fahrzeugschein</h3>
      <p v-if="!f.dokumente.length" class="leise">Noch kein Scan hinterlegt.</p>
      <div class="fotos">
        <template v-for="d in f.dokumente" :key="d.id">
          <a v-if="d.ist_pdf" :href="d.url" target="_blank" class="foto" style="display:grid;place-items:center;text-decoration:none">📄 {{ d.seite || 'PDF' }}</a>
          <div v-else class="foto" @click="gross = d.url"><img :src="d.url" :alt="d.seite" /></div>
        </template>
      </div>
    </div>

    <div v-if="f.offene_maengel.length" class="karte">
      <h3>Offene Meldungen</h3>
      <div v-for="m in f.offene_maengel" :key="m.nummer" class="zeile" style="padding: 6px 0">
        <span>{{ m.text }}</span><span class="leise">{{ datum(m.datum) }}</span>
      </div>
    </div>

    <div class="kacheln" style="grid-template-columns: 1fr 1fr">
      <router-link class="knopf zweit" :to="`/mangel?fahrzeug=${f.id}`">Mangel melden</router-link>
      <router-link v-if="f.typ === 'kfz'" class="knopf zweit" :to="`/kundendienst?fahrzeug=${f.id}`">Kundendienst</router-link>
    </div>

    <div v-if="gross" @click="gross = null" style="position:fixed;inset:0;background:rgba(0,0,0,.9);z-index:20;display:grid;place-items:center">
      <img :src="gross" style="max-width:100%;max-height:100%" alt="Fahrzeugschein" />
    </div>
  </main>
  <main v-else-if="fehler"><div class="fehler">{{ fehler }}</div></main>
</template>
