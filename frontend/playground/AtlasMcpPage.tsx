import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from 'react'
import { useQuery } from '@tanstack/react-query'

type McpTool = {
  name: string
  description: string
  inputSchema: {
    type?: string
    properties?: Record<string, unknown>
    required?: string[]
  }
}

type McpPrompt = {
  name: string
  title: string
  description: string
}

type ServerDetails = {
  transport: string
  tools: McpTool[]
  prompts: McpPrompt[]
}

type InspectorData = Record<'tracker' | 'files', ServerDetails>
type ChatMessage = { id: number; role: 'user' | 'assistant'; content: string }
type Activity = { id: number; label: string; detail: string; failed?: boolean }
type AgentEvent =
  | { type: 'token'; text: string }
  | { type: 'tool_start'; name: string; arguments: string }
  | { type: 'tool_result'; name: string; is_error: boolean }
  | { type: 'error'; message: string }
  | { type: 'done' }

const sampleGoals = [
  'Check the status of ticket 1205',
  'List the open tickets and summarize the most urgent ones',
  'Create a high priority hardware ticket for VPN disconnects',
]

const styles = `
  .atlas-workspace {
    --atlas-ink: #202a25;
    --atlas-muted: #7d8880;
    --atlas-line: #e7eae3;
    --atlas-green: #315d49;
    display: grid;
    height: calc(100vh - 60px);
    min-height: 620px;
    grid-template-columns: 220px minmax(360px, 1fr) 370px;
    overflow: hidden;
    color: var(--atlas-ink);
    background: #f7f8f5;
    font-family: var(--font-body, 'Segoe UI', sans-serif);
  }
  .atlas-rail {
    display: flex;
    flex-direction: column;
    padding: 22px 14px;
    color: #eaf0e8;
    background: #17241e;
  }
  .atlas-rail-brand { display: flex; align-items: center; gap: 10px; padding: 4px 8px 26px; }
  .atlas-brand-mark {
    display: grid; width: 34px; height: 34px; place-items: center;
    border: 1px solid #587362; border-radius: 11px; color: #d3e2d2;
    background: #304d3c; font-size: 15px; font-weight: 700;
  }
  .atlas-brand-title { font-family: var(--font-display, 'Segoe UI', sans-serif); font-size: 14px; font-weight: 700; }
  .atlas-brand-subtitle { margin-top: 2px; color: #9baa9d; font-size: 10px; }
  .atlas-rail-label {
    margin: 12px 9px 8px; color: #8c9b8f; font-family: var(--font-mono, monospace);
    font-size: 9px; letter-spacing: 1.1px; text-transform: uppercase;
  }
  .atlas-rail-button {
    display: flex; width: 100%; align-items: center; gap: 10px; padding: 10px 11px;
    border: 0; border-radius: 8px; color: #d8e1d9; background: transparent;
    cursor: pointer; font: inherit; font-size: 11px; text-align: left;
  }
  .atlas-rail-button:hover, .atlas-rail-button[data-active='true'] { color: #fff; background: #2b4034; }
  .atlas-rail-symbol { width: 18px; color: #a8c1aa; font-size: 14px; text-align: center; }
  .atlas-rail-footer { margin-top: auto; padding: 12px 8px 4px; border-top: 1px solid #304038; }
  .atlas-identity { display: flex; align-items: center; gap: 9px; color: #d8e1d9; font-size: 10px; }
  .atlas-avatar {
    display: grid; width: 29px; height: 29px; place-items: center; border-radius: 50%;
    color: #e6efe2; background: #46634f; font-size: 10px; font-weight: 700;
  }
  .atlas-identity small { display: block; margin-top: 3px; color: #93a398; font-size: 9px; }
  .atlas-conversation { display: flex; min-width: 0; flex-direction: column; background: #fbfcf9; }
  .atlas-topbar {
    display: flex; min-height: 64px; align-items: center; justify-content: space-between;
    gap: 12px; padding: 0 25px; border-bottom: 1px solid var(--atlas-line);
  }
  .atlas-breadcrumb { display: flex; align-items: center; gap: 8px; color: var(--atlas-muted); font-size: 10px; }
  .atlas-breadcrumb strong { color: #39453d; font-weight: 650; }
  .atlas-connection { display: flex; align-items: center; gap: 7px; color: #6b796e; font-size: 9px; }
  .atlas-pulse { width: 7px; height: 7px; border-radius: 50%; background: #67a178; box-shadow: 0 0 0 3px #e8f1e9; }
  .atlas-chat-scroll { flex: 1; overflow: auto; padding: 35px max(24px, calc((100% - 690px) / 2)); }
  .atlas-welcome { width: min(660px, 100%); margin: 8vh auto 0; }
  .atlas-kicker { color: #829182; font-family: var(--font-mono, monospace); font-size: 9px; letter-spacing: 1.4px; text-transform: uppercase; }
  .atlas-welcome h1 { margin: 13px 0 10px; color: #27382d; font-family: var(--font-display, sans-serif); font-size: clamp(30px, 4vw, 43px); font-weight: 600; letter-spacing: -1.7px; }
  .atlas-welcome > p { max-width: 490px; margin: 0; color: #78827a; font-size: 12px; line-height: 1.8; }
  .atlas-suggestions { display: grid; grid-template-columns: repeat(3, 1fr); gap: 9px; margin-top: 30px; }
  .atlas-suggestion {
    min-height: 88px; padding: 13px; border: 1px solid #e4e9e1; border-radius: 10px;
    color: #536157; background: white; cursor: pointer; font: inherit; font-size: 10px;
    line-height: 1.55; text-align: left; transition: border-color .16s, transform .16s;
  }
  .atlas-suggestion:hover { transform: translateY(-2px); border-color: #9eb4a0; }
  .atlas-suggestion span { display: block; margin-bottom: 12px; color: #84a18a; font-size: 13px; }
  .atlas-messages { display: grid; width: min(690px, 100%); gap: 21px; margin: 0 auto; }
  .atlas-message { display: flex; align-items: flex-start; gap: 10px; }
  .atlas-message[data-role='user'] { justify-content: flex-end; }
  .atlas-message-icon {
    display: grid; width: 27px; height: 27px; flex: 0 0 27px; place-items: center;
    border-radius: 9px; color: #e7f0e5; background: #315d49; font-size: 10px; font-weight: 700;
  }
  .atlas-message[data-role='user'] .atlas-message-icon { order: 2; color: #506052; background: #e8ede6; }
  .atlas-message-bubble {
    max-width: min(82%, 580px); padding: 12px 14px; border: 1px solid #e9ece6;
    border-radius: 4px 12px 12px; color: #46534a; background: white;
    font-size: 11px; line-height: 1.75; white-space: pre-wrap; overflow-wrap: anywhere;
  }
  .atlas-message[data-role='user'] .atlas-message-bubble { border-color: #e3ebe1; border-radius: 12px 4px 12px 12px; background: #eff4ed; }
  .atlas-message-bubble[data-error='true'] { color: #a04b43; background: #fff8f5; }
  .atlas-typing { display: inline-flex; gap: 4px; padding: 4px 0; }
  .atlas-typing i { width: 5px; height: 5px; border-radius: 50%; background: #91a495; animation: atlas-dot 1s infinite alternate; }
  .atlas-typing i:nth-child(2) { animation-delay: .2s; } .atlas-typing i:nth-child(3) { animation-delay: .4s; }
  @keyframes atlas-dot { to { opacity: .3; transform: translateY(-3px); } }
  .atlas-compose-area { padding: 12px 24px 18px; }
  .atlas-compose { width: min(690px, 100%); margin: 0 auto; padding: 12px 13px 10px; border: 1px solid #e0e6dd; border-radius: 13px; background: white; box-shadow: 0 5px 20px #334c3810; }
  .atlas-compose textarea { display: block; width: 100%; min-height: 50px; resize: vertical; border: 0; outline: 0; color: #35443a; background: transparent; font: inherit; font-size: 11px; line-height: 1.6; }
  .atlas-compose textarea::placeholder { color: #9aa49b; }
  .atlas-compose-footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
  .atlas-compose-hint { color: #9aa39b; font-size: 9px; }
  .atlas-send {
    display: inline-flex; min-width: 75px; min-height: 31px; align-items: center; justify-content: center;
    gap: 7px; padding: 0 12px; border: 0; border-radius: 7px; color: white; background: #315d49;
    cursor: pointer; font: inherit; font-size: 10px; font-weight: 650;
  }
  .atlas-send:disabled { cursor: not-allowed; opacity: .55; }
  .atlas-inspector { display: flex; min-width: 0; flex-direction: column; border-left: 1px solid var(--atlas-line); background: #fff; }
  .atlas-inspector-head { padding: 21px 19px 0; }
  .atlas-inspector-title-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
  .atlas-inspector-title { margin: 0; color: #334238; font-family: var(--font-display, sans-serif); font-size: 15px; font-weight: 650; letter-spacing: -.3px; }
  .atlas-refresh {
    display: grid; width: 28px; height: 28px; place-items: center; border: 1px solid #e7ebe5;
    border-radius: 7px; color: #6b7b6e; background: #fff; cursor: pointer; font-size: 13px;
  }
  .atlas-inspector-subtitle { margin: 6px 0 15px; color: #8a938c; font-size: 9px; }
  .atlas-tabs { display: flex; gap: 17px; border-bottom: 1px solid #edf0ea; }
  .atlas-tab { position: relative; padding: 9px 0 10px; border: 0; color: #8b948d; background: transparent; cursor: pointer; font: inherit; font-size: 10px; }
  .atlas-tab[data-active='true'] { color: #315d49; font-weight: 650; }
  .atlas-tab[data-active='true']::after { position: absolute; right: 0; bottom: -1px; left: 0; height: 2px; background: #568063; content: ''; }
  .atlas-inspector-body { min-height: 0; flex: 1; overflow: auto; padding: 14px 15px 20px; }
  .atlas-server-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin: 0 2px 10px; }
  .atlas-server-name { color: #445247; font-size: 10px; font-weight: 650; }
  .atlas-server-tag { padding: 4px 6px; border-radius: 5px; color: #718174; background: #f1f4ef; font-family: var(--font-mono, monospace); font-size: 8px; }
  .atlas-tool-list { display: grid; gap: 7px; }
  .atlas-tool-card { overflow: hidden; border: 1px solid #e9ece6; border-radius: 8px; }
  .atlas-tool-select {
    display: flex; width: 100%; align-items: center; justify-content: space-between; gap: 8px;
    padding: 10px; border: 0; color: #49564b; background: #fff; cursor: pointer; text-align: left;
  }
  .atlas-tool-select:hover, .atlas-tool-select[data-active='true'] { background: #f6f8f4; }
  .atlas-tool-name { font-family: var(--font-mono, monospace); font-size: 9px; }
  .atlas-tool-desc { margin-top: 4px; color: #909991; font-size: 8px; line-height: 1.45; }
  .atlas-tool-chevron { color: #9ba69d; font-size: 11px; }
  .atlas-tool-editor { padding: 10px; border-top: 1px solid #edf0ea; background: #fbfcfa; }
  .atlas-field-label { display: block; margin-bottom: 6px; color: #768178; font-size: 9px; }
  .atlas-json-input {
    width: 100%; min-height: 92px; padding: 9px; resize: vertical; border: 1px solid #e5e9e2;
    border-radius: 6px; color: #45554a; background: white; font-family: var(--font-mono, monospace);
    font-size: 9px; line-height: 1.6;
  }
  .atlas-run-tool {
    min-height: 29px; margin-top: 8px; padding: 0 10px; border: 0; border-radius: 6px;
    color: white; background: #486950; cursor: pointer; font: inherit; font-size: 9px; font-weight: 600;
  }
  .atlas-run-tool:disabled { cursor: wait; opacity: .6; }
  .atlas-result { max-height: 190px; overflow: auto; margin: 9px 0 0; padding: 9px; border-radius: 6px; color: #58665b; background: #eef3ed; font-family: var(--font-mono, monospace); font-size: 8px; line-height: 1.55; white-space: pre-wrap; overflow-wrap: anywhere; }
  .atlas-prompts-list { display: grid; gap: 8px; }
  .atlas-prompt-card { padding: 11px; border: 1px solid #e8ece6; border-radius: 8px; }
  .atlas-prompt-name { color: #46574a; font-family: var(--font-mono, monospace); font-size: 9px; }
  .atlas-prompt-card p { margin: 6px 0 10px; color: #8a938b; font-size: 9px; line-height: 1.5; }
  .atlas-prompt-card input { width: 100%; min-height: 32px; padding: 0 8px; border: 1px solid #e5e9e2; border-radius: 6px; font: inherit; font-size: 9px; }
  .atlas-activity { margin-top: 16px; padding-top: 13px; border-top: 1px solid #edf0ea; }
  .atlas-activity-title { margin: 0 0 9px; color: #7b877d; font-family: var(--font-mono, monospace); font-size: 8px; letter-spacing: .8px; text-transform: uppercase; }
  .atlas-activity-item { display: grid; grid-template-columns: 8px 1fr; gap: 7px; padding: 6px 0; color: #738076; font-size: 8px; line-height: 1.5; }
  .atlas-activity-dot { width: 6px; height: 6px; margin-top: 3px; border-radius: 50%; background: #7eaa83; }
  .atlas-activity-item[data-failed='true'] .atlas-activity-dot { background: #d77d6e; }
  .atlas-activity-item strong { display: block; color: #566459; font-family: var(--font-mono, monospace); font-size: 8px; font-weight: 500; }
  .atlas-status { padding: 10px; color: #768178; font-size: 9px; line-height: 1.5; }
  .atlas-status[data-error='true'] { color: #a04b43; }
  @media (max-width: 1080px) {
    .atlas-workspace { grid-template-columns: 64px minmax(320px, 1fr) 330px; }
    .atlas-rail { align-items: center; padding-right: 7px; padding-left: 7px; }
    .atlas-rail-brand { padding-right: 0; padding-left: 0; }
    .atlas-brand-copy, .atlas-rail-label, .atlas-rail-button span:not(.atlas-rail-symbol), .atlas-identity-copy { display: none; }
    .atlas-rail-button { justify-content: center; padding: 11px 8px; }
    .atlas-rail-symbol { width: auto; font-size: 16px; }
    .atlas-identity { justify-content: center; }
  }
  @media (max-width: 760px) {
    .atlas-workspace { height: auto; min-height: calc(100vh - 60px); grid-template-columns: 52px minmax(0, 1fr); overflow: visible; }
    .atlas-inspector { position: fixed; z-index: 8; top: 60px; right: 0; bottom: 0; width: min(370px, calc(100vw - 52px)); box-shadow: -12px 0 32px #1e35201a; }
    .atlas-inspector[data-hidden='true'] { display: none; }
    .atlas-topbar { min-height: 56px; padding: 0 15px; }
    .atlas-chat-scroll { min-height: 440px; padding: 25px 15px; }
    .atlas-welcome { margin-top: 4vh; }
    .atlas-suggestions { grid-template-columns: 1fr; }
    .atlas-suggestion { min-height: 54px; }
    .atlas-suggestion span { display: inline; margin-right: 8px; }
    .atlas-compose-area { padding: 10px 12px 15px; }
    .atlas-compose-hint { display: none; }
  }
`

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail =
      typeof body === 'object' &&
      body !== null &&
      'detail' in body &&
      typeof body.detail === 'string'
        ? body.detail
        : response.statusText
    throw new Error(detail || `Request failed with HTTP ${response.status}.`)
  }
  return response.json() as Promise<T>
}

