import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import PlaygroundRoutes from '../PlaygroundRoutes.tsx'
import CurrentPath from './CurrentPath.tsx'

export function renderApp(path: string) {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        gcTime: Infinity,
        retry: false,
        staleTime: 0,
      },
    },
  })

  return render(
    <MemoryRouter initialEntries={[path]}>
      <QueryClientProvider client={queryClient}>
        <PlaygroundRoutes />
        <CurrentPath />
      </QueryClientProvider>
    </MemoryRouter>,
  )
}
