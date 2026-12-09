import { readdir, readFile } from 'node:fs/promises'
import { gzipSync } from 'node:zlib'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'

const assetsDirectory = fileURLToPath(new URL('../dist/assets/', import.meta.url))
const assetNames = await readdir(assetsDirectory)
const initialBundleName = assetNames.find((name) => /^index-.*\.js$/.test(name))
const chatChunkName = assetNames.find((name) => /^ChatPage-.*\.js$/.test(name))

if (!initialBundleName) {
  throw new Error('Could not find the built initial JavaScript bundle.')
}
if (!chatChunkName) {
  throw new Error('ChatPage was not emitted as a separate lazy-loaded chunk.')
}

const initialBundle = await readFile(join(assetsDirectory, initialBundleName))
const chatChunk = await readFile(join(assetsDirectory, chatChunkName))
const initialGzipBytes = gzipSync(initialBundle).byteLength
const chatGzipBytes = gzipSync(chatChunk).byteLength
const initialBudgetBytes = 125 * 1024
const chatBudgetBytes = 15 * 1024

console.log(
  `Initial JavaScript: ${(initialGzipBytes / 1024).toFixed(2)} KiB gzip / 125 KiB budget`,
)
console.log(
  `Lazy Chat chunk: ${(chatGzipBytes / 1024).toFixed(2)} KiB gzip / 15 KiB budget`,
)

if (initialGzipBytes > initialBudgetBytes) {
  throw new Error('Initial JavaScript bundle exceeds its gzip size budget.')
}
if (chatGzipBytes > chatBudgetBytes) {
  throw new Error('Lazy Chat chunk exceeds its gzip size budget.')
}
