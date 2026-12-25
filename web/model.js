// The same model as server.py, for when the page is opened without a server.
// export_model.py saved the model's numbers in model.json. This file repeats the sums.
// If a rule or a message changes in server.py, change it here too.

const MAX_FILE = 5_000_000; // bytes
const ADD_ONS = ['OnlineSecurity', 'OnlineBackup', 'DeviceProtection', 'TechSupport', 'StreamingTV', 'StreamingMovies'];
const CHANGES = [
  ['One year contract', { Contract: 'One year' }],
  ['Two year contract', { Contract: 'Two year' }],
  ['Add online security', { OnlineSecurity: 'Yes' }],
  ['Add tech support', { TechSupport: 'Yes' }],
  ['Pay by card automatically', { PaymentMethod: 'Credit card (automatic)' }],
];
const NAMES = {
  OnlineSecurity: 'online security',
  OnlineBackup: 'online backup',
  DeviceProtection: 'device protection',
  TechSupport: 'tech support',
  StreamingTV: 'TV streaming',
  StreamingMovies: 'film streaming',
  Partner: 'partner',
  Dependents: 'dependents',
  PhoneService: 'phone service',
  PaperlessBilling: 'paperless billing',
};

let model;

export async function load() {
  const response = await fetch(new URL('model.json', import.meta.url));
  if (!response.ok) throw new Error('model.json is missing');
  model = await response.json();
  return { info: model, predict, sample, list };
}

/* The sums */

// Logistic regression: add up one part per detail, then squeeze the total into 0 to 1
function chanceOf(row) {
  let total = model.intercept;
  for (const [column, n] of Object.entries(model.numbers)) total += ((row[column] - n.mean) / n.scale) * n.weight;
  for (const [column, answers] of Object.entries(model.answers)) total += answers[row[column]].weight;
  return 1 / (1 + Math.exp(-total));
}

// How far each detail moves the total away from the average customer, strongest first
function explain(row) {
  const parts = {};
  for (const [column, n] of Object.entries(model.numbers)) {
    parts[column] = ((row[column] - n.mean) / n.scale - n.average) * n.weight;
  }
  for (const [column, answers] of Object.entries(model.answers)) {
    parts[column] = 0;
    for (const [answer, a] of Object.entries(answers)) parts[column] += ((row[column] === answer ? 1 : 0) - a.average) * a.weight;
  }
  // Total paid follows from time as a customer, so the two count as one reason
  parts.tenure += parts.TotalCharges;
  delete parts.TotalCharges;
  return Object.entries(parts).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
}

// Python rounds a half to the even number (24.5 becomes 24), so this does too
function wholeNumber(x) {
  const down = Math.floor(x);
  const up = x - down > 0.5 || (x - down === 0.5 && down % 2 !== 0);
  return BigInt(up ? down + 1 : down);
}

// Say one detail of a customer the way a person would
function inWords(column, row) {
  const value = row[column];
  if (column in NAMES) return (value === 'Yes' ? 'Has ' : 'No ') + NAMES[column];
  switch (column) {
    case 'tenure': return value === 1 ? '1 month as a customer' : `${BigInt(Math.trunc(value))} months as a customer`;
    case 'MonthlyCharges': return `$${wholeNumber(value)} monthly bill`;
    case 'SeniorCitizen': return value === 1 ? 'Aged 65 or over' : 'Under 65';
    case 'Contract': return `${value} contract`;
    case 'InternetService': return { No: 'No internet service', 'Fiber optic': 'Fibre internet' }[value] ?? 'DSL internet';
    case 'PaymentMethod': return `Pays by ${value.toLowerCase()}`;
    case 'MultipleLines': return { Yes: 'More than one phone line', No: 'One phone line' }[value] ?? value;
    default: return value;
  }
}

/* One customer */

// Turn the form's answers into the columns the model was trained on
function toRow(customer) {
  const row = { ...customer };
  row.SeniorCitizen = customer.SeniorCitizen === 'Yes' ? 1 : 0;
  row.PhoneService = customer.MultipleLines === 'No phone service' ? 'No' : 'Yes';
  row.TotalCharges = customer.tenure * customer.MonthlyCharges;
  // The form leaves the add-ons out when there is no internet
  for (const name of ADD_ONS) row[name] = customer.InternetService === 'No' ? 'No internet service' : customer[name];
  return row;
}

