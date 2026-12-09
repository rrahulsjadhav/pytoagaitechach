import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import {
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

type DocumentRecord = {
  id: number
  title: string
  content: string
}

type DocumentInput = {
  title: string
  content: string
}

class DocumentsApiError extends Error {
  readonly status: number

  constructor(
    message: string,
    status: number,
  ) {
    super(message)
    this.name = 'DocumentsApiError'
    this.status = status
  }
}

const documentsQueryKey = ['documents']

async function getApiError(response: Response): Promise<DocumentsApiError> {
  let message = response.statusText || `Request failed (${response.status}).`
  const responseText = await response.text()

  if (responseText) {
    try {
      const body: unknown = JSON.parse(responseText)
      if (typeof body === 'object' && body !== null && 'detail' in body) {
        const { detail } = body
        message =
          typeof detail === 'string'
            ? detail
            : JSON.stringify(detail) ?? String(detail)
      }
    } catch (error: unknown) {
      if (!(error instanceof SyntaxError)) throw error
    }
  }

  return new DocumentsApiError(message, response.status)
}

function shouldRetry(failureCount: number, error: unknown): boolean {
  if (
    error instanceof DocumentsApiError &&
    error.status >= 400 &&
    error.status < 500
  ) {
    return false
  }

  return failureCount < 2
}

async function fetchDocuments(): Promise<DocumentRecord[]> {
  const response = await fetch('/api/documents?limit=100')
  if (!response.ok) throw await getApiError(response)
  return response.json() as Promise<DocumentRecord[]>
}

async function postDocument(input: DocumentInput): Promise<DocumentRecord> {
  const response = await fetch('/api/documents', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(input),
  })
  if (!response.ok) throw await getApiError(response)
  return response.json() as Promise<DocumentRecord>
}

const styles = `
  .query-demo {
    --query-ink: #30352d;
    --query-muted: #74786d;
    --query-line: #e4e6dc;
    width: min(680px, calc(100% - 48px));
    margin: 0 auto 48px;
    padding: 23px;
    border: 1px solid var(--query-line);
    border-radius: 12px;
    color: var(--query-ink);
    background: #fdfdfb;
    box-shadow: 0 12px 32px rgb(46 57 43 / 4%);
    font-family: var(--font-body, 'Segoe UI', sans-serif);
  }
  .query-demo h2 {
    margin: 8px 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 19px;
    font-weight: 600;
  }
  .query-demo p { color: var(--query-muted); font-size: 12px; line-height: 1.6; }
  .query-demo .query-eyebrow {
    color: #78816f;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.1px;
    text-transform: uppercase;
  }
  .query-form { display: grid; gap: 12px; margin: 18px 0; }
  .query-form label { display: grid; gap: 6px; color: #50564c; font-size: 11px; font-weight: 600; }
  .query-form input, .query-form textarea {
    width: 100%;
    padding: 10px 11px;
    border: 1px solid #dfe1d8;
    border-radius: 7px;
    color: var(--query-ink);
    background: white;
    font: inherit;
    font-size: 12px;
  }
  .query-form textarea { min-height: 75px; resize: vertical; }
  .query-buttons { display: flex; flex-wrap: wrap; gap: 8px; }
  .query-button {
    min-height: 35px;
    padding: 0 12px;
    border: 1px solid #b7c1ae;
    border-radius: 6px;
    color: #42543e;
    background: #f0f3ec;
    cursor: pointer;
    font: inherit;
    font-size: 11px;
    font-weight: 600;
  }
  .query-button:hover:not(:disabled) { background: #e6ecdf; }
  .query-button:disabled { cursor: wait; opacity: .58; }
  .query-button-danger { border-color: #ead9d4; color: #944d43; background: #fbf3f1; }
  .query-metrics {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
    padding: 10px 0;
    border-top: 1px solid var(--query-line);
    border-bottom: 1px solid var(--query-line);
    color: #777a71;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
  }
  .query-error { padding: 10px 12px; border-radius: 7px; color: #944d43; background: #fbf3f1; font-size: 11px; }
  .query-list { display: grid; gap: 9px; margin: 14px 0 0; padding: 0; list-style: none; }
  .query-document { padding: 11px 12px; border: 1px solid #e9e9e2; border-radius: 7px; background: #fafaf7; }
  .query-document .query-doc-title { display: block; color: #424a3e; font-size: 12px; font-weight: 700; text-decoration: none; }
  .query-document .query-doc-title:hover { text-decoration: underline; }
  .query-document span { color: #92958b; font-family: var(--font-mono, Consolas, monospace); font-size: 9px; }
  .query-document p { margin: 5px 0 0; }
  @media (max-width: 520px) { .query-demo { width: calc(100% - 32px); padding: 17px; } }
`

