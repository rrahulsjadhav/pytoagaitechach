import { http, HttpResponse } from 'msw'
import { expect, it } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { server } from './server.ts'
import { renderApp } from './renderApp.tsx'

const document = {
  id: 1,
  title: 'Network recovery guide',
  content: 'Reconnect the secure tunnel.',
}

it('renders the documents list from the API', async () => {
  server.use(
    http.get('*/api/documents', () => HttpResponse.json([document])),
    http.get('*/api/documents/:id', () => HttpResponse.json(document)),
  )

  renderApp('/documents')

  expect(
    await screen.findByRole('link', { name: document.title }),
  ).toBeInTheDocument()
})

it('redirects a signed-out visitor from chat to sign-in', async () => {
  renderApp('/chat')

  expect(
    await screen.findByRole('heading', { name: 'Sign in to continue' }),
  ).toBeInTheDocument()
  expect(screen.getByTestId('current-path')).toHaveTextContent('/sign-in')
})

it('renders SSE tokens as each frame arrives', async () => {
  const encoder = new TextEncoder()
  let releaseRemainingFrames: () => void = () => {
    throw new Error('The stream test did not initialize its release function.')
  }
  const remainingFrames = new Promise<void>((resolve) => {
    releaseRemainingFrames = resolve
  })

  server.use(
    http.get('*/stream', () => {
      const body = new ReadableStream<Uint8Array>({
        async start(controller) {
          controller.enqueue(
            encoder.encode('event: word\ndata: {"word":"One"}\n\n'),
          )
          await remainingFrames
          controller.enqueue(
            encoder.encode('event: word\ndata: {"word":"token"}\n\n'),
          )
          controller.enqueue(
            encoder.encode('event: done\ndata: {}\n\n'),
          )
          controller.close()
        },
      })

      return new HttpResponse(body, {
        headers: { 'Content-Type': 'text/event-stream' },
      })
    }),
  )

  const user = userEvent.setup()
  renderApp('/')

  try {
    await user.click(screen.getByRole('button', { name: 'Start stream' }))

    const answer = screen.getByLabelText('Streamed answer')
    await waitFor(() => expect(answer).toHaveTextContent('One'))
    expect(answer).not.toHaveTextContent('token')

    releaseRemainingFrames()

    await waitFor(() => expect(answer).toHaveTextContent('One token'))
    expect(screen.getByText('Status: complete')).toBeInTheDocument()
  } finally {
    releaseRemainingFrames()
  }
})
