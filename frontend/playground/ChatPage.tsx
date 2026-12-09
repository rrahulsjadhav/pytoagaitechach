import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'

type ChatPageProps = {
  token: string
  displayName: string | null
  onSignOut: () => void
}

function ChatPage({ token, displayName, onSignOut }: ChatPageProps) {
  const navigate = useNavigate()
  const demoRequest = useQuery<number, Error>({
    queryKey: ['chat-auth-demo', token],
    retry: false,
    queryFn: async () => {
      const response = await fetch('/api/documents?limit=1', {
        headers: { Authorization: `Bearer ${token}` },
      })
      if (!response.ok) {
        throw new Error(`Demo API returned HTTP ${response.status}.`)
      }
      const documents: unknown = await response.json()
      if (!Array.isArray(documents)) {
        throw new Error('The demo API returned an unexpected response.')
      }
      return documents.length
    },
  })

  return (
    <main className="route-page">
      <div className="query-eyebrow">Guarded route · Chat</div>
      <h1>Welcome, {displayName ?? 'Atlas Learner'}</h1>
      <p>
        You reached this page through the route guard. The request below is a
        demo call to the existing documents API so its bearer header is visible
        in DevTools → Network.
      </p>
      <section className="route-card">
        <div
          className="route-notice"
          data-kind={demoRequest.isError ? 'error' : 'info'}
          role={demoRequest.isError ? 'alert' : 'status'}
        >
          {demoRequest.isPending
            ? 'Sending request with Authorization: Bearer …'
            : demoRequest.isError
              ? demoRequest.error.message
              : `Authenticated demo request succeeded. Documents returned: ${demoRequest.data}.`}
        </div>
        <button
          className="route-button"
          onClick={() => void demoRequest.refetch()}
          type="button"
        >
          Send authenticated request
        </button>
        <div>
          <button
            className="route-button"
            onClick={() => {
              onSignOut()
              navigate('/sign-in', { replace: true })
            }}
            type="button"
          >
            Sign out
          </button>
        </div>
      </section>
    </main>
  )
}

export default ChatPage
