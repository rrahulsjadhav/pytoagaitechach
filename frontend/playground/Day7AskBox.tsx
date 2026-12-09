import {
  createContext,
  useContext,
  useEffect,
  useReducer,
  useRef,
  useState,
  type Dispatch,
  type FormEvent,
  type ReactNode,
} from 'react'

type AskStatus =
  | { status: 'idle' }
  | { status: 'sending' }
  | { status: 'error'; message: string }
  | { status: 'done'; answer: string }

type AskHistoryEntry = {
  id: number
  question: string
  source: 'form' | 'demo'
  status: 'pending' | 'replied' | 'failed'
  answer?: string
  error?: string
}

type AskPanelState = {
  status: AskStatus
  history: AskHistoryEntry[]
}

type AskAction =
  | { type: 'sent'; id: number; question: string; source: AskHistoryEntry['source'] }
  | { type: 'replied'; id: number; answer: string }
  | { type: 'failed'; id: number; message: string }
  | { type: 'reset' }

const initialAskState: AskPanelState = {
  status: { status: 'idle' },
  history: [],
}

function askReducer(state: AskPanelState, action: AskAction): AskPanelState {
  switch (action.type) {
    case 'sent':
      return {
        status:
          action.source === 'form'
            ? { status: 'sending' }
            : state.status,
        history: [
          ...state.history,
          {
            id: action.id,
            question: action.question,
            source: action.source,
            status: 'pending',
          },
        ],
      }
    case 'replied':
      return {
        status:
          state.history.find((entry) => entry.id === action.id)?.source ===
          'form'
            ? { status: 'done', answer: action.answer }
            : state.status,
        history: state.history.map((entry) =>
          entry.id === action.id
            ? { ...entry, status: 'replied', answer: action.answer }
            : entry,
        ),
      }
    case 'failed':
      return {
        status:
          state.history.find((entry) => entry.id === action.id)?.source ===
          'form'
            ? { status: 'error', message: action.message }
            : state.status,
        history: state.history.map((entry) =>
          entry.id === action.id
            ? { ...entry, status: 'failed', error: action.message }
            : entry,
        ),
      }
    case 'reset':
      return { ...state, status: { status: 'idle' } }
  }
}

type AskContextValue = {
  state: AskPanelState
  dispatch: Dispatch<AskAction>
}

const AskContext = createContext<AskContextValue | null>(null)

function AskProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(askReducer, initialAskState)

  return (
    <AskContext.Provider value={{ state, dispatch }}>
      {children}
    </AskContext.Provider>
  )
}

function useAsk(): AskContextValue {
  const context = useContext(AskContext)
  if (context === null) {
    throw new Error('useAsk must be used inside AskProvider.')
  }
  return context
}

type LoadedDocument = {
  id: number
  title: string
  content: string
}

type DocumentState =
  | { status: 'loading'; id: number }
  | { status: 'error'; id: number; message: string }
  | { status: 'done'; document: LoadedDocument }

function validate(question: string): string {
  const length = question.trim().length

  if (length === 0) return 'Enter a question before sending.'
  if (length < 3) return 'Use at least 3 characters.'
  if (length > 500) return 'Keep your question to 500 characters or fewer.'
  return ''
}

function fakeSend(question: string, forceFailure: boolean): Promise<string> {
  return new Promise((resolve, reject) => {
    window.setTimeout(() => {
      if (forceFailure || Math.random() < 1 / 3) {
        reject(new Error('The demo send failed. Your draft is still here to retry.'))
        return
      }

      resolve(`Got it. Your question was: “${question}”`)
    }, 800)
  })
}

function fakeLoadDocument(
  id: number,
  signal: AbortSignal,
): Promise<LoadedDocument> {
  return new Promise((resolve, reject) => {
    const delay = Math.random() * 1000
    const timeoutId = window.setTimeout(() => {
      signal.removeEventListener('abort', handleAbort)
      resolve({
        id,
        title: id === 1 ? 'Reset your password' : 'Connect to the VPN',
        content:
          id === 1
            ? 'Use the password reset link on the sign-in page. The link expires after 30 minutes.'
            : 'Open Network settings, choose Atlas VPN, and sign in with your work account.',
      })
    }, delay)

    function handleAbort() {
      window.clearTimeout(timeoutId)
      reject(new DOMException('The document request was cancelled.', 'AbortError'))
    }

    if (signal.aborted) {
      handleAbort()
      return
    }

    signal.addEventListener('abort', handleAbort, { once: true })
  })
}

