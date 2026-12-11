import { reactive } from 'vue'

export class ApiFehler extends Error {
  constructor(status, daten) {
    super(ersteMeldung(daten) || `Fehler ${status}`)
    this.status = status
    this.daten = daten
  }
}

function ersteMeldung(daten) {
  if (!daten) return ''
  if (typeof daten === 'string') return daten
  if (daten.fehler) return daten.fehler
  if (daten.detail) return daten.detail
  for (const wert of Object.values(daten)) {
    if (Array.isArray(wert) && wert.length) return String(wert[0])
    if (typeof wert === 'string') return wert
  }
  return ''
}

export async function api(pfad, { methode = 'GET', json, formular } = {}) {
  const optionen = { method: methode, credentials: 'same-origin', headers: { Accept: 'application/json' } }
  if (json !== undefined) {
    optionen.headers['Content-Type'] = 'application/json'
    optionen.body = JSON.stringify(json)
  } else if (formular) {
    optionen.body = formular
  }
  let antwort
  try {
    antwort = await fetch(`/api/${pfad}`, optionen)
  } catch {
    throw new ApiFehler(0, 'Keine Verbindung zum Server. Bitte Netz prüfen und erneut versuchen.')
  }
  const text = await antwort.text()
  let daten = null
  try { daten = text ? JSON.parse(text) : null } catch { daten = text }
  if (antwort.status === 401) {
    sitzung.ich = null
    sitzung.geladen = true
  }
  if (!antwort.ok) throw new ApiFehler(antwort.status, daten)
  return daten
}

export const sitzung = reactive({
  ich: null,
  geladen: false,
  async laden(neu = false) {
    if (this.geladen && !neu) return
    try {
      this.ich = await api('ich')
    } catch (e) {
      if (e.status !== 401) throw e
      this.ich = null
    }
    this.geladen = true
  },
})

/** Verkleinert ein Foto auf max. 2000 px und JPEG, damit der Upload auch bei schlechtem Netz klappt. */
export async function fotoVerkleinern(datei, maxKante = 2000) {
  try {
    const bitmap = await createImageBitmap(datei, { imageOrientation: 'from-image' })
    const faktor = Math.min(1, maxKante / Math.max(bitmap.width, bitmap.height))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(bitmap.width * faktor)
    canvas.height = Math.round(bitmap.height * faktor)
    canvas.getContext('2d').drawImage(bitmap, 0, 0, canvas.width, canvas.height)
    const blob = await new Promise((ok) => canvas.toBlob(ok, 'image/jpeg', 0.82))
    return blob || datei
  } catch {
    return datei // z. B. HEIC in alten Browsern: Original hochladen, der Server wandelt um
  }
}

export function datum(wert) {
  return new Date(wert).toLocaleDateString('de-DE')
}

export function uhrzeit(wert) {
  return new Date(wert).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' })
}
