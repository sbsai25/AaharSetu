import React from 'react';
import { AlertCircle, Wheat } from 'lucide-react';

export function Brand() {
  return <a className="brand" href="/" aria-label="AaharSetu home"><span className="brand-icon"><Wheat size={23}/></span><span>AaharSetu<small lang="kn">ಆಹಾರಸೇತು</small></span></a>;
}

export function ErrorLine({ message }) {
  return message ? <div role="alert" className="error"><AlertCircle size={17}/><span>{message}</span></div> : null;
}

export function DataList({ entries }) {
  return <dl className="data-list">{entries.filter(([, value]) => value !== undefined && value !== null && value !== '').map(([label, value]) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>;
}

export const rupees = value => typeof value === 'number'
  ? new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(value)
  : undefined;

export function Ingredients({ items = [], kn = false }) {
  if (!items.length) return null;
  return <ul className="ingredients">{items.map((item, index) => {
    const uncertain = item.requires_confirmation || (item.confidence != null && item.confidence < 0.75);
    return <li key={index}><div>
      <strong>{kn ? item.name_kn || item.name : item.name}</strong>
      {!kn && item.name_kn && <small lang="kn">{item.name_kn}</small>}
      {item.sub_ingredients?.length > 0 && <small>{item.sub_ingredients.join(', ')}</small>}
      {uncertain && <small className="caution">Review amount</small>}
      {item.allergen_status === 'unknown' && <small className="caution">Needs allergen review</small>}
    </div><span>{item.qty_g == null ? 'Amount needed' : `${item.qty_g} g`}</span></li>;
  })}</ul>;
}


const statusLabels = {
  pending: 'ಬಾಕಿ', approved: 'ಒಪ್ಪಿಗೆ ನೀಡಲಾಗಿದೆ', changed: 'ತಿದ್ದುಪಡಿಯೊಂದಿಗೆ ಒಪ್ಪಿಗೆ',
  cancelled: 'ರದ್ದುಗೊಳಿಸಲಾಗಿದೆ', active: 'ಸಕ್ರಿಯ', recalled: 'ಹಿಂಪಡೆಯಲಾಗಿದೆ', void: 'ರದ್ದು',
  sent: 'ಕಳುಹಿಸಲಾಗಿದೆ', failed: 'ವಿಫಲವಾಗಿದೆ',
};

export function statusLabel(status, kn) {
  return kn ? statusLabels[status] || status : status;
}
