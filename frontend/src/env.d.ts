interface ImportMetaEnv {
  // Public by design: everything prefixed VITE_ ships in the browser bundle.
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
