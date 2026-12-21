import { http, HttpResponse } from 'msw'
import { expect, it } from 'vitest'
import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { server } from './server.ts'
import { renderApp } from './renderApp.tsx'

const inspector = {
  tracker: {
    transport: 'streamable-http',
    tools: [
      {
        name: 'get_ticket_status',
        description: 'Get status and details for a ticket ID.',
        inputSchema: {
          type: 'object',
          properties: { ticket_id: { type: 'string' } },
          required: ['ticket_id'],
        },
      },
    ],
    prompts: [
      {
        name: 'atlas_ticket_assistant',
        title: 'Atlas ticket assistant',
        description: 'Ticket-management instructions.',
      },
    ],
  },
  files: { transport: 'stdio', tools: [], prompts: [] },
}

it('inspects MCP servers and invokes a tool from the inspector', async () => {
  server.use(
    http.get('*/api/ui/inspect', () => HttpResponse.json(inspector)),
    http.post('*/api/ui/tool-call', async ({ request }) => {
      const body = (await request.json()) as {
        server: string
        name: string
        arguments: { ticket_id: string }
      }
      expect(body).toEqual({
        server: 'tracker',
        name: 'get_ticket_status',
        arguments: { ticket_id: '1205' },
      })
      return HttpResponse.json({
        isError: false,
        content: ['Found ticket 1205'],
        structuredContent: { ticket_id: '1205', count: 1 },
      })
    }),
  )

  const user = userEvent.setup()
  renderApp('/atlas')

  expect(await screen.findByRole('heading', { name: 'MCP Inspector' })).toBeInTheDocument()
  expect(await screen.findByText('streamable-http')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: 'Run tool' }))

  await waitFor(() => {
    expect(screen.getByLabelText('Tool result')).toHaveTextContent('"ticket_id": "1205"')
  })
})

it('loads the reusable ticket prompt in the inspector', async () => {
  server.use(
    http.get('*/api/ui/inspect', () => HttpResponse.json(inspector)),
    http.post('*/api/ui/prompt', async ({ request }) => {
      const body = (await request.json()) as { name: string; goal: string }
      expect(body).toEqual({
        name: 'atlas_ticket_assistant',
        goal: 'List all open tickets',
      })
      return HttpResponse.json({
        name: body.name,
        messages: [{ role: 'user', content: 'Use list_open_tickets for the goal.' }],
      })
    }),
  )

  const user = userEvent.setup()
  renderApp('/atlas')
  await user.click(await screen.findByRole('tab', { name: /Prompts/ }))
  await user.click(screen.getByRole('button', { name: 'Load prompt' }))

  expect(await screen.findByLabelText('Prompt result')).toHaveTextContent(
    'Use list_open_tickets for the goal.',
  )
})

it('renders streamed agent text and records MCP tool activity', async () => {
  const encoder = new TextEncoder()
  server.use(
    http.get('*/api/ui/inspect', () => HttpResponse.json(inspector)),
    http.post('*/api/ui/chat', () => {
      const body = new ReadableStream<Uint8Array>({
        start(controller) {
          controller.enqueue(
            encoder.encode(
              'data: {"type":"tool_start","name":"get_ticket_status","arguments":"{\\"ticket_id\\":\\"1205\\"}"}\n\n',
            ),
          )
          controller.enqueue(
            encoder.encode('data: {"type":"token","text":"Ticket 1205 is "}\n\n'),
          )
          controller.enqueue(
            encoder.encode('data: {"type":"token","text":"open."}\n\n'),
          )
          controller.enqueue(
            encoder.encode('data: {"type":"tool_result","name":"get_ticket_status","is_error":false}\n\n'),
          )
          controller.enqueue(encoder.encode('data: {"type":"done"}\n\n'))
          controller.close()
        },
      })
      return new HttpResponse(body, {
        headers: { 'Content-Type': 'text/event-stream' },
      })
    }),
  )

  const user = userEvent.setup()
  renderApp('/atlas')
  await user.type(screen.getByRole('textbox', { name: 'Message Atlas' }), 'Check ticket 1205')
  await user.click(screen.getByRole('button', { name: 'Send' }))

  expect(await screen.findByText('Ticket 1205 is open.')).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Recent tool activity' })).toHaveTextContent(
    'get_ticket_status',
  )
})
