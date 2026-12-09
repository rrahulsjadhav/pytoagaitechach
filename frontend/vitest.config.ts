import { defineConfig } from 'vitest/config'

export default defineConfig({
  test: {
    environment: 'jsdom',
    setupFiles: ['./playground/test/setup.ts'],
    include: ['playground/test/**/*.test.tsx'],
    coverage: {
      provider: 'v8',
      reporter: ['text', 'html'],
      thresholds: {
        branches: 30,
        functions: 40,
        lines: 45,
        statements: 45,
      },
    },
  },
})
