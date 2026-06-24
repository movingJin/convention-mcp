import { useEffect, useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'

interface Health {
  status: string
  docs_dir: string
  docs_dir_exists: boolean
  doc_count: number
  enabled_count: number
  admin_write: boolean
  mcp_auth: boolean
}
interface DocMeta {
  id: string
  title: string
  description: string
  type: 'guide' | 'skill'
  tags: string[]
  enabled: boolean
  updated_at: number
}
interface DocDetail extends DocMeta {
  content: string
  sections: string[]
}
interface ApiKey {
  id: string
  name: string
  prefix: string
  enabled: boolean
  created_at: number
}

const MCP_SNIPPET = `{
  "mcpServers": {
    "convention-mcp": {
      "type": "http",
      "url": "http://<서버호스트>:8765/mcp",
      "headers": { "Authorization": "Bearer <발급한 API 키>" }
    }
  }
}`

const EMPTY_FORM = {
  id: '',
  title: '',
  description: '',
  type: 'guide' as 'guide' | 'skill',
  tags: '',
  enabled: true,
  content: '',
}

// ── 인증 토큰 ───────────────────────────────────────────────────────────
const TOKEN_KEY = 'cmc_admin_token'
const getToken = () => localStorage.getItem(TOKEN_KEY)
const setToken = (t: string) => localStorage.setItem(TOKEN_KEY, t)
const clearToken = () => localStorage.removeItem(TOKEN_KEY)
const authHeaders = (): Record<string, string> => {
  const t = getToken()
  return t ? { Authorization: `Bearer ${t}` } : {}
}
// 토큰 만료/무효 시 호출 — App 이 로그인 화면으로 전환하도록 등록한다.
let onUnauthorized: () => void = () => {}

async function jget(url: string) {
  const r = await fetch(url, { headers: authHeaders() })
  if (r.status === 401) { clearToken(); onUnauthorized(); throw new Error('인증이 만료되었습니다. 다시 로그인하세요.') }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `${r.status}`)
  return r.json()
}

async function jsend(url: string, body: unknown, method = 'POST') {
  const r = await fetch(url, {
    method,
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(body),
  })
  if (r.status === 401) { clearToken(); onUnauthorized(); throw new Error('인증이 만료되었습니다. 다시 로그인하세요.') }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `${r.status}`)
  return r.json()
}

// ── 최상위: 로그인 게이트 ────────────────────────────────────────────────
export default function App() {
  const [authed, setAuthed] = useState<boolean | null>(null)   // null=확인중

  useEffect(() => {
    onUnauthorized = () => setAuthed(false)
    if (!getToken()) { setAuthed(false); return }
    fetch('/api/auth/me', { headers: authHeaders() })
      .then((r) => setAuthed(r.ok))
      .catch(() => setAuthed(false))
  }, [])

  if (authed === null) return <div className="app"><p className="muted">로딩…</p></div>
  if (!authed) return <Login onLogin={() => setAuthed(true)} />
  return <Console onLogout={() => { clearToken(); setAuthed(false) }} />
}

