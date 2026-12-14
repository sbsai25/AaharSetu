import React, { useEffect, useRef, useState } from 'react';
import { Check, Globe2, Headphones, Info, ListChecks, Map, Package, RefreshCw } from 'lucide-react';
import { api } from './api.js';
import { ErrorLine } from './ui.jsx';
import { VoiceGuide } from './VoiceGuide.jsx';
import { ApprovalCard, Workflow } from './Workflow.jsx';
import { Batches } from './Batches.jsx';

const sections = [
  ['voice', 'Voice assistant', 'ಧ್ವನಿ ಸಹಾಯಕ', Headphones],
  ['workflow', 'Workflow', 'ಕಾರ್ಯಯೋಜನೆ', ListChecks],
  ['batches', 'Batches & recall', 'ಬ್ಯಾಚ್ ಮತ್ತು ಹಿಂಪಡೆಯುವಿಕೆ', Package],
];

const journey = [
  ['Recipe', 'ರೆಸಿಪಿ'], ['FSSAI', 'FSSAI'], ['Allergen', 'ಅಲರ್ಜನ್'], ['Label', 'ಲೇಬಲ್'],
  ['Cost', 'ವೆಚ್ಚ'], ['Batch', 'ಬ್ಯಾಚ್'], ['ONDC', 'ONDC'], ['Recall', 'ಹಿಂಪಡೆತ'],
];
const journeyState = {
  ONBOARDING: 0, RECIPE_CAPTURED: 0, RECIPE_CONFIRMED: 1, REG_DRAFTED: 1, REG_SUBMITTING: 1,
  REGISTERED: 2, LABEL_CHECKED: 4, COSTED: 5, BATCH_LOGGED: 6, LISTING_DRAFTED: 6, LISTED: 6,
  RECALL_DRAFTED: 7, RECALL_SENT: 7,
};

function JourneyProgress({ active, complete, kn }) {
  return <ol className="journey-progress" aria-label={kn ? 'ಕಾರ್ಯಯೋಜನೆಯ ಹಂತಗಳು' : 'Workflow progress'}>
    {journey.map(([name, nameKn], index) => {
      const done = index < active || (index === 6 && complete);
      return <li key={name} className={done ? 'done' : undefined} aria-current={index === active ? 'step' : undefined}>
        <span className="step-number" aria-hidden="true">{done ? <Check size={12}/> : index + 1}</span>
        <span>{kn ? nameKn : name}</span>
      </li>;
    })}
  </ol>;
}

function workspaceLocation() {
  const query = new URLSearchParams(window.location.search);
  const requested = query.get('view');
  const page = sections.some(([key]) => key === requested) ? requested : 'voice';
  const batch = Number(query.get('batch'));
  return { page, batchId: Number.isSafeInteger(batch) && batch > 0 ? batch : null };
}

