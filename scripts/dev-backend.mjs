#!/usr/bin/env node
/**
 * Start the FastAPI backend on http://127.0.0.1:8010 using the project virtualenv.
 * Usage: npm run backend            (add -- --reload for auto-reload)
 */
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const backendDir = path.join(root, 'backend')
const candidates = [
  process.env.BACKEND_PYTHON,
  path.join(backendDir, '.venv', 'Scripts', 'python.exe'),
  path.join(backendDir, '.venv', 'bin', 'python'),
].filter(Boolean)
const python = candidates.find((candidate) => existsSync(candidate))
if (!python) {
  console.error('[backend] Python venv not found. Run:')
  console.error('  python -m venv backend/.venv && backend/.venv/Scripts/python -m pip install -r backend/requirements.txt')
  process.exit(1)
}

const port = process.env.BACKEND_PORT || '8010'
const extra = process.argv.slice(2)
const args = ['-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', port, ...extra]
console.log(`[backend] ${python} ${args.join(' ')}`)
const child = spawn(python, args, { cwd: backendDir, stdio: 'inherit' })
child.on('exit', (code) => process.exit(code ?? 0))
for (const signal of ['SIGINT', 'SIGTERM']) {
  process.on(signal, () => child.kill(signal))
}