// ── 로그인 화면 ──────────────────────────────────────────────────────────
function Login({ onLogin }: { onLogin: () => void }) {
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  async function submit() {
    setError(null)
    setBusy(true)
    try {
      const res = await jsend('/api/auth/login', { password })
      setToken(res.token)
      onLogin()
    } catch (e) {
      setError(String(e instanceof Error ? e.message : e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="card login-card">
        <h1>Convention MCP 콘솔</h1>
        <p className="muted">관리자 비밀번호를 입력하세요.</p>
        <input
          type="password"
          autoFocus
          value={password}
          placeholder="비밀번호"
          onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter' && !busy) submit() }}
        />
        {error && <div className="card err">오류: {error}</div>}
        <button className="btn" disabled={busy} onClick={submit}>{busy ? '확인 중…' : '로그인'}</button>
      </div>
    </div>
  )
}

// ── 콘솔(로그인 후) ──────────────────────────────────────────────────────
function Console({ onLogout }: { onLogout: () => void }) {
  const [view, setView] = useState<'docs' | 'keys'>('docs')
  const [health, setHealth] = useState<Health | null>(null)
  const [docs, setDocs] = useState<DocMeta[]>([])
  const [selected, setSelected] = useState<DocDetail | null>(null)
  const [tab, setTab] = useState<'preview' | 'edit' | 'upload' | 'playground'>('preview')
  const [error, setError] = useState<string | null>(null)

  async function refresh() {
    const [h, d] = await Promise.all([jget('/api/health'), jget('/api/docs')])
    setHealth(h)
    setDocs(d.docs)
  }

  useEffect(() => {
    refresh().catch((e) => setError(String(e instanceof Error ? e.message : e)))
  }, [])

  async function open(id: string) {
    setError(null)
    const d = await jget(`/api/docs/${id}`)
    setSelected(d)
    setTab('preview')
  }

  // 로컬에서 수정한 .md 파일을 선택해 현재 문서를 덮어쓴다(재업로드).
  async function reupload(id: string, file: File) {
    setError(null)
    try {
      const text = await file.text()
      const { meta, content } = await jsend('/api/preview', { content: text })
      const cur = await jget(`/api/docs/${id}`)
      await jsend(`/api/docs/${id}`, {
        id,                                            // id 는 고정(현재 문서를 덮어씀)
        title: meta.title ?? cur.title,
        description: meta.description ?? cur.description,
        type: meta.type ?? cur.type,
        tags: Array.isArray(meta.tags) ? meta.tags : cur.tags,
        enabled: typeof meta.enabled === 'boolean' ? meta.enabled : cur.enabled,
        content,
      }, 'PUT')
      await refresh()
      await open(id)
    } catch (e) { setError(String(e instanceof Error ? e.message : e)) }
  }

  const writable = health?.admin_write ?? false

  return (
    <div className="app">
      <div className="header">
        <h1>Convention MCP 콘솔</h1>
        {health && (
          <>
            <span className={`badge ${health.status === 'ok' ? 'ok' : 'warn'}`}>{health.status}</span>
            <span className="badge">{health.enabled_count}/{health.doc_count} docs</span>
            <span className={`badge ${writable ? 'ok' : 'warn'}`}>{writable ? 'write on' : 'read only'}</span>
            <span className={`badge ${health.mcp_auth ? 'ok' : 'warn'}`}>{health.mcp_auth ? 'mcp 인증 on' : 'mcp 무인증'}</span>
          </>
        )}
        <span className="grow" />
        <button className={`btn ghost ${view === 'docs' ? 'sel' : ''}`} onClick={() => setView('docs')}>문서</button>
        <button className={`btn ghost ${view === 'keys' ? 'sel' : ''}`} onClick={() => setView('keys')}>API 키</button>
        <button className="btn ghost" onClick={() => refresh().catch((e) => setError(String(e)))}>새로고침</button>
        <button className="btn ghost" onClick={onLogout}>로그아웃</button>
      </div>

      {error && <div className="card err">오류: {error}</div>}

      {view === 'keys' ? (
        <Keys onError={setError} mcpAuth={health?.mcp_auth ?? true} />
      ) : (
        <div className="layout">
          <nav className="sidebar">
            <div className="row-between">
              <strong>문서</strong>
              {writable && (
                <button className="btn sm" onClick={() => { setSelected(null); setTab('upload') }}>+ 업로드</button>
              )}
            </div>
            {docs.map((d) => (
              <button
                key={d.id}
                className={`doc-item ${selected?.id === d.id ? 'active' : ''}`}
                onClick={() => open(d.id)}
              >
                <span className={`tag ${d.type}`}>{d.type}</span>
                <span className="doc-title">{d.title}</span>
                {!d.enabled && <span className="tag off">off</span>}
              </button>
            ))}

            <div className="connect">
              <strong>연결 (.mcp.json)</strong>
              <div className="snippet">{MCP_SNIPPET}</div>
            </div>
          </nav>

          <main className="card">
            {tab === 'upload' ? (
              <DocForm
                writable={writable}
                onDone={async (id) => { await refresh(); await open(id) }}
                onError={setError}
              />
            ) : !selected ? (
              <p className="muted">왼쪽에서 문서를 선택하거나 업로드하세요.</p>
            ) : (
              <>
                <div className="tabs">
                  <button className={tab === 'preview' ? 'on' : ''} onClick={() => setTab('preview')}>미리보기</button>
                  {writable && <button className={tab === 'edit' ? 'on' : ''} onClick={() => setTab('edit')}>편집</button>}
                  <button className={tab === 'playground' ? 'on' : ''} onClick={() => setTab('playground')}>Tool 테스트</button>
                  <span className="grow" />
                  {writable && (
                    <label className="reup" title="로컬에서 수정한 .md 로 이 문서를 덮어씁니다">
                      재업로드
                      <input type="file" accept=".md,text/markdown" hidden
                        onChange={(e) => {
                          const file = e.target.files?.[0]
                          e.currentTarget.value = ''           // 같은 파일 재선택 허용
                          if (file) reupload(selected.id, file)
                        }} />
                    </label>
                  )}
                  <a className="dl" href={`/api/docs/${encodeURIComponent(selected.id)}/download`} download>다운로드</a>
                  {writable && (
                    <button
                      className="del"
                      onClick={async () => {
                        if (!confirm(`'${selected.id}' 삭제?`)) return
                        try { await jsend(`/api/docs/${selected.id}`, {}, 'DELETE'); setSelected(null); await refresh() }
                        catch (e) { setError(String(e instanceof Error ? e.message : e)) }
                      }}
                    >삭제</button>
                  )}
                </div>

                {tab === 'preview' && (
                  <>
                    <DocMetaBar doc={selected} />
                    <div className="markdown"><ReactMarkdown>{selected.content}</ReactMarkdown></div>
                  </>
                )}
                {tab === 'edit' && (
                  <DocForm
                    writable={writable}
                    initial={selected}
                    onDone={async (id) => { await refresh(); await open(id) }}
                    onError={setError}
                  />
                )}
                {tab === 'playground' && <Playground doc={selected} />}
              </>
            )}
          </main>
        </div>
      )}
    </div>
  )
}

// ── API 키 관리 ──────────────────────────────────────────────────────────
function Keys({ onError, mcpAuth }: { onError: (e: string) => void; mcpAuth: boolean }) {
  const [keys, setKeys] = useState<ApiKey[]>([])
  const [name, setName] = useState('')
  const [issued, setIssued] = useState<string | null>(null)   // 방금 발급된 전체 키(1회 노출)

  async function load() {
    try { setKeys((await jget('/api/keys')).keys) }
    catch (e) { onError(String(e instanceof Error ? e.message : e)) }
  }
  useEffect(() => { load() }, [])

  async function create() {
    try {
      const res = await jsend('/api/keys', { name })
      setIssued(res.key)
      setName('')
      await load()
    } catch (e) { onError(String(e instanceof Error ? e.message : e)) }
  }
  async function toggle(k: ApiKey) {
    try { await jsend(`/api/keys/${k.id}`, { enabled: !k.enabled }, 'PATCH'); await load() }
    catch (e) { onError(String(e instanceof Error ? e.message : e)) }
  }
  async function remove(k: ApiKey) {
    if (!confirm(`키 '${k.name}' (${k.prefix}…) 삭제? 이 키를 쓰는 클라이언트는 연결이 끊깁니다.`)) return
    try { await jsend(`/api/keys/${k.id}`, {}, 'DELETE'); await load() }
    catch (e) { onError(String(e instanceof Error ? e.message : e)) }
  }

  return (
    <div className="card">
      <h3>MCP API 키</h3>
      <p className="muted">
        소비 프로젝트의 Claude 가 <code>/mcp</code> 에 연결할 때 사용하는 키입니다. 발급 시 전체 값은 <b>1회만</b> 표시되며,
        이후에는 접두사만 보입니다.{!mcpAuth && ' ⚠️ 현재 MCP_AUTH=0 이라 키 없이도 /mcp 가 열려 있습니다.'}
      </p>

      <div className="keyform">
        <input value={name} placeholder="키 이름 (예: team-backend)" onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => { if (e.key === 'Enter') create() }} />
        <button className="btn" onClick={create}>발급</button>
      </div>

      {issued && (
        <div className="card issued">
          <strong>발급된 키 — 지금 복사해 두세요(다시 볼 수 없습니다):</strong>
          <div className="snippet">{issued}</div>
          <button className="btn sm ghost" onClick={() => navigator.clipboard?.writeText(issued)}>복사</button>
          <button className="btn sm ghost" onClick={() => setIssued(null)}>닫기</button>
        </div>
      )}

      <table className="keytable">
        <thead>
          <tr><th>이름</th><th>키(접두사)</th><th>발급일</th><th>상태</th><th></th></tr>
        </thead>
        <tbody>
          {keys.length === 0 && <tr><td colSpan={5} className="muted">발급된 키가 없습니다.</td></tr>}
          {keys.map((k) => (
            <tr key={k.id}>
              <td>{k.name}</td>
              <td><code>{k.prefix}…</code></td>
              <td className="muted">{k.created_at ? new Date(k.created_at * 1000).toLocaleString() : '-'}</td>
              <td>
                <span className={`tag ${k.enabled ? 'guide' : 'off'}`}>{k.enabled ? '활성' : '비활성'}</span>
              </td>
              <td className="keyactions">
                <button className="btn sm ghost" onClick={() => toggle(k)}>{k.enabled ? '비활성화' : '활성화'}</button>
                <button className="btn sm del" onClick={() => remove(k)}>삭제</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function DocMetaBar({ doc }: { doc: DocDetail }) {
  return (
    <div className="metabar">
      <span className={`tag ${doc.type}`}>{doc.type}</span>
      <code>{doc.id}</code>
      <span className="muted">{doc.description}</span>
      <div className="tags">{doc.tags.map((t) => <span key={t} className="tag chip">{t}</span>)}</div>
    </div>
  )
}

function DocForm({
  writable, initial, onDone, onError,
}: {
  writable: boolean
  initial?: DocDetail
  onDone: (id: string) => void
  onError: (e: string) => void
}) {
  const editing = !!initial
  const [f, setF] = useState(() =>
    initial
      ? { ...initial, tags: initial.tags.join(', ') }
      : { ...EMPTY_FORM },
  )

  function set<K extends keyof typeof f>(k: K, v: (typeof f)[K]) { setF((p) => ({ ...p, [k]: v })) }

  async function onFile(file: File) {
    const text = await file.text()
    // frontmatter 가 들어 있으면 서버가 분리해 메타를 채워준다.
    const { meta, content } = await jsend('/api/preview', { content: text })
    setF((p) => ({
      ...p,
      id: p.id || meta.id || file.name.replace(/\.md$/, ''),
      title: meta.title || p.title || file.name.replace(/\.md$/, ''),
      description: meta.description || p.description,
      type: (meta.type as 'guide' | 'skill') || p.type,
      tags: Array.isArray(meta.tags) ? meta.tags.join(', ') : p.tags,
      enabled: typeof meta.enabled === 'boolean' ? meta.enabled : p.enabled,
      content,
    }))
  }

  async function submit() {
    const body = {
      id: f.id || undefined,
      title: f.title,
      description: f.description,
      type: f.type,
      tags: f.tags.split(',').map((t) => t.trim()).filter(Boolean),
      enabled: f.enabled,
      content: f.content,
    }
    try {
      const res = editing
        ? await jsend(`/api/docs/${initial!.id}`, body, 'PUT')
        : await jsend('/api/docs', body)
      onDone(res.id)
    } catch (e) { onError(String(e instanceof Error ? e.message : e)) }
  }

  if (!writable) return <p className="muted">읽기 전용 모드입니다 (ADMIN_WRITE=0).</p>

  return (
    <div className="form">
      <h3>{editing ? `편집 — ${initial!.id}` : '새 문서 업로드'}</h3>

      {!editing && (
        <div
          className="drop"
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => { e.preventDefault(); const file = e.dataTransfer.files[0]; if (file) onFile(file) }}
        >
          .md 파일을 끌어다 놓거나{' '}
          <label className="link">
            선택
            <input type="file" accept=".md,text/markdown" hidden
              onChange={(e) => { const file = e.target.files?.[0]; if (file) onFile(file) }} />
          </label>
          {' '}— frontmatter 가 있으면 아래 항목이 자동으로 채워집니다.
        </div>
      )}

      <label>id (파일명) {editing && <span className="muted">— 변경 불가</span>}
        <input value={f.id} disabled={editing} onChange={(e) => set('id', e.target.value)} placeholder="commit-message" />
      </label>
      <label>title
        <input value={f.title} onChange={(e) => set('title', e.target.value)} />
      </label>
      <label>description <span className="muted">— Claude 의 문서 선택 기준. 언제 보는 문서인지 명시</span>
        <input value={f.description} onChange={(e) => set('description', e.target.value)} />
      </label>
      <div className="row">
        <label>type
          <select value={f.type} onChange={(e) => set('type', e.target.value as 'guide' | 'skill')}>
            <option value="guide">guide</option>
            <option value="skill">skill</option>
          </select>
        </label>
        <label>tags (콤마)
          <input value={f.tags} onChange={(e) => set('tags', e.target.value)} placeholder="git, commit" />
        </label>
        <label className="chk">
          <input type="checkbox" checked={f.enabled} onChange={(e) => set('enabled', e.target.checked)} /> enabled
        </label>
      </div>
      <label>본문 (마크다운, frontmatter 제외)
        <textarea rows={14} value={f.content} onChange={(e) => set('content', e.target.value)} />
      </label>
      <button className="btn" onClick={submit}>{editing ? '저장' : '등록'}</button>
    </div>
  )
}

function Playground({ doc }: { doc: DocDetail }) {
  const [query, setQuery] = useState('')
  const [out, setOut] = useState('')
  const sections = useMemo(() => doc.sections, [doc])

  async function runSearch() {
    const params = new URLSearchParams({ query, doc_id: doc.id })
    const r = await jget(`/api/search?${params}`)
    setOut(r.result)
  }
  return (
    <div className="playground">
      <p className="muted">Claude 가 이 문서에 tool 을 호출했을 때 받게 될 결과를 미리 확인합니다.</p>
      <div className="pg-row">
        <code>get_guide("{doc.id}")</code>
        <button className="btn sm" onClick={() => setOut(doc.content)}>실행</button>
      </div>
      <div className="pg-row">
        <code>list_sections("{doc.id}")</code>
        <button className="btn sm" onClick={() => setOut(sections.join('\n'))}>실행</button>
      </div>
      <div className="pg-row">
        <code>search_guide(</code>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="검색어" />
        <code>, "{doc.id}")</code>
        <button className="btn sm" onClick={runSearch}>실행</button>
      </div>
      <pre className="pg-out">{out || '결과가 여기에 표시됩니다.'}</pre>
    </div>
  )
}