const styles = `
  * { box-sizing: border-box; }
  .ask-page {
    --ink: #30352d;
    --muted: #74786d;
    --line: #e4e6dc;
    --green: #566d50;
    min-height: 100vh;
    padding: 48px 24px;
    color: var(--ink);
    background: #f8f8f5;
    font-family: var(--font-body, 'Segoe UI', sans-serif);
  }
  .ask-wrap { width: min(680px, 100%); margin: 0 auto; }
  .ask-brand {
    display: flex;
    align-items: center;
    gap: 10px;
    color: #30382e;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 19px;
    font-weight: 650;
    letter-spacing: -.7px;
  }
  .ask-brand-mark {
    display: grid;
    width: 30px;
    height: 30px;
    place-items: center;
    border-radius: 9px;
    color: #f7f8f3;
    background: #374737;
    font-size: 15px;
  }
  .ask-intro { margin: 70px 0 30px; }
  .ask-eyebrow {
    color: #78816f;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1.25px;
    text-transform: uppercase;
  }
  .ask-intro h1 {
    margin: 14px 0 11px;
    color: #292f27;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: clamp(36px, 7vw, 52px);
    font-weight: 500;
    letter-spacing: -2.4px;
    line-height: 1.08;
  }
  .ask-intro h1 span { color: #74866b; font-style: italic; }
  .ask-intro p {
    max-width: 490px;
    margin: 0;
    color: var(--muted);
    font-size: 14px;
    line-height: 1.7;
  }
  .ask-card {
    padding: 23px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: #fdfdfb;
    box-shadow: 0 12px 32px rgb(46 57 43 / 4%);
  }
  .ask-card-heading {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    margin-bottom: 17px;
  }
  .ask-card-heading h2 {
    margin: 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 17px;
    font-weight: 600;
  }
  .ask-state-pill {
    display: inline-flex;
    align-items: center;
    gap: 7px;
    padding: 6px 9px;
    border: 1px solid #e6e8df;
    border-radius: 999px;
    color: #70756a;
    background: #f7f8f4;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 9px;
    letter-spacing: .3px;
    text-transform: uppercase;
  }
  .ask-state-dot { width: 7px; height: 7px; border-radius: 50%; background: #a7aa9e; }
  .ask-state-pill[data-status='sending'] .ask-state-dot { background: #cf9a43; animation: pulse 800ms infinite alternate; }
  .ask-state-pill[data-status='error'] .ask-state-dot { background: #c36c5d; }
  .ask-state-pill[data-status='done'] .ask-state-dot { background: #78976c; }
  @keyframes pulse { to { opacity: .35; } }
  .ask-label {
    display: block;
    margin-bottom: 8px;
    color: #50564c;
    font-size: 12px;
    font-weight: 600;
  }
  .ask-textarea {
    display: block;
    width: 100%;
    min-height: 140px;
    resize: vertical;
    padding: 13px 14px;
    border: 1px solid #dfe1d8;
    border-radius: 8px;
    outline: none;
    color: #30352d;
    background: #fff;
    font: inherit;
    font-size: 13px;
    line-height: 1.6;
    transition: border-color 140ms ease, box-shadow 140ms ease;
  }
  .ask-textarea::placeholder { color: #a0a297; }
  .ask-textarea:focus { border-color: #83927b; box-shadow: 0 0 0 3px rgb(116 134 107 / 12%); }
  .ask-textarea[aria-invalid='true'] { border-color: #c36c5d; }
  .ask-textarea:disabled { color: #85877e; background: #f6f7f3; }
  .ask-field-meta {
    display: flex;
    justify-content: space-between;
    gap: 12px;
    margin-top: 7px;
    color: #888b81;
    font-size: 10px;
  }
  .ask-validation { color: #a44f43; }
  .ask-validation-placeholder { visibility: hidden; }
  .ask-actions {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 14px;
    margin-top: 19px;
  }
  .ask-failure-toggle {
    display: inline-flex;
    align-items: center;
    gap: 8px;
    color: #6d7167;
    cursor: pointer;
    font-size: 11px;
    line-height: 1.4;
  }
  .ask-failure-toggle input { accent-color: var(--green); }
  .ask-submit {
    display: inline-flex;
    min-width: 124px;
    min-height: 41px;
    align-items: center;
    justify-content: center;
    gap: 9px;
    padding: 0 15px;
    border: 0;
    border-radius: 7px;
    color: white;
    background: #435842;
    cursor: pointer;
    font: inherit;
    font-size: 12px;
    font-weight: 600;
    transition: background 140ms ease, transform 140ms ease;
  }
  .ask-submit:hover:not(:disabled) { transform: translateY(-1px); background: #354a35; }
  .ask-submit:focus-visible, .ask-failure-toggle input:focus-visible { outline: 3px solid #aebba4; outline-offset: 3px; }
  .ask-submit:disabled { cursor: wait; opacity: .62; }
  .ask-response {
    margin-top: 17px;
    padding: 12px 14px;
    border: 1px solid #e5e8df;
    border-radius: 7px;
    color: #596552;
    background: #f4f6f0;
    font-size: 12px;
    line-height: 1.6;
  }
  .ask-response[data-kind='error'] { border-color: #efd9d4; color: #944d43; background: #fbf3f1; }
  .ask-response[data-kind='idle'] { color: #777a71; }
  .ask-try3 {
    margin-top: 20px;
    padding: 21px 23px;
    border: 1px solid var(--line);
    border-radius: 12px;
    background: #fdfdfb;
  }
  .ask-try3-heading {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    gap: 14px;
    margin-bottom: 15px;
  }
  .ask-try3-heading h2 {
    margin: 6px 0 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 16px;
    font-weight: 600;
  }
  .ask-try3-heading p {
    margin: 7px 0 0;
    color: var(--muted);
    font-size: 11px;
    line-height: 1.6;
  }
  .ask-timer {
    flex: 0 0 auto;
    padding: 7px 9px;
    border: 1px solid #e6e8df;
    border-radius: 999px;
    color: #73786c;
    background: #f7f8f4;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 10px;
    font-variant-numeric: tabular-nums;
  }
  .ask-timer[data-active='true'] { color: #7d6133; border-color: #eadcc4; background: #fbf6ed; }
  .ask-doc-controls {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin: 15px 0 12px;
  }
  .ask-doc-button {
    min-height: 34px;
    padding: 0 11px;
    border: 1px solid #e1e3da;
    border-radius: 6px;
    color: #62675d;
    background: #fff;
    cursor: pointer;
    font: inherit;
    font-size: 10px;
    transition: border-color 140ms ease, background 140ms ease;
  }
  .ask-doc-button:hover { border-color: #aeb8a4; }
  .ask-doc-button[aria-pressed='true'] { color: #42543e; border-color: #b7c1ae; background: #f0f3ec; }
  .ask-doc-button:focus-visible { outline: 3px solid #aebba4; outline-offset: 2px; }
  .ask-doc-result {
    min-height: 76px;
    padding: 12px 13px;
    border: 1px solid #e9e9e2;
    border-radius: 7px;
    color: #71756b;
    background: #fafaf7;
    font-size: 11px;
    line-height: 1.65;
  }
  .ask-doc-result strong { display: block; margin-bottom: 3px; color: #424a3e; font-size: 12px; }
  .ask-doc-result[data-status='error'] { color: #944d43; border-color: #efd9d4; background: #fbf3f1; }
  .ask-doc-button:disabled { cursor: not-allowed; opacity: .5; }
  .ask-history {
    display: grid;
    gap: 9px;
    margin: 15px 0 0;
    padding: 0;
    list-style: none;
  }
  .ask-history-entry {
    padding: 11px 12px;
    border: 1px solid #e9e9e2;
    border-radius: 7px;
    background: #fafaf7;
    font-size: 11px;
    line-height: 1.6;
  }
  .ask-history-topline { display: flex; justify-content: space-between; gap: 12px; }
  .ask-history-status {
    flex: 0 0 auto;
    color: #73786c;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 9px;
    text-transform: uppercase;
  }
  .ask-history-entry p { margin: 6px 0 0; color: #66705f; }
  .ask-history-entry .ask-history-error { color: #944d43; }
  .ask-footnote {
    margin: 17px 2px 0;
    color: #909287;
    font-size: 10px;
    line-height: 1.6;
  }
  .ask-page footer {
    display: flex;
    justify-content: space-between;
    gap: 16px;
    margin-top: 54px;
    padding-top: 15px;
    border-top: 1px solid #e6e7df;
    color: #95978d;
    font-family: var(--font-mono, Consolas, monospace);
    font-size: 9px;
    letter-spacing: .8px;
    text-transform: uppercase;
  }
  @media (max-width: 520px) {
    .ask-page { padding: 28px 16px; }
    .ask-intro { margin-top: 53px; }
    .ask-card { padding: 17px; }
    .ask-actions { align-items: stretch; flex-direction: column; }
    .ask-submit { width: 100%; }
    .ask-page footer { font-size: 8px; }
  }
  @media (prefers-reduced-motion: reduce) {
    *, *::before, *::after { animation-duration: .01ms !important; transition-duration: .01ms !important; }
  }
`

