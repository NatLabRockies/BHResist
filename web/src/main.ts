import { DecimalPipe, KeyValuePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, signal, viewChildren } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { bootstrapApplication } from '@angular/platform-browser';
import { Diagram } from './diagram';
import { Icon } from './icons';
import { tokenizeJson } from './json-highlight';
import { Limits, NumberField } from './number-field';
import { Config, examples, fluids, Kind, pipeSizes, Report, types } from './model';
import { FlowUnit, flowSteps, flowUnits, systems, Unit, volumeUnits } from './units';

type InputError = string | { temperatureRange: [number, number] } | { field: NumberField };

@Component({
  selector: 'bhr-app',
  imports: [FormsModule, DecimalPipe, KeyValuePipe, Diagram, Icon, NumberField],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './app.html',
})
class App {
  types = types;
  pipeSizes = pipeSizes;
  fluids = fluids;
  kind: Kind = 'single_u_tube';
  config: Config = structuredClone(examples[this.kind]);
  temperature: number | null = 20;
  flow: number | null = 0.5;
  flowSteps = flowSteps;
  flowUnit: FlowUnit = 'kg/s';
  system: keyof typeof systems = 'SI';
  fields = viewChildren(NumberField);
  temperatureLimits: Limits = {};
  percent = new Unit('%', 100);
  private metricVolume: FlowUnit = 'L/min';

  get units() { return systems[this.system]; }
  get flowDisplay() { return flowUnits[this.flowUnit]; }
  get volumetric() { return this.flowUnit in volumeUnits; }

  switchSystem(system: keyof typeof systems) {
    if (system === this.system) return;
    if (this.system === 'SI' && this.volumetric) this.metricVolume = this.flowUnit;
    this.flowUnit = this.volumetric
      ? (system === 'IP' ? 'US gpm' : this.metricVolume)
      : (system === 'IP' ? 'lbm/s' : 'kg/s');
    this.system = system;
  }

  volumeFlow = 0;
  private density: number | null = null;
  ready = signal(false);
  failure = signal(false);
  report = signal<Report | null>(null);
  error = signal<InputError>('');
  tab = 'Thermal resistance';
  tabs = ['Thermal resistance', 'Hydraulics', 'Model details'];
  components = [
    { key: 'convection', name: 'Fluid convection', color: '#3994ec' },
    { key: 'pipe_conduction', name: 'Pipe conduction', color: '#7062da' },
    { key: 'grout', name: 'Grout', color: '#10a496' },
    { key: 'axial_correction', name: 'Axial temperature correction', color: '#f2a13d' },
  ] as const;
  json = signal('');
  jsonTokens = computed(() => tokenizeJson(this.json()));
  pending = signal(false);
  importError = signal<InputError>('');
  private worker = new Worker(new URL('worker.js', document.baseURI), { type: 'module' });
  private revision = 0;
  private timer?: number;
  private editor?: HTMLDialogElement;

  constructor() {
    this.worker.onerror = () => this.failure.set(true);
    this.worker.onmessage = ({ data }) => {
      if (data.failed) this.failure.set(true);
      if (data.ready) {
        this.ready.set(true);
        this.calculate();
        return;
      }
      if (data.id !== this.revision) return;
      this.pending.set(false);
      const result = data.result;
      if (this.editor) {
        if (!result.configuration) {
          this.importError.set(result.error);
          return;
        }
        this.config = structuredClone(result.configuration);
        this.kind = this.config.borehole_type as Kind;
        this.editor.close();
        this.editor = undefined;
        if (!result.report) {
          // Accept the configuration and let the form report the operating point after it renders.
          const range = result.temperatureRange;
          this.temperatureLimits = range ? { min: range[0], max: range[1] } : {};
          this.schedule();
          return;
        }
      }
      const range = result.temperatureRange ?? result.error?.temperatureRange;
      if (range) this.temperatureLimits = { min: range[0], max: range[1] };
      this.density = result.density ?? null;
      if (data.propertiesOnly) return;
      this.error.set(result.error || '');
      this.volumeFlow = result.volumeFlow ?? 0;
      this.report.set(result.report ?? null);
    };
  }

  get uTube() {
    if ('single_u_tube' in this.config) return this.config.single_u_tube;
    if ('double_u_tube' in this.config) return this.config.double_u_tube;
    return null;
  }

  errorMessage(error: InputError) {
    if (typeof error === 'string') return error;
    if ('field' in error) return error.field.label() + ' — ' + error.field.issue();
    const unit = this.units.temperature;
    const [min, max] = error.temperatureRange.map(t => unit.display(t));
    return `Mean fluid temperature must be between ${min} and ${max} ${unit.label}.`;
  }

  get double() {
    return 'double_u_tube' in this.config ? this.config.double_u_tube : null;
  }

  get coaxial() {
    return 'coaxial' in this.config ? this.config.coaxial : null;
  }

  // Bounds are in metres, matching the Python geometry checks. U-tube legs may touch.
  get boreholeLimits(): Limits {
    const p = this.uTube;
    if (p) return p.shank_space > 0 && p.pipe_outer_diameter > 0
      ? { above: 0, min: 2 * p.shank_space + p.pipe_outer_diameter } : { above: 0 };
    return { above: Math.max(0, this.coaxial!.outer_pipe_outer_diameter) };
  }

