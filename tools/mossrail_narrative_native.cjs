#!/usr/bin/env node
/* Offline quest-profile replay over real native Scene telemetry. */
'use strict';
const fs = require('node:fs');
const path = require('node:path');
const {TextDecoder} = require('node:util');
const profiles = require('./portable_runtime/narrative-session.js');

const LIMITS = {profile: 512 * 1024, telemetry: 16 * 1024 * 1024, actions: 64 * 1024};
const MAX_FRAMES = 3600, MAX_ACTIONS = 256, MAX_EVENTS = 256;
const TOKEN = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$/;
const FLAGS = fs.constants;
const DIRECTORY = FLAGS.O_RDONLY | FLAGS.O_NOFOLLOW | FLAGS.O_DIRECTORY | FLAGS.O_CLOEXEC;
const FILE = FLAGS.O_RDONLY | FLAGS.O_NOFOLLOW | FLAGS.O_NONBLOCK | FLAGS.O_CLOEXEC;

function fail(code, message) {
  const error = new Error(message);
  error.narrativeCli = {code, severity: 'error', message};
  throw error;
}
function requireThat(condition, code, message) {
  if (!condition) fail(code, message);
}
function record(value) { return value !== null && typeof value === 'object' && !Array.isArray(value); }
function exact(value, fields) {
  return record(value) && Object.keys(value).length === fields.length &&
    fields.every((key) => Object.hasOwn(value, key));
}
function id(value) { return typeof value === 'string' && TOKEN.exec(value)?.[0] === value; }
function same(before, after) {
  return before.dev === after.dev && before.ino === after.ino && before.mode === after.mode &&
    before.nlink === after.nlink && before.size === after.size &&
    before.mtimeNs === after.mtimeNs && before.ctimeNs === after.ctimeNs;
}
function parseStrict(text) {
  const value = JSON.parse(text);
  const stack = [];
  for (let i = 0; i < text.length; ++i) {
    const mark = text[i];
    if (mark === '{' || mark === '[') {
      stack.push(mark === '{' ? new Set() : null);
      if (stack.length > 64) throw Error('JSON too deep');
    } else if (mark === '}' || mark === ']') {
      stack.pop();
    } else if (mark === '"') {
      const start = i++;
      while (text[i] !== '"') {
        if (text[i] === '\\') ++i;
        ++i;
      }
      let tail = i + 1;
      while (text[tail] === ' ' || text[tail] === '\t' || text[tail] === '\r' || text[tail] === '\n') ++tail;
      if (text[tail] !== ':') continue;
      const keys = stack.at(-1);
      const key = JSON.parse(text.slice(start, i + 1));
      if (keys.has(key)) throw Error('duplicate JSON key');
      keys.add(key);
    }
  }
  return value;
}
function readSource(value, kind) {
  let dir = null, fd = null;
  try {
    if (typeof value !== 'string' || !value.length || value.endsWith('/') ||
        /[\0-\x1f\x7f\\]/.test(value) || value.split('/').includes('..') ||
        value.split('/').at(-1) === '.') throw Error('path');
    const parts = path.resolve(value).split('/').slice(1);
    const file = parts.pop();
    dir = fs.openSync('/', DIRECTORY);
    for (const component of parts) {
      const child = fs.openSync(`/proc/self/fd/${dir}/${component}`, DIRECTORY);
      fs.closeSync(dir);
      dir = child;
    }
    const named = `/proc/self/fd/${dir}/${file}`;
    fd = fs.openSync(named, FILE);
    const before = fs.fstatSync(fd, {bigint: true});
    if (!before.isFile() || before.nlink !== 1n || before.size <= 0n ||
        before.size > BigInt(LIMITS[kind])) throw Error('size or type');
    const bytes = Buffer.alloc(Number(before.size));
    let read = 0;
    while (read < bytes.length) {
      const count = fs.readSync(fd, bytes, read, bytes.length - read, null);
      if (!count) throw Error('incomplete source');
      read += count;
    }
    if (!same(before, fs.fstatSync(fd, {bigint: true})) ||
        !same(before, fs.lstatSync(named, {bigint: true}))) throw Error('unstable source');
    return parseStrict(new TextDecoder('utf-8', {fatal: true}).decode(bytes));
  } catch (_) {
    fail('MR_NARRATIVE_INPUT', `Expected a stable, bounded local JSON ${kind} file without links.`);
  } finally {
    if (fd !== null) fs.closeSync(fd);
    if (dir !== null) fs.closeSync(dir);
  }
}

