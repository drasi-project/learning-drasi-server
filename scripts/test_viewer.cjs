// Copyright 2026 The Drasi Authors. Licensed under the Apache License, Version 2.0.
const assert = require('node:assert/strict');
const test = require('node:test');
const {applyChange, Output, settings} = require('./viewer/viewer.js');

const change = (operation, id, after, extra = {}) =>
  Object.assign({operation, identity: {namespace: 'n', id}}, after ? {after} : {}, extra);

test('changes are applied by row identity', () => {
  const rows = new Map();
  applyChange(rows, change('ADD', 'a', {Count: 2, Text: 'Hello'}));
  applyChange(rows, change('REPLACE', 'a', {Count: 3, Text: 'Hello'}));
  applyChange(rows, change('PATCH', 'a', {Count: 4}, {removedProperties: ['Text']}));
  assert.deepEqual(rows.get('a'), {Count: 4});
  applyChange(rows, change('DELETE', 'a'));
  assert.equal(rows.size, 0);
});

test('frames wait for the snapshot and those it holds are skipped', () => {
  const output = new Output('message-counts');
  assert.equal(output.frame({sequence: 3, changes: [change('ADD', 'b', {Count: 1})]}), false);
  assert.equal(output.frame({sequence: 4, changes: [change('ADD', 'c', {Count: 1})]}), false);
  output.load([change('ADD', 'a', {Count: 2}), change('ADD', 'b', {Count: 1})], 3);
  assert.deepEqual([...output.rows.keys()].sort(), ['a', 'b', 'c']);
  assert.equal(output.frame({sequence: 2, changes: [change('DELETE', 'a')]}), false);
  assert.equal(output.frame({sequence: 5, changes: [change('DELETE', 'a')]}), true);
  assert.deepEqual([...output.rows.keys()].sort(), ['b', 'c']);
  assert.deepEqual(output.columns(), ['Count']);
});

test('settings come from the page address', () => {
  assert.deepEqual(settings('?sse=http://127.0.0.1:8181/&outputs=a,%20b,,&title=Comfort'),
    {sse: 'http://127.0.0.1:8181', outputs: ['a', 'b'], title: 'Comfort'});
  assert.deepEqual(settings(''), {sse: '', outputs: [], title: 'Drasi live results'});
});