  get pipeLimits(): Limits {
    const spacing = this.uTube!.shank_space;
    if (!(spacing > 0)) return { above: 0 };
    const clearance = this.config.borehole_diameter - 2 * spacing;
    if (clearance <= 0) return { unavailable: 'Reduce shank spacing or increase the borehole diameter.' };
    const separation = spacing * (this.double ? Math.SQRT2 : 2);
    return { above: 0, max: Math.min(clearance, separation) };
  }

  get spacingLimits(): Limits {
    const od = this.uTube!.pipe_outer_diameter;
    if (!(od > 0)) return { above: 0 };
    const min = od / (this.double ? Math.SQRT2 : 2);
    const max = (this.config.borehole_diameter - od) / 2;
    return { above: 0, min, max: max >= min ? max : undefined };
  }

  get coaxialLimits() {
    const p = this.coaxial!;
    const inner = p.inner_pipe_outer_diameter;
    const outer = p.outer_pipe_outer_diameter;
    const fraction = p.outer_pipe_dimension_ratio > 2 ? 1 - 2 / p.outer_pipe_dimension_ratio : 0;
    return {
      inner: { above: 0, below: outer > 0 && fraction > 0 ? outer * fraction : undefined },
      outer: {
        above: fraction > 0 && inner > 0 ? inner / fraction : 0,
        below: this.config.borehole_diameter > 0 ? this.config.borehole_diameter : undefined,
      },
      ratio: { above: inner > 0 && outer > inner ? 2 / (1 - inner / outer) : 2 },
    };
  }

  reset(kind: Kind) {
    this.kind = kind;
    this.config = structuredClone(examples[kind]);
    this.temperatureLimits = {};
    this.temperature = 20;
    this.flow = 0.5;
    this.flowUnit = this.system === 'SI' ? 'kg/s' : 'lbm/s';
    this.schedule();
  }

  canUseFlowUnit(unit: string) {
    return this.volumetric === (unit in volumeUnits) || this.flow === null || this.density !== null;
  }

  changeFlowUnit(unit: FlowUnit) {
    const changeBasis = this.volumetric !== (unit in volumeUnits);
    if (changeBasis && this.flow !== null) {
      if (this.density === null) return;
      this.flow = this.volumetric ? this.flow * this.density : this.flow / this.density;
    }
    this.flowUnit = unit;
  }

  changeFluid(name: string) {
    this.config.fluid_type = name;
    if (name === 'water') this.config.fluid_concentration = 0;
    this.fluidChanged();
  }

  fluidChanged() {
    this.temperatureLimits = {};
    this.schedule();
  }

  schedule() {
    window.clearTimeout(this.timer);
    this.revision++;
    this.pending.set(true);
    this.error.set('');
    this.timer = window.setTimeout(() => this.calculate(), 300);
  }

  calculate(editor?: HTMLDialogElement) {
    window.clearTimeout(this.timer);
    this.editor = editor;
    const id = ++this.revision;
    if (!this.ready()) return;
    const invalid = this.fields().find(field => field.issue());
    if (!editor && invalid) {
      this.pending.set(false);
      this.report.set(null);
      this.density = null;
      const { min, max } = this.temperatureLimits;
      if (invalid.label() === 'Temperature' && invalid.value() !== null && min !== undefined && max !== undefined) {
        this.error.set({ temperatureRange: [min, max] });
      } else {
        this.error.set({ field: invalid });
      }
      // Flow conversions depend on the fluid and temperature, independent of geometry.
      if (this.temperature !== null && this.config.fluid_concentration !== null) {
        this.pending.set(true);
        this.worker.postMessage({
          id, temperature: this.temperature, fluidType: this.config.fluid_type,
          concentration: this.config.fluid_concentration,
        });
      }
      return;
    }
    // Imports reach Python without an operating point, so a valid configuration is still accepted.
    if (!editor && (this.temperature === null || this.flow === null)) {
      this.pending.set(false);
      this.report.set(null);
      this.error.set('Enter both temperature and flow rate.');
      return;
    }
    this.pending.set(true);
    const source = editor ? this.json() : JSON.stringify(this.config);
    // Pyodide converts undefined, but not null, to None.
    this.worker.postMessage({
      id, source, temperature: this.temperature ?? undefined, flow: this.flow ?? undefined, volumetric: this.volumetric,
    });
  }

  edit(dialog: HTMLDialogElement) {
    this.importError.set('');
    this.json.set(JSON.stringify(this.config, null, 2));
    dialog.showModal();
  }

  cancelImport() {
    if (this.editor) this.calculate();
  }

  async readFile(input: HTMLInputElement) {
    const file = input.files?.[0];
    if (!file) return;
    try {
      this.json.set(await file.text());
      this.importError.set('');
    } catch {
      this.importError.set('Could not read this file.');
    }
    input.value = '';
  }

  download(name: string, content: string) {
    const a = document.createElement('a');
    a.download = name + '.json';
    a.href = URL.createObjectURL(new Blob([content + '\n'], { type: 'application/json' }));
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  exportReport() {
    this.download('bhresist-report', JSON.stringify(this.report(), null, 2));
  }

  details(r: Report) {
    return { ...r.network, ...r.per_leg, ...r.coaxial };
  }
}

bootstrapApplication(App).catch(console.error);