function parseAgentEvent(value: unknown): AgentEvent | null {
  if (typeof value !== 'object' || value === null || !('type' in value)) {
    return null
  }
  if (value.type === 'token' && 'text' in value && typeof value.text === 'string') {
    return { type: 'token', text: value.text }
  }
  if (value.type === 'tool_start' && 'name' in value && typeof value.name === 'string') {
    return {
      type: 'tool_start',
      name: value.name,
      arguments: 'arguments' in value ? String(value.arguments) : '',
    }
  }
  if (value.type === 'tool_result' && 'name' in value && typeof value.name === 'string') {
    return {
      type: 'tool_result',
      name: value.name,
      is_error: 'is_error' in value && value.is_error === true,
    }
  }
  if (value.type === 'error' && 'message' in value && typeof value.message === 'string') {
    return { type: 'error', message: value.message }
  }
  if (value.type === 'done') return { type: 'done' }
  return null
}

function getToolInput(tool: McpTool): string {
  const defaults: Record<string, Record<string, string | number>> = {
    get_ticket_status: { ticket_id: '1205' },
    list_open_tickets: { limit: 10 },
    create_ticket: {
      title: 'VPN disconnects frequently',
      priority: 'high',
      category: 'hardware',
      tags: 'vpn; network',
    },
    list_files: { path: '.' },
    read_file: { path: 'README.md' },
    write_file: { path: 'notes.txt', content: 'Add a note here.' },
  }
  return JSON.stringify(defaults[tool.name] ?? {}, null, 2)
}

