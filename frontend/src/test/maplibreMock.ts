// Stand-in for `maplibre-gl` in jsdom: `vi.mock('maplibre-gl', () => import('…/test/maplibreMock'))`.
import { vi } from 'vitest'

type Listener = (event: unknown) => void

// The fake map's projection: not the identity, so code that mixes degrees and pixels fails.
const FAKE_PX_PER_DEGREE = { x: 2, y: -3 }
const FAKE_ORIGIN_PX = { x: 10, y: 200 }

/** Where the fake map draws screen point (`x`, `y`), as [longitude, latitude]. */
export function fakeLngLat(x: number, y: number): [number, number] {
  return [
    (x - FAKE_ORIGIN_PX.x) / FAKE_PX_PER_DEGREE.x,
    (y - FAKE_ORIGIN_PX.y) / FAKE_PX_PER_DEGREE.y,
  ]
}

interface Registration {
  type: string
  layers: string[] | null
  listener: Listener
}

interface FakeLayer {
  id: string
  type: string
  [key: string]: unknown
}

/** A slice of the OpenFreeMap dark style's layer order: fills, a water label, roads, place labels. */
export const BASEMAP_LAYERS: FakeLayer[] = [
  { id: 'background', type: 'background' },
  { id: 'water', type: 'fill', 'source-layer': 'water' },
  { id: 'water_name', type: 'symbol', 'source-layer': 'water_name' },
  { id: 'highway_motorway_inner', type: 'line', 'source-layer': 'transportation' },
  { id: 'place_town', type: 'symbol', 'source-layer': 'place' },
  { id: 'place_city', type: 'symbol', 'source-layer': 'place' },
  { id: 'place_state', type: 'symbol', 'source-layer': 'place' },
]

export class FakeGeoJSONSource {
  setData = vi.fn()
}

export class FakeMap {
  static instances: FakeMap[] = []

  options: unknown
  loaded = false
  removed = false
  sources = new Map<string, FakeGeoJSONSource>()
  layers: FakeLayer[] = []
  registrations: Registration[] = []
  canvas = document.createElement('canvas')
  cooperativeGestures = { enable: vi.fn(), disable: vi.fn() }
  touchZoomRotate = { disableRotation: vi.fn() }
  keyboard = { disableRotation: vi.fn() }

  constructor(options: unknown) {
    this.options = options
    FakeMap.instances.push(this)
  }

  /** The element the map was created in. */
  get container(): HTMLElement | null {
    const options = this.options
    if (typeof options !== 'object' || options === null || !('container' in options)) return null
    return options.container instanceof HTMLElement ? options.container : null
  }

  private assertLoaded(method: string): void {
    if (!this.loaded) throw new Error(`${method} called before the style loaded`)
    if (this.removed) throw new Error(`${method} called on a removed map`)
  }

  on = vi.fn((type: string, layersOrListener: string | string[] | Listener, maybe?: Listener) => {
    if (typeof layersOrListener === 'function') {
      this.registrations.push({ type, layers: null, listener: layersOrListener })
    } else if (maybe) {
      const layers = Array.isArray(layersOrListener) ? layersOrListener : [layersOrListener]
      this.registrations.push({ type, layers, listener: maybe })
    }
    return this
  })

  off = vi.fn((type: string, layersOrListener: string | string[] | Listener, maybe?: Listener) => {
    const listener = typeof layersOrListener === 'function' ? layersOrListener : maybe
    this.registrations = this.registrations.filter(
      (registration) => !(registration.type === type && registration.listener === listener),
    )
    return this
  })

  /** Test helper: run the listeners registered for `type` (without a layer filter). */
  fire(type: string, event: object = {}): void {
    for (const registration of this.registrations) {
      if (registration.type === type && registration.layers === null) {
        registration.listener({ type, target: this, ...event })
      }
    }
  }

  /** Test helper: the basemap has loaded. */
  load(): void {
    this.loaded = true
    this.fire('load')
  }

