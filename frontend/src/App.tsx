import { useEffect, useMemo, useState } from 'react'
import ReactMarkdown from 'react-markdown'

interface Health {
  status: string
  docs_dir: string
  docs_dir_exists: boolean
  doc_count: number
  enabled_count: number
  admin_write: boolean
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

const MCP_SNIPPET = `{
  "mcpServers": {
    "convention-mcp": {
      "type": "http",
      "url": "http://localhost:8765/mcp"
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

async function jpost(url: string, body: unknown, method = 'POST') {
  const r = await fetch(url, {
    method,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || `${r.status}`)
  return r.json()
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null)
  const [docs, setDocs] = useState<DocMeta[]>([])
  const [selected, setSelected] = useState<DocDetail | null>(null)
  const [tab, setTab] = useState<'preview' | 'edit' | 'upload' | 'playground'>('preview')
  const [error, setError] = useState<string | null>(null)

  async function refresh() {
    const [h, d] = await Promise.all([
      fetch('/api/health').then((r) => r.json()),
      fetch('/api/docs').then((r) => r.json()),
    ])
    setHealth(h)
    setDocs(d.docs)
  }

  useEffect(() => {
    refresh().catch((e) => setError(String(e)))
  }, [])

  async function open(id: string) {
    setError(null)
    const d = await fetch(`/api/docs/${id}`).then((r) => r.json())
    setSelected(d)
    setTab('preview')
  }

  // 로컬에서 수정한 .md 파일을 선택해 현재 문서를 덮어쓴다(재업로드).
  async function reupload(id: string, file: File) {
    setError(null)
    try {
      const text = await file.text()
      const { meta, content } = await jpost('/api/preview', { content: text })
      const cur = await fetch(`/api/docs/${id}`).then((r) => r.json())
      await jpost(`/api/docs/${id}`, {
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
    } catch (e) { setError(String(e)) }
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
          </>
        )}
        <button className="btn ghost" onClick={() => refresh()}>새로고침</button>
      </div>
      <p className="muted">
        폐쇄망 내부용 운영 콘솔. 규칙 원문은 이 서버의 <code>docs/</code> 에만 존재합니다. 인증은 네트워크 계층에 위임합니다.
      </p>

      {error && <div className="card err">오류: {error}</div>}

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
                      try { await jpost(`/api/docs/${selected.id}`, {}, 'DELETE'); setSelected(null); await refresh() }
                      catch (e) { setError(String(e)) }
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
    const { meta, content } = await jpost('/api/preview', { content: text })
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
        ? await jpost(`/api/docs/${initial!.id}`, body, 'PUT')
        : await jpost('/api/docs', body)
      onDone(res.id)
    } catch (e) { onError(String(e)) }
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
    const r = await fetch(`/api/search?${params}`).then((res) => res.json())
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
