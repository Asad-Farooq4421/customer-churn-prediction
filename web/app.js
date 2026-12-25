// Draws the page. Every number on it comes from server.py, or from model.js when there is no server.

const $ = (id) => document.getElementById(id);
const percent = (x) => `${Math.round(x * 100)}%`;
const number = (x) => x.toLocaleString('en');

// Text from files goes in as text, never as HTML, so a strange file cannot run code here
function make(tag, props = {}, ...children) {
  const el = Object.assign(document.createElement(tag), props);
  el.append(...children);
  return el;
}

function say(problem) {
  $('problem').hidden = !problem;
  $('problem').textContent = problem || '';
  if (problem) $('problem').scrollIntoView({ block: 'nearest' });
}

async function ask(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error('The server did not answer. Check that it is running, then try again.');
  }
  const answer = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof answer.detail === 'string' ? answer.detail : 'Something went wrong. Try again.');
  }
  return answer;
}

// Both of these answer the same questions with the same numbers
const server = {
  predict: (customer) =>
    ask('api/predict', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(customer),
    }),
  sample: () => ask('api/sample'),
  list: (file) => ask('api/list', { method: 'POST', body: file }),
};

async function findModel() {
  const info = await ask('api/info').catch(() => null);
  if (info?.results) return { ...server, info };
  try {
    const { load } = await import('./model.js');
    const local = await load();
    $('file-note').textContent = 'It stays in your browser: it is not sent anywhere and not saved.';
    return local;
  } catch {
    throw new Error('The model did not load. Check your connection, then reload the page.');
  }
}
const ready = findModel();

/* Tabs */

const tabs = [...document.querySelectorAll('[role=tab]')];
function openTab(tab) {
  for (const t of tabs) {
    const on = t === tab;
    t.setAttribute('aria-selected', on);
    t.tabIndex = on ? 0 : -1;
    $(t.getAttribute('aria-controls')).hidden = !on;
  }
  say('');
}
tabs.forEach((tab, i) => {
  tab.onclick = () => openTab(tab);
  tab.onkeydown = (e) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
    if (!step) return;
    const next = tabs[(i + step + tabs.length) % tabs.length];
    openTab(next);
    next.focus();
  };
});

/* One customer */

const YES_NO = ['No', 'Yes'];
const MAIN = [
  { name: 'Contract', label: 'Contract', options: ['Month-to-month', 'One year', 'Two year'] },
  { name: 'tenure', label: 'Time as a customer', min: 0, max: 72, value: 12, show: (v) => (Number(v) === 1 ? '1 month' : `${v} months`) },
  { name: 'MonthlyCharges', label: 'Monthly bill', min: 18, max: 120, value: 80, show: (v) => `$${v}` },
  { name: 'InternetService', label: 'Internet', options: [['Fiber optic', 'Fibre'], 'DSL', ['No', 'None']] },
  {
    name: 'PaymentMethod',
    label: 'How they pay',
    options: [
      'Electronic check',
      'Mailed check',
      ['Bank transfer (automatic)', 'Automatic bank transfer'],
      ['Credit card (automatic)', 'Automatic card'],
    ],
  },
  { name: 'OnlineSecurity', label: 'Online security', options: YES_NO, online: true },
];
const MORE = [
  { name: 'TechSupport', label: 'Tech support', options: YES_NO, online: true },
  { name: 'OnlineBackup', label: 'Online backup', options: YES_NO, online: true },
  { name: 'DeviceProtection', label: 'Device protection', options: YES_NO, online: true },
  { name: 'StreamingTV', label: 'TV streaming', options: YES_NO, online: true },
  { name: 'StreamingMovies', label: 'Film streaming', options: YES_NO, online: true },
  { name: 'PaperlessBilling', label: 'Paperless billing', options: YES_NO, value: 'Yes' },
  { name: 'MultipleLines', label: 'Phone lines', wide: true, options: [['No', 'One'], ['Yes', 'More than one'], ['No phone service', 'None']] },
  { name: 'SeniorCitizen', label: 'Aged 65 or over', options: YES_NO },
  { name: 'gender', label: 'Gender', options: ['Female', 'Male'] },
  { name: 'Partner', label: 'Has a partner', options: YES_NO },
  { name: 'Dependents', label: 'Has dependents', options: YES_NO },
];

