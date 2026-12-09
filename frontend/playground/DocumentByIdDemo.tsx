import { Component, useState, type ReactNode } from 'react'
import {
  QueryErrorResetBoundary,
  useQuery,
} from '@tanstack/react-query'

type DocumentRecord = {
  id: number
  title: string
  content: string
}

class DocumentRequestError extends Error {
  readonly status: number | undefined
  readonly timedOut: boolean

  constructor(
    message: string,
    status?: number,
    timedOut = false,
  ) {
    super(message)
    this.name = 'DocumentRequestError'
    this.status = status
    this.timedOut = timedOut
  }
}

type ErrorBoundaryProps = {
  children: ReactNode
  resetQueryError: () => void
}

type ErrorBoundaryState = {
  error: Error | null
}

class DocumentPanelErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error }
  }

  private retry = () => {
    this.props.resetQueryError()
    this.setState({ error: null })
  }

  render() {
    if (this.state.error) {
      return (
        <div className="document-by-id-error" role="alert">
          <strong>Could not load this document.</strong>
          <span>{this.state.error.message}</span>
          <button
            className="query-button"
            onClick={this.retry}
            type="button"
          >
            Retry
          </button>
        </div>
      )
    }

    return this.props.children
  }
}

function abortableDelay(delayMs: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      reject(signal.reason)
      return
    }

    const timeoutId = window.setTimeout(() => {
      signal.removeEventListener('abort', handleAbort)
      resolve()
    }, delayMs)

    function handleAbort() {
      window.clearTimeout(timeoutId)
      reject(signal.reason)
    }

    signal.addEventListener('abort', handleAbort, { once: true })
  })
}

function getErrorMessage(body: unknown, fallback: string): string {
  if (
    typeof body === 'object' &&
    body !== null &&
    'detail' in body &&
    typeof body.detail === 'string'
  ) {
    return body.detail
  }
  return fallback
}

async function fetchDocument(
  id: number,
  querySignal: AbortSignal,
  simulateTimeout: boolean,
  onCancelled: () => void,
): Promise<DocumentRecord> {
  const controller = new AbortController()
  const timeoutError = new DOMException(
    'The request timed out after 5 seconds.',
    'TimeoutError',
  )
  const timeoutId = window.setTimeout(
    () => controller.abort(timeoutError),
    5000,
  )
  const handleQueryAbort = () => {
    onCancelled()
    controller.abort(querySignal.reason)
  }

  querySignal.addEventListener('abort', handleQueryAbort, { once: true })

  try {
    const [response] = await Promise.all([
      fetch(`/api/documents/${id}`, { signal: controller.signal }),
      abortableDelay(simulateTimeout ? 6000 : 1200, controller.signal),
    ])

    if (!response.ok) {
      const body: unknown = await response.json().catch(() => null)
      throw new DocumentRequestError(
        getErrorMessage(body, response.statusText),
        response.status,
      )
    }

    return (await response.json()) as DocumentRecord
  } catch (error: unknown) {
    if (controller.signal.reason === timeoutError) {
      throw new DocumentRequestError(timeoutError.message, undefined, true)
    }
    throw error
  } finally {
    window.clearTimeout(timeoutId)
    querySignal.removeEventListener('abort', handleQueryAbort)
  }
}

function shouldRetryDocument(failureCount: number, error: Error): boolean {
  if (error instanceof DocumentRequestError) {
    if (error.timedOut) return false
    if (error.status !== undefined && error.status >= 400 && error.status < 500) {
      return false
    }
  }

  return failureCount < 2
}

function DocumentResult({
  id,
  simulateTimeout,
  onCancelled,
}: {
  id: number
  simulateTimeout: boolean
  onCancelled: () => void
}) {
  const documentQuery = useQuery<DocumentRecord, Error>({
    queryKey: ['document-by-id', id, simulateTimeout],
    queryFn: ({ signal }) =>
      fetchDocument(id, signal, simulateTimeout, onCancelled),
    retry: shouldRetryDocument,
    throwOnError: true,
  })

  if (documentQuery.isPending || !documentQuery.data) {
    return (
      <div className="document-by-id-result" role="status">
        Loading document #{id}…{' '}
        {simulateTimeout
          ? 'This request is set to time out.'
          : 'A short demo delay makes cancellation visible.'}
      </div>
    )
  }

  return (
    <article className="document-by-id-result">
      <span>Document #{documentQuery.data.id}</span>
      <strong>{documentQuery.data.title}</strong>
      <p>{documentQuery.data.content}</p>
    </article>
  )
}

