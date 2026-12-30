#!/usr/bin/env node
/** Run a command with the backend virtualenv Python, from the backend directory.
 *  Usage: node scripts/run-backend.mjs -m pytest -q
 *         node scripts/run-backend.mjs app.seed --embed
 */
import { spawn } from 'node:child_process'
import { existsSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const backendDir = path.join(root, 'backend')
const python = [
  process.env.BACKEND_PYTHON,
  path.join(backendDir, '.venv', 'Scripts', 'python.exe'),
  path.join(backendDir, '.venv', 'bin', 'python'),
].filter(Boolean).find((candidate) => existsSync(candidate))
if (!python) {
  console.error('[backend] Python venv not found. Create it with: python -m venv backend/.venv && backend/.venv/Scripts/python -m pip install -r backend/requirements.txt')
  process.exit(1)
}
const child = spawn(python, process.argv.slice(2), { cwd: backendDir, stdio: 'inherit' })
child.on('exit', (code) => process.exit(code ?? 0))
