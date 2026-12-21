import { test, expect, Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFile } from 'node:fs/promises';

function cli(path: string, temperature = 20, flow = 0.5, input?: string) {
  const args = ['run', '--locked', '--project', '..', 'bhresist', 'report', path,
    '--temperature', String(temperature), '--mass-flow-rate', String(flow), '--format', 'json'];
  return JSON.parse(execFileSync('uv', args, { encoding: 'utf8', input }));
}

async function exportedReport(page: Page) {
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export report' }).click();
  return JSON.parse(await readFile(await (await download).path(), 'utf8'));
}

// CPython and WebAssembly libm can differ by a few units in the last place.
function compare(actual: unknown, expected: unknown) {
  if (typeof expected === 'number') {
    expect(actual).toBeCloseTo(expected, 8);
  } else if (expected && typeof expected === 'object') {
    expect(Object.keys(actual as object).sort()).toEqual(Object.keys(expected).sort());
    for (const [key, value] of Object.entries(expected)) {
      compare((actual as Record<string, unknown>)[key], value);
    }
  } else {
    expect(actual).toEqual(expected);
  }
}

const resistanceTips = [
  {
    label: 'Effective resistance Rb*', id: 'effective-tip',
    description: 'Local resistance (Rb) plus the axial temperature correction for changes in fluid temperature ' +
      'along the borehole and heat exchange between the two flow paths.',
  },
  {
    label: 'Local resistance Rb', id: 'local-tip',
    description: 'Thermal resistance between the circulating fluid and the borehole wall at a given depth, ' +
      'including fluid convection, pipe conduction, and grout conduction, before accounting for axial temperature variations.',
  },
];

test.beforeEach(async ({ page }) => {
  await page.goto('./');
  await expect(page.locator('.hero')).toBeVisible({ timeout: 20000 });
});

