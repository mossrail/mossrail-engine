/* Accessible captions from observed gameplay cues, not waveform recognition. */
(function(root) {
  'use strict';
  const ID = 'mossrail-a11y-captions';
  const CUES = Object.freeze({
    step: {text:'[Passos]', window:72},
    jump: {text:'[Salto]', window:30},
    land: {text:'[Aterrissagem]', window:30},
    interact: {text:'[Interação]', window:42},
    pickup: {text:'[Item coletado]', window:24},
  });
  const PRIORITY = ['pickup','interact','jump','land','step'];
  const MAX_EVENTS = 256;
  const MAX_HISTORY = 32;
  const safeSpeaker = value => typeof value === 'string' && value.length <= 64 &&
    /^[\p{L}\p{N}][\p{L}\p{M}\p{N}_. -]{0,63}$/u.test(value) ? value.trim() : null;

  function connect(prefs, transcripts={}) {
    const phrases = new Map();
    if (transcripts && typeof transcripts === 'object' && !Array.isArray(transcripts)) {
      for (const [actor, text] of Object.entries(transcripts).slice(0, 32)) {
        if (/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/.test(actor) && typeof text === 'string' &&
            Array.from(text).length <= 240 && text.trim() && !/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(text)) {
          phrases.set(actor,text.trim());
        }
      }
    }
    if (!prefs || typeof prefs.get !== 'function') throw Error('Preferências de acessibilidade ausentes.');
    const document = root.document;
    let region = document?.getElementById(ID) ?? null;
    if (!region && document) {
      region = document.createElement('output');
      region.id = ID;
      const target = document.querySelector('main > footer') || document.querySelector('main') || document.body;
      target.appendChild(region);
    }
    if (region) {
      region.setAttribute('role','status');
      region.setAttribute('aria-live','polite');
      region.setAttribute('aria-atomic','true');
      region.setAttribute('aria-label','Legendas e estado da partida');
    }
    let last, speaker, speechAnnounced, goal, goalAnnounced, recent, caption, ends, lastAudio, lastKind;
    const enabled = () => prefs.get()?.captions === true;
    function paint(value) {
      caption = value;
      if (region && region.textContent !== value) region.textContent = value;
    }
    function syncPrefs() {
      const active = enabled();
      if (region) region.hidden = !active;
      if (!active) {
        paint('');
        speechAnnounced = null;
        lastAudio = -Infinity;
        lastKind.clear();
      }
      return active;
    }
    function reset() {
      last = -1;
      speaker = null;
      speechAnnounced = null;
      goal = false;
      goalAnnounced = false;
      recent = [];
      ends = -1;
      lastAudio = -Infinity;
      lastKind = new Map();
      paint('');
      syncPrefs();
    }
    function say(frame, kind, value, speakerName=null, hold=54) {
      paint(value);
      ends = frame+hold;
      recent.push({frame,kind,text:value,...(speakerName ? {speaker:speakerName} : {})});
      if (recent.length > MAX_HISTORY) recent.shift();
    }
    function observeFrame(state) {
      const active = syncPrefs();
      if (!Number.isSafeInteger(state?.frame) || state.frame < 0 || state.frame <= last ||
          !Array.isArray(state.events) || state.events.length > MAX_EVENTS) return false;
      const frame = last = state.frame;
      const current = state.dialogue;
      const dialogue = current && typeof current === 'object' &&
        Number.isSafeInteger(current.visible_chars) && current.visible_chars >= 0;
      speaker = dialogue ? (safeSpeaker(current.actor) || 'personagem') : null;
      if (speaker === null) speechAnnounced = null;
      const seen = new Map();
      for (const row of state.events) {
        const kind = row?.type;
        if (kind === 'goal') goal = true;
        const code = kind === 'coin' ? 'pickup' : kind;
        if (typeof code === 'string' && Object.hasOwn(CUES,code) && !seen.has(code)) seen.set(code,row);
      }
      if (state.goal === true) goal = true;
      if (!active) return true;
      if (goal) {
        if (!goalAnnounced || caption === '') {
          if (!goalAnnounced) say(frame,'goal','Objetivo alcançado.',null,Infinity);
          else paint('Objetivo alcançado.');
          goalAnnounced = true;
        }
        return true;
      }
      if (caption && frame >= ends) paint('');
      if (speaker !== null) {
        if (speechAnnounced !== speaker) {
          const phrase = phrases.get(speaker);
          say(frame,'dialogue',phrase ? speaker+': '+phrase : 'Fala de '+speaker+'.',speaker,105);
          speechAnnounced = speaker;
        }
        return true;
      }

      if (frame-lastAudio < 16) return true;
      for (const kind of PRIORITY) {
        if (!seen.has(kind) || frame-(lastKind.get(kind) ?? -Infinity) < CUES[kind].window) continue;
        const who = kind === 'interact' ? safeSpeaker(seen.get(kind)?.actor) : null;
        say(frame,kind,who ? 'Interação com '+who+'.' : CUES[kind].text,who);
        lastKind.set(kind,frame);
        lastAudio=frame;
        break;
      }
      return true;
    }
    function inspect() {
      return {enabled:enabled(),last_frame:last,speaker,goal,caption,recent:recent.map(row=>({...row}))};
    }
    reset();
    if (typeof prefs.subscribe === 'function') prefs.subscribe(syncPrefs);
    return Object.freeze({observeFrame,reset,inspect});
  }
  const api=Object.freeze({connect});
  if (typeof module === 'object' && module.exports) module.exports=api;
  else Object.defineProperty(root,'MossrailA11yCaptions',{value:api});
})(globalThis);
