import React, { useEffect, useState } from 'react';
import { createPortal, flushSync } from 'react-dom';
import { AlertTriangle, ArrowRight, ExternalLink, Package, Printer, QrCode, Search } from 'lucide-react';
import QRCode from 'qrcode';
import { api } from './api.js';
import { Brand, DataList, ErrorLine, statusLabel } from './ui.jsx';

const MAX_STICKERS = 200;
const shortDate = value => new Date(`${value}T00:00:00`).toLocaleDateString('en-IN', { day: '2-digit', month: 'short', year: 'numeric' });

// The stickers for one batch, one per pack. Hidden on screen; styles.css shows only this when printing.
function StickerSheet({ batch, product, qr, copies }) {
  return createPortal(<div className="sticker-sheet">{Array.from({ length: copies }, (_, index) => <div className="sticker" key={index}>
    <img src={qr} alt=""/>
    <div><strong>{product?.name}</strong><strong lang="kn">{product?.name_kn}</strong>
      <span>Batch: <b>{batch.code}</b></span>
      <span>Made: {shortDate(batch.made_on)}</span>
      <span>Best before: {shortDate(batch.best_before)}</span>
      <small>Scan to check this batch<br/><span lang="kn">ಬ್ಯಾಚ್ ಪರಿಶೀಲಿಸಲು ಸ್ಕ್ಯಾನ್ ಮಾಡಿ</span></small></div>
  </div>)}</div>, document.body);
}

function PrintStickers({ batch, product, qr, kn }) {
  const t = (english, kannada) => kn ? kannada : english;
  const [copies, setCopies] = useState(String(batch.packs));
  const [sheet, setSheet] = useState(0);
  const count = Number(copies);
  const valid = Number.isInteger(count) && count >= 1 && count <= MAX_STICKERS;
  return <form className="packs print-stickers" onSubmit={event => {
    event.preventDefault();
    if (!valid) return;
    flushSync(() => setSheet(count)); // the sheet must be on the page before the print window opens
    window.print();
  }}>
    <label className="form-label">{t('Stickers to print', 'ಮುದ್ರಿಸಬೇಕಾದ ಸ್ಟಿಕ್ಕರ್‌ಗಳು')}
      <input type="number" inputMode="numeric" min="1" max={MAX_STICKERS} value={copies} onChange={event => setCopies(event.target.value)} required/></label>
    <button className="primary" disabled={!valid}><Printer size={16}/>{t('Print stickers', 'ಸ್ಟಿಕ್ಕರ್ ಮುದ್ರಿಸಿ')}</button>
    {sheet > 0 && <StickerSheet batch={batch} product={product} qr={qr} copies={sheet}/>}
  </form>;
}

