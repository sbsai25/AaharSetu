import React, { useState } from 'react';
import { ArrowRight, CalendarClock, Check, CheckCircle2, ClipboardList, History, ListChecks, Mic, Package, QrCode, ScrollText, ShieldCheck, Store, Wallet } from 'lucide-react';
import { DataList, Ingredients, rupees, statusLabel } from './ui.jsx';

const stages = [
  ['Recipe', 'ಪಾಕವಿಧಾನ', Mic], ['Registration', 'ನೋಂದಣಿ', ScrollText], ['Label review', 'ಲೇಬಲ್ ಪರಿಶೀಲನೆ', ShieldCheck],
  ['Costing', 'ವೆಚ್ಚ', Wallet], ['Batch logging', 'ಬ್ಯಾಚ್ ದಾಖಲೆ', Package], ['Listing', 'ಪಟ್ಟಿ', Store],
];
const stateIndex = {
  ONBOARDING: 0, RECIPE_CAPTURED: 0, RECIPE_CONFIRMED: 1, REG_DRAFTED: 1, REG_SUBMITTING: 1, REGISTERED: 2,
  LABEL_CHECKED: 3, COSTED: 4, BATCH_LOGGED: 5, LISTING_DRAFTED: 5, LISTED: 6,
};
const approvalNames = { submission: 'Registration', label: 'Label', price: 'Price', listing: 'ONDC listing', recall: 'Batch recall' };
const approvalTitlesKn = {
  submission: 'ನೋಂದಣಿಗೆ ಒಪ್ಪಿಗೆ', label: 'ಲೇಬಲ್‌ಗೆ ಒಪ್ಪಿಗೆ', price: 'ಬೆಲೆಗೆ ಒಪ್ಪಿಗೆ',
  listing: 'ONDC ಪಟ್ಟಿಗೆ ಒಪ್ಪಿಗೆ', recall: 'ಬ್ಯಾಚ್ ಹಿಂಪಡೆಯಲು ಒಪ್ಪಿಗೆ',
};

export function Roadmap({ agentCase, kn, open }) {
  const stage = stateIndex[agentCase?.state];
  return <aside className="card roadmap">
    <div className="side-head"><div className="head-icon"><ListChecks size={20}/></div><h2>{kn ? 'ನಿಮ್ಮ ಕಾರ್ಯಯೋಜನೆ' : 'Your workflow'}</h2></div>
    <ol>{stages.map(([label, kannada, Icon], index) => <li key={label} className={index === stage ? 'current' : index < stage ? 'done' : ''} aria-current={index === stage ? 'step' : undefined}>
      <span className="step-icon">{index < stage ? <Check size={17}/> : <Icon size={17}/>}</span>
      <span>{kn ? kannada : label}</span>
      {index === stage && <small>{kn ? 'ಈಗ' : 'Current'}</small>}
    </li>)}</ol>
    {agentCase?.state.startsWith('RECALL_') && <p className="warning">{kn ? 'ಹಿಂಪಡೆಯುವಿಕೆ ಪ್ರಗತಿಯಲ್ಲಿದೆ' : 'Recall in progress'}</p>}
    {open && <button className="secondary full" onClick={open}>{kn ? 'ಕಾರ್ಯಯೋಜನೆ ತೆರೆಯಿರಿ' : 'Open workflow'} <ArrowRight size={17}/></button>}
  </aside>;
}

export function Activity({ agentCase }) {
  const history = agentCase?.history || [];
  return <section className="card flow-card">
    <div className="side-head"><div className="head-icon"><History size={19}/></div><h2>Activity</h2></div>
    {history.length ? <ol className="history">{history.slice().reverse().map((item, index) =>
      <li key={index} className={item.ok === false ? 'attention' : ''}>
        <p>{item.text}</p><time dateTime={item.at}>{formatTime(item.at)}</time>
      </li>)}</ol> : <p className="muted">The backend will show completed steps and any issues here.</p>}
  </section>;
}

