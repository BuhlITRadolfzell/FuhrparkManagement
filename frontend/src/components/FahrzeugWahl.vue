<script setup>
import { ref, watch, onMounted, computed } from 'vue'
import { api, sitzung } from '../api'

// Auswahl eines Fahrzeugs per Kennzeichen. Eigene, aktuell zugeordnete Fahrzeuge stehen oben.
const props = defineProps({ typ: String })
const emit = defineEmits(['gewaehlt'])
const suche = ref('')
const treffer = ref([])
const fehler = ref('')
let zeitgeber = null

const eigene = computed(() =>
  (sitzung.ich?.fahrzeuge || []).filter((f) => !props.typ || f.typ === props.typ),
)

async function laden() {
  fehler.value = ''
  try {
    const q = new URLSearchParams({ q: suche.value })
    if (props.typ) q.set('typ', props.typ)
    treffer.value = await api(`fahrzeuge?${q}`)
  } catch (e) {
    fehler.value = e.message
  }
}

watch(suche, () => {
  clearTimeout(zeitgeber)
  zeitgeber = setTimeout(laden, 200)
})
onMounted(laden)
</script>

<template>
  <div>
    <div v-if="eigene.length" class="liste" style="margin-bottom: 16px">
      <p class="hinweis" style="margin: 0">Dir aktuell zugeordnet:</p>
      <button v-for="f in eigene" :key="'e' + f.id" class="kachel aktiv" @click="emit('gewaehlt', f)">
        <span class="icon">🔑</span><span>{{ f.kennzeichen }}</span>
      </button>
    </div>
    <input v-model="suche" class="feld" placeholder="Kennzeichen eintippen, z. B. KN AB 12" autocapitalize="characters" autocomplete="off" />
    <div v-if="fehler" class="fehler">{{ fehler }}</div>
    <div class="liste" style="margin-top: 12px">
      <button v-for="f in treffer" :key="f.id" class="kachel" @click="emit('gewaehlt', f)">
        <span class="icon">{{ f.typ === 'kfz' ? '🚐' : '🛞' }}</span>
        <span>
          {{ f.kennzeichen }}
          <small>{{ f.hersteller }} {{ f.modell }}<template v-if="f.aktuell_bei"> · bei {{ f.aktuell_bei }}</template><template v-if="f.status !== 'aktiv'"> · {{ f.status_text }}</template></small>
        </span>
      </button>
      <p v-if="!treffer.length && suche" class="hinweis">Kein Fahrzeug gefunden.</p>
    </div>
  </div>
</template>
