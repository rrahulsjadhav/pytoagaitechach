import { useRef, useState } from 'react'

type StreamStatus =
  | 'idle'
  | 'streaming'
  | 'stopping'
  | 'stopped'
  | 'complete'
  | 'failed'

type SseFrame = {
  event: string
  data: string
}

const styles = `
  .stream-ui-demo {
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
  .stream-ui-demo h2 {
    margin: 8px 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 19px;
    font-weight: 600;
  }
  .stream-ui-demo > p {
    color: #74786d;
    font-size: 12px;
    line-height: 1.6;
  }
  .stream-ui-controls { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0 12px; }
  .stream-ui-toggle {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    margin-right: auto;
    color: #50564c;
    cursor: pointer;
    font-size: 11px;
  }
  .stream-ui-toggle input { accent-color: #566d50; }
  .stream-ui-button {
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
  .stream-ui-button:hover:not(:disabled) { background: #e6ecdf; }
  .stream-ui-button:disabled { cursor: not-allowed; opacity: .55; }
  .stream-ui-status {
    padding: 9px 11px;
    border-top: 1px solid #e4e6dc;
    border-bottom: 1px solid #e4e6dc;
    color: #777a71;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
  }
  .stream-ui-status[data-status='failed'] { color: #944d43; }
  .stream-ui-output {
    min-height: 94px;
    margin-top: 12px;
    padding: 13px;
    border: 1px solid #e9e9e2;
    border-radius: 7px;
    color: #424a3e;
    background: #fafaf7;
    font-size: 13px;
    line-height: 1.8;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
  }
  .stream-ui-error {
    margin: 10px 0 0;
    color: #944d43;
    font-size: 11px;
  }
  @media (max-width: 520px) {
    .stream-ui-demo { width: calc(100% - 32px); padding: 17px; }
  }
`

function parseFrame(block: string): SseFrame | null {
  let event = 'message'
  const data: string[] = []

  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) {
      event = line.slice('event:'.length).trim()
    } else if (line.startsWith('data:')) {
      data.push(line.slice('data:'.length).trimStart())
    }
  }

  return data.length > 0 ? { event, data: data.join('\n') } : null
}

function parseJsonData(data: string): unknown {
  try {
    return JSON.parse(data) as unknown
  } catch (error: unknown) {
    if (error instanceof SyntaxError) {
      throw new Error('The server sent an invalid SSE data frame.')
    }
    throw error
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function readStringField(data: unknown, field: string): string {
  if (isRecord(data) && typeof data[field] === 'string') {
    return data[field]
  }
  throw new Error(`The server sent an SSE frame without "${field}".`)
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

function StreamIntoUiDemo() {
  const [failMode, setFailMode] = useState(false)
  const [answer, setAnswer] = useState('')
  const [status, setStatus] = useState<StreamStatus>('idle')
  const [errorMessage, setErrorMessage] = useState('')
  const controllerRef = useRef<AbortController | null>(null)

  async function startStream() {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    setStatus('streaming')
    setErrorMessage('')
    setAnswer('')

    try {
      const response = await fetch(
        `/stream?fail=${failMode ? 'true' : 'false'}`,
        { signal: controller.signal },
      )
      if (!response.ok) {
        throw new Error(`Stream request failed with HTTP ${response.status}.`)
      }
      if (!response.body) {
        throw new Error('This browser does not support streaming responses.')
      }

      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      let receivedErrorEvent = false

      while (true) {
        const { done, value } = await reader.read()
        buffer += decoder.decode(value, { stream: !done }).replace(/\r\n/g, '\n')

        let frameBoundary = buffer.indexOf('\n\n')
        while (frameBoundary !== -1) {
          const block = buffer.slice(0, frameBoundary)
          buffer = buffer.slice(frameBoundary + 2)
          const frame = parseFrame(block)
          if (frame) {
            const data = parseJsonData(frame.data)
            if (frame.event === 'word') {
              const word = readStringField(data, 'word')
              setAnswer((current) => (current ? `${current} ${word}` : word))
            } else if (frame.event === 'error') {
              setErrorMessage(readStringField(data, 'message'))
              setStatus('failed')
              receivedErrorEvent = true
              await reader.cancel()
              break
            } else if (frame.event === 'done') {
              setStatus('complete')
            }
          }
          frameBoundary = buffer.indexOf('\n\n')
        }

        if (receivedErrorEvent || done) break
      }

      if (!receivedErrorEvent && !controller.signal.aborted) {
        setStatus((current) =>
          current === 'complete' ? current : 'complete',
        )
      }
    } catch (error: unknown) {
      if (isAbortError(error)) {
        setStatus('stopped')
      } else {
        setErrorMessage(
          error instanceof Error ? error.message : 'The stream could not be read.',
        )
        setStatus('failed')
      }
    } finally {
      if (controllerRef.current === controller) {
        controllerRef.current = null
      }
    }
  }

  function stopStream() {
    if (!controllerRef.current) return
    setStatus('stopping')
    controllerRef.current.abort()
  }

  const canRetry = status === 'failed' || status === 'stopped'

  return (
    <section className="stream-ui-demo" aria-labelledby="stream-ui-title">
      <style>{styles}</style>
      <div className="query-eyebrow">Try it 6 · Stream into the UI</div>
      <h2 id="stream-ui-title">Watch the answer arrive</h2>
      <p>
        Read Try it 5’s SSE stream token by token. Stop aborts the request so
        the server can stop generating; fail mode sends an error event and
        leaves the partial answer visible.
      </p>

      <div className="stream-ui-controls">
        <label className="stream-ui-toggle">
          <input
            checked={failMode}
            disabled={status === 'streaming' || status === 'stopping'}
            onChange={(event) => setFailMode(event.target.checked)}
            type="checkbox"
          />
          Fail halfway
        </label>
        <button
          className="stream-ui-button"
          disabled={status === 'streaming' || status === 'stopping'}
          onClick={() => void startStream()}
          type="button"
        >
          Start stream
        </button>
        <button
          className="stream-ui-button"
          disabled={status !== 'streaming'}
          onClick={stopStream}
          type="button"
        >
          Stop
        </button>
        {canRetry && (
          <button
            className="stream-ui-button"
            onClick={() => void startStream()}
            type="button"
          >
            Retry
          </button>
        )}
      </div>

      <div className="stream-ui-status" data-status={status} role="status">
        Status: {status}
      </div>
      <div className="stream-ui-output" aria-label="Streamed answer" aria-live="polite">
        {answer || 'Your streamed answer will appear here.'}
      </div>
      {errorMessage && (
        <p className="stream-ui-error" role="alert">
          {errorMessage}
        </p>
      )}
    </section>
  )
}

export default StreamIntoUiDemo