function AtlasMcpPage() {
  const [activeTab, setActiveTab] = useState<'tools' | 'prompts'>('tools')
  const [selectedTool, setSelectedTool] = useState('')
  const [toolArguments, setToolArguments] = useState('{}')
  const [toolResult, setToolResult] = useState('')
  const [toolBusy, setToolBusy] = useState(false)
  const [promptGoal, setPromptGoal] = useState('List all open tickets')
  const [promptResult, setPromptResult] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [activities, setActivities] = useState<Activity[]>([])
  const [goal, setGoal] = useState('')
  const [sending, setSending] = useState(false)
  const [inspectorOpen, setInspectorOpen] = useState(
    () => window.innerWidth > 760,
  )
  const [errorMessage, setErrorMessage] = useState('')
  const nextId = useRef(0)
  const scrollRef = useRef<HTMLDivElement>(null)
  const inspectorQuery = useQuery<InspectorData, Error>({
    queryKey: ['atlas-mcp-inspector'],
    queryFn: async () =>
      readJson<InspectorData>(await fetch('/api/ui/inspect')),
    retry: false,
  })
  const inspector = inspectorQuery.data ?? null
  const inspectError = inspectorQuery.error?.message ?? ''
  const selectedToolName =
    selectedTool || inspector?.tracker.tools[0]?.name || ''
  const activeTool = useMemo(() => {
    const allTools = [
      ...(inspector?.tracker.tools ?? []),
      ...(inspector?.files.tools ?? []),
    ]
    return allTools.find((tool) => tool.name === selectedToolName) ?? null
  }, [inspector, selectedToolName])
  const effectiveToolArguments =
    toolArguments === '{}' && activeTool
      ? getToolInput(activeTool)
      : toolArguments

  useEffect(() => {
    if (scrollRef.current) scrollRef.current.scrollTop = scrollRef.current.scrollHeight
  }, [messages])

  function chooseTool(tool: McpTool) {
    setSelectedTool(tool.name)
    setToolArguments(getToolInput(tool))
    setToolResult('')
  }

  async function runTool(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!activeTool) return
    setToolBusy(true)
    setToolResult('')
    try {
      const args: unknown = JSON.parse(effectiveToolArguments)
      if (typeof args !== 'object' || args === null || Array.isArray(args)) {
        throw new Error('Tool arguments must be a JSON object.')
      }
      const server = inspector?.tracker.tools.some(
        (tool) => tool.name === activeTool.name,
      )
        ? 'tracker'
        : 'files'
      const result = await readJson<{
        isError: boolean
        content: string[]
        structuredContent: unknown
      }>(
        await fetch('/api/ui/tool-call', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ server, name: activeTool.name, arguments: args }),
        }),
      )
      setToolResult(JSON.stringify(result, null, 2))
      setActivities((current) => [
        {
          id: ++nextId.current,
          label: activeTool.name,
          detail: result.isError ? 'Tool returned an error' : 'Tool completed',
          failed: result.isError,
        },
        ...current,
      ].slice(0, 8))
      if (activeTool.name === 'create_ticket') {
        await inspectorQuery.refetch()
      }
    } catch (error) {
      setToolResult(
        error instanceof Error ? error.message : 'Tool call failed.',
      )
    } finally {
      setToolBusy(false)
    }
  }

  async function loadPrompt(prompt: McpPrompt) {
    setPromptResult('')
    try {
      const result = await readJson<{ messages: { role: string; content: string }[] }>(
        await fetch('/api/ui/prompt', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: prompt.name, goal: promptGoal }),
        }),
      )
      setPromptResult(result.messages.map((item) => `${item.role}: ${item.content}`).join('\n\n'))
    } catch (error) {
      setPromptResult(error instanceof Error ? error.message : 'Prompt request failed.')
    }
  }

  async function sendGoal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const submittedGoal = goal.trim()
    if (!submittedGoal || sending) return
    setGoal('')
    setErrorMessage('')
    setSending(true)
    const userId = ++nextId.current
    const assistantId = ++nextId.current
    setMessages((current) => [
      ...current,
      { id: userId, role: 'user', content: submittedGoal },
      { id: assistantId, role: 'assistant', content: '' },
    ])
    try {
      const response = await fetch('/api/ui/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ goal: submittedGoal }),
      })
      if (!response.ok || !response.body) {
        await readJson<never>(response)
        throw new Error('The streaming response was unavailable.')
      }
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''
        for (const frame of frames) {
          const dataLine = frame.split('\n').find((line) => line.startsWith('data:'))
          if (!dataLine) continue
          const payload = parseAgentEvent(JSON.parse(dataLine.slice(5).trim()))
          if (!payload) continue
          if (payload.type === 'token') {
            const text = payload.text
            setMessages((current) =>
              current.map((message) =>
                message.id === assistantId
                  ? { ...message, content: message.content + text }
                  : message,
              ),
            )
          } else if (payload.type === 'tool_start') {
            const toolName = payload.name
            const args = payload.arguments
            setActivities((current) => [
              { id: ++nextId.current, label: toolName, detail: args },
              ...current,
            ].slice(0, 8))
          } else if (payload.type === 'tool_result') {
            const toolName = payload.name
            const failed = payload.is_error
            setActivities((current) => [
              {
                id: ++nextId.current,
                label: toolName,
                detail: 'Tool result returned',
                failed,
              },
              ...current,
            ].slice(0, 8))
          } else if (payload.type === 'error') {
            const errorText = payload.message
            setErrorMessage(errorText)
            setMessages((current) =>
              current.map((chatMessage) =>
                chatMessage.id === assistantId
                  ? { ...chatMessage, content: errorText }
                  : chatMessage,
              ),
            )
          }
        }
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Agent request failed.'
      setErrorMessage(message)
      setMessages((current) =>
        current.map((item) =>
          item.id === assistantId ? { ...item, content: message } : item,
        ),
      )
    } finally {
      setSending(false)
    }
  }

  const hasMessages = messages.length > 0

  return (
    <>
      <style>{styles}</style>
      <main className="atlas-workspace">
        <aside className="atlas-rail" aria-label="Atlas workspace">
          <div className="atlas-rail-brand">
            <div className="atlas-brand-mark" aria-hidden="true">A</div>
            <div className="atlas-brand-copy">
              <div className="atlas-brand-title">Atlas Copilot</div>
              <div className="atlas-brand-subtitle">Support workspace</div>
            </div>
          </div>
          <div className="atlas-rail-label">Workspace</div>
          <button className="atlas-rail-button" data-active="true" type="button">
            <span className="atlas-rail-symbol" aria-hidden="true">✳</span><span>Agent chat</span>
          </button>
          <button
            className="atlas-rail-button"
            onClick={() => setInspectorOpen((value) => !value)}
            type="button"
          >
            <span className="atlas-rail-symbol" aria-hidden="true">⌘</span><span>MCP inspector</span>
          </button>
          <div className="atlas-rail-label">Connected servers</div>
          {(['tracker', 'files'] as const).map((name) => (
            <button
              className="atlas-rail-button"
              key={name}
              onClick={() => setInspectorOpen(true)}
              type="button"
            >
              <span className="atlas-rail-symbol" aria-hidden="true">{name === 'tracker' ? '◈' : '▤'}</span>
              <span>{name === 'tracker' ? 'Ticket tracker' : 'Local files'}</span>
            </button>
          ))}
          <div className="atlas-rail-footer">
            <div className="atlas-identity">
              <div className="atlas-avatar">AT</div>
              <div className="atlas-identity-copy">Atlas Tools<small>Local playground</small></div>
            </div>
          </div>
        </aside>

        <section className="atlas-conversation" aria-label="Agent conversation">
          <header className="atlas-topbar">
            <div className="atlas-breadcrumb"><span>Playground</span><span>/</span><strong>Atlas agent</strong></div>
            <div className="atlas-connection"><span className="atlas-pulse" />{inspector ? 'MCP servers connected' : 'Connecting to MCP'}</div>
            <button
              aria-expanded={inspectorOpen}
              aria-label={inspectorOpen ? 'Hide MCP inspector' : 'Show MCP inspector'}
              className="atlas-refresh"
              onClick={() => setInspectorOpen((value) => !value)}
              type="button"
            >⌘</button>
          </header>
          <div className="atlas-chat-scroll" ref={scrollRef}>
            {hasMessages ? (
              <div className="atlas-messages" aria-live="polite">
                {messages.map((message) => (
                  <article className="atlas-message" data-role={message.role} key={message.id}>
                    <div className="atlas-message-icon">{message.role === 'assistant' ? 'A' : 'You'}</div>
                    <div
                      className="atlas-message-bubble"
                      data-error={Boolean(errorMessage && message.role === 'assistant' && message.content === errorMessage)}
                    >
                      {message.content || (sending && message.role === 'assistant' ? (
                        <span className="atlas-typing" aria-label="Atlas is thinking"><i /><i /><i /></span>
                      ) : null)}
                    </div>
                  </article>
                ))}
              </div>
            ) : (
              <div className="atlas-welcome">
                <div className="atlas-kicker">Your MCP-powered support agent</div>
                <h1>How can I help<br />with your tickets?</h1>
                <p>
                  Ask Atlas to look up ticket status, create a support ticket, or
                  scan the open queue. The agent chooses tools from the connected
                  MCP servers and streams its answer here.
                </p>
                <div className="atlas-suggestions">
                  {sampleGoals.map((sample, index) => (
                    <button className="atlas-suggestion" key={sample} onClick={() => setGoal(sample)} type="button">
                      <span>{['↗', '▤', '＋'][index]}</span>{sample}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
          <div className="atlas-compose-area">
            <form className="atlas-compose" onSubmit={(event) => void sendGoal(event)}>
              <textarea
                aria-label="Message Atlas"
                onChange={(event) => setGoal(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' && !event.shiftKey) {
                    event.preventDefault()
                    event.currentTarget.form?.requestSubmit()
                  }
                }}
                placeholder="Ask about a ticket or describe what you need..."
                value={goal}
              />
              <div className="atlas-compose-footer">
                <span className="atlas-compose-hint">Enter to send · Shift + Enter for a new line</span>
                <button className="atlas-send" disabled={!goal.trim() || sending} type="submit">
                  {sending ? 'Working…' : 'Send'} <span aria-hidden="true">↗</span>
                </button>
              </div>
            </form>
          </div>
        </section>

        <aside className="atlas-inspector" data-hidden={!inspectorOpen} aria-label="MCP inspector">
          <div className="atlas-inspector-head">
            <div className="atlas-inspector-title-row">
              <h2 className="atlas-inspector-title">MCP Inspector</h2>
              <button
                aria-label="Refresh MCP connections"
                className="atlas-refresh"
                onClick={() => void inspectorQuery.refetch()}
                type="button"
              >↻</button>
            </div>
            <p className="atlas-inspector-subtitle">Explore server capabilities and call tools directly.</p>
            <div className="atlas-tabs" role="tablist" aria-label="Inspector sections">
              <button aria-selected={activeTab === 'tools'} className="atlas-tab" data-active={activeTab === 'tools'} onClick={() => setActiveTab('tools')} role="tab" type="button">
                Tools <span>{inspector ? inspector.tracker.tools.length + inspector.files.tools.length : ''}</span>
              </button>
              <button aria-selected={activeTab === 'prompts'} className="atlas-tab" data-active={activeTab === 'prompts'} onClick={() => setActiveTab('prompts')} role="tab" type="button">
                Prompts <span>{inspector?.tracker.prompts.length ?? ''}</span>
              </button>
            </div>
          </div>
          <div className="atlas-inspector-body">
            {inspectError ? (
              <div className="atlas-status" data-error="true" role="alert">
                {inspectError}<br />Start the Atlas MCP server, then refresh.
              </div>
            ) : !inspector ? (
              <div className="atlas-status" role="status">Connecting to MCP servers…</div>
            ) : activeTab === 'tools' ? (
              <>
                {(['tracker', 'files'] as const).map((server) => (
                  <section key={server}>
                    <div className="atlas-server-row">
                      <div className="atlas-server-name">{server === 'tracker' ? 'Ticket tracker' : 'Local files'}</div>
                      <span className="atlas-server-tag">{inspector[server].transport}</span>
                    </div>
                    <div className="atlas-tool-list">
                      {inspector[server].tools.map((tool) => (
                        <div className="atlas-tool-card" key={`${server}:${tool.name}`}>
                          <button
                            className="atlas-tool-select"
                            data-active={selectedToolName === tool.name}
                            onClick={() => chooseTool(tool)}
                            type="button"
                          >
                            <span>
                              <span className="atlas-tool-name">{tool.name}</span>
                              <span className="atlas-tool-desc">{tool.description}</span>
                            </span>
                            <span className="atlas-tool-chevron">{selectedToolName === tool.name ? '⌄' : '›'}</span>
                          </button>
                          {selectedToolName === tool.name && (
                            <form className="atlas-tool-editor" onSubmit={(event) => void runTool(event)}>
                              <label className="atlas-field-label" htmlFor={`args-${tool.name}`}>Arguments · JSON</label>
                              <textarea
                                className="atlas-json-input"
                                id={`args-${tool.name}`}
                                onChange={(event) => setToolArguments(event.target.value)}
                                spellCheck={false}
                                value={effectiveToolArguments}
                              />
                              <button className="atlas-run-tool" disabled={toolBusy} type="submit">
                                {toolBusy ? 'Calling…' : 'Run tool'}
                              </button>
                              {toolResult && <pre className="atlas-result" aria-label="Tool result">{toolResult}</pre>}
                            </form>
                          )}
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
              </>
            ) : (
              <div className="atlas-prompts-list">
                {inspector.tracker.prompts.map((prompt) => (
                  <section className="atlas-prompt-card" key={prompt.name}>
                    <div className="atlas-prompt-name">{prompt.name}</div>
                    <p>{prompt.description || prompt.title}</p>
                    <label className="atlas-field-label" htmlFor="prompt-goal">Goal argument</label>
                    <input id="prompt-goal" onChange={(event) => setPromptGoal(event.target.value)} value={promptGoal} />
                    <button className="atlas-run-tool" onClick={() => void loadPrompt(prompt)} type="button">Load prompt</button>
                    {promptResult && <pre className="atlas-result" aria-label="Prompt result">{promptResult}</pre>}
                  </section>
                ))}
                {inspector.tracker.prompts.length === 0 && <div className="atlas-status">No prompts registered on this server.</div>}
              </div>
            )}
            {activities.length > 0 && (
              <section className="atlas-activity" aria-label="Recent tool activity">
                <h3 className="atlas-activity-title">Recent activity</h3>
                {activities.map((activity) => (
                  <div className="atlas-activity-item" data-failed={activity.failed} key={activity.id}>
                    <span className="atlas-activity-dot" />
                    <div><strong>{activity.label}</strong>{activity.detail}</div>
                  </div>
                ))}
              </section>
            )}
          </div>
        </aside>
      </main>
    </>
  )
}

export default AtlasMcpPage