function TraceLink({ batch, product, kn }) {
  const { code } = batch;
  const t = (english, kannada) => kn ? kannada : english;
  const [qr, setQr] = useState('');
  const url = new URL(`/b/${encodeURIComponent(code)}`, window.location.origin).href;
  useEffect(() => {
    let mounted = true;
    setQr('');
    QRCode.toDataURL(url, { width: 300, margin: 4 }).then(image => mounted && setQr(image)).catch(() => {});
    return () => { mounted = false; };
  }, [url]);
  const localOnly = ['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname);
  return <div className="trace-link">
    {qr && <img src={qr} width="96" height="96" alt={`QR code for batch ${code}`}/>}
    <a className="secondary" href={url} target="_blank" rel="noreferrer"><ExternalLink size={16}/>{t('Open public batch page', 'ಸಾರ್ವಜನಿಕ ಬ್ಯಾಚ್ ಪುಟ ತೆರೆಯಿರಿ')}</a>
    {qr && <a className="secondary" href={qr} download={`${code}-qr.png`}>{t('Save QR image', 'QR ಚಿತ್ರ ಉಳಿಸಿ')}</a>}
    {localOnly && <p className="muted">Open this workspace by its network address before making a QR for another device.</p>}
    {qr && batch.status === 'active' && <PrintStickers batch={batch} product={product} qr={qr} kn={kn}/>}
  </div>;
}

export function Batches({ workspace, kn, busy, run, onDraft, goWorkflow, batchId, onSelect }) {
  const { batches, approval, product } = workspace;
  const t = (english, kannada) => kn ? kannada : english;
  const batch = batches?.find(item => item.id === batchId) || batches?.[0];
  if (!batch) return <section className="card flow-card"><h2>{t('Batch ledger', 'ಬ್ಯಾಚ್ ದಾಖಲೆ')}</h2><p className="muted">Batches logged by the backend will appear here.</p></section>;

  return <div className="flow-stack">
    <section className="card flow-card">
      <div className="side-head"><div className="head-icon"><Package size={19}/></div><h2>{t('Batch ledger', 'ಬ್ಯಾಚ್ ದಾಖಲೆ')}</h2></div>
      <div className="batch-list">{batches.map(item => <button key={item.id} type="button" className={batch.id === item.id ? 'selected' : ''}
        onClick={() => onSelect(item.id)} aria-pressed={batch.id === item.id}><strong>{item.code}</strong>
        <span>{item.made_on} · {item.packs} {t('packs', 'ಪ್ಯಾಕ್‌ಗಳು')}</span><span className={`tag ${item.status}`}>{statusLabel(item.status, kn)}</span></button>)}</div>
    </section>
    <BatchDetails key={batch.id} batch={batch} product={product} approval={approval} busy={busy} run={run} onDraft={onDraft} goWorkflow={goWorkflow} kn={kn}/>
  </div>;
}

function BatchDetails({ batch, product, approval, busy, run, onDraft, goWorkflow, kn }) {
  const t = (english, kannada) => kn ? kannada : english;
  const [status, setStatus] = useState(null);
  const [buyers, setBuyers] = useState(null);
  const [reason, setReason] = useState('');

  useEffect(() => {
    let current = true;
    if (batch.status === 'recalled') {
      api.recall(batch.id).then(value => current && setStatus(value)).catch(() => {});
    }
    return () => { current = false; };
  }, [batch.id, batch.status]);

  async function getBuyers() {
    await run(async () => setBuyers(await api.buyers(batch.id)));
  }

  const recallPending = approval?.kind === 'recall' && approval.payload.batch_id === batch.id;
  return <section className="card flow-card">
    <div className="side-head"><div className="head-icon"><QrCode size={20}/></div><h2>{batch.code}</h2><span className={`tag ${batch.status}`}>{statusLabel(batch.status, kn)}</span></div>
    <DataList entries={[[t('Packs', 'ಪ್ಯಾಕ್‌ಗಳು'), batch.packs], [t('Made on', 'ತಯಾರಿಸಿದ ದಿನ'), batch.made_on], [t('Best before', 'ಬಳಕೆಗೆ ಸೂಕ್ತ ದಿನಾಂಕ'), batch.best_before], [t('Void reason', 'ರದ್ದತಿಯ ಕಾರಣ'), batch.void_reason]]}/>
    {batch.status !== 'void' && <TraceLink batch={batch} product={product} kn={kn}/>}
    <div className="divider"/>
    <h3>{t('Buyer trace and recall', 'ಖರೀದಿದಾರರ ಪತ್ತೆ ಮತ್ತು ಹಿಂಪಡೆಯುವಿಕೆ')}</h3>
    <button className="secondary" disabled={busy} onClick={getBuyers}><Search size={16}/>{t('Check recorded buyers', 'ದಾಖಲಾದ ಖರೀದಿದಾರರನ್ನು ನೋಡಿ')}</button>
    {buyers && <div>
      <DataList entries={[[t('Recorded orders', 'ದಾಖಲಾದ ಆರ್ಡರ್‌ಗಳು'), buyers.total_recorded_orders], [t('Reachable by phone', 'ಫೋನ್ ಮೂಲಕ ಸಂಪರ್ಕಿಸಬಹುದು'), buyers.reachable_by_phone]]}/>
      {buyers.note && <p className="muted">{buyers.note}</p>}
      {buyers.by_channel.map(group => <details key={group.channel}><summary>{group.channel} · {group.orders} orders · {group.packs} packs</summary>
        <ul>{group.buyers.map((item, index) => <li key={index}>{item.buyer_name || item.name} · {item.buyer_phone || item.phone || 'No phone'} · {item.packs} packs</li>)}</ul>
      </details>)}
    </div>}
    {recallPending && <p><button className="text-button" onClick={goWorkflow}>{t('Open recall approval', 'ಹಿಂಪಡೆಯುವಿಕೆಯ ಒಪ್ಪಿಗೆ ತೆರೆಯಿರಿ')} <ArrowRight size={16}/></button></p>}
    {batch.status === 'active' && !recallPending && <form className="form-block" onSubmit={async event => {
      event.preventDefault();
      if (reason.trim() && await onDraft(batch.id, reason.trim())) setReason('');
    }}><label className="form-label">{t('Reason for recall', 'ಹಿಂಪಡೆಯುವಿಕೆಯ ಕಾರಣ')}<input value={reason} onChange={event => setReason(event.target.value)} required/></label>
      <button className="secondary" disabled={busy || !reason.trim()}>{t('Review recall draft', 'ಹಿಂಪಡೆಯುವಿಕೆಯ ಕರಡು ಪರಿಶೀಲಿಸಿ')}</button>
    </form>}
    {batch.status === 'recalled' && <div className="recall-status">
      <p className="warning"><AlertTriangle size={17}/> {t('The public batch page shows the recall.', 'ಸಾರ್ವಜನಿಕ ಬ್ಯಾಚ್ ಪುಟದಲ್ಲಿ ಹಿಂಪಡೆಯುವಿಕೆ ಕಾಣಿಸುತ್ತದೆ.')}</p>
      <button className="secondary" disabled={busy} onClick={() => run(async () => setStatus(await api.recall(batch.id)))}>{t('Refresh message status', 'ಸಂದೇಶ ಸ್ಥಿತಿ ನವೀಕರಿಸಿ')}</button>
      {status && <>
        <DataList entries={[[t('Sent', 'ಕಳುಹಿಸಲಾಗಿದೆ'), status.counts.sent], [t('Pending', 'ಬಾಕಿ'), status.counts.pending], [t('Failed', 'ವಿಫಲವಾಗಿದೆ'), status.counts.failed],
          [t('No phone on record', 'ಫೋನ್ ಸಂಖ್ಯೆ ದಾಖಲಾಗಿಲ್ಲ'), status.not_reachable.length]]}/>
        <p className="muted">WhatsApp delivery is simulated by this backend.</p>
        <ul>{status.messages.map(msg => <li key={msg.id}><strong>{msg.to_name}</strong> · {statusLabel(msg.status, kn)} · {msg.attempts} {t('attempts', 'ಪ್ರಯತ್ನಗಳು')} {msg.last_error && `· ${msg.last_error}`}</li>)}</ul>
        {status.note && <p>{status.note}</p>}
        {status.counts.pending > 0 && <button className="secondary" disabled={busy} onClick={() => run(async () => setStatus(await api.retryRecall(batch.id)))}>{t('Retry pending messages', 'ಬಾಕಿ ಸಂದೇಶಗಳನ್ನು ಮತ್ತೆ ಕಳುಹಿಸಿ')}</button>}
      </>}
    </div>}
  </section>;
}

export function PublicBatch({ initialCode = '' }) {
  const initial = initialCode || new URLSearchParams(window.location.search).get('code') || '';
  const [code, setCode] = useState(initial);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const lookup = async value => {
    setResult(null); setError(''); setLoading(true);
    try { setResult(await api.publicBatch(value)); }
    catch (failure) { setError(failure.message); }
    finally { setLoading(false); }
  };
  useEffect(() => {
    document.documentElement.lang = 'kn';
    if (initial) lookup(initial);
  }, [initial]);

  return <main className="public-page">
    <Brand/>
    <section className="card flow-card">
      <h1>ಬ್ಯಾಚ್ ಪರಿಶೀಲಿಸಿ</h1>
      <form className="packs" onSubmit={event => {
        event.preventDefault();
        if (!code.trim() || loading) return;
        window.history.replaceState(null, '', `/b/${encodeURIComponent(code.trim())}`);
        lookup(code.trim());
      }}>
        <label className="form-label">ಬ್ಯಾಚ್ ಕೋಡ್<input value={code} onChange={event => setCode(event.target.value)} required/></label>
        <button className="primary" disabled={loading || !code.trim()}><Search size={17}/>ಬ್ಯಾಚ್ ಪರಿಶೀಲಿಸಿ</button>
      </form>
      <ErrorLine message={error}/>
      {result && <div className={`public-result ${result.status === 'recalled' ? 'public-recalled' : ''}`} role="status">
        <h2>{result.product_name}</h2><p lang="kn">{result.product_name_kn}</p>
        <DataList entries={[['ಬ್ಯಾಚ್', result.code], ['ತಯಾರಕರು', result.maker_name], ['ಜಿಲ್ಲೆ', result.district],
          ['ಸ್ಥಿತಿ', statusLabel(result.status, true)], ['ತಯಾರಿಸಿದ ದಿನ', result.made_on], ['ಬಳಕೆಗೆ ಸೂಕ್ತ ದಿನಾಂಕ', result.best_before], ['ನೋಂದಣಿ', result.fssai_no]]}/>
        <p lang="kn"><strong>{result.message_kn || result.message_en || 'ಸಕ್ರಿಯ ಬ್ಯಾಚ್ ದಾಖಲೆ'}</strong></p>
        <p lang="en">{result.message_en || 'Active batch record'}</p>
      </div>}
    </section>
  </main>;
}
