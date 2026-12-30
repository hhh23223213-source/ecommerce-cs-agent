#!/usr/bin/env node
/** Run FastAPI (port 8010) and the Vite dev server (port 5173) together. */
import { spawn } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const backend = spawn(process.execPath, [path.join(root, 'scripts', 'dev-backend.mjs')], { cwd: root, stdio: 'inherit' })
const frontend = spawn(process.execPath, [path.join(root, 'scripts', 'dev-frontend.mjs')], { cwd: root, stdio: 'inherit' })

let closing = false
function shutdown(code = 0) {
  if (closing) return
  closing = true
  backend.kill()
  frontend.kill()
  process.exit(code)
}
backend.on('exit', (code) => {
  if (!closing) {
    console.error('[dev:all] backend exited, stopping frontend')
    shutdown(code ?? 1)
  }
})
frontend.on('exit', (code) => {
  if (!closing) {
    console.error('[dev:all] frontend exited, stopping backend')
    shutdown(code ?? 0)
  }
})
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => shutdown(0))
