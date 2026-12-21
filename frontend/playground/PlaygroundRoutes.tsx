import {
  createContext,
  useContext,
  lazy,
  Suspense,
  useState,
  type FormEvent,
  type ReactNode,
} from 'react'
import {
  Link,
  Navigate,
  NavLink,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
  useParams,
} from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import Day7AskBox from './Day7AskBox.tsx'
import DocumentByIdDemo from './DocumentByIdDemo.tsx'
import DocumentsQueryDemo from './DocumentsQueryDemo.tsx'
import StreamIntoUiDemo from './StreamIntoUiDemo.tsx'
import VirtualizedListDemo from './VirtualizedListDemo.tsx'

const LazyChatPage = lazy(() => import('./ChatPage.tsx'))
const LazyAtlasMcpPage = lazy(() => import('./AtlasMcpPage.tsx'))

const TOKEN_STORAGE_KEY = 'atlas-playground-token'
const DISPLAY_NAME_STORAGE_KEY = 'atlas-playground-display-name'
const DEMO_TOKEN = 'atlas-playground-demo-token'

type AuthContextValue = {
  token: string | null
  displayName: string | null
  signIn: (name: string) => void
  signOut: () => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function AuthProvider({ children }: { children: ReactNode }) {
  const [token, setToken] = useState(
    () => window.localStorage.getItem(TOKEN_STORAGE_KEY),
  )
  const [displayName, setDisplayName] = useState(
    () => window.localStorage.getItem(DISPLAY_NAME_STORAGE_KEY),
  )

  function signIn(name: string) {
    const savedName = name || 'Atlas Learner'
    window.localStorage.setItem(TOKEN_STORAGE_KEY, DEMO_TOKEN)
    window.localStorage.setItem(DISPLAY_NAME_STORAGE_KEY, savedName)
    setToken(DEMO_TOKEN)
    setDisplayName(savedName)
  }

  function signOut() {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY)
    window.localStorage.removeItem(DISPLAY_NAME_STORAGE_KEY)
    setToken(null)
    setDisplayName(null)
  }

  return (
    <AuthContext.Provider value={{ token, displayName, signIn, signOut }}>
      {children}
    </AuthContext.Provider>
  )
}

function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used inside AuthProvider.')
  return context
}

const styles = `
  .playground-shell { min-height: 100vh; padding-bottom: 24px; }
  .playground-nav {
    position: sticky;
    z-index: 5;
    top: 0;
    display: flex;
    min-height: 60px;
    align-items: center;
    justify-content: space-between;
    gap: 18px;
    padding: 0 max(24px, calc((100vw - 960px) / 2));
    border-bottom: 1px solid #e4e6dc;
    background: rgb(248 248 245 / 94%);
    backdrop-filter: blur(12px);
  }
  .playground-nav-brand {
    color: #30382e;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: 15px;
    font-weight: 700;
    text-decoration: none;
  }
  .playground-nav-links { display: flex; align-items: center; gap: 16px; }
  .playground-nav-links a, .playground-nav-links button {
    padding: 6px 0;
    border: 0;
    color: #74786d;
    background: transparent;
    cursor: pointer;
    font: inherit;
    font-size: 11px;
    text-decoration: none;
  }
  .playground-nav-links a[aria-current='page'] { color: #435842; font-weight: 700; }
  .playground-nav-links a:hover, .playground-nav-links button:hover { color: #435842; }
  .route-page {
    width: min(680px, calc(100% - 48px));
    margin: 48px auto;
    color: #30352d;
    font-family: var(--font-body, 'Segoe UI', sans-serif);
  }
  .route-page h1 {
    margin: 8px 0;
    color: #353a32;
    font-family: var(--font-display, 'Segoe UI', sans-serif);
    font-size: clamp(30px, 6vw, 42px);
    font-weight: 550;
    letter-spacing: -1.5px;
  }
  .route-page > p { color: #74786d; font-size: 13px; line-height: 1.7; }
  .route-page a { color: #435842; }
  .route-card {
    margin-top: 20px;
    padding: 22px;
    border: 1px solid #e4e6dc;
    border-radius: 12px;
    background: #fdfdfb;
  }
  .route-card label { display: grid; gap: 7px; color: #50564c; font-size: 12px; }
  .route-card input {
    min-height: 40px;
    padding: 0 11px;
    border: 1px solid #dfe1d8;
    border-radius: 7px;
    font: inherit;
  }
  .route-button {
    min-height: 39px;
    margin-top: 14px;
    padding: 0 14px;
    border: 0;
    border-radius: 7px;
    color: white;
    background: #435842;
    cursor: pointer;
    font: inherit;
    font-size: 12px;
    font-weight: 600;
  }
  .route-button:hover { background: #354a35; }
  .route-notice {
    margin-top: 14px;
    padding: 11px 12px;
    border-radius: 7px;
    color: #596552;
    background: #f0f3ec;
    font-size: 11px;
    line-height: 1.6;
  }
  .route-notice[data-kind='error'] { color: #944d43; background: #fbf3f1; }
  .route-doc-link { display: inline-block; margin-top: 12px; font-size: 12px; }
  @media (max-width: 520px) {
    .playground-nav { padding: 0 16px; }
    .playground-nav-links { gap: 10px; }
    .playground-nav-links a, .playground-nav-links button { font-size: 10px; }
    .route-page { width: calc(100% - 32px); margin-top: 32px; }
  }
`