function predict(customer) {
  const row = toRow(customer);
  const chance = chanceOf(row);

  // Ask the model about the same customer with one thing changed
  const whatIf = [];
  for (const [label, change] of CHANGES) {
    const [[name, value]] = Object.entries(change);
    if (customer.InternetService === 'No' && ADD_ONS.includes(name)) continue;
    if (customer.Contract === 'Two year' && name === 'Contract') continue;
    if (customer[name] === value) continue;
    const changed = chanceOf(toRow({ ...customer, ...change }));
    if (changed < chance) whatIf.push({ label, change, chance: changed });
  }

  return {
    chance,
    reasons: explain(row).slice(0, 6).map(([column, push]) => ({ text: inWords(column, row), push })),
    what_if: whatIf.sort((a, b) => a.chance - b.chance),
  };
}

/* Customer list */

// The customers kept aside for testing, already scored by export_model.py
function sample() {
  const { reasons, rows } = model.sample;
  return { rows: rows.map(([id, chance, reason]) => ({ id, chance, reason: reasons[reason] })) };
}

// Split CSV text into rows of cells. Cells in quotes may hold commas, new lines and "" for a quote
function parseCsv(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let inQuotes = false;
  let fresh = true; // nothing of this cell has been read yet
  const endRow = () => {
    const blank = !row.length && (fresh || /^[ \t]+$/.test(cell));
    if (!blank) rows.push([...row, cell]);
    row = [];
    cell = '';
    fresh = true;
  };
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c !== '"') cell += c;
      else if (text[i + 1] === '"') cell += text[++i];
      else inQuotes = false;
    } else if (c === '"' && fresh) {
      inQuotes = true;
      fresh = false;
    } else if (c === ',') {
      row.push(cell);
      cell = '';
      fresh = true;
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      endRow();
    } else {
      cell += c;
      fresh = false;
    }
  }
  if (inQuotes) throw new Error('a quote was never closed');
  endRow();

  const [header, ...lines] = rows;
  if (!header) throw new Error('the file is empty');
  const width = Math.max(header.length, lines[0]?.length ?? 0);
  if (lines.some((line) => line.length > width)) throw new Error('a line has too many cells');
  return { header, lines };
}

// A number, or NaN when the text is not one
function toNumber(text) {
  const x = /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(text) ? Number(text) : NaN;
  return Number.isFinite(x) ? x : NaN;
}

async function list(file) {
  if (file.size > MAX_FILE) throw new Error('This file is larger than 5 MB. Split it into smaller files and try again.');
  let table;
  try {
    // "fatal" refuses files that are not text. A hidden mark (BOM) at the start is dropped
    table = parseCsv(new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer()));
  } catch {
    throw new Error('This file could not be read. Save it as a CSV file and try again.');
  }
  const { header, lines } = table;
  if (!lines.length) throw new Error('This file has no customers in it.');
  const missing = model.columns.filter((c) => !header.includes(c));
  if (missing.length) throw new Error(`These columns are missing: ${missing.join(', ')}.`);

  const customers = lines.map((line) => Object.fromEntries(model.columns.map((c) => [c, line[header.indexOf(c)] ?? ''])));
  for (const column of Object.keys(model.numbers)) {
    customers.forEach((customer, i) => {
      const text = customer[column].trim();
      customer[column] = toNumber(text === '' && column === 'TotalCharges' ? '0' : text);
      // Line 1 of the file is the header
      if (Number.isNaN(customer[column])) throw new Error(`Line ${i + 2} needs a number in the column ${column}.`);
    });
  }
  for (const [column, answers] of Object.entries(model.answers)) {
    const allowed = Object.keys(answers);
    const [unknown] = customers.map((c) => c[column]).filter((a) => !allowed.includes(a)).sort();
    if (unknown !== undefined) {
      throw new Error(
        `The column ${column} has an answer the model does not know: “${[...unknown].slice(0, 40).join('')}”. ` +
        `It can be: ${allowed.join(', ')}.`,
      );
    }
  }

  const id = header.indexOf('customerID');
  const rows = customers.map((customer, i) => {
    const why = explain(customer).filter(([, push]) => push > 0).slice(0, 2);
    return {
      id: id < 0 ? `Line ${i + 2}` : lines[i][id] ?? '',
      chance: Number(chanceOf(customer).toFixed(4)),
      reason: why.map(([column]) => inWords(column, customer)).join(', ') || 'Nothing stands out',
    };
  });
  return { rows: rows.sort((a, b) => b.chance - a.chance) };
}
