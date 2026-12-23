import { useCallback, useEffect, useState } from 'react';
import {
  Archive,
  Bot,
  Copy,
  History,
  MessageSquare,
  Play,
  Plus,
  Send,
  Sparkles,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  archiveAgentApi,
  createAgentApi,
  createConversationApi,
  duplicateAgentApi,
  fetchAgentsApi,
  fetchAgentVersionsApi,
  fetchConversationsApi,
  fetchMessagesApi,
  fetchTemplatesApi,
  postMessageApi,
  restoreAgentVersionApi,
  testAgentPlaygroundApi,
} from '@/services/platform.service';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const TABS = ['My Agents', 'Templates', 'Playground', 'Conversations'];

const AgentManagementPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { agents: demoAgents, toggleAgentStatus } = usePlatformStore();

  const [tab, setTab] = useState('My Agents');
  const [agents, setAgents] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [activeConvId, setActiveConvId] = useState(null);
  const [versionsFor, setVersionsFor] = useState(null);
  const [versions, setVersions] = useState([]);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Create Agent form
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: '',
    description: '',
    category: 'productivity',
    system_instructions: '',
    model_provider: 'gemini',
    model_name: 'gemini-2.5-flash',
  });

  // Playground
  const [pgAgentId, setPgAgentId] = useState('');
  const [pgPrompt, setPgPrompt] = useState('');
  const [pgResult, setPgResult] = useState(null);
  const [pgRunning, setPgRunning] = useState(false);

  // Conversation composer
  const [msgDraft, setMsgDraft] = useState('');

  const loadAll = useCallback(async () => {
    if (demoMode) return;
    setLoading(true);
    setError(null);
    try {
      const [aRes, tRes, cRes] = await Promise.all([
        fetchAgentsApi({ limit: 100 }),
        fetchTemplatesApi(),
        fetchConversationsApi(),
      ]);
      const aList = aRes?.items || [];
      setAgents(aList);
      setTemplates(tRes?.items || []);
      const cList = cRes?.items || [];
      setConversations(cList);
      if (aList[0] && !pgAgentId) setPgAgentId(aList[0].id);
      if (cList[0] && !activeConvId) setActiveConvId(cList[0].id);
    } catch (err) {
      setError(err?.message || 'Unable to load Agent Studio data.');
    } finally {
      setLoading(false);
    }
  }, [demoMode, pgAgentId, activeConvId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (demoMode || !activeConvId) return;
    fetchMessagesApi(activeConvId)
      .then((res) => setMessages(res?.items || []))
      .catch((err) => setError(err?.message || 'Failed to load messages.'));
  }, [demoMode, activeConvId]);

  const handleCreateAgent = async (e) => {
    e.preventDefault();
    if (demoMode || !form.name.trim()) return;
    setError(null);
    try {
      await createAgentApi(form);
      setForm({ name: '', description: '', category: 'productivity', system_instructions: '', model_provider: 'gemini', model_name: 'gemini-2.5-flash' });
      setShowCreate(false);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to create agent.');
    }
  };

  const handleUseTemplate = (tpl) => {
    setForm({
      name: tpl.name,
      description: tpl.description || '',
      category: tpl.category || 'productivity',
      system_instructions: tpl.configuration?.system_instructions || '',
      model_provider: tpl.configuration?.model_provider || 'gemini',
      model_name: tpl.configuration?.model_name || 'gemini-2.5-flash',
    });
    setShowCreate(true);
    setTab('My Agents');
  };

  const handleShowVersions = async (agentId) => {
    try {
      const res = await fetchAgentVersionsApi(agentId);
      setVersionsFor(agentId);
      setVersions(res?.items || []);
    } catch (err) {
      setError(err?.message || 'Unable to load version history.');
    }
  };

  const handlePlaygroundRun = async (e) => {
    e.preventDefault();
    if (!pgAgentId || !pgPrompt.trim()) return;
    setPgRunning(true);
    setError(null);
    setPgResult(null);
    try {
      const res = await testAgentPlaygroundApi(pgAgentId, pgPrompt.trim());
      setPgResult(res);
    } catch (err) {
      setError(err?.message || 'Playground run failed.');
    } finally {
      setPgRunning(false);
    }
  };

  const handleSendMessage = async (e) => {
    e.preventDefault();
    if (!activeConvId || !msgDraft.trim()) return;
    try {
      const created = await postMessageApi(activeConvId, msgDraft.trim());
      setMessages((p) => [...p, created]);
      setMsgDraft('');
    } catch (err) {
      setError(err?.message || 'Failed to send message.');
    }
  };

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Agent Studio"
        title="Persistent Agents & Templates"
        description="Create, version, duplicate, test, and converse with reusable tenant-scoped AI agents."
        actions={
          !demoMode && (
            <button type="button" onClick={() => setShowCreate((v) => !v)} className="pn-btn-primary">
              <Plus size={14} /> Create Agent
            </button>
          )
        }
      />

      {demoMode && <DemoNotice message="Demo mode shows local sample agents. Sign in to persist agent definitions, versions, templates, conversations, and playground runs in PostgreSQL." />}
      {error && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {!demoMode && (
        <div className="flex flex-wrap gap-1.5 border-b border-[var(--soc-line)] pb-2">
          {TABS.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => setTab(name)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                tab === name
                  ? 'border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--pn-active-text)]'
                  : 'text-[var(--soc-muted)] hover:bg-[var(--pn-subtle-fill-hover)]'
              }`}
            >
              {name}
            </button>
          ))}
        </div>
      )}

      {demoMode && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {demoAgents.map((agent) => (
            <article key={agent.id} className="soc-card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <div className="grid h-9 w-9 place-items-center rounded-lg border border-[var(--pn-active-border)] bg-[var(--pn-active-bg)] text-[var(--soc-teal)]">
                      <Bot size={17} />
                    </div>
                    <div>
                      <h2 className="text-sm font-semibold text-[var(--soc-text)]">{agent.name}</h2>
                      <p className="text-[11px] text-[var(--soc-faint)]">{agent.role}</p>
                    </div>
                  </div>
                  <StatusBadge status={agent.status} />
                </div>
                <p className="mt-3 text-xs text-[var(--soc-muted)]">{agent.description}</p>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-[var(--soc-line)] pt-3">
                <span className="soc-mono text-[11px] text-[var(--soc-faint)]">{agent.provider} / {agent.model}</span>
                <button type="button" onClick={() => toggleAgentStatus(agent.id)} className="pn-btn-secondary h-7 px-2.5 text-xs">
                  Toggle
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {!demoMode && tab === 'My Agents' && (
        <div className="space-y-4">
          {showCreate && (
            <form onSubmit={handleCreateAgent} className="soc-card space-y-3 p-5">
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input required placeholder="Agent name" value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} className="pn-input sm:col-span-2" />
                <input placeholder="Category" value={form.category} onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))} className="pn-input" />
              </div>
              <input placeholder="Description" value={form.description} onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))} className="pn-input" />
              <textarea rows={3} placeholder="System instructions..." value={form.system_instructions} onChange={(e) => setForm((p) => ({ ...p, system_instructions: e.target.value }))} className="pn-input" />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <select value={form.model_provider} onChange={(e) => setForm((p) => ({ ...p, model_provider: e.target.value }))} className="pn-input">
                  <option value="gemini">Google Gemini</option>
                  <option value="openai">OpenAI</option>
                  <option value="ollama">Ollama (Local)</option>
                </select>
                <input placeholder="Model name" value={form.model_name} onChange={(e) => setForm((p) => ({ ...p, model_name: e.target.value }))} className="pn-input" />
              </div>
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => setShowCreate(false)} className="pn-btn-secondary">Cancel</button>
                <button type="submit" className="pn-btn-primary">Save Agent</button>
              </div>
            </form>
          )}

          {loading ? (
            <div className="soc-skeleton h-40 w-full" />
          ) : agents.length === 0 ? (
            <div className="soc-card p-8 text-center text-xs text-[var(--soc-faint)]">
              No agents created yet. Click &quot;Create Agent&quot; or start from a template.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {agents.map((a) => (
                <article key={a.id} className="soc-card flex flex-col justify-between p-5">
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h2 className="text-sm font-semibold text-[var(--soc-text)]">{a.name}</h2>
                        <p className="text-[11px] text-[var(--soc-faint)]">{a.category} · v{a.current_version}</p>
                      </div>
                      <StatusBadge status={a.status} />
                    </div>
                    <p className="mt-2 text-xs text-[var(--soc-muted)]">{a.description || 'No description.'}</p>
                  </div>
                  <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-[var(--soc-line)] pt-3">
                    <button type="button" onClick={() => handleShowVersions(a.id)} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <History size={12} /> Versions
                    </button>
                    <button type="button" onClick={async () => { await duplicateAgentApi(a.id); loadAll(); }} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <Copy size={12} /> Duplicate
                    </button>
                    <button type="button" onClick={async () => { const c = await createConversationApi({ agent_id: a.id, title: `Chat with ${a.name}` }); setActiveConvId(c.id); setTab('Conversations'); loadAll(); }} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <MessageSquare size={12} /> Chat
                    </button>
                    <button type="button" onClick={async () => { await archiveAgentApi(a.id); loadAll(); }} className="pn-btn-secondary h-7 px-2 text-[11px] text-[var(--soc-red)]">
                      <Archive size={12} />
                    </button>
                  </div>
                </article>
              ))}
            </div>
          )}

          {versionsFor && (
            <div className="soc-card p-4 text-xs">
              <div className="mb-2 flex items-center justify-between">
                <h3 className="font-semibold text-[var(--soc-text)]">Version History</h3>
                <button type="button" onClick={() => setVersionsFor(null)} className="text-[var(--soc-faint)] hover:text-[var(--soc-text)]">Close</button>
              </div>
              <div className="divide-y divide-[var(--soc-line)]">
                {versions.map((v) => (
                  <div key={v.id} className="flex items-center justify-between py-2">
                    <span>v{v.version_number} — {v.change_summary}</span>
                    <button type="button" onClick={async () => { await restoreAgentVersionApi(versionsFor, v.id); setVersionsFor(null); loadAll(); }} className="pn-btn-secondary h-6 px-2 text-[11px]">
                      Restore
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {!demoMode && tab === 'Templates' && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {templates.map((tpl) => (
            <article key={tpl.id} className="soc-card flex flex-col justify-between p-5">
              <div>
                <div className="flex items-center gap-2">
                  <Sparkles size={14} className="text-[var(--soc-teal)]" />
                  <h2 className="text-sm font-semibold text-[var(--soc-text)]">{tpl.name}</h2>
                </div>
                <p className="mt-1 text-[10px] uppercase tracking-wider text-[var(--soc-faint)]">{tpl.category}</p>
                <p className="mt-2 text-xs text-[var(--soc-muted)]">{tpl.description}</p>
              </div>
              <button type="button" onClick={() => handleUseTemplate(tpl)} className="pn-btn-primary mt-4 w-full text-xs">
                Use Template
              </button>
            </article>
          ))}
        </div>
      )}

      {!demoMode && tab === 'Playground' && (
        <form onSubmit={handlePlaygroundRun} className="soc-card space-y-4 p-5">
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <select value={pgAgentId} onChange={(e) => setPgAgentId(e.target.value)} className="pn-input">
              <option value="">Select an agent...</option>
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name} ({a.model_provider || 'default'})</option>)}
            </select>
          </div>
          <textarea rows={4} value={pgPrompt} onChange={(e) => setPgPrompt(e.target.value)} placeholder="Enter a test prompt..." className="pn-input" />
          <button type="submit" disabled={pgRunning || !pgAgentId || !pgPrompt.trim()} className="pn-btn-primary">
            <Play size={13} /> {pgRunning ? 'Running...' : 'Run Test'}
          </button>
          {pgResult && (
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-4 text-xs">
              <p className="font-medium text-[var(--soc-text)]">{pgResult.message}</p>
              <p className="soc-mono mt-1 text-[10px] text-[var(--soc-faint)]">
                configured={String(pgResult.configured)} · latency={pgResult.latency_ms}ms · usage={pgResult.usage ? 'reported' : 'not reported'}
              </p>
              {pgResult.response && <p className="mt-2 whitespace-pre-wrap text-[var(--soc-text)]">{pgResult.response}</p>}
            </div>
          )}
        </form>
      )}

      {!demoMode && tab === 'Conversations' && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <aside className="soc-card space-y-1.5 p-3 lg:col-span-4">
            {conversations.length === 0 ? (
              <p className="p-3 text-xs text-[var(--soc-faint)]">No conversations yet. Click &quot;Chat&quot; on any agent.</p>
            ) : (
              conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setActiveConvId(c.id)}
                  className={`w-full rounded-lg border p-2.5 text-left text-xs ${
                    activeConvId === c.id ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)]' : 'border-transparent bg-[var(--pn-subtle-fill)]'
                  }`}
                >
                  <p className="font-medium text-[var(--soc-text)]">{c.title}</p>
                  <p className="text-[10px] text-[var(--soc-faint)]">{c.status}</p>
                </button>
              ))
            )}
          </aside>
          <section className="soc-card flex min-h-[380px] flex-col p-4 lg:col-span-8">
            <div className="flex-1 space-y-2 overflow-y-auto">
              {messages.map((m) => (
                <div key={m.id} className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] px-3 py-2 text-xs">
                  <p className="text-[10px] font-semibold uppercase text-[var(--soc-faint)]">{m.role}</p>
                  <p className="mt-1 text-[var(--soc-text)]">{m.content}</p>
                </div>
              ))}
            </div>
            <form onSubmit={handleSendMessage} className="mt-3 flex gap-2 border-t border-[var(--soc-line)] pt-3">
              <input value={msgDraft} onChange={(e) => setMsgDraft(e.target.value)} placeholder="Type a message..." className="pn-input flex-1" />
              <button type="submit" disabled={!activeConvId || !msgDraft.trim()} className="pn-btn-primary">
                <Send size={13} /> Send
              </button>
            </form>
          </section>
        </div>
      )}
    </div>
  );
};

export default AgentManagementPage;
