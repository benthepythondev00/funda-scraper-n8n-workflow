import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'funda-property-watch.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.type === 'n8n-nodes-base.code');
assert.ok(node, 'workflow must contain the Code node');
assert.equal(node.name, 'Compare listing snapshot');
const code = node.parameters.jsCode;

const realRows = JSON.parse(
  fs.readFileSync(path.join(root, 'examples', 'real-run.json'), 'utf8')
);
assert.equal(realRows.length, 5);

const settings = {
  cities: 'amsterdam',
  listingType: 'koop',
  maxResults: 25,
  minPrice: 0,
  maxPrice: 0,
  minBedrooms: 0,
  keywordFilter: '',
  excludeKeyword: '',
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};
const watchKey = 'listing:koop|cities:amsterdam|min:0|max:0|beds:0|kw:|ex:';

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

// First run: every returned listing is new, normalized and stored under the watch scope.
const state = {};
let out = runCode([realRows], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 5);
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.price_dropped_count, 0);
assert.equal(out[0].json.price_increased_count, 0);
assert.equal(out[0].json.updated_count, 0);
assert.equal(out[0].json.removed_count, 0);
assert.equal(out[0].json.subject, 'Funda listing update: 5 new');
assert.equal(out[0].json.watch_key, watchKey);
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.changes.length, 5);
assert.equal(out[0].json.changes[0].listing_id, '8262995');
const first = out[0].json.changes.find((change) => change.listing_id === '8264361');
assert.equal(first.change_type, 'new');
assert.equal(first.listing_id, '8264361');
assert.equal(first.address, 'Kometensingel 122');
assert.equal(first.city, 'Amsterdam');
assert.equal(first.postcode, '1033BZ');
assert.equal(first.object_type, 'house');
assert.equal(first.offering_type, 'buy');
assert.equal(first.price_eur, 695000);
assert.equal(first.price_condition, 'kosten_koper');
assert.equal(first.bedrooms, 3);
assert.equal(first.rooms, 4);
assert.equal(first.floor_area_m2, 95);
assert.equal(first.plot_area_m2, 172);
assert.equal(first.energy_label, 'D');
assert.equal(first.agent, 'REMAX Connect al meer dan 20 jaar in Westfriesland');
assert.equal(first.agent_association, 'VN');
assert.equal(first.url, 'https://www.funda.nl/detail/koop/amsterdam/huis-kometensingel-122/80073360/');
assert.equal(first.source, 'funda');
assert.equal(first.watch_key, watchKey);
assert.equal(first.changed_fields, '');
assert.ok(out[0].json.digest.includes('Kometensingel 122, Amsterdam (new)'));
assert.ok(out[0].json.digest.includes('asking € 695,000 kosten_koper | 3 bed | 95 m² | € 7,316/m² | energy D | house | buy | 1033BZ'));
assert.ok(out[0].json.digest.includes('Agent: REMAX Connect al meer dan 20 jaar in Westfriesland (VN) https://www.funda.nl/makelaar/'));
assert.ok(out[0].json.digest.includes('Listing: https://www.funda.nl/detail/koop/amsterdam/huis-kometensingel-122/80073360/'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/funda-scraper'));
assert.equal(Object.keys(state.fundaListingsSeen[watchKey]).length, 5);

// Second run with the same rows reports nothing.
out = runCode([realRows], state);
assert.deepEqual(out, []);
assert.equal(Object.keys(state.fundaListingsSeen[watchKey]).length, 5);

// A lower asking price becomes price_dropped with the previous value and delta.
const dropped = structuredClone(realRows);
dropped[0].price = 650000;
out = runCode([dropped], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.price_dropped_count, 1);
assert.equal(out[0].json.subject, 'Funda listing update: 1 price drop');
const priceDrop = out[0].json.changes[0];
assert.equal(priceDrop.change_type, 'price_dropped');
assert.equal(priceDrop.changed_fields, 'price_eur');
assert.equal(priceDrop.previous_price_eur, 695000);
assert.equal(priceDrop.price_change_eur, -45000);
assert.equal(priceDrop.price_eur, 650000);
assert.ok(out[0].json.digest.includes('Kometensingel 122, Amsterdam (price_dropped)'));
assert.ok(out[0].json.digest.includes('price: € 695,000 -> € 650,000 (-€ 45,000)'));
assert.equal(state.fundaListingsSeen[watchKey]['8264361'].price_eur, 650000);

// A higher asking price becomes price_increased.
const raised = structuredClone(dropped);
raised[0].price = 700000;
out = runCode([raised], state);
assert.equal(out[0].json.price_increased_count, 1);
assert.equal(out[0].json.subject, 'Funda listing update: 1 price increase');
assert.equal(out[0].json.changes[0].change_type, 'price_increased');
assert.equal(out[0].json.changes[0].price_change_eur, 50000);
assert.ok(out[0].json.digest.includes('price: € 650,000 -> € 700,000 (+€ 50,000)'));

// A changed non-price field becomes updated with old and new values in the digest.
const edited = structuredClone(raised);
edited[1].energy_label = 'A+++';
out = runCode([edited], state);
assert.equal(out[0].json.updated_count, 1);
assert.equal(out[0].json.subject, 'Funda listing update: 1 updated');
assert.equal(out[0].json.changes[0].change_type, 'updated');
assert.equal(out[0].json.changes[0].changed_fields, 'energy_label');
assert.equal(out[0].json.changes[0].previous.energy_label, 'A');
assert.ok(out[0].json.digest.includes('Johannes Verhulststraat 184 2, Amsterdam (updated: energy_label A -> A+++)'));

// A missing listing on a complete result becomes removed and is dropped from the scope.
const listState = {};
runCode([realRows], listState);
const subset = realRows.slice(0, 4);
out = runCode([subset], listState);
assert.equal(out.length, 1);
assert.equal(out[0].json.removed_count, 1);
assert.equal(out[0].json.subject, 'Funda listing update: 1 removed');
const removed = out[0].json.changes[0];
assert.equal(removed.change_type, 'removed');
assert.equal(removed.listing_id, '8262486');
assert.ok(out[0].json.digest.includes('Weesperzijde 22 1, Amsterdam (removed)'));
assert.equal(Object.keys(listState.fundaListingsSeen[watchKey]).length, 4);
assert.ok(!('8262486' in listState.fundaListingsSeen[watchKey]));

// A capped run never reports removals.
const cappedState = {};
runCode([realRows], cappedState);
const cappedConfig = { ...settings, maxResults: 2 };
out = runCode([realRows.slice(0, 2)], cappedState, cappedConfig);
assert.deepEqual(out, []);
assert.equal(Object.keys(cappedState.fundaListingsSeen[watchKey]).length, 5);

// A row that stops matching a local filter stays in the snapshot and is not reported as removed.
const keywordConfig = { ...settings, keywordFilter: 'REMAX' };
const keywordKey = 'listing:koop|cities:amsterdam|min:0|max:0|beds:0|kw:remax|ex:';
const keywordState = {};
out = runCode([realRows], keywordState, keywordConfig);
assert.equal(out[0].json.new_count, 1);
assert.equal(out[0].json.changes[0].listing_id, '8264361');
assert.equal(out[0].json.watch_key, keywordKey);
const agentChanged = structuredClone(realRows);
agentChanged[0].agent = 'Another agency';
out = runCode([agentChanged], keywordState, keywordConfig);
assert.deepEqual(out, []);
assert.equal(Object.keys(keywordState.fundaListingsSeen[keywordKey]).length, 1);
const excludeConfig = { ...settings, excludeKeyword: 'Kometensingel' };
const excludeState = {};
out = runCode([realRows], excludeState, excludeConfig);
assert.equal(out[0].json.new_count, 4);
assert.equal(out[0].json.watch_key, 'listing:koop|cities:amsterdam|min:0|max:0|beds:0|kw:|ex:kometensingel');

// A no_results marker or empty response reports nothing and keeps the snapshot.
const markerState = {};
runCode([realRows], markerState);
out = runCode([[{ status: 'no_results' }]], markerState);
assert.deepEqual(out, []);
out = runCode([], markerState);
assert.deepEqual(out, []);
assert.equal(Object.keys(markerState.fundaListingsSeen[watchKey]).length, 5);

// City order and casing do not change the watch key; price and filter changes create a new scope.
const cityState = {};
const cityConfigA = { ...settings, cities: 'rotterdam, Den Haag' };
const cityConfigB = { ...settings, cities: 'den-haag, ROTTERDAM' };
out = runCode([realRows], cityState, cityConfigA);
assert.equal(out[0].json.watch_key, 'listing:koop|cities:den-haag,rotterdam|min:0|max:0|beds:0|kw:|ex:');
out = runCode([realRows], cityState, cityConfigB);
assert.deepEqual(out, []);
out = runCode([realRows], cityState, { ...settings, minPrice: 300000 });
assert.equal(out[0].json.new_count, 5);
assert.equal(out[0].json.watch_key, 'listing:koop|cities:amsterdam|min:300000|max:0|beds:0|kw:|ex:');
assert.equal(Object.keys(cityState.fundaListingsSeen).length, 2);

console.log('all checks passed');