function Layout() {
  const { token, signOut } = useAuth()

  return (
    <div className="playground-shell">
      <style>{styles}</style>
      <nav className="playground-nav" aria-label="Main navigation">
        <NavLink className="playground-nav-brand" to="/">
          Atlas Playground
        </NavLink>
        <div className="playground-nav-links">
          <NavLink end to="/">Home</NavLink>
          <NavLink to="/documents">Documents</NavLink>
          <NavLink to="/atlas">Atlas MCP</NavLink>
          {token ? (
            <>
              <NavLink to="/chat">Chat</NavLink>
              <button onClick={signOut} type="button">Sign out</button>
            </>
          ) : (
            <NavLink to="/sign-in">Sign in</NavLink>
          )}
        </div>
      </nav>
      <Outlet />
    </div>
  )
}

function HomePage() {
  return (
    <>
      <Day7AskBox />
      <StreamIntoUiDemo />
    </>
  )
}

function DocumentsPage() {
  return (
    <>
      <DocumentsQueryDemo />
      <DocumentByIdDemo />
      <VirtualizedListDemo />
    </>
  )
}

type DocumentRecord = {
  id: number
  title: string
  content: string
}

async function fetchDocument(id: string): Promise<DocumentRecord> {
  const response = await fetch(`/api/documents/${encodeURIComponent(id)}`)
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail =
      typeof body === 'object' &&
      body !== null &&
      'detail' in body &&
      typeof body.detail === 'string'
        ? body.detail
        : response.statusText
    throw new Error(`HTTP ${response.status}: ${detail}`)
  }
  return response.json() as Promise<DocumentRecord>
}

function DocumentDetailPage() {
  const { id = '' } = useParams()
  const documentQuery = useQuery({
    queryKey: ['document-route', id],
    queryFn: () => fetchDocument(id),
    retry: false,
  })

  return (
    <main className="route-page">
      <div className="query-eyebrow">Document details</div>
      {documentQuery.isPending ? (
        <h1>Loading document #{id}…</h1>
      ) : documentQuery.isError ? (
        <>
          <h1>Document unavailable</h1>
          <p role="alert">{documentQuery.error.message}</p>
        </>
      ) : (
        <>
          <h1>{documentQuery.data.title}</h1>
          <p>Document #{documentQuery.data.id}</p>
          <section className="route-card">
            <p>{documentQuery.data.content}</p>
            <Link className="route-doc-link" to="/documents">
              ← Back to documents
            </Link>
          </section>
        </>
      )}
    </main>
  )
}

function SignInPage() {
  const { token, signIn } = useAuth()
  const location = useLocation()
  const navigate = useNavigate()
  const state = location.state
  const returnTo =
    typeof state === 'object' &&
    state !== null &&
    'from' in state &&
    typeof state.from === 'object' &&
    state.from !== null &&
    'pathname' in state.from &&
    typeof state.from.pathname === 'string'
      ? state.from.pathname
      : '/chat'
  const [displayName, setDisplayName] = useState('Atlas Learner')

  if (token) return <Navigate replace to={returnTo} />

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    signIn(displayName.trim())
    navigate(returnTo, { replace: true })
  }

  return (
    <main className="route-page">
      <div className="query-eyebrow">Playground authentication</div>
      <h1>Sign in to continue</h1>
      <p>
        This is a fake sign-in for route-guard practice. It creates a local
        demo bearer token; do not use it as real authentication.
      </p>
      <form className="route-card" onSubmit={handleSubmit}>
        <label>
          Display name
          <input
            onChange={(event) => setDisplayName(event.target.value)}
            required
            value={displayName}
          />
        </label>
        <button className="route-button" type="submit">
          Sign in and return
        </button>
      </form>
    </main>
  )
}

function RequireAuth() {
  const { token } = useAuth()
  const location = useLocation()

  if (!token) {
    return (
      <Navigate
        replace
        to="/sign-in"
        state={{ from: { pathname: location.pathname } }}
      />
    )
  }

  return <Outlet />
}

function LazyChatRoute() {
  const { token, displayName, signOut } = useAuth()
  if (!token) return null

  return (
    <Suspense
      fallback={
        <main className="route-page" role="status">
          Loading chat…
        </main>
      }
    >
      <LazyChatPage
        displayName={displayName}
        onSignOut={signOut}
        token={token}
      />
    </Suspense>
  )
}

function LazyAtlasMcpRoute() {
  return (
    <Suspense
      fallback={
        <main className="route-page" role="status">
          Loading Atlas MCP workspace…
        </main>
      }
    >
      <LazyAtlasMcpPage />
    </Suspense>
  )
}

function NotFoundPage() {
  return (
    <main className="route-page">
      <h1>Page not found</h1>
      <p>This route is not part of the playground.</p>
      <Link to="/">Return home</Link>
    </main>
  )
}

export function PlaygroundRoutes() {
  return (
    <AuthProvider>
      <Routes>
        <Route element={<Layout />}>
          <Route element={<HomePage />} index />
          <Route element={<LazyAtlasMcpRoute />} path="atlas" />
          <Route element={<DocumentsPage />} path="documents" />
          <Route element={<DocumentDetailPage />} path="documents/:id" />
          <Route element={<SignInPage />} path="sign-in" />
          <Route element={<RequireAuth />}>
            <Route element={<LazyChatRoute />} path="chat" />
          </Route>
          <Route element={<NotFoundPage />} path="*" />
        </Route>
      </Routes>
    </AuthProvider>
  )
}

export default PlaygroundRoutes