function DocumentsQueryDemo() {
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [getRequestCount, setGetRequestCount] = useState(0)
  const [postRequestCount, setPostRequestCount] = useState(0)

  const documentsQuery = useQuery<DocumentRecord[], DocumentsApiError>({
    queryKey: documentsQueryKey,
    queryFn: async () => {
      setGetRequestCount((count) => count + 1)
      return fetchDocuments()
    },
    retry: shouldRetry,
  })

  const createMutation = useMutation<
    DocumentRecord,
    DocumentsApiError,
    DocumentInput
  >({
    mutationFn: async (input: DocumentInput) => {
      setPostRequestCount((count) => count + 1)
      return postDocument(input)
    },
    retry: shouldRetry,
    onSuccess: (createdDocument) => {
      queryClient.setQueryData<DocumentRecord[]>(
        documentsQueryKey,
        (documents) => [...(documents ?? []), createdDocument],
      )
      setTitle('')
      setContent('')
    },
  })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    createMutation.mutate({ title: title.trim(), content: content.trim() })
  }

  function sendInvalidRequest() {
    createMutation.mutate({ title: '', content: '' })
  }

  const lastUpdated = documentsQuery.dataUpdatedAt
    ? new Date(documentsQuery.dataUpdatedAt).toLocaleTimeString()
    : 'not yet'

  return (
    <section className="query-demo" aria-labelledby="query-demo-title">
      <style>{styles}</style>
      <div className="query-eyebrow">TanStack Query · useQuery + useMutation</div>
      <h2 id="query-demo-title">Documents, cached and refreshed</h2>
      <p>
        The list stays fresh for one minute. Refocus this tab during that time:
        React Query should use the cache without another GET. Creating a
        document updates the list immediately without a reload.
      </p>

      <form className="query-form" onSubmit={handleSubmit}>
        <label>
          Title
          <input
            onChange={(event) => setTitle(event.target.value)}
            required
            value={title}
          />
        </label>
        <label>
          Content
          <textarea
            onChange={(event) => setContent(event.target.value)}
            required
            value={content}
          />
        </label>
        <div className="query-buttons">
          <button
            className="query-button"
            disabled={createMutation.isPending}
            type="submit"
          >
            {createMutation.isPending ? 'Adding…' : 'Add document'}
          </button>
          <button
            className="query-button query-button-danger"
            disabled={createMutation.isPending}
            onClick={sendInvalidRequest}
            type="button"
          >
            Test invalid request (422)
          </button>
        </div>
      </form>

      <div className="query-metrics" aria-live="polite">
        <span>GET requests: {getRequestCount}</span>
        <span>POST requests: {postRequestCount}</span>
        <span>List last fetched: {lastUpdated}</span>
        <span>
          {documentsQuery.isFetching ? 'Fetching…' : 'Query idle'}
        </span>
      </div>

      {createMutation.isError && (
        <p className="query-error" role="alert">
          POST {createMutation.error.status}: {createMutation.error.message}
          {createMutation.error.status === 422 &&
            ' No retry was made for this validation error.'}
        </p>
      )}
      {documentsQuery.isError && (
        <p className="query-error" role="alert">
          GET failed: {documentsQuery.error.message}
        </p>
      )}

      {documentsQuery.isPending ? (
        <p role="status">Loading documents…</p>
      ) : (
        <ul className="query-list">
          {(documentsQuery.data ?? []).map((document) => (
            <li className="query-document" key={document.id}>
              <span>Document #{document.id}</span>
              <Link className="query-doc-title" to={`/documents/${document.id}`}>
                {document.title}
              </Link>
              <p>{document.content}</p>
            </li>
          ))}
          {documentsQuery.data?.length === 0 && (
            <li className="query-document">
              <p>No documents yet. Add one above.</p>
            </li>
          )}
        </ul>
      )}
    </section>
  )
}

export default DocumentsQueryDemo