const styles = `
  .document-by-id-demo {
    width: min(680px, calc(100% - 48px));
    margin: 0 auto 48px;
    padding: 23px;
    border: 1px solid #e4e6dc;
    border-radius: 12px;
    color: #30352d;
    background: #fdfdfb;
    box-shadow: 0 12px 32px rgb(46 57 43 / 4%);
    font-family: var(--font-body, 'Segoe UI', sans-serif);
  }
  .document-by-id-demo h2 {
    margin: 8px 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 19px;
    font-weight: 600;
  }
  .document-by-id-demo p {
    color: #74786d;
    font-size: 12px;
    line-height: 1.6;
  }
  .document-by-id-controls {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin: 16px 0 12px;
  }
  .document-by-id-controls label {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    color: #50564c;
    font-size: 11px;
    font-weight: 600;
  }
  .document-by-id-controls input {
    width: 76px;
    min-height: 35px;
    padding: 0 8px;
    border: 1px solid #dfe1d8;
    border-radius: 6px;
    font: inherit;
  }
  .document-by-id-controls .query-button { min-height: 35px; }
  .document-by-id-error, .document-by-id-result {
    display: grid;
    gap: 8px;
    margin-top: 12px;
    padding: 13px;
    border: 1px solid #e9e9e2;
    border-radius: 7px;
    color: #71756b;
    background: #fafaf7;
    font-size: 11px;
    line-height: 1.6;
  }
  .document-by-id-error {
    border-color: #efd9d4;
    color: #944d43;
    background: #fbf3f1;
  }
  .document-by-id-error .query-button { justify-self: start; }
  .document-by-id-result > span {
    color: #92958b;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 9px;
  }
  .document-by-id-result strong { color: #424a3e; font-size: 12px; }
  .document-by-id-result p { margin: 0; }
  .document-by-id-metrics {
    color: #777a71;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
  }
  @media (max-width: 520px) {
    .document-by-id-demo { width: calc(100% - 32px); padding: 17px; }
  }
`

function DocumentByIdDemo() {
  const [idInput, setIdInput] = useState('1')
  const [cancelledCount, setCancelledCount] = useState(0)
  const [simulateTimeout, setSimulateTimeout] = useState(false)
  const parsedId = Number(idInput)
  const validId = Number.isInteger(parsedId) && parsedId > 0
  const id = validId ? parsedId : 1

  return (
    <section
      className="document-by-id-demo"
      aria-labelledby="document-by-id-title"
    >
      <style>{styles}</style>
      <div className="query-eyebrow">Try it 4 · Cancel and recover</div>
      <h2 id="document-by-id-title">Load one document by ID</h2>
      <p>
        Each ID change cancels the previous query. Requests have a 5-second
        timeout; 4xx errors and timeouts are not retried automatically. If the
        API is unavailable, restart it and use Retry here.
      </p>

      <div className="document-by-id-controls">
        <label>
          Document ID
          <input
            min="1"
            onChange={(event) => setIdInput(event.target.value)}
            type="number"
            value={idInput}
          />
        </label>
        <button
          className="query-button"
          onClick={() => setSimulateTimeout((current) => !current)}
          type="button"
        >
          {simulateTimeout ? 'Use normal request' : 'Test timeout'}
        </button>
      </div>

      <div className="document-by-id-metrics" aria-live="polite">
        Cancelled requests: {cancelledCount}
      </div>

      {validId ? (
        <QueryErrorResetBoundary>
          {({ reset }) => (
            <DocumentPanelErrorBoundary
              key={`${id}-${simulateTimeout}`}
              resetQueryError={reset}
            >
              <DocumentResult
                id={id}
                onCancelled={() => {
                  setCancelledCount((count) => count + 1)
                  console.info(`[Try it 4] Cancelled request for document #${id}`)
                }}
                simulateTimeout={simulateTimeout}
              />
            </DocumentPanelErrorBoundary>
          )}
        </QueryErrorResetBoundary>
      ) : (
        <div className="document-by-id-result" role="status">
          Enter a positive whole-number document ID.
        </div>
      )}
    </section>
  )
}

export default DocumentByIdDemo
