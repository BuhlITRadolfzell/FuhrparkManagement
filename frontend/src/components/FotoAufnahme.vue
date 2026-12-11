<script setup>
import { fotoVerkleinern } from '../api'

// v-model: Liste von { blob, url }
const fotos = defineModel({ type: Array, default: () => [] })
const props = defineProps({ max: { type: Number, default: 5 } })

async function gewaehlt(ereignis) {
  const dateien = [...ereignis.target.files]
  ereignis.target.value = ''
  for (const datei of dateien) {
    if (fotos.value.length >= props.max) break
    const blob = await fotoVerkleinern(datei)
    fotos.value = [...fotos.value, { blob, url: URL.createObjectURL(blob) }]
  }
}

function entfernen(i) {
  URL.revokeObjectURL(fotos.value[i].url)
  fotos.value = fotos.value.filter((_, j) => j !== i)
}
</script>

<template>
  <div>
    <div v-if="fotos.length" class="fotos">
      <div v-for="(f, i) in fotos" :key="f.url" class="foto">
        <img :src="f.url" alt="Foto" />
        <button @click="entfernen(i)" aria-label="Foto entfernen">✕</button>
      </div>
    </div>
    <label v-if="fotos.length < max" class="knopf" :class="{ zweit: fotos.length }">
      📷 {{ fotos.length ? 'Weiteres Foto' : 'Foto aufnehmen' }}
      <input type="file" accept="image/*" capture="environment" hidden @change="gewaehlt" />
    </label>
    <label v-if="fotos.length < max" class="knopf zweit" style="margin-top: 10px; font-weight: 400">
      Aus der Galerie wählen
      <input type="file" accept="image/*" multiple hidden @change="gewaehlt" />
    </label>
  </div>
</template>
