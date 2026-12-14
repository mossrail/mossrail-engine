'use strict';
const assert = require('node:assert/strict');
const test = require('node:test');
require('../tools/portable_runtime/accessibility-prefs.js');
const {create} = globalThis.MossrailA11yPreferences;
const key = 'mossrail-accessibility-v1';

function fakeStorage() {
  const data = new Map();
  return {getItem: (name) => data.get(name) ?? null, setItem: (name, value) => data.set(name, value)};
}

test('defaults preserve all native keyboard bit bindings and add no optional settings', () => {
  const prefs = create({});
  const bindings = {ArrowLeft: 1, KeyA: 1, ArrowRight: 2, KeyD: 2, ArrowUp: 4, KeyW: 4,
    ArrowDown: 8, KeyS: 8, Space: 16, KeyE: 32};
  assert.deepEqual(prefs.get(), {text_pct: 100, contrast: 'default', color: 'default',
    reduced_motion: false, limit_flashes: false, stable_view: false, captions: false,
    toggle_hold: false, speed_pct: 100, remap: bindings});
  for (const [code, mask] of Object.entries(bindings)) assert.equal(prefs.key(code), mask);
  assert.equal(prefs.key('KeyZ'), 0);
  assert.equal(prefs.key(null), 0);
});

test('validated partial changes persist, report detached snapshots and reset', () => {
  const localStorage = fakeStorage(), host = {localStorage};
  const prefs = create(host), updates = [];
  const off = prefs.subscribe((value) => {
    value.remap.KeyH = 32;
    updates.push(value);
  });
  const patch = {text_pct: 150, contrast: 'high', color: 'tritanopia', captions: true,
    limit_flashes: true, stable_view: true, speed_pct: 50, remap: {KeyH: 1, NumpadEnter: 16}};
  const value = prefs.set(patch);
  assert.deepEqual(prefs.get(), value);
  assert.equal(updates.length, 1);
  assert.equal(updates[0].remap.KeyH, 32);
  assert.equal(value.remap.KeyH, 1);
  assert.equal(prefs.key('KeyA'), 0);
  assert.equal(prefs.key('KeyH'), 1);
  patch.remap.KeyH = 4;
  value.remap.KeyH = 2;
  assert.equal(prefs.key('KeyH'), 1);
  assert.deepEqual(create(host).get(), prefs.get());
  assert.equal(JSON.parse(localStorage.getItem(key)).remap.KeyH, 1);
  off();
  prefs.reset();
  assert.equal(updates.length, 1);
  assert.equal(create(host).get().text_pct, 100);
});

test('malformed settings and unavailable or damaged storage never poison the session', () => {
  const localStorage = fakeStorage();
  localStorage.setItem(key, '{"text_pct":124}');
  const prefs = create({localStorage});
  const initial = prefs.get();
  for (const bad of [{speed_pct: 80}, {contrast: 'custom'}, {color: 'protanopia'},
    {captions: 1}, {unknown: true}, {text_pct: '150'}, {remap: {KeyQ: 3}},
    {remap: {'KeyA\n': 1}}, {remap: {JustWords: 1}}, {remap: []}, null]) {
    assert.throws(() => prefs.set(bad), TypeError);
    assert.deepEqual(prefs.get(), initial);
  }
  const browser = create({get localStorage() { throw Error('denied'); }});
  assert.equal(browser.set({reduced_motion: true}).reduced_motion, true);
  assert.equal(browser.reset().reduced_motion, false);
});

test('safe standard gamepad selection, axes deadzone and dpad/native action mask', () => {
  const pad = (pressed, axes, options = {}) => ({
    connected: true, mapping: 'standard', axes,
    buttons: Array.from({length: 16}, (_, index) => ({pressed: pressed.includes(index)})), ...options,
  });
  const entries = [null, pad([15], [0, 0], {connected: false}),
    pad([14], [0, 0], {mapping: ''}), pad([], [.39, -.39]), pad([0, 2, 13], [-.4, -.8]), pad([15], [0, 0])];
  const prefs = create({navigator: {getGamepads: () => entries}});
  assert.equal(prefs.pad(), 1 | 4 | 8 | 16 | 32);
  entries.length = 4;
  assert.equal(prefs.pad(), 0);
  entries[0] = pad([15, 12], [NaN, -2]);
  assert.equal(prefs.pad(), 2 | 4);
  assert.equal(create({navigator: {getGamepads() { throw Error('unavailable'); }}}).pad(), 0);
});
