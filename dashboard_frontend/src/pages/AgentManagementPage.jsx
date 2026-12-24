import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Archive,
  Bot,
  Copy,
  History,
  MessageSquare,
  Pencil,
  Play,
  Plus,
  RotateCcw,
  Send,
  Sparkles,
  Square,
} from 'lucide-react';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import {
  archiveAgentApi,
  createAgentApi,
  createConversationApi,
  duplicateAgentApi,
  fetchAgentsApi,
  fetchAgentUsageApi,
  fetchAgentVersionsApi,
  fetchConversationsApi,
  fetchMessagesApi,
  fetchProvidersStatusApi,
  fetchTemplatesApi,
  postMessageApi,
  restoreAgentVersionApi,
  retryMessageApi,
  testAgentPlaygroundApi,
  updateAgentApi,
  updateConversationApi,
} from '@/services/platform.service';
import { DemoNotice, PageTitle, StatusBadge } from '@/components/platform/PlatformBadges';

const TABS = ['My Agents', 'Templates', 'Playground', 'Conversations'];

const EMPTY_FORM = {
  name: '',
  description: '',
  category: 'productivity',
  system_instructions: '',
  model_provider: 'gemini',
  model_name: 'gemini-2.5-flash',
  temperature: '0.2',
  max_tokens: '',
  change_summary: 'Updated agent configuration',
};

const formatTimestamp = (iso) => {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return '';
  }
};

const buildConfigFromForm = (f) => {
  const configuration = {};
  if (f.temperature !== '' && f.temperature !== null && f.temperature !== undefined) {
    const t = Number(f.temperature);
    if (!Number.isNaN(t)) configuration.temperature = t;
  }
  if (f.max_tokens !== '' && f.max_tokens !== null && f.max_tokens !== undefined) {
    const m = Number(f.max_tokens);
    if (!Number.isNaN(m)) configuration.max_tokens = Math.round(m);
  }
  return configuration;
};

