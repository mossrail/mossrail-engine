/* Local demo controller; no resource requests, persistence, or hardware emulation. */
const commands = ['continue', 'route', 'retry', 'cancel', 'hold'];
const visible = {
  ready: ['continue', 'route'], loading: ['hold', 'cancel'],
  error: ['retry', 'route', 'cancel'], success: ['route', 'cancel'], route: ['cancel'],
};
const labels = {
  ready: 'Pronto para continuar.',
  loading: 'Carregando…',
  error: 'Não foi possível continuar. Tente novamente.',
  success: 'Operação concluída.',
  route: 'Rota revelada.',
};
const directions = {ArrowLeft:-1, ArrowUp:-1, ArrowRight:1, ArrowDown:1};
const padKeys = ['left','right','up','down','accept','cancel'];

export function mount(root, {delay=120, gamepad=true}={}) {
  if (!root || root.id !== 'console' || root.tagName !== 'MAIN' ||
      !Number.isInteger(delay) || delay < 0 || delay > 10000 || typeof gamepad !== 'boolean') {
    throw new TypeError('Invalid Ronda console root or options');
  }
  const buttons=[...root.querySelectorAll('button[data-command]')];
  if (buttons.length!==commands.length || commands.some(k=>buttons.filter(b=>b.dataset.command===k).length!==1))
    throw new TypeError('Expected one button for every Ronda command');
  const status=root.querySelector('[data-role=status]');
  if (!status) throw new TypeError('Missing local status output');
  const route=root.querySelector('[data-role=route]');
  const win=root.ownerDocument.defaultView;
  let state='ready', selection=null, timer=null, generation=0, failed=false, raf=null, stopped=false;
  let injected={}, observed={};
  const available=()=>buttons.filter(b=>visible[state].includes(b.dataset.command)&&b.dataset.command!=='hold');
  status.setAttribute('aria-live','polite');
  status.setAttribute('aria-atomic','true');

  function update(focus=false) {
    root.dataset.state=state;
    root.setAttribute('aria-busy',state==='loading'?'true':'false');
    for(const b of buttons) {
      const command=b.dataset.command;
      b.hidden=!visible[state].includes(command);
      b.disabled=b.hidden||command==='hold';
      b.tabIndex=-1;
    }
    const allowed=available();
    if (!allowed.includes(selection)) selection=allowed[0];
    if (selection) {
      selection.tabIndex=0;
      if (focus) selection.focus();
    }
    if (route) route.hidden=state!=='route';
    status.setAttribute('role',state==='error'?'alert':'status');
    if (status.textContent!==labels[state]) status.textContent=labels[state];
  }
  function clear() {
    generation++;
    if (timer!==null) win.clearTimeout(timer);
    timer=null;
  }
  function action(command) {
    if (stopped || !visible[state].includes(command) || command==='hold') return;
    if (command==='cancel') {
      clear(); state='ready'; selection=null; update(true); return;
    }
    if (command==='route') {
      clear(); state='route'; selection=null; update(true); return;
    }
    const shouldFail=command==='continue'&&!failed;
    state='loading'; selection=null; update(true);
    const request=++generation;
    timer=win.setTimeout(()=>{
      if (stopped || request!==generation || state!=='loading') return;
      timer=null;
      if (shouldFail) failed=true;
      state=shouldFail?'error':'success'; selection=null;
      update(root.contains(root.ownerDocument.activeElement));
    },delay);
  }
  function move(offset) {
    const allowed=available();
    if (!allowed.length) return;
    const index=allowed.indexOf(selection);
    selection=allowed[(index+offset+allowed.length)%allowed.length];
    update(true);
  }
  function keys(e) {
    if (!e.altKey&&!e.ctrlKey&&!e.metaKey&&Object.hasOwn(directions,e.key)) {
      e.preventDefault(); move(directions[e.key]);
    } else if (e.key==='Escape'&&state!=='ready') {
      e.preventDefault(); action('cancel');
    }
  }
  function click(e) {
    const b=e.target?.closest?.('button[data-command]');
    if (buttons.includes(b)&&!b.disabled) action(b.dataset.command);
  }
  function focusIn(e) {
    if (available().includes(e.target)&&selection!==e.target) {
      selection=e.target; update();
    }
  }
  function consume(current,last) {
    const edge=k=>current[k]&&!last[k];
    if (edge('cancel')) { action('cancel'); return; }
    const prev=edge('left')||edge('up'), next=edge('right')||edge('down');
    if (prev!==next) move(next?1:-1);
    if (edge('accept')&&selection) action(selection.dataset.command);
  }
  function inputGamepad(snapshot) {
    if (stopped) return;
    if (!snapshot||typeof snapshot!=='object'||Array.isArray(snapshot)||Object.keys(snapshot).some(
      k=>!padKeys.includes(k)||typeof snapshot[k]!=='boolean')) throw new TypeError('Invalid gamepad snapshot');
    consume(snapshot,injected);
    injected={...snapshot};
  }
  function poll() {
    if (stopped) return;
    try {
      const p=[...win.navigator.getGamepads()].find(candidate=>candidate?.connected);
      const pressed=i=>Boolean(p?.buttons?.[i]?.pressed);
      const axis=(i,threshold)=>threshold<0?(p?.axes?.[i]??0)<=threshold:(p?.axes?.[i]??0)>=threshold;
      const current=p?{left:pressed(14)||axis(0,-.55),right:pressed(15)||axis(0,.55),
        up:pressed(12)||axis(1,-.55),down:pressed(13)||axis(1,.55),
        accept:pressed(0),cancel:pressed(1)}:{};
      // A physical controller never steals focus from another page section.
      if (root.contains(root.ownerDocument.activeElement)) consume(current,observed);
      observed=current;
    } catch {
      // Browser/permissions may forbid the optional API.
    }
    raf=win.requestAnimationFrame(poll);
  }

  root.addEventListener('keydown',keys);
  root.addEventListener('click',click);
  root.addEventListener('focusin',focusIn);
  update();
  if (gamepad&&typeof win?.navigator?.getGamepads==='function'&&typeof win.requestAnimationFrame==='function')
    raf=win.requestAnimationFrame(poll);
  return Object.freeze({
    inspect:()=>({state,selected:selection?.dataset.command??null,failed_once:failed}),
    inputGamepad,
    destroy() {
      if (stopped) return;
      stopped=true; clear();
      if (raf!==null) win.cancelAnimationFrame(raf);
      root.removeEventListener('keydown',keys);
      root.removeEventListener('click',click);
      root.removeEventListener('focusin',focusIn);
    },
  });
}
