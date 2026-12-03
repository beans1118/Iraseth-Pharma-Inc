import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { runInNewContext } from 'node:vm';
const require = createRequire(import.meta.url), ts = require('typescript');
const load = (file, dependencies = {}) => {
  const exports = {};
  const code = ts.transpileModule(readFileSync(new URL('../lib/' + file, import.meta.url), 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  runInNewContext(code, { exports, require: name => dependencies[name] ?? require(name) });
  return exports;
};
const { replyTo, welcome, suggestions } = load('chat.ts', { './content': load('content.ts') });
assert.equal(welcome, 'Hi there! 👋 Welcome to Iraseth Pharma. How can I help you today?');
for (const [question, link] of [
  ['Explore products', '/products'], ['How do I place an order?', '/cart'],
  ['Track my order', '/track-order'], ['Contact the team', '/contact'],
  ['Where is your office?', '/contact'], ['What products do you offer?', '/products'],
  ['How can I request a quotation?', '/cart'], ['What if a product is out of stock?', '/products'],
  ['How do I contact your team?', '/contact'], ['My Order', '/cart'], ['About the company', '/about'],
]) assert.equal(replyTo(question).href, link, question);
assert.equal(suggestions.length, 4);
assert.match(replyTo('track order ABC').text, /cannot access orders/);
assert.match(replyTo('price').text, /cannot confirm prices/);
assert.match(replyTo('How do I place an order?').text, /submit a quotation request/);
assert.match(replyTo('How do I place an order?').text, /does not reserve stock/);
assert.match(replyTo('stock').text, /cannot confirm live stock/);
assert.match(replyTo('contact').text, /does not send a message/);
assert.match(replyTo('diagnose my symptoms').text, /don’t have a verified answer/);
assert.equal(replyTo('<script>alert(1)</script>').href, '/contact');
console.log('Chat guidance: supported intents, follow-ups, exact welcome and truthful order/stock/contact/fallback limits passed.');
