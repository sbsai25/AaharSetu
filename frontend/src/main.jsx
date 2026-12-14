import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import { PublicBatch } from './Batches.jsx';
import './styles.css';

const page = window.location.pathname.replace(/\/$/, '');
const batchMatch = page.match(/^\/b\/([^/]+)$/);
let batchCode = '';
try { if (batchMatch) batchCode = decodeURIComponent(batchMatch[1]); } catch { /* Let the user enter a code. */ }

createRoot(document.getElementById('root')).render(
  page === '/batch' || batchMatch ? <PublicBatch initialCode={batchCode} /> : <App />
);