  setMissingStyleImageResolver = vi.fn()
  addControl = vi.fn()
  getStyle = vi.fn(() => ({ version: 8, sources: {}, layers: BASEMAP_LAYERS }))

  addSource = vi.fn((id: string) => {
    this.assertLoaded('addSource')
    this.sources.set(id, new FakeGeoJSONSource())
  })

  getSource = vi.fn((id: string) => this.sources.get(id))

  addImage = vi.fn()
  hasImage = vi.fn(() => false)

  addLayer = vi.fn((layer: FakeLayer, before?: string) => {
    this.assertLoaded('addLayer')
    const index = before ? this.layers.findIndex((existing) => existing.id === before) : -1
    if (index === -1) this.layers.push(layer)
    else this.layers.splice(index, 0, layer)
  })

  setPaintProperty = vi.fn((layerId: string) => {
    this.assertLoaded(`setPaintProperty(${layerId})`)
  })

  setFilter = vi.fn((layerId: string) => {
    this.assertLoaded(`setFilter(${layerId})`)
  })

  queryRenderedFeatures = vi.fn((): unknown[] => [])
  project = vi.fn(([lng, lat]: [number, number]) => ({
    x: lng * FAKE_PX_PER_DEGREE.x + FAKE_ORIGIN_PX.x,
    y: lat * FAKE_PX_PER_DEGREE.y + FAKE_ORIGIN_PX.y,
  }))
  fitBounds = vi.fn()
  panBy = vi.fn()
  getContainer = vi.fn(() => this.container ?? document.createElement('div'))
  resize = vi.fn()
  getCanvas = vi.fn(() => this.canvas)

  remove = vi.fn(() => {
    this.removed = true
  })

  /** Every `setData` call on every source of this map. */
  setDataCalls(): number {
    let calls = 0
    for (const source of this.sources.values()) calls += source.setData.mock.calls.length
    return calls
  }
}

export class FakePopup {
  static instances: FakePopup[] = []

  options: unknown
  content: Node | null = null
  lngLat: unknown = null
  open = false

  constructor(options?: unknown) {
    this.options = options
    FakePopup.instances.push(this)
  }

  setLngLat = vi.fn((lngLat: unknown) => {
    this.lngLat = lngLat
    return this
  })

  setDOMContent = vi.fn((node: Node) => {
    this.content = node
    return this
  })

  addTo = vi.fn(() => {
    this.open = true
    return this
  })

  remove = vi.fn(() => {
    this.open = false
    return this
  })

  isOpen = vi.fn(() => this.open)
  element = document.createElement('div')
  getElement = vi.fn(() => this.element)
}

export class FakeMarker {
  static instances: FakeMarker[] = []

  element: HTMLElement | null
  lngLat: unknown = null
  map: FakeMap | null = null

  constructor(options?: { element?: HTMLElement }) {
    this.element = options?.element ?? null
    FakeMarker.instances.push(this)
  }

  setLngLat = vi.fn((lngLat: unknown) => {
    this.lngLat = lngLat
    return this
  })

  getElement = vi.fn(() => {
    this.element ??= document.createElement('div')
    return this.element
  })

  addTo = vi.fn((map: FakeMap) => {
    this.map = map
    map.container?.append(this.getElement())
    return this
  })

  remove = vi.fn(() => {
    this.element?.remove()
    this.map = null
    return this
  })
}

export class FakeNavigationControl {
  options: unknown

  constructor(options?: unknown) {
    this.options = options
  }
}

/** Called once when the map module is first imported; calls are kept across tests. */
export const setWorkerUrl = vi.fn()

export function resetMapLibreMock(): void {
  FakeMap.instances = []
  FakePopup.instances = []
  FakeMarker.instances = []
}

export {
  FakeMap as Map,
  FakeMarker as Marker,
  FakeNavigationControl as NavigationControl,
  FakePopup as Popup,
}