function formatTime(value) {
  const date = new Date(value && !/(Z|[+-]\d\d:\d\d)$/.test(value) ? value + 'Z' : value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
}

export function ApprovalCard({ approval, onDecide, busy, demoRules, kn }) {
  const [editPrice, setEditPrice] = useState('');
  const p = approval.payload;
  const mock = ['submission', 'listing', 'recall'].includes(approval.kind);
  const t = (english, kannada) => kn ? kannada : english;
  const title = t(`${approvalNames[approval.kind] || approval.kind} approval`, approvalTitlesKn[approval.kind] || 'ಒಪ್ಪಿಗೆ');
  const extra = Number(editPrice);
  return <section id="approval-card" tabIndex={-1} className="card flow-card approval">
    <div className="side-head"><div className="head-icon"><ClipboardList size={21}/></div><h2>{title}</h2>
      <span className={`tag ${approval.status === 'pending' ? 'pending' : ''}`}>{statusLabel(approval.status, kn)}</span></div>
    {mock && <p className="call-note">{t('Demo service', 'ಪ್ರಾತ್ಯಕ್ಷಿಕೆಯ ಸೇವೆ')} · {approval.kind === 'recall' ? 'WhatsApp' : approval.kind === 'listing' ? 'ONDC' : 'FoSCoS'}</p>}
    {demoRules && ['price','label'].includes(approval.kind) && <p className="warning">The backend reports fallback compliance or costing modules.</p>}
    {approval.kind === 'submission' && <DataList entries={[
      ['Application', p.type], ['Applicant', p.applicant_name], ['Phone', p.applicant_phone],
      ['District', p.district], ['Address', p.address], ['Products', p.products?.map(item => item.name).join(', ')],
    ]}/>}
    {approval.kind === 'label' && <>
      <DataList entries={[['Product', p.product_name], ['Ingredients', p.ingredients_desc_order?.join(', ')],
        ['Declared allergens', p.allergens?.length ? p.allergens.join(', ') : 'None listed in this draft'],
        ['Net quantity', p.net_qty], ['MRP', rupees(p.mrp)], ['Unit sale price', p.unit_sale_price],
        ['Batch', p.batch_no], ['Made on', p.mfg_date], ['Best before', p.best_before],
        ['Registration', p.fssai_no], ['Packer address', p.packer_address], ['Vegetarian mark', p.veg_mark != null ? (p.veg_mark ? 'Yes' : 'No') : undefined]]}/>
      {p.nutrition_per_100g && <details><summary>Nutrition per 100 g</summary><DataList entries={Object.entries(p.nutrition_per_100g).map(([key, value]) => [key.replaceAll('_',' '), String(value)])}/></details>}
      {p.flags?.map((flag, index) => <div key={index} className="warning"><strong>{flag.severity} · {flag.rule_id}</strong>
        <p>{(kn && flag.message_kn) || flag.message_en}</p>
        <p>{flag.suggested_fix}</p><small>{flag.citation}</small></div>)}
    </>}
    {approval.kind === 'price' && <>
      <DataList entries={[[t('Cost per pack', 'ಪ್ರತಿ ಪ್ಯಾಕ್ ವೆಚ್ಚ'), rupees(p.breakdown?.cost_per_pack)], [t('Current price', 'ಪ್ರಸ್ತುತ ಬೆಲೆ'), rupees(p.current_price)],
        [t('Suggested price', 'ಸೂಚಿಸಿದ ಬೆಲೆ'), rupees(p.new_price)], ['Ingredients', rupees(p.breakdown?.ingredients)],
        ['Packaging', rupees(p.breakdown?.packaging)], ['Fuel', rupees(p.breakdown?.fuel)],
        ['Labour', rupees(p.breakdown?.labour)], ['Wastage', typeof p.breakdown?.wastage_pct === 'number' ? `${p.breakdown.wastage_pct}%` : undefined]]}/>
      {p.breakdown?.stale_prices?.length > 0 && <p className="warning">Update dated prices for {p.breakdown.stale_prices.join(', ')}.</p>}
      {p.breakdown?.price_dates && <details><summary>Dates used by costing</summary><DataList entries={Object.entries(p.breakdown.price_dates)}/></details>}
      {approval.status === 'pending' && <label className="form-label">{t('Your price in rupees (optional)', 'ನಿಮ್ಮ ಬೆಲೆ ರೂಪಾಯಿಗಳಲ್ಲಿ (ಐಚ್ಛಿಕ)')}<input type="number" min="0.01" step="0.01" value={editPrice} onChange={event => setEditPrice(event.target.value)}/></label>}
    </>}
    {approval.kind === 'listing' && <DataList entries={[['Product', p.product_name], ['Kannada name', p.product_name_kn],
      ['Price', rupees(p.price)], ['Pack size', p.pack_size_g ? `${p.pack_size_g} g` : undefined],
      ['Batch', p.batch_code], ['Packs available', p.packs_available], ['Best before', p.best_before], ['Registration', p.fssai_no]]}/>}
    {approval.kind === 'recall' && <>
      <DataList entries={[['Batch', p.code], ['Reason', p.reason], ['Customers to notify', p.recipients?.length], ['No phone on record', p.not_reachable?.length]]}/>
      <div className="warning"><p lang="kn">{p.message_kn}</p><p>{p.message_en}</p></div>
      {(p.recipients?.length > 0 || p.not_reachable?.length > 0) && <details><summary>{t('Review recorded buyers', 'ದಾಖಲಾದ ಖರೀದಿದಾರರನ್ನು ಪರಿಶೀಲಿಸಿ')}</summary>
        <ul>{[...(p.recipients || []), ...(p.not_reachable || [])].map((item, index) =>
          <li key={index}>{item.to_name || item.buyer_name || item.name || item.channel} · {item.to_phone || item.buyer_phone || item.phone || 'No phone'}</li>)}</ul></details>}
    </>}
    {approval.status === 'pending' && (Object.hasOwn(approvalNames, approval.kind) ?
      <div className="button-row">
        <button className="primary" disabled={busy || (approval.kind === 'price' && editPrice !== '' && !(Number.isFinite(extra) && extra > 0))}
          onClick={() => approval.kind === 'price' && editPrice !== ''
            ? onDecide('changed', { new_price: extra }) : onDecide('approved')}>
          <Check size={18}/>{approval.kind === 'price' && editPrice !== '' ? t('Approve my price', 'ನನ್ನ ಬೆಲೆಗೆ ಒಪ್ಪಿಗೆ ನೀಡಿ') : t('Approve', 'ಒಪ್ಪಿಗೆ ನೀಡಿ')}</button>
        <button className="secondary" disabled={busy} onClick={() => onDecide('cancelled')}>{t('Cancel request', 'ರದ್ದುಗೊಳಿಸಿ')}</button>
      </div> : <p className="warning">This approval type needs a compatible frontend before a decision can be recorded.</p>)}
  </section>;
}

function PriceRow({ price, update, busy }) {
  const [amount, setAmount] = useState('');
  return <form className="price-row" onSubmit={async event => {
    event.preventDefault();
    const value = Number(amount);
    if (Number.isFinite(value) && value > 0 && await update(price.name, value)) setAmount('');
  }}>
    <div><strong>{price.name}</strong><small>{rupees(price.price_per_kg)}/kg · {price.source} · {price.as_of}</small></div>
    <input type="number" min="0.01" step="0.01" value={amount} onChange={event => setAmount(event.target.value)} placeholder="₹ / kg" aria-label={`New price for ${price.name}`}/>
    <button className="secondary" disabled={busy || !amount}>Update</button>
  </form>;
}

const actionLabels = {
  ONBOARDING: 'Prepare registration',
  RECIPE_CAPTURED: 'Check recipe and prepare registration',
  RECIPE_CONFIRMED: 'Prepare registration',
  REG_DRAFTED: 'Submit demo registration',
  REG_SUBMITTING: 'Retry demo registration',
  REGISTERED: 'Check the label',
  LABEL_CHECKED: 'Review costing',
  COSTED: 'Log batch and create QR',
  BATCH_LOGGED: 'Prepare demo listing',
  LISTING_DRAFTED: 'Publish demo listing',
  RECALL_SENT: 'Continue after recall',
};

const actionLabelsKn = {
  ONBOARDING: 'ನೋಂದಣಿ ಸಿದ್ಧಪಡಿಸಿ',
  RECIPE_CAPTURED: 'ಪಾಕವಿಧಾನ ಪರಿಶೀಲಿಸಿ ಮತ್ತು ನೋಂದಣಿ ಸಿದ್ಧಪಡಿಸಿ',
  RECIPE_CONFIRMED: 'ನೋಂದಣಿ ಸಿದ್ಧಪಡಿಸಿ',
  REG_DRAFTED: 'ಪ್ರಾತ್ಯಕ್ಷಿಕೆಯ ನೋಂದಣಿ ಸಲ್ಲಿಸಿ',
  REG_SUBMITTING: 'ನೋಂದಣಿ ಸಲ್ಲಿಸಲು ಮತ್ತೆ ಪ್ರಯತ್ನಿಸಿ',
  REGISTERED: 'ಲೇಬಲ್ ಪರಿಶೀಲಿಸಿ',
  LABEL_CHECKED: 'ವೆಚ್ಚ ಪರಿಶೀಲಿಸಿ',
  COSTED: 'ಬ್ಯಾಚ್ ದಾಖಲಿಸಿ ಮತ್ತು QR ರಚಿಸಿ',
  BATCH_LOGGED: 'ಪ್ರಾತ್ಯಕ್ಷಿಕೆಯ ಪಟ್ಟಿ ಸಿದ್ಧಪಡಿಸಿ',
  LISTING_DRAFTED: 'ಪ್ರಾತ್ಯಕ್ಷಿಕೆಯ ಪಟ್ಟಿ ಪ್ರಕಟಿಸಿ',
  RECALL_SENT: 'ಹಿಂಪಡೆಯುವಿಕೆಯ ನಂತರ ಮುಂದುವರಿಸಿ',
};

export function Workflow({ workspace, kn, onDecide, onStep, onContinue, onPacks, onPrice, busy, goVoice, goBatch, selectedBatchId }) {
  const { agentCase, approval, saved, prices, modules, batches } = workspace;
  const [packs, setPacks] = useState('');
  const t = (english, kannada) => kn ? kannada : english;
  const state = agentCase?.state;
  const waiting = agentCase?.pending_approval_id != null && (!approval || approval.status === 'pending');
  const decided = !!approval && approval.status !== 'pending';
  const needsRecipe = ['ONBOARDING', 'RECIPE_CAPTURED'].includes(state) && !saved?.confirmed;
  const wantsPacks = state === 'COSTED' && !approval;
  const packCount = agentCase?.inputs?.packs;
  const packValue = Number(packs);
  const invalidPacks = !Number.isSafeInteger(packValue) || packValue < 1;
  const demoRules = Object.entries(modules || {}).some(([name, module]) => name.startsWith('p4.') && (module.source === 'fake' || module.error));
  const latest = agentCase?.history?.at(-1);
  const blockedRecipe = latest?.ok === false && /^Label blocked/.test(latest.text);
  const attention = latest?.ok === false && !['rejected', 'approved'].includes(latest.kind);
  const batch = state === 'RECALL_SENT' ? batches?.find(item => item.id === selectedBatchId)
    : ['BATCH_LOGGED', 'LISTING_DRAFTED', 'LISTED'].includes(state) ? batches?.find(item => item.status === 'active') : null;
  const sectionTitle = waiting && approval ? t(`Review ${approvalNames[approval.kind]?.toLowerCase() || 'approval'}`, 'ಒಪ್ಪಿಗೆ ಕಾರ್ಡ್ ಪರಿಶೀಲಿಸಿ')
    : state === 'LISTED' ? t('Demo listing complete', 'ಪ್ರಾತ್ಯಕ್ಷಿಕೆಯ ಪಟ್ಟಿ ಪೂರ್ಣಗೊಂಡಿದೆ')
    : decided ? t('Decision recorded', 'ನಿರ್ಧಾರ ದಾಖಲಾಗಿದೆ')
    : needsRecipe ? t('Confirm a recipe to begin', 'ಮೊದಲು ಪಾಕವಿಧಾನವನ್ನು ದೃಢಪಡಿಸಿ')
    : state === 'BATCH_LOGGED' && batch ? t('Batch and QR ready', 'ಬ್ಯಾಚ್ ಮತ್ತು QR ಸಿದ್ಧವಾಗಿದೆ') : t('Continue your product setup', 'ಉತ್ಪನ್ನದ ಕಾರ್ಯಯೋಜನೆ ಮುಂದುವರಿಸಿ');

  return <div className="flow-stack">
    <section className="card flow-card">
      <div className="side-head"><div className="head-icon"><ClipboardList size={20}/></div><h2>{sectionTitle}</h2></div>
      {waiting && <p className="muted">Review the approval card below. Your choice controls what goes ahead.</p>}
      {!agentCase && <p className="muted">Connect to the backend to load the product workflow.</p>}
      {attention && <p className="warning" role="status">{latest.text}</p>}
      {needsRecipe && <p className="muted">Record or type the recipe, answer any questions, and confirm the amounts and total yield.</p>}
      {state === 'ONBOARDING' && saved?.confirmed && <p className="muted">Start with confirmed recipe version {saved.version}. The backend checks the ingredients before preparing the demo registration.</p>}
      {state === 'LISTED' && <p className="muted">The backend recorded the simulated ONDC listing. Use the batch ledger to open its QR or trace a recall.</p>}
      {batch && <p>Batch <strong>{batch.code}</strong> · {batch.packs} packs</p>}
      {wantsPacks && <form className="packs" onSubmit={async event => {
        event.preventDefault();
        if (!invalidPacks && await onPacks(packValue)) setPacks('');
      }}>
        <label className="form-label">{t('How many packs did you make?', 'ಎಷ್ಟು ಪ್ಯಾಕ್ ತಯಾರಿಸಿದ್ದೀರಿ?')}
          <input type="number" placeholder={packCount?.toString()} min="1" step="1" value={packs} onChange={event => setPacks(event.target.value)}/></label>
        <button className="secondary" disabled={busy || invalidPacks}>{t('Confirm pack count', 'ಪ್ಯಾಕ್ ಸಂಖ್ಯೆಯನ್ನು ದೃಢಪಡಿಸಿ')}</button>
      </form>}
      {wantsPacks && packCount != null && <p>Recorded count · <strong>{packCount}</strong></p>}
      <div className="button-row">
        {decided && <button className="primary" disabled={busy} onClick={onStep}>{t('Apply recorded decision', 'ದಾಖಲಿಸಿದ ನಿರ್ಧಾರ ಅನ್ವಯಿಸಿ')} <ArrowRight size={17}/></button>}
        {needsRecipe && <button className="primary" onClick={goVoice}><Mic size={17}/>Open recipe assistant</button>}
        {!waiting && !decided && !needsRecipe && state !== 'LISTED' && agentCase &&
          <button className="primary" disabled={busy || (wantsPacks && !packCount)} onClick={state === 'RECALL_SENT' ? onStep : onContinue}>
            {blockedRecipe ? t('Recheck saved recipe', 'ಉಳಿಸಿದ ಪಾಕವಿಧಾನ ಮತ್ತೆ ಪರಿಶೀಲಿಸಿ')
              : t(actionLabels[state] || 'Continue workflow', actionLabelsKn[state] || 'ಕಾರ್ಯಯೋಜನೆ ಮುಂದುವರಿಸಿ')} <ArrowRight size={17}/>
          </button>}
        {blockedRecipe && !needsRecipe && <button className="secondary" onClick={goVoice}><Mic size={17}/>Review recipe</button>}
        {(batch || state === 'RECALL_SENT' || state === 'LISTED') &&
          <button className="secondary" onClick={() => goBatch(batch?.id)}><QrCode size={17}/>{batch ? t('Open batch QR', 'ಬ್ಯಾಚ್ QR ತೆರೆಯಿರಿ') : t('Open batch ledger', 'ಬ್ಯಾಚ್ ದಾಖಲೆ ತೆರೆಯಿರಿ')}</button>}
      </div>
    </section>
    {approval && <ApprovalCard key={approval.id} approval={approval} onDecide={onDecide} busy={busy} demoRules={demoRules} kn={kn}/>}
    {saved && <section className="card flow-card">
      <div className="side-head"><div className="head-icon"><CheckCircle2 size={20}/></div><h2>Saved recipe</h2></div>
      <p>Version {saved.version} · {saved.confirmed ? 'Confirmed' : 'Awaiting confirmation'} · {saved.yield_g} g yield</p>
      <Ingredients items={saved.ingredients}/>
      {saved.ingredients.some(item => item.allergen_status == null) && <p className="muted">Some ingredients are awaiting the backend’s allergen check.</p>}
    </section>}
    {!!prices?.length && <details className="card flow-card"><summary><CalendarClock size={19}/>Ingredient prices</summary>
      {prices.map(price => <PriceRow key={price.id} price={price} update={onPrice} busy={busy}/>)}
    </details>}
    <Activity agentCase={agentCase}/>
  </div>;
}