export default function App() {
  const [{ page, batchId }, setLocation] = useState(workspaceLocation);
  const [kn, setKn] = useState(() => {
    try { return localStorage.getItem('aaharsetu-language') !== 'en'; }
    catch { return true; }
  });
  const [headerPanel, setHeaderPanel] = useState(null);
  const [workspace, setWorkspace] = useState({});
  const [talk, setTalk] = useState(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState('');
  const [details, setDetails] = useState('');
  const [busy, setBusy] = useState(true);
  const [connected, setConnected] = useState(false);
  const [recover, setRecover] = useState(false);
  const running = useRef(false);
  const main = useRef(null);

  async function action(work, { refresh = false } = {}) {
    if (running.current || (recover && !refresh)) return false;
    running.current = true;
    setBusy(true);
    setError('');
    try {
      await work();
      if (refresh) setRecover(false);
      return true;
    } catch (failure) {
      setError(failure.code ? `${failure.message} (${failure.code})` : failure.message);
      if (refresh) setConnected(false);
      if ((!failure.status && !refresh) || failure.status === 409 || failure.status >= 500) setRecover(true);
      return false;
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  async function loadCase(existing) {
    const agentCase = existing || await api.case();
    const approval = agentCase.pending_approval_id != null ? await api.approval(agentCase.pending_approval_id) : null;
    setWorkspace(current => ({ ...current, agentCase, approval }));
  }

  async function loadWorkspace() {
    const [maker, products, agentCase, voice, prices] = await Promise.all([
      api.maker(), api.products(), api.case(), api.talk(), api.priceList(),
    ]);
    const product = products.reduce((first, item) => !first || item.id < first.id ? item : first, null);
    const [saved, batches, approval] = await Promise.all([
      product ? api.savedRecipe(product.id) : null,
      product ? api.batches(product.id) : [],
      agentCase.pending_approval_id != null ? api.approval(agentCase.pending_approval_id) : null,
    ]);
    const modules = await api.modules().catch(() => null);
    setWorkspace({ maker, product, saved, batches, agentCase, approval, prices, modules });
    setTalk(voice);
    setConnected(true);
  }

  useEffect(() => { action(loadWorkspace, { refresh: true }); }, []);
  useEffect(() => {
    const language = kn ? 'kn' : 'en';
    document.documentElement.lang = language;
    try { localStorage.setItem('aaharsetu-language', language); } catch { /* Storage can be disabled. */ }
  }, [kn]);
  useEffect(() => {
    const restore = () => setLocation(workspaceLocation());
    window.addEventListener('popstate', restore);
    return () => window.removeEventListener('popstate', restore);
  }, []);

  function navigate(next, selected = batchId, { replace = false } = {}) {
    setHeaderPanel(null);
    const url = new URL(window.location.href);
    if (next === 'voice') url.searchParams.delete('view');
    else url.searchParams.set('view', next);
    if (selected != null) url.searchParams.set('batch', String(selected));
    else url.searchParams.delete('batch');
    if (url.href !== window.location.href) {
      if (replace) window.history.replaceState(null, '', url);
      else window.history.pushState(null, '', url);
    }
    setLocation(workspaceLocation());
    if (!replace) window.requestAnimationFrame(() => {
      main.current?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    });
  }

  const ready = connected && !busy && !recover;
  const refresh = () => action(loadWorkspace, { refresh: true });
  const recordError = async (answer, input) => action(async () => {
    setDetails('');
    const turn = await api.voiceTurn(answer, input);
    setTalk(turn);
    if (!turn.error) setDraft(current => current === draft ? '' : current);
    if (turn.error) throw Object.assign(new Error(turn.error), { status: 422 });
  });

  async function confirm() {
    await action(async () => {
      setDetails('');
      const result = await api.confirmRecipe(workspace.product.id);
      if (!result.confirmed) throw new Error('The backend did not confirm the recipe. Refresh to check its status.');
      setWorkspace(current => ({ ...current, saved: result }));
      setTalk(current => ({ ...current, state: 'ready' }));
      const latest = await api.savedRecipe(workspace.product.id);
      if (latest?.id !== result.id) throw new Error('The latest recipe changed. Refresh the workspace to review it.');
      setWorkspace(current => ({ ...current, saved: latest }));
      setDetails(`Recipe version ${latest.version} saved and verified.`);
    });
  }

  async function nextStep(continueJourney = false) {
    await action(async () => {
      setDetails('');
      let current = workspace.agentCase;
      let response;
      // Each request runs one committed backend step. Stop wherever the maker needs to act.
      for (let step = 0; step < 6; step += 1) {
        const previous = current;
        response = await api.step();
        current = response.case;
        const recent = current.history.slice(previous?.history.length ?? 0);
        if (!continueJourney || current.pending_approval_id != null ||
            ['BATCH_LOGGED', 'LISTED', 'RECALL_DRAFTED', 'RECALL_SENT'].includes(current.state) ||
            (current.state === 'COSTED' && !current.inputs?.packs) ||
            ['done', 'wait_approval'].includes(response.did) ||
            recent.some(event => event.ok === false) ||
            (current.state === previous?.state && !recent.length)) break;
      }
      await loadCase(current);
      const product = workspace.product;
      if (product) {
        const [saved, batches, products, maker] = await Promise.all([api.savedRecipe(product.id), api.batches(product.id), api.products(), api.maker()]);
        setWorkspace(state => ({ ...state, saved, batches, maker, product: products.find(item => item.id === product.id) || product }));
      }
      if (response?.did === 'done' && current.state !== 'LISTED') setDetails('The backend has no further step in this case.');
    });
  }

  const decide = (decision, payload) => action(async () => {
    setDetails('');
    const approval = await api.decide(workspace.approval.id, decision, payload);
    setWorkspace(current => ({ ...current, approval }));
  });

  const demoRules = Object.entries(workspace.modules || {}).some(([name, module]) =>
    name.startsWith('p4.') && (module.source === 'fake' || module.error));

  const [, sectionName, sectionNameKn] = sections.find(([key]) => key === page);
  const backendState = workspace.agentCase?.state;
  const activeStage = workspace.approval?.kind === 'label' && workspace.approval?.status === 'pending'
    ? 3 : journeyState[backendState] ?? 0;
  const progress = <JourneyProgress active={activeStage} complete={backendState === 'LISTED'} kn={kn}/>;
  const panelButton = (key, label, className, accessibleLabel) => <button type="button" className={className} aria-label={accessibleLabel}
    aria-expanded={headerPanel === key} aria-controls={`heritage-${key}`}
    onClick={() => setHeaderPanel(current => current === key ? null : key)}>{label}</button>;
  return <div className="heritage-app">
    <header className="heritage-topbar">
      <button type="button" className="lakshmi-brand" onClick={() => navigate('voice')} aria-label="Lakshmi Assistant, AaharSetu">
        <span className="lakshmi-mark" lang="kn">ಲ</span><span lang="en">Lakshmi Assistant</span>
      </button>
      <button type="button" className="language" onClick={() => setKn(!kn)} aria-label={kn ? 'Switch to English' : 'Switch to Kannada'}>
        <Globe2 size={15}/><span><span className="translate-label">{kn ? 'Translate · ' : ''}</span>{kn ? 'EN' : 'ಕನ್ನಡ'}</span>
      </button>
      {panelButton('connection', <><span className="connection-dot"/>{connected ? 'Live' : 'API'}</>, `connection ${connected ? 'online' : ''}`)}
      {panelButton('scenes', <><Map size={15}/><span>{kn ? 'ಹಂತಗಳು' : 'Scenes'}</span></>, 'header-tool', kn ? 'ಹಂತಗಳು' : 'Scenes')}
      {panelButton('pitch', <><Info size={15}/><span>{kn ? 'ಪರಿಚಯ' : 'Pitch'}</span></>, 'header-tool', kn ? 'ಪರಿಚಯ' : 'Pitch')}
    </header>
      <main ref={main} tabIndex={-1} className="main">
        <section className="card connection-panel" id="heritage-connection" hidden={headerPanel !== 'connection'}>
          <h2>{kn ? 'ಬ್ಯಾಕೆಂಡ್ ಸಂಪರ್ಕ' : 'Backend connection'}</h2>
          <p role="status">{connected ? (kn ? 'ಸಂಪರ್ಕಿತ' : 'Connected') : busy ? (kn ? 'ಸಂಪರ್ಕಿಸುತ್ತಿದೆ' : 'Connecting') : (kn ? 'ಸಂಪರ್ಕವಿಲ್ಲ' : 'Offline')}</p>
          <button type="button" className="secondary" disabled={busy} onClick={refresh}><RefreshCw size={16}/>{kn ? 'ಮಾಹಿತಿ ನವೀಕರಿಸಿ' : 'Refresh workspace'}</button>
          {workspace.modules && <details className="module-status"><summary>{kn ? 'ಸಂಪರ್ಕಗಳ ಸ್ಥಿತಿ' : 'Integration status'}</summary>
            <ul>{Object.entries(workspace.modules).map(([name, item]) =>
              <li key={name}><span>{name}</span><strong>{item.source || 'unknown'}</strong>{item.error && <small>{item.error}</small>}</li>)}</ul>
          </details>}
        </section>
        <section className="card connection-panel" id="heritage-scenes" hidden={headerPanel !== 'scenes'}>
          <h2>{kn ? 'ಹಂತಕ್ಕೆ ಹೋಗಿ' : 'Go to a screen'}</h2>
          <div className="button-row">{sections.map(([key, name, nameKn, Icon]) => <button key={key} type="button" className="secondary" onClick={() => navigate(key)}>
            <Icon size={16}/>{kn ? nameKn : name}
          </button>)}</div>
        </section>
        <section className="card connection-panel" id="heritage-pitch" hidden={headerPanel !== 'pitch'}>
          <h2>{kn ? 'ಆಹಾರಸೇತು' : 'AaharSetu'}</h2>
          <p>{kn ? 'ಮನೆ ಆಹಾರ ತಯಾರಕರಿಗೆ ಕನ್ನಡ ಧ್ವನಿ ಸಹಾಯಕ. ಪಾಕವಿಧಾನ ಹೇಳಿ, ವೆಚ್ಚ ಮತ್ತು ಲೇಬಲ್ ಪರಿಶೀಲಿಸಿ, ನಂತರ ಬ್ಯಾಚ್ ದಾಖಲಿಸಿ.'
            : 'A Kannada voice assistant for home food makers. Speak a recipe, review the price and label, and create a traceable batch.'}</p>
          <p>{kn ? 'ನೋಂದಣಿ, ಪಟ್ಟಿ ಮತ್ತು ಸಂದೇಶ ಸೇವೆಗಳು ಮಾದರಿ ಸೇವೆಗಳು.' : 'Registration, listing and messaging use demo services.'}</p>
        </section>
        <ErrorLine message={error}/>
        {recover && <div className="warning"><button className="text-button" onClick={refresh} disabled={busy}><RefreshCw size={16}/>{kn ? 'ಮಾಹಿತಿ ನವೀಕರಿಸಿ' : 'Refresh workspace'}</button></div>}
        {details && <p className="inline-success" role="status">{details}</p>}
        {page !== 'voice' && <><h1 className="section-title">{kn ? sectionNameKn : sectionName}</h1>{progress}</>}
            {page === 'voice' && <div className="flow-stack"><VoiceGuide talk={talk} saved={workspace.saved} product={workspace.product}
              connected={connected} busy={busy || recover} draft={draft} setDraft={setDraft} onTurn={recordError}
              progress={progress} stageTitle={`${activeStage + 1}/${journey.length} · ${journey[activeStage][kn ? 1 : 0]}`}
              onConfirm={confirm} waitingApproval={workspace.approval?.status === 'pending'}
              recallActive={workspace.agentCase?.state.startsWith('RECALL_') || workspace.approval?.kind === 'recall'}
              goApproval={() => {
                const card = document.getElementById('approval-card');
                if (card) {
                  card.focus({ preventScroll: true });
                  card.scrollIntoView({ block: 'nearest' });
                }
                else navigate('workflow');
              }}
              goWorkflow={() => navigate('workflow')} kn={kn}/>
              {workspace.approval?.status === 'pending' &&
                <ApprovalCard key={workspace.approval.id} approval={workspace.approval} onDecide={decide} busy={!ready} demoRules={demoRules} kn={kn}/>}
              {workspace.approval && workspace.approval.status !== 'pending' &&
                <div className="inline-success" role="status"><span>Decision recorded.</span>
                  <button className="text-button" disabled={!ready} onClick={() => nextStep()}>{kn ? 'ದಾಖಲಿಸಿದ ನಿರ್ಧಾರ ಅನ್ವಯಿಸಿ' : 'Apply recorded decision'}</button>
                </div>}
            </div>}
            {page === 'workflow' && <Workflow workspace={workspace} kn={kn} busy={!ready} onStep={() => nextStep()} onContinue={() => nextStep(true)}
              goVoice={() => navigate('voice')} goBatch={id => navigate('batches', id ?? batchId)} selectedBatchId={batchId}
              onDecide={decide}
              onPacks={packs => action(async () => loadCase(await api.packs(packs)))}
              onPrice={(name, value) => action(async () => {
                const price = await api.updatePrice(name, value);
                setWorkspace(current => ({ ...current, prices: current.prices.map(item => item.id === price.id ? price : item) }));
              })}/>}
            {page === 'batches' && <Batches workspace={workspace} kn={kn} busy={!ready} run={action} batchId={batchId}
              onSelect={id => navigate('batches', id, { replace: true })}
              onDraft={(id, reason) => action(async () => {
                await api.draftRecall(id, reason);
                await loadCase();
                navigate('workflow', id);
              })} goWorkflow={() => navigate('workflow', batchId)}/>}
      </main>
      <nav className="heritage-dock" aria-label={kn ? 'ಕಾರ್ಯಕ್ಷೇತ್ರ' : 'Workspace'}>
        {sections.map(([key, name, nameKn, Icon]) => <button type="button" key={key}
          onClick={() => navigate(key)} aria-current={page === key ? 'page' : undefined}>
          <Icon size={17}/><span>{kn ? nameKn : name}</span>
        </button>)}
      </nav>
  </div>;
}