const AgentManagementPage = () => {
  const demoMode = useAuthStore((s) => s.demoMode);
  const { agents: demoAgents, toggleAgentStatus } = usePlatformStore();

  const [tab, setTab] = useState('My Agents');
  const [agents, setAgents] = useState([]);
  const [templates, setTemplates] = useState([]);
  const [providers, setProviders] = useState([]);
  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [messagesTotal, setMessagesTotal] = useState(0);
  const [activeConvId, setActiveConvId] = useState(null);
  const [versionsFor, setVersionsFor] = useState(null);
  const [versions, setVersions] = useState([]);
  const [usageByAgent, setUsageByAgent] = useState({});

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  // Create / Edit Agent form
  const [showForm, setShowForm] = useState(false);
  const [editingAgentId, setEditingAgentId] = useState(null);
  const [form, setForm] = useState(EMPTY_FORM);

  // Playground
  const [pgAgentId, setPgAgentId] = useState('');
  const [pgPrompt, setPgPrompt] = useState('');
  const [pgResult, setPgResult] = useState(null);
  const [pgRunning, setPgRunning] = useState(false);
  const pgAbortRef = useRef(null);

  // Conversation composer
  const [msgDraft, setMsgDraft] = useState('');
  const [sending, setSending] = useState(false);
  const [generateReply, setGenerateReply] = useState(true);
  const [renamingConvId, setRenamingConvId] = useState(null);
  const [renameDraft, setRenameDraft] = useState('');
  const chatAbortRef = useRef(null);

  const loadAll = useCallback(async () => {
    if (demoMode) return;
    setLoading(true);
    setError(null);
    try {
      const [aRes, tRes, cRes, pRes] = await Promise.all([
        fetchAgentsApi({ limit: 100 }),
        fetchTemplatesApi(),
        fetchConversationsApi({ limit: 100 }),
        fetchProvidersStatusApi().catch(() => ({ items: [] })),
      ]);
      const aList = aRes?.items || [];
      setAgents(aList);
      setTemplates(tRes?.items || []);
      setProviders(pRes?.items || []);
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

  useEffect(() => () => {
    pgAbortRef.current?.abort();
    chatAbortRef.current?.abort();
  }, []);

  const loadMessages = useCallback(async (convId, offset = 0, append = false) => {
    if (demoMode || !convId) return;
    try {
      const res = await fetchMessagesApi(convId, { limit: 50, offset });
      const items = res?.items || [];
      setMessages((prev) => (append ? [...prev, ...items] : items));
      setMessagesTotal(typeof res?.total === 'number' ? res.total : items.length);
    } catch (err) {
      setError(err?.message || 'Failed to load messages.');
    }
  }, [demoMode]);

  useEffect(() => {
    if (demoMode || !activeConvId) return;
    loadMessages(activeConvId, 0, false);
  }, [demoMode, activeConvId, loadMessages]);

  const handleOpenCreate = () => {
    setEditingAgentId(null);
    setForm(EMPTY_FORM);
    setShowForm(true);
    setNotice(null);
    setTab('My Agents');
  };

  const handleOpenEdit = (agent) => {
    setEditingAgentId(agent.id);
    setForm({
      name: agent.name || '',
      description: agent.description || '',
      category: agent.category || 'productivity',
      system_instructions: agent.system_instructions || '',
      model_provider: agent.model_provider || 'gemini',
      model_name: agent.model_name || '',
      temperature:
        agent.configuration?.temperature !== undefined && agent.configuration?.temperature !== null
          ? String(agent.configuration.temperature)
          : '',
      max_tokens:
        agent.configuration?.max_tokens !== undefined && agent.configuration?.max_tokens !== null
          ? String(agent.configuration.max_tokens)
          : '',
      change_summary: 'Updated agent configuration',
    });
    setShowForm(true);
    setNotice(null);
  };

  const handleSaveAgent = async (e) => {
    e.preventDefault();
    if (demoMode || !form.name.trim()) return;
    setError(null);
    setNotice(null);
    const payload = {
      name: form.name.trim(),
      description: form.description.trim(),
      category: form.category.trim() || 'productivity',
      system_instructions: form.system_instructions,
      model_provider: form.model_provider || null,
      model_name: form.model_name.trim() || null,
      configuration: buildConfigFromForm(form),
    };
    try {
      if (editingAgentId) {
        await updateAgentApi(editingAgentId, { ...payload, change_summary: form.change_summary || 'Updated agent configuration' });
        setNotice('Agent updated and new version saved.');
      } else {
        await createAgentApi(payload);
        setNotice('Agent created.');
      }
      setForm(EMPTY_FORM);
      setEditingAgentId(null);
      setShowForm(false);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to save agent.');
    }
  };

  const handleUseTemplate = (tpl) => {
    setEditingAgentId(null);
    setForm({
      ...EMPTY_FORM,
      name: tpl.name,
      description: tpl.description || '',
      category: tpl.category || 'productivity',
      system_instructions: tpl.configuration?.system_instructions || '',
      model_provider: tpl.configuration?.model_provider || 'gemini',
      model_name: tpl.configuration?.model_name || 'gemini-2.5-flash',
    });
    setShowForm(true);
    setTab('My Agents');
  };

  const handleShowVersions = async (agentId) => {
    try {
      const [vRes, uRes] = await Promise.all([
        fetchAgentVersionsApi(agentId),
        fetchAgentUsageApi(agentId).catch(() => null),
      ]);
      setVersionsFor(agentId);
      setVersions(vRes?.items || []);
      if (uRes) setUsageByAgent((prev) => ({ ...prev, [agentId]: uRes }));
    } catch (err) {
      setError(err?.message || 'Unable to load version history.');
    }
  };

  const handlePlaygroundRun = async (e) => {
    e.preventDefault();
    if (!pgAgentId || !pgPrompt.trim() || pgRunning) return;
    pgAbortRef.current?.abort();
    const controller = new AbortController();
    pgAbortRef.current = controller;
    setPgRunning(true);
    setError(null);
    setPgResult(null);
    try {
      const res = await testAgentPlaygroundApi(pgAgentId, pgPrompt.trim(), { signal: controller.signal });
      setPgResult(res);
    } catch (err) {
      if (err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
        setError(err?.message || 'Playground run failed.');
      }
    } finally {
      setPgRunning(false);
    }
  };

  const handleStopPlayground = () => {
    pgAbortRef.current?.abort();
    setPgRunning(false);
  };

  const handleSendMessage = async (e) => {
    e.preventDefault();
    const content = msgDraft.trim();
    if (!activeConvId || !content || sending) return;
    chatAbortRef.current?.abort();
    const controller = new AbortController();
    chatAbortRef.current = controller;
    setSending(true);
    setError(null);
    const clientMessageId = typeof crypto !== 'undefined' && crypto.randomUUID ? crypto.randomUUID() : `msg-${Date.now()}`;
    try {
      const created = await postMessageApi(activeConvId, content, {
        clientMessageId,
        generateReply,
        signal: controller.signal,
      });
      setMessages((prev) => {
        const next = prev.some((m) => m.id === created.id) ? prev : [...prev, created];
        if (created?.assistant_message && !next.some((m) => m.id === created.assistant_message.id)) {
          next.push(created.assistant_message);
        }
        return next;
      });
      setMsgDraft('');
    } catch (err) {
      if (err?.name !== 'CanceledError' && err?.code !== 'ERR_CANCELED') {
        setError(err?.message || 'Failed to send message.');
      }
    } finally {
      setSending(false);
    }
  };

  const handleStopGeneration = () => {
    chatAbortRef.current?.abort();
    setSending(false);
  };

  const handleRetryMessage = async (messageId) => {
    if (!activeConvId || sending) return;
    setSending(true);
    setError(null);
    try {
      const reply = await retryMessageApi(activeConvId, messageId);
      setMessages((prev) => [...prev, reply]);
    } catch (err) {
      setError(err?.message || 'Retry failed.');
    } finally {
      setSending(false);
    }
  };

  const handleRenameConversation = async (convId) => {
    if (!renameDraft.trim()) return;
    try {
      await updateConversationApi(convId, { title: renameDraft.trim() });
      setRenamingConvId(null);
      setRenameDraft('');
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to rename conversation.');
    }
  };

  const handleArchiveConversation = async (convId) => {
    try {
      await updateConversationApi(convId, { status: 'archived' });
      if (activeConvId === convId) {
        setActiveConvId(null);
        setMessages([]);
      }
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to archive conversation.');
    }
  };

  const activeProviderCount = providers.filter((p) => p.configured).length;

  return (
    <div className="soc-page soc-panel-enter mx-auto max-w-[1440px] space-y-5">
      <PageTitle
        eyebrow="Agent Studio"
        title="Persistent Agents & Templates"
        description="Create, edit, version, duplicate, test, and converse with reusable tenant-scoped AI agents."
        actions={
          !demoMode && (
            <button type="button" onClick={handleOpenCreate} className="pn-btn-primary">
              <Plus size={14} /> Create Agent
            </button>
          )
        }
      />

      {demoMode && <DemoNotice message="Demo mode shows local sample agents. Sign in to persist agent definitions, versions, templates, conversations, and playground runs in PostgreSQL." />}
      {!demoMode && providers.length > 0 && activeProviderCount === 0 && (
        <div className="rounded-lg border border-[var(--soc-sev-medium-border)] bg-[var(--soc-sev-medium-bg)] px-4 py-2 text-xs text-[var(--soc-sev-medium)]">
          No live LLM provider is configured on the backend. Agent creation and message history persist in PostgreSQL; Playground and assistant replies will report <code>not_configured</code> until Gemini, OpenAI, or Ollama is configured.
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-lg border border-[var(--soc-teal)]/40 bg-[var(--pn-active-bg)] px-4 py-2 text-xs text-[var(--soc-text)]">
          {notice}
        </div>
      )}
      {error && (
        <div role="alert" className="rounded-lg border border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)] px-4 py-2.5 text-xs text-[var(--soc-sev-critical)]">
          {error}
        </div>
      )}

      {!demoMode && (
        <div className="flex flex-wrap gap-1.5 border-b border-[var(--soc-line)] pb-2" role="tablist">
          {TABS.map((name) => (
            <button
              key={name}
              type="button"
              role="tab"
              aria-selected={tab === name}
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
          {showForm && (
            <form onSubmit={handleSaveAgent} className="soc-card space-y-3 p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-[var(--soc-text)]">
                  {editingAgentId ? 'Edit Agent (creates new version)' : 'Create Agent'}
                </h2>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <input required placeholder="Agent name" value={form.name} onChange={(e) => setForm((p) => ({ ...p, name: e.target.value }))} className="pn-input sm:col-span-2" />
                <input placeholder="Category" value={form.category} onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))} className="pn-input" />
              </div>
              <input placeholder="Description" value={form.description} onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))} className="pn-input" />
              <textarea rows={3} placeholder="System instructions..." value={form.system_instructions} onChange={(e) => setForm((p) => ({ ...p, system_instructions: e.target.value }))} className="pn-input" />
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <select aria-label="Model provider" value={form.model_provider} onChange={(e) => setForm((p) => ({ ...p, model_provider: e.target.value }))} className="pn-input">
                  <option value="gemini">Google Gemini</option>
                  <option value="openai">OpenAI</option>
                  <option value="ollama">Ollama (Local)</option>
                </select>
                <input placeholder="Model name" value={form.model_name} onChange={(e) => setForm((p) => ({ ...p, model_name: e.target.value }))} className="pn-input" />
                <input type="number" step="0.1" min="0" max="2" placeholder="Temperature (0–2)" value={form.temperature} onChange={(e) => setForm((p) => ({ ...p, temperature: e.target.value }))} className="pn-input" />
                <input type="number" min="1" max="8192" placeholder="Max tokens (optional)" value={form.max_tokens} onChange={(e) => setForm((p) => ({ ...p, max_tokens: e.target.value }))} className="pn-input" />
              </div>
              {editingAgentId && (
                <input placeholder="Change summary" value={form.change_summary} onChange={(e) => setForm((p) => ({ ...p, change_summary: e.target.value }))} className="pn-input" />
              )}
              <div className="flex justify-end gap-2">
                <button type="button" onClick={() => { setShowForm(false); setEditingAgentId(null); }} className="pn-btn-secondary">Cancel</button>
                <button type="submit" className="pn-btn-primary">{editingAgentId ? 'Save New Version' : 'Save Agent'}</button>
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
                        <p className="text-[11px] text-[var(--soc-faint)]">{a.category} · v{a.current_version} · {a.model_provider || 'default'}</p>
                      </div>
                      <StatusBadge status={a.status} />
                    </div>
                    <p className="mt-2 text-xs text-[var(--soc-muted)]">{a.description || 'No description.'}</p>
                  </div>
                  <div className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-[var(--soc-line)] pt-3">
                    <button type="button" onClick={() => handleOpenEdit(a)} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <Pencil size={12} /> Edit
                    </button>
                    <button type="button" onClick={() => handleShowVersions(a.id)} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <History size={12} /> Versions
                    </button>
                    <button type="button" onClick={async () => { await duplicateAgentApi(a.id); loadAll(); }} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <Copy size={12} /> Duplicate
                    </button>
                    <button type="button" onClick={async () => { const c = await createConversationApi({ agent_id: a.id, title: `Chat with ${a.name}` }); setActiveConvId(c.id); setTab('Conversations'); loadAll(); }} className="pn-btn-secondary h-7 px-2 text-[11px]">
                      <MessageSquare size={12} /> Chat
                    </button>
                    <button type="button" aria-label={`Archive ${a.name}`} onClick={async () => { await archiveAgentApi(a.id); loadAll(); }} className="pn-btn-secondary h-7 px-2 text-[11px] text-[var(--soc-red)]">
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
                <div>
                  <h3 className="font-semibold text-[var(--soc-text)]">Version History</h3>
                  {usageByAgent[versionsFor] && (
                    <p className="text-[11px] text-[var(--soc-faint)]">
                      Usage: {usageByAgent[versionsFor].conversations} conversation(s) · {usageByAgent[versionsFor].messages} message(s) · {usageByAgent[versionsFor].tasks} task(s)
                    </p>
                  )}
                </div>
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
            <select aria-label="Playground agent" value={pgAgentId} onChange={(e) => setPgAgentId(e.target.value)} className="pn-input">
              <option value="">Select an agent...</option>
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name} ({a.model_provider || 'default'})</option>)}
            </select>
          </div>
          <textarea rows={4} value={pgPrompt} onChange={(e) => setPgPrompt(e.target.value)} placeholder="Enter a test prompt..." className="pn-input" />
          <div className="flex gap-2">
            <button type="submit" disabled={pgRunning || !pgAgentId || !pgPrompt.trim()} className="pn-btn-primary">
              <Play size={13} /> {pgRunning ? 'Running...' : 'Run Test'}
            </button>
            {pgRunning && (
              <button type="button" onClick={handleStopPlayground} className="pn-btn-secondary">
                <Square size={12} /> Stop
              </button>
            )}
          </div>
          {pgResult && (
            <div className="rounded-lg border border-[var(--soc-line)] bg-[var(--pn-subtle-fill)] p-4 text-xs">
              <p className="font-medium text-[var(--soc-text)]">{pgResult.message}</p>
              <p className="soc-mono mt-1 text-[10px] text-[var(--soc-faint)]">
                configured={String(pgResult.configured)} · status={pgResult.error_code || 'ok'} · latency={pgResult.latency_ms}ms · usage={pgResult.usage ? `${pgResult.usage.total_tokens} tok` : 'not reported'}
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
                <div
                  key={c.id}
                  className={`rounded-lg border p-2.5 text-left text-xs ${
                    activeConvId === c.id ? 'border-[var(--pn-active-border)] bg-[var(--pn-active-bg)]' : 'border-transparent bg-[var(--pn-subtle-fill)]'
                  }`}
                >
                  {renamingConvId === c.id ? (
                    <div className="flex gap-1.5">
                      <input
                        value={renameDraft}
                        onChange={(e) => setRenameDraft(e.target.value)}
                        className="pn-input h-7 flex-1 text-xs"
                        aria-label="Conversation title"
                      />
                      <button type="button" onClick={() => handleRenameConversation(c.id)} className="pn-btn-primary h-7 px-2 text-[11px]">Save</button>
                    </div>
                  ) : (
                    <div className="flex items-start justify-between gap-2">
                      <button type="button" onClick={() => setActiveConvId(c.id)} className="flex-1 text-left">
                        <p className="font-medium text-[var(--soc-text)]">{c.title}</p>
                        <p className="text-[10px] text-[var(--soc-faint)]">{c.status} · {formatTimestamp(c.updated_at)}</p>
                      </button>
                      <div className="flex gap-1">
                        <button type="button" aria-label={`Rename ${c.title}`} onClick={() => { setRenamingConvId(c.id); setRenameDraft(c.title); }} className="text-[var(--soc-faint)] hover:text-[var(--soc-text)]">
                          <Pencil size={12} />
                        </button>
                        <button type="button" aria-label={`Archive ${c.title}`} onClick={() => handleArchiveConversation(c.id)} className="text-[var(--soc-faint)] hover:text-[var(--soc-red)]">
                          <Archive size={12} />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}
          </aside>
          <section className="soc-card flex min-h-[380px] flex-col p-4 lg:col-span-8">
            <div className="flex-1 space-y-2 overflow-y-auto">
              {messages.map((m) => {
                const failed = m.metadata?.status === 'failed';
                return (
                  <div
                    key={m.id}
                    className={`rounded-lg border px-3 py-2 text-xs ${
                      failed
                        ? 'border-[var(--soc-sev-critical-border)] bg-[var(--soc-sev-critical-bg)]'
                        : 'border-[var(--soc-line)] bg-[var(--pn-subtle-fill)]'
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-[10px] font-semibold uppercase text-[var(--soc-faint)]">
                        {m.role} {failed ? `· ${m.metadata?.error_code || 'failed'}` : ''}
                      </p>
                      <span className="text-[10px] text-[var(--soc-faint)]">{formatTimestamp(m.created_at)}</span>
                    </div>
                    <p className="mt-1 whitespace-pre-wrap text-[var(--soc-text)]">{m.content}</p>
                    {failed && (
                      <button
                        type="button"
                        onClick={() => handleRetryMessage(m.id)}
                        disabled={sending}
                        className="pn-btn-secondary mt-2 h-6 px-2 text-[11px]"
                      >
                        <RotateCcw size={11} /> Retry
                      </button>
                    )}
                  </div>
                );
              })}
              {messages.length < messagesTotal && (
                <button
                  type="button"
                  onClick={() => loadMessages(activeConvId, messages.length, true)}
                  className="pn-btn-secondary mx-auto block h-7 px-3 text-[11px]"
                >
                  Load more ({messagesTotal - messages.length} remaining)
                </button>
              )}
            </div>
            <form onSubmit={handleSendMessage} className="mt-3 space-y-2 border-t border-[var(--soc-line)] pt-3">
              <div className="flex items-center gap-2 text-[11px] text-[var(--soc-faint)]">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={generateReply}
                    onChange={(e) => setGenerateReply(e.target.checked)}
                  />
                  Generate assistant reply using agent&apos;s configured provider
                </label>
              </div>
              <div className="flex gap-2">
                <input
                  value={msgDraft}
                  onChange={(e) => setMsgDraft(e.target.value)}
                  placeholder="Type a message..."
                  className="pn-input flex-1"
                  disabled={!activeConvId || sending}
                />
                {sending ? (
                  <button type="button" onClick={handleStopGeneration} className="pn-btn-secondary">
                    <Square size={12} /> Stop
                  </button>
                ) : (
                  <button type="submit" disabled={!activeConvId || !msgDraft.trim()} className="pn-btn-primary">
                    <Send size={13} /> Send
                  </button>
                )}
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
};

export default AgentManagementPage;