function telemetryFrames(report) {
  requireThat(record(report) && report.version === 1 && Number.isInteger(report.frame_count) &&
    report.frame_count >= 1 && report.frame_count <= MAX_FRAMES && Array.isArray(report.frames) &&
    report.frames.length === report.frame_count, 'MR_NARRATIVE_TELEMETRY',
    'Expected bounded version 1 native telemetry.');
  for (let i = 0; i < report.frames.length; ++i) {
    const row = report.frames[i];
    requireThat(record(row) && row.frame === i && typeof row.goal === 'boolean' &&
      Array.isArray(row.events) && row.events.length <= MAX_EVENTS &&
      row.events.every((event) => record(event) && id(event.type)), 'MR_NARRATIVE_TELEMETRY',
      'Native telemetry frames and event names must be well-formed and consecutive.');
  }
  return report.frames;
}

function stagedActions(value, frames) {
  requireThat(Array.isArray(value) && value.length <= MAX_ACTIONS, 'MR_NARRATIVE_ACTION',
    'Expected a bounded array of staged actions.');
  const byFrame = new Map();
  let previous = -1;
  for (const row of value) {
    requireThat(exact(row, ['frame', 'action']) && Number.isInteger(row.frame) &&
      row.frame >= previous && row.frame >= 0 && row.frame < frames && record(row.action),
      'MR_NARRATIVE_ACTION', 'Narrative actions require an existing ordered replay frame.');
    const action = row.action;
    requireThat((action.type === 'choose' && exact(action, ['type', 'choice']) && id(action.choice)) ||
      (action.type === 'start' && exact(action, ['type', 'quest']) && id(action.quest)) ||
      (action.type === 'close_dialogue' && exact(action, ['type'])),
      'MR_NARRATIVE_ACTION', 'Unsupported or malformed narrative action.');
    previous = row.frame;
    if (!byFrame.has(previous)) byFrame.set(previous, []);
    byFrame.get(previous).push(action);
  }
  return byFrame;
}

function create(profile) {
  try {
    return profiles.create(profile);
  } catch (_) {
    fail('MR_NARRATIVE_PROFILE', 'Narrative profile does not pass the shared quest and localization validator.');
  }
}
function run(profile, report, rawActions) {
  const frames = telemetryFrames(report);
  const actions = stagedActions(rawActions, frames.length);
  const session = create(profile);
  let applied = 0;
  for (const frame of frames) {
    try {
      requireThat(session.observeFrame(frame) === true, 'MR_NARRATIVE_REPLAY',
        'The narrative session rejected a native telemetry frame.');
    } catch (_) {
      fail('MR_NARRATIVE_REPLAY', 'The narrative session rejected a native telemetry frame.');
    }
    for (const action of actions.get(frame.frame) || []) {
      try {
        const revision = session.inspect().revision;
        const result = action.type === 'choose' ? session.choose(action.choice) :
          action.type === 'start' ? session.startQuest(action.quest) : session.closeDialogue();
        requireThat(result?.revision === revision + 1 && !result.fault,
          'MR_NARRATIVE_ACTION', 'The staged narrative action was not accepted.');
        ++applied;
      } catch (_) {
        fail('MR_NARRATIVE_ACTION', 'The staged narrative action was not accepted.');
      }
    }
  }
  return {schema: 'mossrail.narrative-native-replay/v1', frames_observed: frames.length,
    actions_applied: applied, inspection: session.inspect()};
}

function main(argv) {
  try {
    let report;
    if (argv.length === 2 && argv[0] === 'validate') {
      create(readSource(argv[1], 'profile'));
      report = {schema: 'mossrail.narrative-native-validation/v1', valid: true};
    } else if (argv.length === 4 && argv[0] === 'replay') {
      report = run(readSource(argv[1], 'profile'), readSource(argv[2], 'telemetry'),
        readSource(argv[3], 'actions'));
    } else {
      fail('MR_NARRATIVE_ARGUMENT', 'Use validate PROFILE.json or replay PROFILE.json TELEMETRY.json ACTIONS.json.');
    }
    const encoded = JSON.stringify(report) + '\n';
    requireThat(Buffer.byteLength(encoded) <= 1024 * 1024,
      'MR_NARRATIVE_REPLAY', 'Narrative inspection exceeds the report byte budget.');
    process.stdout.write(encoded);
    return 0;
  } catch (error) {
    const diagnostic = error.narrativeCli ||
      {code: 'MR_NARRATIVE_INTERNAL', severity: 'error', message: 'Cannot complete the local narrative replay.'};
    process.stderr.write(JSON.stringify({diagnostics: [diagnostic]}) + '\n');
    return 2;
  }
}

if (require.main === module) process.exitCode = main(process.argv.slice(2));
module.exports = {run, telemetryFrames, stagedActions};
