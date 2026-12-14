import React, { useEffect, useRef, useState } from 'react';
import { ChevronDown, CircleHelp, Globe2, Headphones, Leaf, ListChecks, Package, RefreshCw, ShieldCheck, Wifi, WifiOff } from 'lucide-react';
import { api } from './api.js';
import { Brand, ErrorLine } from './ui.jsx';
import { VoiceGuide } from './VoiceGuide.jsx';
import { ApprovalCard, Roadmap, Workflow } from './Workflow.jsx';
import { Batches } from './Batches.jsx';

const sections = [
  ['voice', 'Voice assistant', 'ಧ್ವನಿ ಸಹಾಯಕ', Headphones],
  ['workflow', 'Workflow', 'ಕಾರ್ಯಯೋಜನೆ', ListChecks],
  ['batches', 'Batches & recall', 'ಬ್ಯಾಚ್ ಮತ್ತು ಹಿಂಪಡೆಯುವಿಕೆ', Package],
];

function workspaceLocation() {
  const query = new URLSearchParams(window.location.search);
  const requested = query.get('view');
  const page = sections.some(([key]) => key === requested) ? requested : 'voice';
  const batch = Number(query.get('batch'));
  return { page, batchId: page !== 'voice' && Number.isSafeInteger(batch) && batch > 0 ? batch : null };
}

export default function App() {
  const [{ page, batchId }, setLocation] = useState(workspaceLocation);
  const [kn, setKn] = useState(true);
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
  useEffect(() => { document.documentElement.lang = kn ? 'kn' : 'en'; }, [kn]);
  useEffect(() => {
    const restore = () => setLocation(workspaceLocation());
    window.addEventListener('popstate', restore);
    return () => window.removeEventListener('popstate', restore);
  }, []);

  function navigate(next, selected = null, { replace = false } = {}) {
    const url = new URL(window.location.href);
    if (next === 'voice') url.searchParams.delete('view');
    else url.searchParams.set('view', next);
    if (next !== 'voice' && selected != null) url.searchParams.set('batch', String(selected));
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

  const [,_en,_kn] = sections.find(([key]) => key === page);
  const productName = kn ? workspace.product?.name_kn || workspace.product?.name : workspace.product?.name;
  return <div className="app">
    <header className="topbar">
      <div className="top-inner"><Brand/>
        <span className="header-divider"/><span className="workspace-title">{kn ? 'ತಯಾರಕರ ಕಾರ್ಯಕ್ಷೇತ್ರ' : 'Maker workspace'}</span>
        <div className="top-actions">
          <span className={`connection ${connected ? 'online' : ''}`} role="status">
            {connected ? <Wifi size={16}/> : <WifiOff size={16}/>}
            <span>{connected ? (kn ? 'ಸಂಪರ್ಕಿತ' : 'Connected') : (busy ? 'Connecting' : 'Offline')}</span>
          </span>
          <button type="button" className="language" onClick={() => setKn(!kn)} aria-label={kn ? 'Switch to English' : 'Switch to Kannada'}><Globe2 size={17}/><span>{kn ? 'English' : 'ಕನ್ನಡ'}</span><ChevronDown size={14}/></button>
          {workspace.maker && <span className="profile" title={workspace.maker.name}>{workspace.maker.name.slice(0, 1)}</span>}
        </div>
      </div>
    </header>
    <div className="app-grid">
      <nav className="sidebar" aria-label="Workspace">
        <div className="nav-links">{sections.map(([key, name, nameKn, Icon]) =>
          <button type="button" key={key} onClick={() => navigate(key)} aria-current={page === key ? 'page' : undefined}>
            <Icon size={20}/><span>{kn ? nameKn : name}</span>
          </button>)}</div>
        <div className="sidebar-foot"><button type="button" className="text-button" disabled={busy} onClick={refresh}><RefreshCw size={17}/>Refresh workspace</button>
          {workspace.modules && <details className="module-status"><summary><CircleHelp size={17}/>Integration status</summary>
            <ul>{Object.entries(workspace.modules).map(([name, item]) =>
              <li key={name}><span>{name}</span><strong>{item.source || 'unknown'}</strong>{item.error && <small>{item.error}</small>}</li>)}</ul>
          </details>}
        </div>
      </nav>
      <main ref={main} tabIndex={-1} className="main">
        <div className="intro"><div>
          <h1>{page === 'voice' ? (kn ? 'ನಿಮ್ಮ ಅಡುಗೆಯನ್ನು ಹಂಚಿಕೊಳ್ಳಿ' : 'Tell us what you make.') : kn ? _kn : _en}</h1>
          <p>{page === 'voice' ? (kn ? 'ನಿಮ್ಮ ಪಾಕವಿಧಾನ ಹೇಳಿ. ಸಹಾಯಕನ ಉತ್ತರ ಕೇಳಿ ಮತ್ತು ಉಳಿಸುವ ಮೊದಲು ಪರಿಶೀಲಿಸಿ.' :
            'Describe your recipe, hear the reply, and review it before saving.') : page === 'workflow'
              ? 'Review the backend’s next step and decide what goes ahead.' : 'Check batch codes, trace recorded buyers, and review recalls.'}</p>
        </div>{productName && <span className="product-chip"><Leaf size={17}/>{productName}</span>}</div>
        <ErrorLine message={error}/>
        {recover && <p className="call-note">Refresh to check the latest saved state before retrying. <button className="text-button" onClick={refresh} disabled={busy}>Refresh workspace</button></p>}
        {details && <p className="inline-success" role="status">{details}</p>}
        <div className="workspace-layout">
          <div className="content-column">
            {page === 'voice' && <div className="flow-stack"><VoiceGuide talk={talk} saved={workspace.saved} product={workspace.product}
              connected={connected} busy={busy || recover} draft={draft} setDraft={setDraft} onTurn={recordError}
              onConfirm={confirm} waitingApproval={workspace.approval?.status === 'pending'}
              recallActive={workspace.agentCase?.state.startsWith('RECALL_') || workspace.approval?.kind === 'recall'}
              goApproval={() => {
                const card = document.getElementById('approval-card');
                if (card) card.focus();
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
          </div>
          <div className="right-rail">
            <Roadmap agentCase={workspace.agentCase} kn={kn} open={page === 'workflow' ? undefined : () => navigate('workflow')}/>
            <div className="decision-note"><ShieldCheck size={20}/><p>{kn ? 'ನಿಮ್ಮ ಒಪ್ಪಿಗೆ ಅಗತ್ಯ.' : 'You approve every recipe and decision.'}</p></div>
          </div>
        </div>
      </main>
    </div>
  </div>;
}