function AskHistory() {
  const { state } = useAsk()

  return (
    <ol className="ask-history">
      {state.history.length === 0 ? (
        <li className="ask-footnote">
          No requests yet. Send one or try a dispatch button.
        </li>
      ) : (
        state.history.map((entry) => (
          <li className="ask-history-entry" key={entry.id}>
            <div className="ask-history-topline">
              <span>{entry.question}</span>
              <span className="ask-history-status">{entry.status}</span>
            </div>
            {entry.answer && <p>{entry.answer}</p>}
            {entry.error && <p className="ask-history-error">{entry.error}</p>}
          </li>
        ))
      )}
    </ol>
  )
}

function AskPanel() {
  const { state: askState, dispatch } = useAsk()
  const status = askState.status
  const requestId = useRef(0)
  const [question, setQuestion] = useState('')
  const [touched, setTouched] = useState(false)
  const [forceNextFailure, setForceNextFailure] = useState(false)
  const [elapsedMs, setElapsedMs] = useState(0)
  const [documentId, setDocumentId] = useState(1)
  const [documentState, setDocumentState] = useState<DocumentState>({
    status: 'loading',
    id: 1,
  })

  const validationError = validate(question)
  const showValidationError = touched && validationError !== ''
  const isSending = status.status === 'sending'
  const characterCount = question.trim().length

  useEffect(() => {
    if (!isSending) return

    console.log('[Try 3] timer setup')
    const startedAt = Date.now()
    const intervalId = window.setInterval(() => {
      setElapsedMs(Date.now() - startedAt)
    }, 100)

    return () => {
      window.clearInterval(intervalId)
      console.log('[Try 3] timer cleanup')
    }
  }, [isSending])

  useEffect(() => {
    const controller = new AbortController()
    console.log(`[Try 3] document ${documentId} effect setup`)

    fakeLoadDocument(documentId, controller.signal)
      .then((document) => {
        if (!controller.signal.aborted) {
          setDocumentState({ status: 'done', document })
        }
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return

        setDocumentState({
          status: 'error',
          id: documentId,
          message:
            error instanceof Error ? error.message : 'Could not load document.',
        })
      })

    return () => {
      console.log(`[Try 3] document ${documentId} effect cleanup`)
      controller.abort()
    }
  }, [documentId])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setTouched(true)

    if (validationError || isSending) return

    const shouldFail = forceNextFailure
    const id = ++requestId.current
    const submittedQuestion = question.trim()
    setForceNextFailure(false)
    setElapsedMs(0)
    dispatch({
      type: 'sent',
      id,
      question: submittedQuestion,
      source: 'form',
    })

    try {
      const answer = await fakeSend(submittedQuestion, shouldFail)
      setQuestion('')
      setTouched(false)
      setElapsedMs(0)
      dispatch({ type: 'replied', id, answer })
    } catch (error: unknown) {
      setElapsedMs(0)
      dispatch({
        type: 'failed',
        id,
        message:
          error instanceof Error ? error.message : 'The demo send failed.',
      })
    }
  }

  function dispatchDemoSent() {
    const id = ++requestId.current
    dispatch({
      type: 'sent',
      id,
      question: `Reducer demo request #${id}`,
      source: 'demo',
    })
  }

  const latestDemoPending = [...askState.history]
    .reverse()
    .find((entry) => entry.source === 'demo' && entry.status === 'pending')

  function dispatchDemoReply() {
    if (!latestDemoPending) return
    dispatch({
      type: 'replied',
      id: latestDemoPending.id,
      answer: 'A reply action updated this history item.',
    })
  }

  function dispatchDemoFailure() {
    if (!latestDemoPending) return
    dispatch({
      type: 'failed',
      id: latestDemoPending.id,
      message: 'A failed action updated this history item.',
    })
  }

  function handleDocumentChange(id: number) {
    if (id === documentId) return

    setDocumentState({ status: 'loading', id })
    setDocumentId(id)
  }

  function handleQuestionChange(value: string) {
    setQuestion(value)
    setTouched(true)
    if (status.status === 'done' || status.status === 'error') {
      dispatch({ type: 'reset' })
    }
  }

  let responseMessage: string
  let responseKind: 'idle' | 'error' | 'done'

  switch (status.status) {
    case 'idle':
      responseKind = 'idle'
      responseMessage = 'Your answer will appear here after you send a question.'
      break
    case 'sending':
      responseKind = 'idle'
      responseMessage = 'Sending your question… (demo delay: 800 ms)'
      break
    case 'error':
      responseKind = 'error'
      responseMessage = status.message
      break
    case 'done':
      responseKind = 'done'
      responseMessage = status.answer
      break
  }

  return (
    <main className="ask-page">
      <style>{styles}</style>
      <div className="ask-wrap">
        <div className="ask-brand" aria-label="Atlas">
          <span className="ask-brand-mark" aria-hidden="true">
            A
          </span>
          atlas
        </div>

        <header className="ask-intro">
          <div className="ask-eyebrow">Day 7 · State and forms</div>
          <h1>
            A better way
            <br />
            to <span>ask.</span>
          </h1>
          <p>
            A small AskBox demo for React state, controlled inputs, validation,
            and async feedback.
          </p>
        </header>

        <section className="ask-card" aria-labelledby="ask-title">
          <div className="ask-card-heading">
            <h2 id="ask-title">Ask Atlas</h2>
            <span className="ask-state-pill" data-status={status.status}>
              <span className="ask-state-dot" aria-hidden="true" />
              {status.status}
            </span>
          </div>

          <form onSubmit={handleSubmit} noValidate>
            <label className="ask-label" htmlFor="question">
              What would you like help with?
            </label>
            <textarea
              aria-describedby="question-help question-error"
              aria-invalid={showValidationError}
              className="ask-textarea"
              id="question"
              maxLength={500}
              onChange={(event) => handleQuestionChange(event.target.value)}
              placeholder="For example: How do I reset my VPN connection?"
              value={question}
              disabled={isSending}
            />
            <div className="ask-field-meta">
              <span
                id="question-error"
                className={
                  showValidationError
                    ? 'ask-validation'
                    : 'ask-validation-placeholder'
                }
              >
                {showValidationError
                  ? validationError
                  : 'Enter 3–500 characters.'}
              </span>
              <span id="question-help">{characterCount}/500</span>
            </div>

            <div className="ask-actions">
              <label className="ask-failure-toggle">
                <input
                  checked={forceNextFailure}
                  disabled={isSending}
                  onChange={(event) => setForceNextFailure(event.target.checked)}
                  type="checkbox"
                />
                Force next send to fail
              </label>
              <button className="ask-submit" disabled={isSending} type="submit">
                {isSending ? 'Sending…' : 'Send question'}
                {!isSending && <span aria-hidden="true">→</span>}
              </button>
            </div>
          </form>

          <div
            aria-live="polite"
            className="ask-response"
            data-kind={responseKind}
            role={responseKind === 'error' ? 'alert' : 'status'}
          >
            {responseMessage}
          </div>
          <p className="ask-footnote">
            The fake send waits 800 ms and randomly fails one time in three.
            Check “Force next send to fail” to test draft retention on demand.
          </p>
        </section>

        <section className="ask-try3" aria-labelledby="try3-title">
          <div className="ask-try3-heading">
            <div>
              <div className="ask-eyebrow">Try 3 · Effects and cleanup</div>
              <h2 id="try3-title">Watch effects do their work</h2>
              <p>
                The send timer runs only while sending. Document loads are
                cancelled when you switch IDs.
              </p>
            </div>
            <output
              aria-label="Elapsed sending time"
              className="ask-timer"
              data-active={isSending}
            >
              {isSending ? `${(elapsedMs / 1000).toFixed(1)}s` : '0.0s'}
            </output>
          </div>

          <div className="ask-doc-controls" aria-label="Choose a document">
            {[1, 2].map((id) => (
              <button
                aria-pressed={documentId === id}
                className="ask-doc-button"
                key={id}
                onClick={() => handleDocumentChange(id)}
                type="button"
              >
                Load document {id}
              </button>
            ))}
            <span className="area-status">
              <span className="status-dot" />
              {documentState.status === 'loading'
                ? `Loading #${documentState.id}`
                : documentState.status === 'error'
                  ? `Error #${documentState.id}`
                  : `Loaded #${documentState.document.id}`}
            </span>
          </div>

          <div
            aria-live="polite"
            className="ask-doc-result"
            data-status={documentState.status}
            role={documentState.status === 'error' ? 'alert' : 'status'}
          >
            {documentState.status === 'loading' ? (
              `Loading document ${documentState.id} (random delay up to 1 second)…`
            ) : documentState.status === 'error' ? (
              documentState.message
            ) : (
              <>
                <strong>
                  #{documentState.document.id} · {documentState.document.title}
                </strong>
                {documentState.document.content}
              </>
            )}
          </div>
          <p className="ask-footnote">
            Switch IDs quickly and check the browser console for effect setup
            and cleanup logs. StrictMode also runs an extra setup/cleanup cycle
            in development.
          </p>
        </section>

        <section className="ask-try3" aria-labelledby="try4-title">
          <div className="ask-try3-heading">
            <div>
              <div className="ask-eyebrow">Try 4 · Reducers and context</div>
              <h2 id="try4-title">Dispatch actions and follow the history</h2>
              <p>
                These buttons dispatch sent, replied, and failed actions. The
                history below reads shared state through context without props.
              </p>
            </div>
          </div>
          <div className="ask-doc-controls" aria-label="Reducer demo actions">
            <button
              className="ask-doc-button"
              onClick={dispatchDemoSent}
              type="button"
            >
              Dispatch sent
            </button>
            <button
              className="ask-doc-button"
              disabled={!latestDemoPending}
              onClick={dispatchDemoReply}
              type="button"
            >
              Dispatch replied
            </button>
            <button
              className="ask-doc-button"
              disabled={!latestDemoPending}
              onClick={dispatchDemoFailure}
              type="button"
            >
              Dispatch failed
            </button>
          </div>
          <AskHistory />
        </section>

        <footer>
          <span>Atlas Copilot · Try 1 + Try 2 + Try 3 + Try 4</span>
          <span>Draft stays until success</span>
        </footer>
      </div>
    </main>
  )
}

function Day7AskBox() {
  return (
    <AskProvider>
      <AskPanel />
    </AskProvider>
  )
}

export default Day7AskBox
