// Copyright 2026 The Drasi Authors.
// Licensed under the Apache License, Version 2.0.
//
// Live tables of an SSE reaction's outputs. Each table starts from the
// reaction's snapshot of the output (GET /snapshot/<alias>) and applies every
// later change from its event stream (GET /events). The stream is opened
// first and frames the snapshot already holds are skipped, so no change is
// lost or applied twice.

'use strict';

/** Applies one change to `rows` (a Map of identity id to row). */
function applyChange(rows, change) {
  const id = change.identity && change.identity.id;
  if (id === undefined) return;
  switch (change.operation) {
    case 'ADD':
    case 'REPLACE':
      rows.set(id, Object.assign({}, change.after));
      break;
    case 'PATCH': {
      const row = Object.assign({}, rows.get(id), change.after);
      for (const name of change.removedProperties || []) delete row[name];
      rows.set(id, row);
      break;
    }
    case 'DELETE':
      rows.delete(id);
      break;
  }
}

/** One output's table: its rows and the position its snapshot was read at. */
class Output {
  constructor(alias) {
    this.alias = alias;
    this.rows = new Map();
    this.position = null;
    this.pending = [];
  }

  /** Replaces the rows with a snapshot read at `position`. */
  load(changes, position) {
    this.rows = new Map();
    for (const change of changes) applyChange(this.rows, change);
    this.position = position;
    const pending = this.pending;
    this.pending = [];
    for (const frame of pending) this.frame(frame);
  }

  /** Applies a frame of the event stream; frames before the snapshot wait. */
  frame(frame) {
    if (this.position === null) {
      this.pending.push(frame);
      return false;
    }
    if (frame.sequence <= this.position) return false;
    for (const change of frame.changes || []) applyChange(this.rows, change);
    return true;
  }

  /** The column names: every property of every row, sorted. */
  columns() {
    const names = new Set();
    for (const row of this.rows.values()) for (const name of Object.keys(row)) names.add(name);
    return [...names].sort();
  }
}

/** Reads `?sse=<origin>&outputs=a,b&title=...` from a page URL. */
function settings(search) {
  const params = new URLSearchParams(search);
  const outputs = (params.get('outputs') || '').split(',').map(s => s.trim()).filter(Boolean);
  return {
    sse: (params.get('sse') || '').replace(/\/+$/, ''),
    outputs,
    title: params.get('title') || 'Drasi live results',
  };
}

function render(document, container, outputs) {
  const sections = [];
  for (const output of outputs) {
    const section = document.createElement('section');
    const heading = document.createElement('h2');
    heading.textContent = `${output.alias} (${output.rows.size})`;
    const table = document.createElement('table');
    const columns = output.columns();
    const header = table.insertRow();
    for (const name of columns) {
      const cell = header.insertCell();
      cell.textContent = name;
      cell.className = 'heading';
    }
    for (const row of output.rows.values()) {
      const line = table.insertRow();
      for (const name of columns) {
        const value = row[name];
        line.insertCell().textContent =
          value === undefined ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value);
      }
    }
    section.append(heading, table);
    sections.push(section);
  }
  container.replaceChildren(...sections);
}

/** Connects the page: opens the stream, reads each snapshot, keeps tables current. */
function start(window) {
  const document = window.document;
  const config = settings(window.location.search);
  const status = document.getElementById('status');
  const container = document.getElementById('outputs');
  const log = document.getElementById('events');
  document.title = config.title;
  document.getElementById('title').textContent = config.title;
  let source = null;

  const note = text => {
    const item = document.createElement('li');
    item.textContent = `${new Date().toLocaleTimeString()} ${text}`;
    log.prepend(item);
    while (log.children && log.children.length > 50) log.lastChild.remove();
  };

  const connect = async () => {
    if (source) source.close();
    if (!config.sse || config.outputs.length === 0) {
      status.textContent = 'Open this page with ?sse=<reaction origin>&outputs=<a,b,...>';
      return;
    }
    const outputs = new Map(config.outputs.map(alias => [alias, new Output(alias)]));
    const draw = () => render(document, container, outputs.values());
    source = new window.EventSource(`${config.sse}/events`);
    source.onmessage = event => {
      const frame = JSON.parse(event.data);
      if (frame.type === 'heartbeat') return;
      const output = frame.output && outputs.get(frame.output.alias);
      if (output && output.frame(frame)) {
        note(`${output.alias}: ${frame.changes.map(c => c.operation).join(', ')}`);
        draw();
      }
    };
    source.onerror = () => {
      status.textContent = 'Disconnected; reconnecting reads every snapshot again.';
    };
    status.textContent = 'Reading snapshots...';
    try {
      for (const output of outputs.values()) {
        const response = await window.fetch(
          `${config.sse}/snapshot/${encodeURIComponent(output.alias)}`);
        if (!response.ok) throw new Error(`${output.alias}: HTTP ${response.status}`);
        const position = Number(response.headers.get('x-drasi-output-position'));
        output.load(await response.json(), position);
      }
      status.textContent = `Live: ${config.outputs.join(', ')}`;
      draw();
    } catch (error) {
      status.textContent = `Snapshot failed: ${error.message}`;
    }
  };

  document.getElementById('connect').addEventListener('click', connect);
  connect();
}

if (typeof module !== 'undefined') {
  module.exports = {applyChange, Output, settings, render, start};
} else {
  window.addEventListener('DOMContentLoaded', () => start(window));
}
