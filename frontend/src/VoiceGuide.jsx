import React, { useEffect, useRef, useState } from 'react';
import { AudioLines, Captions, CircleStop, FileUp, Headphones, Mic, Play, RotateCcw, Send, Square } from 'lucide-react';
import { api } from './api.js';
import { ErrorLine, Ingredients } from './ui.jsx';
import { useVoiceRecorder } from './useVoiceRecorder.js';

const maxClipBytes = 25 * 1024 * 1024;

export function VoiceGuide({ talk, saved, product, connected, busy, draft, setDraft, onTurn, onConfirm, goWorkflow, waitingApproval, recallActive, goApproval, kn }) {
  const [restart, setRestart] = useState(false);
  const [audioError, setAudioError] = useState('');
  const [clip, setClip] = useState(null);
  const [playing, setPlaying] = useState(false);
  const [loadingAudio, setLoadingAudio] = useState(false);
  const [conversation, setConversation] = useState(false);
  const conversationActive = useRef(false);
  const audio = useRef(null);
  const readVersion = useRef(0);
  const autoRead = useRef(false);
  const fileInput = useRef(null);
  const clipPreview = useRef(null);
  const t = (english, kannada) => kn ? kannada : english;
  const needsAnswer = !restart && talk?.state === 'needs_clarification';
  const needsReview = !restart && talk?.state === 'awaiting_confirmation';
  const answering = needsAnswer || needsReview;
  const localizedQuestions = kn && talk?.clarification_questions_kn?.length === talk?.clarification_questions?.length
    ? talk?.clarification_questions_kn : talk?.clarification_questions;
  const questions = restart ? [] : localizedQuestions || [];
  const inFlight = busy;
  const audioActive = playing || loadingAudio;
  const ingredients = talk?.recipe?.ingredients || [];
  const canConfirm = needsReview && !questions.length && ingredients.length > 0 &&
    ingredients.every(item => typeof item.qty_g === 'number' && !item.requires_confirmation) &&
    Number(talk.recipe.yield_g) > 0;

  function stopAudio() {
    readVersion.current++;
    if (audio.current) {
      const { player, url } = audio.current;
      player.pause();
      player.src = '';
      URL.revokeObjectURL(url);
      audio.current = null;
    }
  }

  useEffect(() => {
    if (!clip || !clipPreview.current) return;
    const player = clipPreview.current;
    const url = URL.createObjectURL(clip);
    player.src = url;
    return () => {
      player.pause();
      player.removeAttribute('src');
      player.load();
      URL.revokeObjectURL(url);
    };
  }, [clip]);

  function silenceReply() {
    stopAudio();
    setPlaying(false);
    setLoadingAudio(false);
  }

  function finishConversation() {
    conversationActive.current = false;
    setConversation(false);
  }

  function endConversation() {
    finishConversation();
    autoRead.current = false;
    cancelRecording();
    silenceReply();
  }

  function recordingError(message) {
    finishConversation();
    setAudioError(message);
  }

  function selectClip(file) {
    if (!file) return;
    if (!file.size || file.size > maxClipBytes) {
      recordingError('Choose a non-empty audio file under 25 MB.');
      return;
    }
    setAudioError('');
    setClip(file);
  }

  function acceptRecording(file, automatic) {
    if (!automatic) {
      selectClip(file);
    } else if (conversationActive.current) {
      if (!file.size || file.size > maxClipBytes) selectClip(file);
      else send(file, true);
    }
  }

  const { mode, start, stop, cancel: cancelRecording } = useVoiceRecorder({
    onClip: acceptRecording, onError: recordingError,
  });

  function beginConversation() {
    clipPreview.current?.pause();
    silenceReply();
    setAudioError('');
    conversationActive.current = true;
    setConversation(true);
    start({ automatic: true });
  }

  useEffect(() => {
    if (!conversation) return;
    const onVisibility = () => {
      if (document.hidden && conversationActive.current) endConversation();
    };
    document.addEventListener('visibilitychange', onVisibility);
    return () => document.removeEventListener('visibilitychange', onVisibility);
  }, [conversation]);

  useEffect(() => {
    silenceReply();
    if (autoRead.current) {
      const continueAfterReply = conversationActive.current && talk?.state === 'needs_clarification';
      if (!continueAfterReply || !talk?.readback_url) finishConversation();
      if (talk?.readback_url) playReadback({ automatic: true, continueAfterReply });
    }
    autoRead.current = false;
    return stopAudio;
  }, [talk]);

  async function playReadback({ automatic = false, continueAfterReply = false } = {}) {
    const request = ++readVersion.current;
    clipPreview.current?.pause();
    setAudioError('');
    setLoadingAudio(true);
    try {
      const audioFile = await api.readback();
      if (request !== readVersion.current) return;
      const url = URL.createObjectURL(audioFile);
      const player = new Audio(url);
      audio.current = { player, url };
      player.onended = () => {
        if (request !== readVersion.current) return;
        silenceReply();
        if (continueAfterReply && conversationActive.current && !document.hidden) start({ automatic: true });
      };
      await player.play();
      if (request === readVersion.current) setPlaying(true);
    } catch {
      if (request === readVersion.current) {
        stopAudio();
        setPlaying(false);
        if (continueAfterReply) finishConversation();
        if (!automatic || continueAfterReply) {
          setAudioError('Audio could not play. Use Hear reply or answer the question below.');
        }
      }
    } finally {
      if (request === readVersion.current || !audio.current) setLoadingAudio(false);
    }
  }

  async function send(input, handsFree = false) {
    clipPreview.current?.pause();
    silenceReply();
    setAudioError('');
    autoRead.current = true;
    const sent = await onTurn(answering, input);
    if (!sent) {
      autoRead.current = false;
      if (handsFree && conversationActive.current) {
        finishConversation();
        setClip(input);
      }
      return;
    }
    setClip(null);
    setRestart(false);
  }

  const recording = mode === 'recording';
  const available = connected && !inFlight && mode === 'idle' && !conversation;
  const pose = recallActive ? 'recall' : waitingApproval ? 'approval' : playing ? 'speaking'
    : recording ? 'listening' : connected && (busy || loadingAudio) ? 'thinking' : 'idle';
  const status = playing ? t('Speaking', 'ಮಾತನಾಡುತ್ತಿದೆ')
    : recording ? t('Listening', 'ಆಲಿಸುತ್ತಿದೆ')
    : mode === 'starting' ? t('Opening microphone', 'ಮೈಕ್ ಸಿದ್ಧವಾಗುತ್ತಿದೆ')
    : loadingAudio ? t('Loading Kannada reply', 'ಕನ್ನಡ ಉತ್ತರ ಸಿದ್ಧವಾಗುತ್ತಿದೆ')
    : busy ? t('Working on your request', 'ದಯವಿಟ್ಟು ಕಾಯಿರಿ')
    : !connected ? t('Backend offline', 'ಸಂಪರ್ಕವಿಲ್ಲ')
    : needsAnswer ? t('Waiting for your answer', 'ನಿಮ್ಮ ಉತ್ತರಕ್ಕಾಗಿ ಕಾಯುತ್ತಿದೆ')
    : needsReview ? t('Recipe ready to review', 'ಪಾಕವಿಧಾನ ಪರಿಶೀಲಿಸಲು ಸಿದ್ಧ')
    : waitingApproval ? t('Approval requested', 'ಒಪ್ಪಿಗೆ ಅಗತ್ಯ')
    : t('Ready to listen', 'ಕೇಳಲು ಸಿದ್ಧ');

  return <section className="voice-stack" aria-label={t('Voice assistant', 'ಧ್ವನಿ ಸಹಾಯಕ')}>
    <article className="card call-card">
      <div className="card-head">
        <div className="head-icon"><AudioLines size={21} /></div>
        <div><h2>{t('Voice assistant', 'ಧ್ವನಿ ಸಹಾಯಕ')}</h2><p>{t('Speak Kannada or type your recipe', 'ಕನ್ನಡದಲ್ಲಿ ಹೇಳಿ ಅಥವಾ ಪಾಕವಿಧಾನ ಬರೆಯಿರಿ')}</p></div>
        <span className="tag ai-tag" lang="en"><span /> AI assistant</span>
      </div>
      <div className={`stage assistant-${pose}${waitingApproval ? ' approval-ring' : ''}`} data-state={pose}>
        <div className="assistant-symbol" aria-hidden="true"><span className="assistant-halo"/>
          <span className="assistant-ring"/><span className="assistant-core"><AudioLines size={37}/></span>
        </div>
        <div className="assistant-state" role="status" aria-live="polite">
          <span className={recording || recallActive ? 'red-dot' : 'status-dot'}/>
          {recallActive ? t('Recall', 'ಹಿಂಪಡೆಯುವಿಕೆ') : waitingApproval ? t('Tap the card', 'ಕಾರ್ಡ್ ಒತ್ತಿ') : status}
        </div>
        {waitingApproval && <button className="secondary approval-shortcut" type="button" onClick={goApproval}>
          {recallActive ? t('Tap the card', 'ಕಾರ್ಡ್ ಒತ್ತಿ') : t('Show approval', 'ಒಪ್ಪಿಗೆ ಕಾರ್ಡ್ ನೋಡಿ')}
        </button>}
      </div>
      {talk?.spoken_response && <div className="caption" aria-live="polite"><Captions size={19}/><p lang="kn">{talk.spoken_response}</p></div>}
      <div className="call-actions">
        <button type="button" className={recording && !conversation ? 'danger' : 'secondary'}
          disabled={!recording && !available}
          onClick={() => {
            if (recording) stop();
            else {
              clipPreview.current?.pause();
              silenceReply();
              setAudioError('');
              start();
            }
          }}>
          {recording ? <Square size={17}/> : <Mic size={19}/>}
          {recording ? (conversation ? t('Send this turn', 'ಉತ್ತರ ಕಳುಹಿಸಿ') : t('Finish recording', 'ಧ್ವನಿಮುದ್ರಣ ಮುಗಿಸಿ'))
            : answering ? t('Record an answer', 'ಉತ್ತರ ದಾಖಲಿಸಿ') : t('Record recipe', 'ಪಾಕವಿಧಾನ ದಾಖಲಿಸಿ')}
        </button>
        <button type="button" className="secondary" disabled={!audioActive && (!talk?.readback_url || inFlight || mode !== 'idle')}
          onClick={() => {
            if (audioActive) {
              if (conversation) endConversation();
              else silenceReply();
            } else {
              playReadback();
            }
          }}>
          {audioActive ? <CircleStop size={18}/> : <Play size={17}/>}
          {audioActive ? t('Stop audio', 'ಧ್ವನಿ ನಿಲ್ಲಿಸಿ') : t('Hear reply', 'ಉತ್ತರ ಕೇಳಿ')}
        </button>
        <button type="button" className="secondary upload-button" disabled={!available} onClick={() => fileInput.current.click()}>
          <FileUp size={18}/>{t('Upload audio', 'ಧ್ವನಿ ಸೇರಿಸಿ')}
        </button>
        <input hidden ref={fileInput} type="file" accept="audio/*,.webm,.m4a,.wav,.ogg"
          onChange={event => { selectClip(event.target.files?.[0]); event.target.value = ''; }}/>
      </div>
      <div className="conversation-control">
        <button type="button" className={conversation ? 'danger' : 'primary'}
          disabled={!conversation && (!available || !!clip || needsReview)}
          aria-describedby="conversation-help"
          onClick={() => conversationActive.current ? endConversation() : beginConversation()}>
          {conversation ? <Square size={17}/> : <Headphones size={18}/>}
          {conversation ? t('End conversation', 'ಸಂಭಾಷಣೆ ಮುಗಿಸಿ') : t('Start voice conversation', 'ಧ್ವನಿ ಸಂಭಾಷಣೆ ಆರಂಭಿಸಿ')}
        </button>
        <p id="conversation-help" className="muted">
          {conversation
            ? t('Speak naturally. Pause to send your turn.', 'ಸಹಜವಾಗಿ ಮಾತನಾಡಿ. ಉತ್ತರ ಕಳುಹಿಸಲು ಕ್ಷಣ ನಿಲ್ಲಿಸಿ.')
            : t('Hands-free turns send after a pause. The mic closes while the assistant replies.', 'ಮಾತು ನಿಲ್ಲಿಸಿದಾಗ ಉತ್ತರ ಕಳುಹಿಸುತ್ತದೆ. ಸಹಾಯಕ ಉತ್ತರಿಸುವಾಗ ಮೈಕ್ ಮುಚ್ಚಿರುತ್ತದೆ.')}
        </p>
      </div>
      {recording && !conversation && <div className="call-note" role="status">{t('Speak now. Tap Finish recording to review your clip.', 'ಈಗ ಮಾತನಾಡಿ. ಧ್ವನಿ ಪರಿಶೀಲಿಸಲು ಧ್ವನಿಮುದ್ರಣ ಮುಗಿಸಿ.')}</div>}
      {talk?.tts_error && <ErrorLine message={`Kannada audio unavailable: ${talk.tts_error}`}/>}
      <ErrorLine message={audioError}/>
      <ErrorLine message={talk?.error}/>
      {questions.length > 0 && <div className="warning turn-questions" id="recipe-questions" aria-live="polite">
        <strong>{t('Questions to answer', 'ಉತ್ತರಿಸಬೇಕಾದ ಪ್ರಶ್ನೆಗಳು')}</strong>
        <ul>{questions.map((question, index) => <li key={index}>{question}</li>)}</ul>
      </div>}
      {clip && <div className="attachment">
        <div className="clip-summary"><strong>{t('Review your recording', 'ನಿಮ್ಮ ಧ್ವನಿ ಪರಿಶೀಲಿಸಿ')}</strong><small>{clip.name}</small></div>
        <audio ref={clipPreview} controls preload="metadata" aria-label={t('Preview your audio clip', 'ನಿಮ್ಮ ಧ್ವನಿ ಕೇಳಿ')}
          onPlay={silenceReply} />
        <button type="button" className="text-button" disabled={busy} onClick={() => setClip(null)}>{t('Remove', 'ತೆಗೆದುಹಾಕಿ')}</button>
        <button type="button" className="primary" disabled={!available} onClick={() => send(clip)}>
          <Send size={16}/>{answering ? t('Send answer clip', 'ಉತ್ತರದ ಧ್ವನಿ ಕಳುಹಿಸಿ') : t('Send recipe clip', 'ಪಾಕವಿಧಾನದ ಧ್ವನಿ ಕಳುಹಿಸಿ')}
        </button>
      </div>}
      <form className="composer" onSubmit={event => { event.preventDefault(); if (available && draft.trim()) send(draft.trim()); }}>
        <label className="visually-hidden" htmlFor="recipe-text">{answering ? t('Your answer or correction', 'ನಿಮ್ಮ ಉತ್ತರ ಅಥವಾ ತಿದ್ದುಪಡಿ') : t('Your recipe', 'ನಿಮ್ಮ ಪಾಕವಿಧಾನ')}</label>
        <textarea id="recipe-text" aria-describedby={questions.length ? 'recipe-questions' : undefined} value={draft} rows="2" onChange={event => setDraft(event.target.value)}
          placeholder={answering ? t('Type an answer or correction…', 'ಉತ್ತರ ಅಥವಾ ತಿದ್ದುಪಡಿ ಬರೆಯಿರಿ…') : t('Type your recipe in Kannada…', 'ಪಾಕವಿಧಾನವನ್ನು ಕನ್ನಡದಲ್ಲಿ ಬರೆಯಿರಿ…')}/>
        <button type="submit" className="icon-button send" aria-label={t('Send text', 'ಬರಹ ಕಳುಹಿಸಿ')} disabled={!available || !draft.trim()}><Send size={19}/></button>
      </form>
      {talk && <button type="button" className="text-button fresh" disabled={!available} onClick={() => {
        silenceReply(); setRestart(!restart);
      }}><RotateCcw size={15}/>{restart ? t('Return to this recipe', 'ಈ ಪಾಕವಿಧಾನಕ್ಕೆ ಹಿಂದಿರುಗಿ') : t('Start a new recipe', 'ಹೊಸ ಪಾಕವಿಧಾನ ಪ್ರಾರಂಭಿಸಿ')}</button>}
    </article>
    {!restart && talk && <article className="card recipe-card">
      <h2>{t('Review your recipe', 'ಪಾಕವಿಧಾನ ಪರಿಶೀಲಿಸಿ')}</h2>
      {talk.transcript && <details className="transcript"><summary>{t('What the assistant heard', 'ಸಹಾಯಕ ಕೇಳಿದ್ದು')}</summary><p>{talk.transcript}</p></details>}
      <Ingredients items={ingredients} kn={kn} />
      {talk.recipe.yield_g > 0
        ? <p>{t('Recipe yield', 'ಒಟ್ಟು ತೂಕ')} · <strong>{talk.recipe.yield_g} g</strong></p>
        : answering && <p className="muted">{t('Total batch weight is needed before saving.', 'ಉಳಿಸಲು ಒಟ್ಟು ಬ್ಯಾಚ್ ತೂಕ ಅಗತ್ಯ.')}</p>}
      {talk.state === 'ready' && saved?.confirmed
        ? <div className="inline-success" role="status">{t('Saved recipe version', 'ಉಳಿಸಿದ ಪಾಕವಿಧಾನದ ಆವೃತ್ತಿ')} {saved.version}
            <button className="text-button" onClick={goWorkflow}>{t('Open workflow', 'ಕಾರ್ಯಯೋಜನೆ ತೆರೆಯಿರಿ')} →</button></div>
        : <button type="button" className="primary" disabled={!connected || busy || conversation || mode !== 'idle' || !canConfirm || !product}
            onClick={() => { silenceReply(); onConfirm(); }}>{t('Confirm and save recipe', 'ದೃಢಪಡಿಸಿ ಉಳಿಸಿ')}</button>}
    </article>}
  </section>;
}
