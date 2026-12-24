interface ImportMetaEnv {
  readonly DEV: boolean
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

declare module "*.svg?raw" {
  const src: string
  export default src
}