for (const [name, file] of [['Single U-tube', 'single-u'], ['Double U-tube', 'double-u'], ['Coaxial', 'coaxial']]) {
  test(name + ' displays IP results and preserves the SI report', async ({ page }) => {
    const button = (name: string) => page.getByRole('button', { name, exact: true });
    const field = (name: string) => page.getByRole('spinbutton', { name, exact: true });
    await button('IP').click();
    await button(name).click();
    const expected = cli('../bhr/examples/' + file + '.json');
    await expect(field('Temperature')).toHaveValue('68');
    await expect(field('Borehole diameter')).toHaveValue('5');
    await expect.poll(async () => Number(await field('Length').inputValue())).toBeCloseTo(656.167979, 5);
    await expect.poll(async () => Number(await field('Mass flow rate').inputValue())).toBeCloseTo(1.10231131, 7);
    await expect(page.getByLabel('Flow rate unit')).toHaveValue('lbm/s');
    await expect(page.locator('.drawing')).toContainText('Ø 5 in');
    await expect(page.locator('.hero')).toContainText((expected.totals.effective * 1.73073466637).toFixed(5));
    await expect(page.locator('.hero')).toContainText('h·ft·°F/Btu');
    const pressure = (expected.hydraulics.pressure_loss_kpa / 2.98906692).toFixed(1) + ' ft H₂O';
    await expect(page.locator('.results')).toContainText(pressure);
    await expect(page.locator('tbody')).toContainText((expected.contributions.grout * 1.73073466637).toFixed(6));
    await button('Hydraulics').click();
    await expect(page.locator('.panel')).toContainText('US gpm');
    await expect(page.locator('.panel dl div').filter({hasText: 'Total pressure loss'}).locator('dd')).toHaveText(pressure);
    const properties = page.getByRole('region', {name: 'Fluid properties'});
    await expect(properties.locator('p')).toHaveText('Propylene glycol (20%) at 68 °F');
    await expect(properties.locator('dd')).toHaveText([
      '63.35 lbm/ft³', '4.9109 lbm/(ft·h)', '0.9498 Btu/(lbm·°F)', '0.2844 Btu/(h·ft·°F)', '16.402', '19.09 °F',
    ]);
    if (name === 'Coaxial') {
      await expect(page.locator('.panel')).toContainText(
        (expected.hydraulics.inner_pipe_pressure_loss_kpa / 2.98906692).toFixed(5) + ' ft H₂O');
    }
    await button('Model details').click();
    await expect(page.locator('.panel')).toContainText((expected.network.internal * 1.73073466637).toFixed(8));
    compare(await exportedReport(page), expected);
    await button('SI').click();
    await expect(field('Temperature')).toHaveValue('20');
    await expect(field('Borehole diameter')).toHaveValue('127');
    await expect(field('Mass flow rate')).toHaveValue('0.5');
    await expect(page.locator('.drawing')).toContainText('Ø 127 mm');
    compare(await exportedReport(page), expected);
  });

  test(name + ' shows resistance symbols and consistent hydraulic precision', async ({page}) => {
    const button = (name: string) => page.getByRole('button', {name, exact: true});
    await button(name).click();
    const report = cli('../bhr/examples/' + file + '.json');
    const h = report.hydraulics;
    const pressure = h.pressure_loss_kpa.toFixed(1) + ' kPa';
    const reynolds = name === 'Coaxial'
      ? [h.inner_pipe_reynolds_number.toFixed(0), h.annulus_reynolds_number.toFixed(0)]
      : [h.reynolds_number.toFixed(0)];
    await expect(page.locator('.results dd').nth(1)).toHaveText(pressure);
    await expect(page.locator('.results dd').filter({hasText: /^\d+$/})).toHaveText(reynolds);
    const legs = name === 'Single U-tube' ? 2 : 4;
    const pipeTerms = name === 'Coaxial' ? ['Rc,ao', 'Rp,a'] : ['Rconv/' + legs, 'Rcond/' + legs];
    await expect(page.locator('tbody .symbol')).toHaveText([...pipeTerms, 'Rg', 'Rb* − Rb']);

    await button('Hydraulics').click();
    await expect(page.locator('.panel dl div').filter({hasText: 'Reynolds number'}).locator('dd')).toHaveText(reynolds);
    await expect(page.locator('.panel dl div').filter({hasText: 'Total pressure loss'}).locator('dd')).toHaveText(pressure);
    const properties = page.getByRole('region', {name: 'Fluid properties'});
    await expect(properties.locator('p')).toHaveText('Propylene glycol (20%) at 20 °C');
    await expect(properties.locator('dd')).toHaveText([
      '1,014.78 kg/m³', '2.0301 mPa·s', '3,976.77 J/(kg·K)', '0.4922 W/(m·K)', '16.402', '-7.17 °C',
    ]);
    await button('Model details').click();
    const symbol = (label: string) => page.locator('.panel dt button').filter({hasText: label}).locator('.symbol');
    await expect(symbol('flow parameter').locator('sub')).toHaveText('v');
    await expect(page.locator('.panel .symbol')).toHaveCount(
      Object.keys({...report.network, ...report.per_leg, ...report.coaxial}).length);
    await expect(page.locator('.panel .symbol:empty')).toHaveCount(0);
    if (name === 'Single U-tube') {
      await expect(symbol('direct coupling').locator('sub')).toHaveText('12');
      await expect(page.locator('#model-direct_coupling')).toContainText(
        /delta network.*negative or infinite values while the total internal resistance \(Rₐ\) remains positive/);
      await expect(page.locator('.panel dl div').filter({hasText: 'direct coupling'}).locator('dd'))
        .toHaveText(report.network.direct_coupling.toFixed(8));
      await expect(symbol('leg to wall')).toHaveText('2Rb');
      await expect(symbol('fluid pipe')).toHaveText('Rp');
    } else if (name === 'Double U-tube') {
      await expect(symbol('internal').locator('sup')).toHaveText('d');
      await page.getByLabel('Inlet arrangement').selectOption('ADJACENT');
      await expect(symbol('internal').locator('sup')).toHaveText('a');
      await expect(page.locator('#model-internal')).toContainText('adjacent inlets');
    } else {
      await expect(symbol('internal')).toHaveText('Ra = R12');
      await expect(symbol('series')).toHaveText('Ra + Rb');
      await expect(symbol('annulus convection sum')).toHaveText('Rc,ai + Rc,ao');
    }
  });

  test(name + ' explains each resistance symbol in the breakdown and model details', async ({page}) => {
    await page.getByRole('button', {name, exact: true}).click();
    await expect(page.locator('.output')).toHaveAttribute('aria-busy', 'false');
    const coaxial = name === 'Coaxial';
    const terms = page.locator('tbody button');
    const convection = terms.first();
    await expect(convection).toHaveAccessibleName(coaxial ? /^Annulus outer surface convection/ : /^Fluid convection/);
    await expect(terms.nth(1)).toHaveAccessibleName(coaxial ? /^Outer pipe conduction/ : /^Pipe conduction/);
    await expect(terms.nth(2)).toHaveAccessibleName(coaxial ? /^Grout conduction Rg$/ : /^Effective grout resistance Rg$/);
    await expect(terms.nth(2)).toHaveAccessibleDescription(coaxial ? /outer pipe and the borehole wall/ : /after subtracting/);
    await expect(page.getByRole('columnheader').last()).toHaveText('Share of Rb*');
    await expect(page.locator('.panel table + p')).toHaveText(
      'Component shares represent equivalent contributions to effective borehole thermal resistance ' +
      'at the specified operating conditions. They do not represent the fraction of heat transferred ' +
      'through each component or the sensitivity of total resistance to individual design parameters.');
    const axial = terms.nth(3);
    await expect(axial).toHaveAccessibleName(/^Axial temperature correction/);
    if (coaxial) {
      await expect(axial).toHaveAccessibleDescription(
        /internal resistance \(Ra\).*conduction through the inner pipe wall with convection on both sides/);
    } else {
      await expect(axial).toHaveAccessibleDescription(/U-tube legs/);
      await expect(axial).not.toHaveAccessibleDescription(/inner pipe/);
    }
    await convection.hover();
    const tip = page.getByRole('tooltip');
    if (coaxial) {
      await expect(tip).toContainText('inner surface of the outer pipe');
      await expect(tip).toContainText('c means convection, a means annulus, and o means the outer boundary');
    } else {
      await expect(tip).toContainText(name === 'Single U-tube' ? '2 legs act in parallel' : '4 legs act in parallel');
    }
    await page.keyboard.press('Escape');
    await expect(tip).toBeHidden();
    for (const tab of ['Thermal resistance', 'Model details']) {
      await page.getByRole('button', {name: tab}).click();
      const rows = page.locator('.panel tbody tr, .panel dt');
      await expect(rows.first()).toBeVisible();
      for (const row of await rows.all()) {
        const trigger = row.getByRole('button');
        await expect(trigger.locator('.symbol')).toBeVisible();
        await expect(trigger).toHaveAccessibleDescription(/\S/);
      }
    }
    if (coaxial) {
      const inner = page.locator('[aria-describedby="model-annulus_inner_convection"]');
      await inner.focus();
      await expect(tip).toContainText('outside of the inner pipe');
      await expect(tip).toContainText('i means the inner boundary');
      await inner.press('Tab');
      await expect(tip).toContainText('o means the outer boundary');
    }
  });

  test(name + ' converts total volumetric flow before calculating the report', async ({ page }) => {
    await page.getByRole('button', { name, exact: true }).click();
    const unit = page.getByRole('combobox', { name: 'Flow rate unit' });
    await unit.selectOption('L/min');
    const flow = page.getByRole('spinbutton', { name: 'Volumetric flow rate' });
    // SecondaryCoolantProps density for 20% propylene glycol at 20 °C, in kg/m³.
    const density = 1014.7765850357973;
    await expect.poll(async () => Number(await flow.inputValue())).toBeCloseTo(0.5 * 60000 / density, 6);
    await flow.fill('10');
    const expected = cli('../bhr/examples/' + file + '.json', 20, 10 * density / 60000);
    compare(await exportedReport(page), expected);
    await page.getByRole('button', { name: 'Hydraulics' }).click();
    await expect(page.locator('.panel')).toContainText('10 L/min');
    await unit.selectOption('kg/s');
    const mass = page.getByRole('spinbutton', { name: 'Mass flow rate' });
    await expect.poll(async () => Number(await mass.inputValue())).toBeCloseTo(expected.mass_flow_rate_kg_s, 8);
    compare(await exportedReport(page), expected);
  });

  for (const {label, id, description} of resistanceTips) {
    test(name + ' explains ' + label + ' in Results', async ({page}) => {
      await page.setViewportSize({width: 980, height: 850});
      await page.getByRole('button', {name, exact: true}).click();
      await expect(page.locator('.output')).toHaveAttribute('aria-busy', 'false');
      const trigger = page.getByRole('button', {name: label, exact: true});
      const tip = page.locator('#' + id);
      await expect(trigger.locator('sub')).toHaveText('b');
      await expect(trigger).toHaveAccessibleDescription(description);
      await trigger.hover();
      await expect(tip).toBeInViewport({ratio: 1});
      await page.keyboard.press('Escape');
      await expect(tip).toBeHidden();
      await trigger.focus();
      await expect(tip).toBeVisible();
      await trigger.press('Tab');
      await expect(tip).toBeHidden();
    });
  }

  test(name + ' matches the CLI', async ({page}) => {
    await page.getByRole('button', { name, exact: true }).click();
    compare(await exportedReport(page), cli('../bhr/examples/' + file + '.json'));
    const gap = await page.locator('.stack').evaluate(el =>
      el.getBoundingClientRect().right - el.lastElementChild!.getBoundingClientRect().right);
    expect(Math.abs(gap)).toBeLessThan(1);
    const correction = page.getByRole('button', { name: 'Axial temperature correction' });
    const tip = page.getByRole('tooltip');
    await correction.hover();
    await expect(tip).toContainText('changes in fluid temperature along the borehole');
    await expect(tip).toContainText(name === 'Coaxial' ? 'inner pipe and the annulus' : 'U-tube legs');
    await page.keyboard.press('Escape');
    await expect(tip).toBeHidden();
    await correction.focus();
    await expect(tip).toBeVisible();
    await correction.press('Tab');
    await expect(tip).toBeHidden();
    await page.getByRole('button', { name: 'Hydraulics' }).click();
    await expect(page.locator('.panel')).toContainText(name === 'Coaxial' ? 'Annulus pressure loss' : 'Flow per U-tube');
    await page.getByRole('button', { name: 'Model details' }).click();
    await expect(page.locator('.panel')).toContainText('flow parameter');
  });
}