function field(f) {
  if (f.show) {
    const value = make('output', { textContent: f.show(f.value) });
    const input = make('input', { type: 'range', id: f.name, name: f.name, min: f.min, max: f.max, value: f.value });
    input.addEventListener('input', () => (value.textContent = f.show(input.value)));
    return make('div', { className: 'slider' }, make('label', { htmlFor: f.name }, make('span', { textContent: f.label }), value), input);
  }
  const choices = make('div', { className: 'choices' });
  f.options.forEach((option, i) => {
    const [value, text] = Array.isArray(option) ? option : [option, option];
    const id = `${f.name}-${i}`;
    const checked = f.value ? f.value === value : i === 0;
    choices.append(make('input', { type: 'radio', name: f.name, id, value, checked }), make('label', { htmlFor: id, textContent: text }));
  });
  const set = make('fieldset', { className: f.wide ? 'wide' : '' }, make('legend', { textContent: f.label }), choices);
  if (f.online) set.dataset.online = '';
  return set;
}
$('main-fields').append(...MAIN.map(field));
$('more-fields').append(...MORE.map(field));

let average = 0.27;
let latest = 0;

async function predict() {
  const form = $('customer');
  const online = form.elements.InternetService.value !== 'No';
  form.querySelectorAll('[data-online]').forEach((set) => (set.disabled = !online));
  const customer = Object.fromEntries(new FormData(form));
  customer.tenure = Number(customer.tenure);
  customer.MonthlyCharges = Number(customer.MonthlyCharges);

  const mine = ++latest;
  $('result').setAttribute('aria-busy', 'true');
  try {
    const answer = await (await ready).predict(customer);
    if (mine !== latest) return; // a newer question has been asked since
    say('');
    show(answer);
  } catch (error) {
    if (mine === latest) say(error.message);
  }
  $('result').setAttribute('aria-busy', 'false');
}

function show({ chance, reasons, what_if }) {
  const high = chance >= 0.5;
  $('chance').textContent = percent(chance);
  $('fill').style.strokeDasharray = `${chance * 100} 200`;
  $('fill').classList.toggle('high', high);
  const times = chance / average;
  const compared =
    times >= 1.15 ? `${times.toFixed(1)} times the average of ${percent(average)} (the line on the dial).`
    : times <= 0.87 ? `Below the average of ${percent(average)}.`
    : `About the average of ${percent(average)}.`;
  $('verdict').textContent = `${high ? 'More likely to leave than stay. ' : ''}${compared}`;

  const longest = Math.max(...reasons.map((r) => Math.abs(r.push)), 0.8);
  $('reasons').replaceChildren(
    ...reasons.map((r) => {
      const bar = make('i', { className: r.push > 0 ? 'leave' : 'stay' });
      bar.style.width = `${(Math.abs(r.push) / longest) * 50}%`;
      const direction = make('span', { className: 'bar', title: r.push > 0 ? 'Towards leaving' : 'Towards staying' }, bar);
      direction.setAttribute('role', 'img');
      direction.setAttribute('aria-label', r.push > 0 ? 'pushes towards leaving' : 'pushes towards staying');
      return make('li', {}, make('span', { textContent: r.text }), direction);
    }),
  );

  $('what-if-block').hidden = !what_if.length;
  $('what-if').replaceChildren(
    ...what_if.map((w) => {
      const button = make(
        'button',
        { type: 'button' },
        make('span', { textContent: w.label }),
        make('b', { textContent: `${percent(chance)} to ${percent(w.chance)}` }),
        make('span', { className: 'try', textContent: 'Try it' }),
      );
      button.onclick = () => {
        for (const [name, value] of Object.entries(w.change)) $('customer').elements[name].value = value;
        predict();
      };
      return make('li', {}, button);
    }),
  );
}

let wait;
$('customer').addEventListener('input', () => {
  clearTimeout(wait);
  wait = setTimeout(predict, 120);
});
$('customer').addEventListener('submit', (e) => e.preventDefault());

/* Customer list */

const BANDS = [
  { key: 'high', name: 'High risk', note: '50% or more', test: (c) => c >= 0.5 },
  { key: 'some', name: 'Some risk', note: '25% to 49%', test: (c) => c >= 0.25 && c < 0.5 },
  { key: 'low', name: 'Low risk', note: 'under 25%', test: (c) => c < 0.25 },
];
let everyone = [];
let band = null;
let limit = 50;
const chosen = () => (band ? everyone.filter((r) => band.test(r.chance)) : everyone);