test('single U-tube shows infinite direct resistance when Ra equals 4Rb', async ({page}) => {
  // Supply the open-branch report directly to avoid relying on exact floating-point equality in Pyodide.
  const report = await exportedReport(page);
  report.network.internal = 4 * report.totals.local;
  report.network.direct_coupling = null;
  await page.route('**/worker.js', route => route.fulfill({
    contentType: 'application/javascript',
    body: `self.onmessage = ({data}) => self.postMessage({id: data.id, result: {report: ${JSON.stringify(report)}}});
           self.postMessage({ready: true});`,
  }));
  await page.reload();
  await page.getByRole('button', {name: 'Model details'}).click();
  const coupling = page.locator('.panel dl div').filter({hasText: 'direct coupling'}).locator('dd');
  await expect(coupling).toHaveText('∞');
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await expect(coupling).toHaveText('∞');
  expect((await exportedReport(page)).network.direct_coupling).toBeNull();
});

test('fluid properties follow temperature, concentration and fluid changes', async ({page}) => {
  await page.setViewportSize({width: 375, height: 812});
  await page.getByRole('button', {name: 'Hydraulics'}).click();
  const properties = page.getByRole('region', {name: 'Fluid properties'});
  await expect(properties.locator('dt')).toHaveText([
    'Density', 'Dynamic viscosity', 'Specific heat capacity', 'Thermal conductivity', 'Prandtl number', 'Freeze point',
  ]);
  await page.getByRole('spinbutton', {name: 'Temperature'}).fill('5');
  await expect(properties.locator('dd').first()).toHaveText('1,019.09 kg/m³');
  await expect(properties.locator('dd').last()).toHaveText('-7.17 °C');
  await page.getByRole('spinbutton', {name: 'Concentration'}).fill('25');
  await expect(properties.locator('p')).toHaveText('Propylene glycol (25%) at 5 °C');
  await expect(properties.locator('dd')).toHaveText([
    '1,024.48 kg/m³', '4.3929 mPa·s', '3,884.19 J/(kg·K)', '0.4541 W/(m·K)', '37.571', '-9.79 °C',
  ]);
  await page.getByRole('combobox', {name: 'Fluid', exact: true}).selectOption('water');
  await expect(properties.locator('p')).toHaveText('Water at 5 °C');
  await expect(properties.locator('dd')).toHaveText([
    '999.96 kg/m³', '1.5183 mPa·s', '4,202.72 J/(kg·K)', '0.5704 W/(m·K)', '11.186', '0.00 °C',
  ]);
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await expect(properties.locator('p')).toHaveText('Water at 41 °F');
  await expect(properties.locator('dd').last()).toHaveText('32.00 °F');
  expect(await properties.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
});

test('IP edits convert to SI and preserve the volumetric operating point', async ({page}) => {
  const field = (name: string) => page.getByRole('spinbutton', {name, exact: true});
  const unit = page.getByLabel('Flow rate unit');
  await unit.selectOption('L/s');
  await page.getByRole('button', { name: 'IP', exact: true }).click();
  await expect(unit).toHaveValue('US gpm');
  await field('Temperature').fill('220');
  await expect(page.getByRole('alert')).toContainText('212 °F');
  await field('Temperature').fill('41');
  await field('Volumetric flow rate').fill('5');
  await field('Length').fill('500');
  await field('Borehole diameter').fill('6');
  await field('Pipe outer diameter').fill('1.25');
  await field('Shank spacing').fill('1.5');
  await page.getByText('Materials & boundary condition').click();
  await field('Grout conductivity').fill('1');
  const config = cli('../bhr/examples/single-u.json').configuration;
  Object.assign(config, {length: 152.4, borehole_diameter: 0.1524, grout_conductivity: 1.730734666371391});
  Object.assign(config.single_u_tube, {pipe_outer_diameter: 0.03175, shank_space: 0.0381});
  const expected = cli('-', 5, 5 * 0.003785411784 / 60 * 1019.0860907889305, JSON.stringify(config));
  compare(await exportedReport(page), expected);
  await page.getByRole('button', {name: 'SI', exact: true}).click();
  await expect(field('Temperature')).toHaveValue('5');
  await expect(field('Length')).toHaveValue('152.4');
  await expect(unit).toHaveValue('L/s');
  await expect.poll(async () => Number(await field('Volumetric flow rate').inputValue())).toBeCloseTo(0.315450982, 8);
  compare(await exportedReport(page), expected);
});

test('volumetric flow stays fixed when density changes and supports other units', async ({ page }) => {
  const unit = page.getByRole('combobox', { name: 'Flow rate unit' });
  await unit.selectOption('L/s');
  const flow = page.getByRole('spinbutton', { name: 'Volumetric flow rate' });
  await flow.fill('0');
  await expect(page.getByRole('alert')).toContainText('positive');
  await flow.fill('0.25');
  await page.getByRole('spinbutton', { name: 'Temperature' }).fill('5');
  await page.getByRole('spinbutton', { name: 'Concentration' }).fill('25');
  expect((await exportedReport(page)).mass_flow_rate_kg_s).toBeCloseTo(0.00025 * 1024.4825485760823, 9);
  await expect(flow).toHaveValue('0.25');
  await unit.selectOption('m³/s');
  await expect(flow).toHaveValue('0.00025');
  await flow.fill('0.0005');
  expect((await exportedReport(page)).mass_flow_rate_kg_s).toBeCloseTo(0.0005 * 1024.4825485760823, 9);
  await unit.selectOption('US gpm');
  await expect.poll(async () => Number(await flow.inputValue())).toBeCloseTo(30 / 3.785411784, 7);
  await flow.fill('5');
  await page.getByRole('combobox', { name: 'Fluid', exact: true }).selectOption('water');
  await page.getByRole('spinbutton', { name: 'Temperature' }).fill('20');
  expect((await exportedReport(page)).mass_flow_rate_kg_s).toBeCloseTo(5 * 0.003785411784 / 60 * 998.2041322005837, 9);
  await page.getByText('Reset example').click();
  await expect(unit).toHaveValue('kg/s');
  await expect(page.getByRole('spinbutton', { name: 'Mass flow rate' })).toHaveValue('0.5');
});

test.describe('touchscreen', () => {
  test.use({ hasTouch: true, viewport: { width: 375, height: 812 } });
  test('the converted flow fits beside its unit on mobile', async ({page}) => {
    const unit = page.getByRole('combobox', { name: 'Flow rate unit' });
    for (const [value, converted] of [['L/min', '29.5631575'], ['m³/s', '0.000492719291']]) {
      await unit.selectOption(value);
      const flow = page.getByRole('spinbutton', { name: 'Volumetric flow rate' });
      await expect(flow).toHaveValue(converted);
      expect(await flow.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
    }
  });

  for (const {label, id} of resistanceTips) {
    test(label + ' opens on tap and closes on an outside tap', async ({page}) => {
      await page.getByRole('button', {name: label, exact: true}).tap();
      await expect(page.locator('#' + id)).toBeInViewport({ratio: 1});
      await page.getByText('Pressure loss', {exact: true}).tap();
      await expect(page.locator('#' + id)).toBeHidden();
    });
  }

  test('the correction tooltip opens on tap and closes on an outside tap', async ({page}) => {
    await page.getByRole('button', { name: 'Axial temperature correction' }).tap();
    await expect(page.getByRole('tooltip')).toBeInViewport({ ratio: 1 });
    await page.getByText('Resistance breakdown').tap();
    await expect(page.getByRole('tooltip')).toBeHidden();
  });

  test('coaxial resistance help stays visible near the top of a phone screen', async ({page}) => {
    await page.getByRole('button', {name: 'Coaxial', exact: true}).tap();
    const trigger = page.getByRole('button', {name: /Annulus outer surface convection/});
    await trigger.evaluate(el => el.scrollIntoView({block: 'start'}));
    await trigger.tap();
    await expect(page.getByRole('tooltip')).toBeInViewport({ratio: 1});
    await expect(page.locator('#breakdown-convection')).toContainText('inner surface of the outer pipe');
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  });
});

test('custom dimensions, operating point, fluid and validation', async ({ page }) => {
  const field = (name: string) => page.getByRole('spinbutton', { name, exact: true });
  await field('Mass flow rate').fill('0');
  await expect(page.getByRole('alert')).toContainText('positive');
  await expect(page.getByText('Export report')).toBeDisabled();
  await field('Mass flow rate').fill('0.33');
  await field('Temperature').fill('15');
  await field('Borehole diameter').fill('150');
  await field('Concentration').fill('25');
  await page.getByText('Materials & boundary condition').click();
  await field('Soil conductivity').fill('2.5');
  await page.getByRole('combobox', { name: 'Boundary condition' }).selectOption('uniform_borehole_wall_temp');
  const config = cli('../bhr/examples/single-u.json').configuration;
  Object.assign(config, {borehole_diameter: 0.15, fluid_concentration: 0.25, soil_conductivity: 2.5,
    boundary_condition: 'uniform_borehole_wall_temp'});
  compare(await exportedReport(page), cli('-', 15, 0.33, JSON.stringify(config)));
  await page.getByRole('combobox', { name: 'Fluid' }).selectOption('water');
  await expect(field('Concentration')).toHaveValue('0');
  await expect(field('Concentration')).toBeDisabled();
  await page.getByText('Reset example').click();
  compare(await exportedReport(page), cli('../bhr/examples/single-u.json'));
});

test('import rejects duplicate fields and opens a valid custom file on mobile', async ({page}) => {
  await page.setViewportSize({width: 375, height: 812});
  await page.getByRole('button', { name: 'Input JSON' }).click();
  const editor = page.getByLabel('Configuration JSON');
  await expect(editor).toHaveValue(/"single_u_tube"/);
  await editor.fill('{"length": 20, "length": 30}');
  await page.getByText('Apply inputs').click();
  await expect(page.getByRole('alert')).toContainText('Duplicate field');
  const config = cli('../bhr/examples/coaxial.json').configuration;
  config.length = 153;
  const source = JSON.stringify(config);
  await page.locator('input[type=file]').setInputFiles({
    name: 'custom.json', mimeType: 'application/json', buffer: Buffer.from(source),
  });
  await expect(editor).toHaveValue(source);
  await page.getByText('Apply inputs').click();
  await expect(editor).toBeHidden();
  compare(await exportedReport(page), cli('-', 20, 0.5, source));
  await expect(page.getByRole('spinbutton', {name: 'Length'})).toHaveValue('153');
  await expect(page.locator('body')).toContainText('Annulus Re');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

for (const arrangement of ['DIAGONAL', 'ADJACENT']) {
  test('series double U-tube matches the CLI with ' + arrangement + ' inlets', async ({page}) => {
    const button = (name: string) => page.getByRole('button', {name, exact: true});
    await button('Double U-tube').click();
    const connection = page.getByLabel('Flow configuration');
    await expect(connection).toHaveValue('PARALLEL');
    await connection.selectOption('SERIES');
    await page.getByLabel('Inlet arrangement').selectOption(arrangement);
    await page.getByText('Materials & boundary condition').click();
    const boundary = page.getByRole('combobox', {name: 'Boundary condition'});
    await expect(boundary).toHaveValue('uniform_borehole_wall_temp');
    await expect(boundary).toBeDisabled();
    const config = cli('../bhr/examples/double-u.json').configuration;
    config.boundary_condition = 'uniform_borehole_wall_temp';
    Object.assign(config.double_u_tube, {flow_configuration: 'SERIES', pipe_inlet_arrangement: arrangement});
    const expected = cli('-', 20, 0.5, JSON.stringify(config));
    compare(await exportedReport(page), expected);
    const diagonal = arrangement === 'DIAGONAL';
    await page.setViewportSize({width: 971, height: 900});
    const drawing = page.locator('.drawing');
    await expect(drawing.locator('.flow-path')).toHaveText('Inlet A ↓ → B ↑ → C ↓ → D ↑ Outlet');
    expect(await drawing.locator('.flow-path').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
    const legs = drawing.locator('svg g[transform]');
    await expect(legs.locator('text')).toHaveText(['A', 'B', 'C', 'D']);
    await expect(legs.nth(2)).toHaveAttribute('transform', diagonal ? /^translate\([\d.]+ 0\)$/ : /^translate\(0 [\d.]+\)$/);
    await expect(page.locator('#breakdown-convection')).toContainText('divided by four');
    await expect(page.locator('#breakdown-axial_correction')).toContainText('both internal resistances');

    await button('Hydraulics').click();
    const hydraulics = page.getByRole('region', {name: 'Flow and pressure loss'});
    await expect(hydraulics.locator('div').filter({hasText: 'Flow per U-tube'}).locator('dd')).toHaveText('0.5 kg/s');
    await expect(hydraulics).toContainText(expected.hydraulics.reynolds_number.toFixed(0));
    await expect(hydraulics).toContainText(expected.hydraulics.pressure_loss_kpa.toFixed(1) + ' kPa');
    await expect(hydraulics).toContainText('all four straight legs');

    await button('Model details').click();
    await expect(page.locator('#model-flow_parameter')).toContainText('full flow');
    for (const [key, label] of [['internal', diagonal ? 'diagonal' : 'adjacent'],
      ['other_arrangement_internal', diagonal ? 'adjacent' : 'diagonal']]) {
      const trigger = page.locator('[aria-describedby="model-' + key + '"]');
      await expect(trigger).toContainText('Internal (' + label + ')');
      await expect(trigger.locator('sup')).toHaveText(label[0]);
      await expect(trigger).toHaveAccessibleDescription(new RegExp(label + ' inlets'));
      await expect(page.locator('.panel dl div').filter({has: trigger}).locator('dd'))
        .toHaveText(expected.network[key].toFixed(8));
    }
    await connection.selectOption('PARALLEL');
    await expect(boundary).toBeEnabled();
    await expect(boundary).toHaveValue('uniform_heat_flux');
    await expect(page.locator('#model-other_arrangement_internal')).toHaveCount(0);
    await expect(drawing.locator('.flow-path')).toHaveCount(0);
    await boundary.selectOption('uniform_borehole_wall_temp');
    await connection.selectOption('SERIES');
    await connection.selectOption('PARALLEL');
    await expect(boundary).toHaveValue('uniform_borehole_wall_temp');
  });
}

test('series JSON requires wall temperature and supports volumetric flow in IP units', async ({page}) => {
  await page.setViewportSize({width: 375, height: 812});
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await page.getByLabel('Flow rate unit').selectOption('US gpm');
  await page.getByRole('spinbutton', {name: 'Volumetric flow rate'}).fill('5');
  await page.getByRole('button', {name: 'Input JSON'}).click();
  const editor = page.getByLabel('Configuration JSON');
  const config = cli('../bhr/examples/double-u.json').configuration;
  config.double_u_tube.flow_configuration = 'series';
  await editor.fill(JSON.stringify(config));
  await page.getByText('Apply inputs').click();
  await expect(page.getByRole('alert')).toContainText('uniform_borehole_wall_temp');
  await expect(editor).toBeVisible();
  config.boundary_condition = 'uniform_borehole_wall_temp';
  await editor.fill(JSON.stringify(config));
  await page.getByText('Apply inputs').click();
  await expect(editor).toBeHidden();
  await expect(page.getByLabel('Flow configuration')).toHaveValue('SERIES');
  const expected = cli('-', 20, 5 * 0.003785411784 / 60 * 1014.7765850357973, JSON.stringify(config));
  compare(await exportedReport(page), expected);
  await page.getByRole('button', {name: 'Hydraulics'}).click();
  await expect(page.locator('.panel')).toContainText((expected.hydraulics.pressure_loss_kpa / 2.98906692).toFixed(1) + ' ft H₂O');
  await page.getByRole('button', {name: 'Model details'}).click();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  await page.getByRole('button', {name: 'Enlarge cross section'}).click();
  await expect(page.getByRole('dialog').locator('.flow-path')).toBeVisible();
  await page.getByRole('button', {name: 'Close drawing'}).click();
  await page.getByText('Reset example').click();
  await expect(page.getByLabel('Flow configuration')).toHaveValue('PARALLEL');
  compare(await exportedReport(page), cli('../bhr/examples/double-u.json'));
});

test('wheel scrolling leaves inputs alone and buttons and keys use the displayed units', async ({ page }) => {
  const field = (name: string) => page.getByRole('spinbutton', { name, exact: true });
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  const flow = field('Mass flow rate');
  await flow.click();
  await page.mouse.wheel(0, 100);
  await expect.poll(() => page.evaluate(() => scrollY)).toBeGreaterThan(0);
  await expect(flow).toHaveValue('0.5');
  await flow.fill('0.333');
  await flow.press('ArrowUp');
  await expect(flow).toHaveValue('0.383');
  await button('Decrease Mass flow rate').click();
  await expect(flow).toHaveValue('0.333');
  await button('Increase Temperature').click();
  await expect(field('Temperature')).toHaveValue('21');
  compare(await exportedReport(page), cli('../bhr/examples/single-u.json', 21, 0.333));
  await page.getByLabel('Flow rate unit').selectOption('L/min');
  await field('Volumetric flow rate').fill('10');
  await button('Increase Volumetric flow rate').click();
  await expect(field('Volumetric flow rate')).toHaveValue('11');
  await button('IP').click();
  await button('Decrease Borehole diameter').click();
  await expect(field('Borehole diameter')).toHaveValue('4.75');
  await field('Pipe outer diameter').fill('1.25');
  await field('Pipe outer diameter').press('ArrowUp');
  await expect(field('Pipe outer diameter')).toHaveValue('1.3125');
  await field('Volumetric flow rate').fill('5');
  await field('Volumetric flow rate').press('ArrowDown');
  await expect(field('Volumetric flow rate')).toHaveValue('4.5');
});

test('buttons respect fluid and material limits and invalid edits block exports', async ({ page }) => {
  const field = (name: string) => page.getByRole('spinbutton', { name, exact: true });
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  await field('Temperature').fill('100');
  await expect(button('Increase Temperature')).toBeDisabled();
  await field('Temperature').press('ArrowUp');
  await expect(field('Temperature')).toHaveValue('100');
  await field('Temperature').fill('20');
  await field('Concentration').fill('60');
  await expect(button('Increase Concentration')).toBeDisabled();
  await field('Concentration').fill('61');
  await expect(field('Concentration')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByRole('alert')).toContainText('60 %');
  await page.getByRole('combobox', { name: 'Fluid', exact: true }).selectOption('water');
  await expect(button('Increase Concentration')).toBeDisabled();
  await field('Dimension ratio').fill('3');
  await expect(button('Decrease Dimension ratio')).toBeDisabled();
  await page.getByText('Materials & boundary condition').click();
  await field('Soil conductivity').fill('0.05');
  await expect(button('Decrease Soil conductivity')).toBeDisabled();
  await field('Mass flow rate').fill('0.05');
  await expect(button('Decrease Mass flow rate')).toBeDisabled();
  for (const text of ['', '1e999', '12abc', '-1']) {
    await field('Length').fill(text);
    await expect(field('Length')).toHaveAttribute('aria-invalid', 'true');
    await expect(button('Export report')).toBeDisabled();
    await expect(page.locator('.results')).toBeHidden();
  }
  await button('Reset example').click();
  await expect(button('Export report')).toBeEnabled();
});

test('geometry limits keep U-tube legs inside the borehole and the annulus open', async ({page}) => {
  const field = (name: string) => page.getByRole('spinbutton', { name, exact: true });
  const button = (name: string) => page.getByRole('button', { name, exact: true });
  await field('Shank spacing').fill('16');
  await expect(button('Decrease Shank spacing')).toBeDisabled();
  await expect(button('Increase Pipe outer diameter')).toBeDisabled();
  await field('Shank spacing').fill('47.5');
  await expect(button('Increase Shank spacing')).toBeDisabled();
  await expect(button('Decrease Borehole diameter')).toBeDisabled();
  await button('Double U-tube').click();
  await expect(page.getByRole('combobox', { name: 'Inlet arrangement' })).toBeVisible();
  await expect(field('Shank spacing')).toHaveValue('32');
  await field('Shank spacing').fill('23');
  await expect(button('Decrease Shank spacing')).toBeDisabled();
  await field('Shank spacing').fill('22');
  await expect(field('Shank spacing')).toHaveAttribute('aria-invalid', 'true');
  await expect(button('Export report')).toBeDisabled();
  await button('Coaxial').click();
  await field('Inner pipe OD').fill('100');
  await expect(button('Increase Inner pipe OD')).toBeDisabled();
  await expect(button('Decrease Outer pipe DR')).toBeDisabled();
  await field('Inner pipe OD').fill('101');
  await expect(field('Inner pipe OD')).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByRole('alert')).toContainText('Inner pipe OD');
  await field('Inner pipe OD').fill('60');
  await expect(button('Export report')).toBeEnabled();
});

test('pipe presets use actual OD, preserve DR, and support custom entries in both systems', async ({ page }) => {
  const size = page.getByRole('combobox', { name: 'Pipe size' });
  const diameter = page.getByRole('spinbutton', { name: 'Pipe outer diameter' });
  const ratio = page.getByRole('spinbutton', { name: 'Dimension ratio' });
  await expect(size).toHaveValue('32 mm');
  await expect(size.getByRole('option')).toHaveText([
    'Custom', '3/4" IPS', '32 mm', '1" IPS', '40 mm', '1-1/4" IPS', '1-1/2" IPS', '50 mm', '2" IPS',
  ]);
  await ratio.fill('13.5');
  for (const [label, mm] of [
    ['3/4" IPS', '26.67'], ['1" IPS', '33.401'], ['1-1/4" IPS', '42.164'],
    ['40 mm', '40'], ['50 mm', '50'],
  ]) {
    await size.selectOption(label);
    await expect(diameter).toHaveValue(mm);
    await expect(ratio).toHaveValue('13.5');
  }
  await size.selectOption('1" IPS');
  const config = cli('../bhr/examples/single-u.json').configuration;
  Object.assign(config.single_u_tube, {pipe_dimension_ratio: 13.5, pipe_outer_diameter: 0.033401});
  compare(await exportedReport(page), cli('-', 20, 0.5, JSON.stringify(config)));
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await expect(size).toHaveValue('1" IPS');
  await expect(diameter).toHaveValue('1.315');
  await size.selectOption({label: 'Custom'});
  await expect(diameter).toBeFocused();
  await diameter.fill('1.4');
  await diameter.blur();
  await expect(size).toHaveValue('');
  await size.selectOption('1-1/4" IPS');
  await expect(diameter).toHaveValue('1.66');
  await diameter.press('ArrowUp');
  await expect(size).toHaveValue('');
  await page.getByText('Reset example').click();
  await expect(size).toHaveValue('32 mm');
});

test('double U-tube presets respect shank spacing', async ({page}) => {
  await page.getByRole('button', {name: 'Double U-tube'}).click();
  await expect(page.getByRole('combobox', {name:'Inlet arrangement'})).toBeVisible();
  const size = page.getByRole('combobox', {name:'Pipe size'});
  const large = size.getByRole('option', {name:'50 mm'});
  await expect(large).toBeDisabled();
  await page.getByRole('spinbutton', {name:'Shank spacing'}).fill('36');
  await expect(large).toBeEnabled();
  await size.selectOption('50 mm');
  expect((await exportedReport(page)).configuration.double_u_tube.pipe_outer_diameter).toBe(0.05);
});

test('coaxial pipe sizes are independent and preserve the annular clearance', async ({page}) => {
  await page.setViewportSize({width: 375, height: 812});
  await page.getByRole('button', {name:'Coaxial'}).click();
  const inner = page.getByRole('combobox', {name:'Inner pipe size'});
  const outer = page.getByRole('combobox', {name:'Outer pipe size'});
  await expect(inner).toHaveValue('');
  await expect(outer).toHaveValue('');
  await expect(outer.getByRole('option', {name:'50 mm'})).toBeDisabled();
  await inner.selectOption('40 mm');
  await outer.selectOption('50 mm');
  await expect(inner.getByRole('option', {name:'1-1/2" IPS'})).toBeDisabled();
  const report = await exportedReport(page);
  expect(report.configuration.coaxial.inner_pipe_outer_diameter).toBe(0.04);
  expect(report.configuration.coaxial.outer_pipe_outer_diameter).toBe(0.05);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
});

test('invalid geometry preserves flow conversions with current fluid properties', async ({ page }) => {
  const field = (name: string) => page.getByRole('spinbutton', { name, exact: true });
  const unit = page.getByLabel('Flow rate unit');
  const diameter = field('Borehole diameter');
  await diameter.fill('90');
  await expect(page.getByRole('alert')).toContainText('Minimum 96 mm');
  await unit.selectOption('L/min');
  const volume = field('Volumetric flow rate');
  await expect.poll(async () => Number(await volume.inputValue())).toBeCloseTo(0.5 * 60000 / 1014.7765850357973, 6);
  await volume.fill('10');
  await field('Temperature').fill('5');
  await field('Concentration').fill('25');
  await unit.selectOption('kg/s');
  const expected = 10 * 1024.4825485760823 / 60000;
  await expect.poll(async () => Number(await field('Mass flow rate').inputValue())).toBeCloseTo(expected, 8);
  await expect(page.getByText('Export report')).toBeDisabled();
  await diameter.fill('127');
  expect((await exportedReport(page)).mass_flow_rate_kg_s).toBeCloseTo(expected, 10);
});

test('invalid temperature prevents conversion without clearing the entered flow', async ({ page }) => {
  const temperature = page.getByRole('spinbutton', { name: 'Temperature' });
  const unit = page.getByLabel('Flow rate unit');
  await temperature.fill('150');
  await expect(page.getByRole('alert')).toContainText('100 °C');
  await expect(unit.getByRole('option', {name: 'L/min'})).toBeDisabled();
  await expect(page.getByRole('spinbutton', { name: 'Mass flow rate' })).toHaveValue('0.5');
  await temperature.fill('20');
  await expect(unit.getByRole('option', {name: 'L/min'})).toBeEnabled();
  await unit.selectOption('L/min');
  await expect(page.getByRole('spinbutton', {name: 'Volumetric flow rate'})).toHaveValue('29.5631575');
});

for (const name of ['Single U-tube', 'Double U-tube']) {
  test(name + ' disables every preset at zero or negative pipe clearance', async ({page}) => {
    if (name === 'Double U-tube') {
      await page.getByRole('button', { name, exact: true }).click();
      await expect(page.getByRole('combobox', {name: 'Inlet arrangement'})).toBeVisible();
    }
    const spacing = page.getByRole('spinbutton', {name: 'Shank spacing'});
    const size = page.getByRole('combobox', {name: 'Pipe size'});
    for (const value of ['63.5', '65']) {
      await spacing.fill(value);
      await expect(size.locator('option:enabled')).toHaveText(['Custom']);
      await expect(page.getByRole('button', {name: 'Decrease Pipe outer diameter'})).toBeDisabled();
      await expect(page.getByText('Export report')).toBeDisabled();
    }
    await spacing.fill('32');
    await expect(size.getByRole('option', {name: '40 mm'})).toBeEnabled();
    await expect(page.getByText('Export report')).toBeEnabled();
  });
}

test('invalid geometry messages follow the current unit system', async ({page}) => {
  await page.getByRole('spinbutton', {name: 'Borehole diameter'}).fill('90');
  const summary = page.getByRole('alert');
  const inline = page.locator('#borehole-diameter-error');
  for (const [system, limit] of [['SI', '96 mm'], ['IP', '3.77952756 in'], ['SI', '96 mm']]) {
    await page.getByRole('button', {name: system, exact: true}).click();
    await expect(inline).toContainText(limit);
    await expect(summary).toContainText(limit);
    await expect(page.getByText('Export report')).toBeDisabled();
  }
});

test('typing a displayed temperature limit accepts the exact fluid limit', async ({page}) => {
  const temperature = page.getByRole('spinbutton', {name: 'Temperature'});
  await temperature.fill('-10');
  await expect(page.locator('#temperature-error')).toHaveText('Minimum -7.17467035 °C.');
  await temperature.fill('-7.17467035');
  await expect(page.locator('#temperature-error')).toBeHidden();
  compare(await exportedReport(page), cli('../bhr/examples/single-u.json', -7.174670348955828));
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await expect(temperature).toHaveAttribute('aria-valuetext', / °F$/);
  await page.getByRole('combobox', {name: 'Fluid', exact: true}).selectOption('ethylene_glycol');
  await page.getByRole('spinbutton', {name: 'Concentration'}).fill('30');
  await temperature.fill('0');
  await expect(page.locator('#temperature-error')).toHaveText('Minimum 5.76325975 °F.');
  await temperature.fill('5.76325975');
  await expect(page.locator('#temperature-error')).toBeHidden();
  await expect(page.getByText('Export report')).toBeEnabled();
});

test('import keeps a valid configuration when the form operating point needs attention', async ({page}) => {
  const temperature = page.getByRole('spinbutton', {name: 'Temperature'});
  const editor = page.getByLabel('Configuration JSON');
  const config = cli('../bhr/examples/single-u.json').configuration;
  Object.assign(config, {fluid_type: 'water', fluid_concentration: 0, length: 120});
  await temperature.fill('');
  await page.getByRole('button', {name: 'Input JSON'}).click();
  await editor.fill(JSON.stringify(config));
  await page.getByText('Apply inputs').click();
  await expect(editor).toBeHidden();
  await expect(page.getByRole('spinbutton', {name: 'Length'})).toHaveValue('120');
  await expect(page.getByRole('alert')).toContainText('Temperature');

  config.length = 130;
  await temperature.fill('-5');
  await page.getByRole('button', {name: 'Input JSON'}).click();
  await editor.fill(JSON.stringify(config));
  await page.getByText('Apply inputs').click();
  await expect(editor).toBeHidden();
  await expect(page.getByRole('spinbutton', {name: 'Length'})).toHaveValue('130');
  await expect(page.getByRole('alert')).toContainText('between 0 and 100 °C');
  await temperature.fill('20');
  compare(await exportedReport(page), cli('-', 20, 0.5, JSON.stringify(config)));
});

test('an out-of-range concentration does not supply fluid properties', async ({page}) => {
  const unit = page.getByLabel('Flow rate unit');
  await page.getByRole('spinbutton', {name: 'Concentration'}).fill('70');
  await expect(page.getByRole('alert')).toContainText('Concentration');
  await expect(page.locator('.output')).toHaveAttribute('aria-busy', 'false');
  await expect(unit.getByRole('option', {name: 'L/min'})).toBeDisabled();
});

test('number fields announce values with their units', async ({page}) => {
  const diameter = page.getByRole('spinbutton', {name: 'Borehole diameter'});
  await expect(diameter).toHaveAttribute('aria-valuetext', '127 mm');
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await expect(diameter).toHaveAttribute('aria-valuetext', '5 in');
});

test('stepping back to a fluid limit keeps the exact limit', async ({page}) => {
  const temperature = page.getByRole('spinbutton', {name: 'Temperature'});
  await page.getByRole('button', {name: 'IP', exact: true}).click();
  await expect(temperature).toHaveAttribute('aria-valuetext', / °F$/);
  await temperature.fill('19.0855934');
  await temperature.press('ArrowUp');
  await temperature.press('ArrowDown');
  await expect(temperature).toHaveValue('19.0855934');
  compare(await exportedReport(page), cli('../bhr/examples/single-u.json', -7.174670348955828));
});

test('the JSON editor highlights the text it holds without changing it', async ({page}) => {
  await page.getByRole('button', {name: 'Input JSON'}).click();
  const editor = page.getByLabel('Configuration JSON');
  const layer = page.locator('.json-editor pre');
  await expect(layer.locator('.key').first()).toHaveText('"borehole_type"');
  await expect(layer.locator('.string').first()).toHaveText('"single_u_tube"');
  await expect(layer.locator('.number').first()).toHaveText('0.127');
  const source = '{\n  "ok": true,\n  "n": null,\n  "open": "unterminated\n  "x": -1.5e-3\n}\n';
  await editor.fill(source);
  await expect(layer).toHaveText(source, {useInnerText: false});
  await expect(layer.locator('.literal')).toHaveText(['true', 'null']);
  await expect(layer.locator('.string')).toHaveText(['"unterminated']);
  await expect(layer.locator('.number')).toHaveText(['-1.5e-3']);
  await editor.fill(source.repeat(20));
  await editor.evaluate(el => { el.scrollTop = el.scrollHeight; });
  const offset = await editor.evaluate(el => el.scrollTop);
  expect(offset).toBeGreaterThan(0);
  await expect.poll(() => layer.evaluate(el => el.scrollTop)).toBe(offset);
});