async function rank(question, button) {
  button.disabled = true;
  try {
    everyone = (await question(await ready)).rows;
    band = null;
    limit = 50;
    say('');
    $('ranking').hidden = false;
    drawRanking();
  } catch (error) {
    $('ranking').hidden = true;
    say(error.message);
  }
  button.disabled = false;
}

function drawRanking() {
  $('bands').replaceChildren(
    ...BANDS.map((b) => {
      const count = everyone.filter((r) => b.test(r.chance)).length;
      const button = make('button', { type: 'button', className: b.key }, make('b', { textContent: number(count) }), `${b.name} `, make('small', { textContent: b.note }));
      button.setAttribute('aria-pressed', band === b);
      button.onclick = () => {
        band = band === b ? null : b;
        limit = 50;
        drawRanking();
        $('bands').children[BANDS.indexOf(b)].focus();
      };
      return button;
    }),
  );
  const rows = chosen();
  $('showing').textContent = `Showing ${number(Math.min(limit, rows.length))} of ${number(rows.length)} ${band ? band.name.toLowerCase() : ''} customers, highest risk first`.replace('  ', ' ');
  $('rows').replaceChildren(
    ...rows.slice(0, limit).map((r) => {
      const bar = make('i');
      bar.style.setProperty('--part', `${r.chance * 100}%`);
      bar.style.setProperty('--shade', r.chance >= 0.5 ? 'var(--coral-ink)' : 'var(--stay)');
      return make('tr', {}, make('td', { textContent: r.id }), make('td', {}, make('span', { className: 'score' }, percent(r.chance), bar)), make('td', { textContent: r.reason }));
    }),
  );
  $('more').hidden = rows.length <= limit;
}

$('sample').onclick = () => rank((model) => model.sample(), $('sample'));
$('file').onchange = () => {
  const [file] = $('file').files;
  if (file) rank((model) => model.list(file), $('sample'));
  $('file').value = '';
};
$('more').onclick = () => {
  limit += 50;
  drawRanking();
};
$('download').onclick = () => {
  // A leading =, +, - or @ would be run as a formula by Excel, so it is made plain text
  const cell = (v) => `"${String(v).replace(/^[=+\-@]/, "'$&").replaceAll('"', '""')}"`;
  const lines = [['Customer', 'Chance of leaving', 'Main reasons'], ...chosen().map((r) => [r.id, percent(r.chance), r.reason])];
  const url = URL.createObjectURL(new Blob([lines.map((l) => l.map(cell).join(',')).join('\r\n')], { type: 'text/csv' }));
  make('a', { href: url, download: 'customers-by-risk.csv' }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};

/* How good is it */

function drawProof(results) {
  const [best] = results.models;
  $('tested').textContent = number(results.tested_on);
  $('sample-size').textContent = number(results.tested_on);
  $('summary').textContent = `The model was right about ${(best.accuracy * 100).toFixed(1)}% of them. It is a useful guide for who to contact first, not a certainty about any one person.`;
  $('models').replaceChildren(
    ...results.models.map((m) => {
      const bar = make('i');
      bar.style.setProperty('--part', percent(m.accuracy));
      return make('li', { className: m === best ? 'best' : '' }, make('span', { textContent: m.model }), bar, make('span', { textContent: `${(m.accuracy * 100).toFixed(1)}%` }));
    }),
  );
  $('baseline').textContent = `Always guessing “stays” would be right ${(results.always_guess_stay * 100).toFixed(1)}% of the time, so these scores are less impressive than they first look. Logistic regression scored highest and is the easiest to explain, so this page uses it.`;

  const draw = () => {
    const c = results.cutoffs.find((x) => x.percent === Number($('cutoff').value));
    $('cutoff-value').textContent = `${c.percent}%`;
    $('caught').textContent = `${c.caught}`;
    $('missed').textContent = `${results.left - c.caught}`;
    $('alarms').textContent = `${c.false_alarms}`;
  };
  $('cutoff').oninput = draw;
  draw();
}

ready
  .then(({ info }) => {
    average = info.average;
    $('average-mark').style.transform = `rotate(${(average - 0.5) * 180}deg)`;
    drawProof(info.results);
    return predict();
  })
  .catch((error) => say(error.message));
