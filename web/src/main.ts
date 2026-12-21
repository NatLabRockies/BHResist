import { DecimalPipe, KeyValuePipe } from '@angular/common';
import {
  Component, computed, DestroyRef, inject, provideBrowserGlobalErrorListeners, signal, viewChildren,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { bootstrapApplication } from '@angular/platform-browser';
import { Diagram } from './diagram';
import { Icon } from './icons';
import { tokenizeJson } from './json-highlight';
import { Limits, NumberField } from './number-field';
import { Config, examples, FlowConfiguration, FluidProperties, fluids, isSeries, Kind, pipeSizes, Report, types } from './model';
import { breakdownHelp, internalArrangement, resistanceHelp } from './resistance-help';
import { Tooltip } from './tooltip';
import { FlowUnit, flowSteps, flowUnits, systems, Unit, volumeUnits } from './units';

type InputError = string | { temperatureRange: [number, number] } | { field: NumberField };
type System = keyof typeof systems;
type UTube = typeof examples.double_u_tube.double_u_tube;
type Coaxial = typeof examples.coaxial.coaxial;

// All view state lives in signals, so the default OnPush change detection sees every update,
// including those from the worker and timers.
@Component({
  selector: 'bhr-app',
  imports: [FormsModule, DecimalPipe, KeyValuePipe, Diagram, Icon, NumberField, Tooltip],
  templateUrl: './app.html',
})
class App {
  protected readonly types = types;
  protected readonly pipeSizes = pipeSizes;
  protected readonly fluids = fluids;
  protected readonly flowSteps = flowSteps;
  protected readonly percent = new Unit('%', 100);
  protected readonly tabs = ['Thermal resistance', 'Hydraulics', 'Model details'];
  protected readonly breakdownHelp = breakdownHelp;
  protected readonly resistanceHelp = resistanceHelp;
  protected readonly internalArrangement = internalArrangement;
  protected readonly isSeries = isSeries;
  protected readonly components = [
    { key: 'convection', name: 'Fluid convection', coaxialName: 'Annulus outer surface convection', color: '#3994ec' },
    { key: 'pipe_conduction', name: 'Pipe conduction', coaxialName: 'Outer pipe conduction', color: '#7062da' },
    { key: 'grout', name: 'Effective grout resistance', coaxialName: 'Grout conduction', color: '#10a496' },
    { key: 'axial_correction', name: 'Axial temperature correction', color: '#f2a13d' },
  ] as const;

  protected readonly config = signal<Config>(structuredClone(examples.single_u_tube));
  protected readonly temperature = signal<number | null>(20);
  protected readonly flow = signal<number | null>(0.5);
  protected readonly flowUnit = signal<FlowUnit>('kg/s');
  protected readonly system = signal<System>('SI');
  protected readonly temperatureLimits = signal<Limits>({});
  protected readonly tab = signal(this.tabs[0]);
  protected readonly volumeFlow = signal(0);
  protected readonly ready = signal(false);
  protected readonly failure = signal(false);
  protected readonly pending = signal(false);
  protected readonly report = signal<Report | null>(null);
  protected readonly error = signal<InputError>('');
  protected readonly json = signal('');
  protected readonly importError = signal<InputError>('');
  protected readonly fluidProperties = signal<FluidProperties | null>(null);
  private readonly fields = viewChildren(NumberField);

  protected readonly kind = computed(() => this.config().borehole_type as Kind);
  protected readonly units = computed(() => systems[this.system()]);
  protected readonly flowDisplay = computed(() => flowUnits[this.flowUnit()]);
  protected readonly volumetric = computed(() => this.flowUnit() in volumeUnits);
  protected readonly jsonTokens = computed(() => tokenizeJson(this.json()));
  protected readonly uTube = computed(() => {
    const c = this.config();
    return 'single_u_tube' in c ? c.single_u_tube : 'double_u_tube' in c ? c.double_u_tube : null;
  });
  protected readonly double = computed(() => {
    const c = this.config();
    return 'double_u_tube' in c ? c.double_u_tube : null;
  });
  protected readonly coaxial = computed(() => {
    const c = this.config();
    return 'coaxial' in c ? c.coaxial : null;
  });

  // Bounds are in metres, matching the Python geometry checks. U-tube legs may touch.
  protected readonly boreholeLimits = computed<Limits>(() => {
    const p = this.uTube();
    if (p) return p.shank_space > 0 && p.pipe_outer_diameter > 0
      ? { above: 0, min: 2 * p.shank_space + p.pipe_outer_diameter } : { above: 0 };
    return { above: Math.max(0, this.coaxial()?.outer_pipe_outer_diameter ?? 0) };
  });

  protected readonly pipeLimits = computed<Limits>(() => {
    const spacing = this.uTube()?.shank_space ?? 0;
    if (!(spacing > 0)) return { above: 0 };
    const clearance = this.config().borehole_diameter - 2 * spacing;
    if (clearance <= 0) return { unavailable: 'Reduce shank spacing or increase the borehole diameter.' };
    const separation = spacing * (this.double() ? Math.SQRT2 : 2);
    return { above: 0, max: Math.min(clearance, separation) };
  });

  protected readonly spacingLimits = computed<Limits>(() => {
    const od = this.uTube()?.pipe_outer_diameter ?? 0;
    if (!(od > 0)) return { above: 0 };
    const min = od / (this.double() ? Math.SQRT2 : 2);
    const max = (this.config().borehole_diameter - od) / 2;
    return { above: 0, min, max: max >= min ? max : undefined };
  });

  protected readonly coaxialLimits = computed(() => {
    const p = this.coaxial();
    const inner = p?.inner_pipe_outer_diameter ?? 0;
    const outer = p?.outer_pipe_outer_diameter ?? 0;
    const ratio = p?.outer_pipe_dimension_ratio ?? 0;
    const fraction = ratio > 2 ? 1 - 2 / ratio : 0;
    const borehole = this.config().borehole_diameter;
    const limits: Record<'inner' | 'outer' | 'ratio', Limits> = {
      inner: { above: 0, below: outer > 0 && fraction > 0 ? outer * fraction : undefined },
      outer: { above: fraction > 0 && inner > 0 ? inner / fraction : 0, below: borehole > 0 ? borehole : undefined },
      ratio: { above: inner > 0 && outer > inner ? 2 / (1 - inner / outer) : 2 },
    };
    return limits;
  });

  private readonly worker = new Worker(new URL('worker.js', document.baseURI), { type: 'module' });
  private metricVolume: FlowUnit = 'L/min';
  private parallelBoundary = examples.double_u_tube.boundary_condition;
  private revision = 0;
  private timer?: number;
  private editor?: HTMLDialogElement;

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      window.clearTimeout(this.timer);
      this.worker.terminate();
    });
    this.worker.onerror = () => this.failure.set(true);
    this.worker.onmessage = ({ data }) => this.receive(data);
  }

  private receive(data: any) {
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
      this.config.set(structuredClone(result.configuration));
      this.parallelBoundary = result.configuration.boundary_condition;
      this.editor.close();
      this.editor = undefined;
      if (!result.report) {
        // Accept the configuration and let the form report the operating point after it renders.
        const range = result.temperatureRange;
        this.temperatureLimits.set(range ? { min: range[0], max: range[1] } : {});
        this.schedule();
        return;
      }
    }
    const range = result.temperatureRange ?? result.error?.temperatureRange;
    if (range) this.temperatureLimits.set({ min: range[0], max: range[1] });
    this.fluidProperties.set(result.fluidProperties ?? null);
    if (data.propertiesOnly) return;
    this.error.set(result.error || '');
    this.volumeFlow.set(result.volumeFlow ?? 0);
    this.report.set(result.report ?? null);
  }

  protected switchSystem(system: System) {
    const current = this.system();
    if (system === current) return;
    const volumetric = this.volumetric();
    if (current === 'SI' && volumetric) this.metricVolume = this.flowUnit();
    this.flowUnit.set(volumetric
      ? (system === 'IP' ? 'US gpm' : this.metricVolume)
      : (system === 'IP' ? 'lbm/s' : 'kg/s'));
    this.system.set(system);
  }

  // Edits replace the configuration object, so computed limits and the drawing see every change.
  protected setConfig<K extends keyof Config>(key: K, value: Config[K] | null) {
    this.config.update(c => ({ ...c, [key]: value }) as Config);
    if (key === 'fluid_concentration') this.temperatureLimits.set({});
    this.schedule();
  }

  protected changeConnection(flow: FlowConfiguration) {
    const c = this.config();
    if (!('double_u_tube' in c)) return;
    if (!isSeries(c)) this.parallelBoundary = c.boundary_condition;
    this.config.set({
      ...c,
      boundary_condition: flow === 'SERIES' ? 'uniform_borehole_wall_temp' : this.parallelBoundary,
      double_u_tube: { ...c.double_u_tube, flow_configuration: flow },
    });
    this.schedule();
  }

  // Pipe dimensions and inlet arrangement can be edited independently of the boundary condition.
  protected setUTube<K extends keyof UTube>(key: K, value: UTube[K] | null) {
    this.setPipe(key, value);
  }

  protected setCoaxial<K extends keyof Coaxial>(key: K, value: Coaxial[K] | null) {
    this.setPipe(key, value);
  }

  // Pipe fields sit in the group named by borehole_type, which load_config keeps in step.
  private setPipe(key: string, value: unknown) {
    this.config.update(c => {
      const group = c.borehole_type as Kind;
      return { ...c, [group]: { ...(c as unknown as Record<Kind, object>)[group], [key]: value } } as Config;
    });
    this.schedule();
  }

  protected changeFluid(name: string) {
    this.config.update(c => ({ ...c, fluid_type: name, ...(name === 'water' ? { fluid_concentration: 0 } : {}) }));
    this.temperatureLimits.set({});
    this.schedule();
  }

  protected errorMessage(error: InputError) {
    if (typeof error === 'string') return error;
    if ('field' in error) return error.field.label() + ' — ' + error.field.issue();
    const unit = this.units().temperature;
    const [min, max] = error.temperatureRange.map(t => unit.display(t));
    return `Mean fluid temperature must be between ${min} and ${max} ${unit.label}.`;
  }

  protected reset(kind: Kind) {
    this.config.set(structuredClone(examples[kind]));
    this.temperatureLimits.set({});
    this.temperature.set(20);
    this.flow.set(0.5);
    this.flowUnit.set(this.system() === 'SI' ? 'kg/s' : 'lbm/s');
    this.schedule();
  }

  protected canUseFlowUnit(unit: string) {
    return this.volumetric() === (unit in volumeUnits) || this.flow() === null || this.fluidProperties() !== null;
  }

  protected changeFlowUnit(unit: FlowUnit) {
    const flow = this.flow();
    if (this.volumetric() !== (unit in volumeUnits) && flow !== null) {
      const density = this.fluidProperties()?.density;
      if (density === undefined) return;
      this.flow.set(this.volumetric() ? flow * density : flow / density);
    }
    this.flowUnit.set(unit);
  }

  protected schedule() {
    window.clearTimeout(this.timer);
    this.revision++;
    this.pending.set(true);
    this.error.set('');
    this.timer = window.setTimeout(() => this.calculate(), 300);
  }

  protected calculate(editor?: HTMLDialogElement) {
    window.clearTimeout(this.timer);
    this.editor = editor;
    const id = ++this.revision;
    if (!this.ready()) return;
    const config = this.config();
    const temperature = this.temperature();
    const flow = this.flow();
    const invalid = this.fields().find(field => field.issue());
    if (!editor && invalid) {
      this.pending.set(false);
      this.report.set(null);
      this.fluidProperties.set(null);
      const { min, max } = this.temperatureLimits();
      if (invalid.label() === 'Temperature' && invalid.value() !== null && min !== undefined && max !== undefined) {
        this.error.set({ temperatureRange: [min, max] });
      } else {
        this.error.set({ field: invalid });
      }
      // Flow conversions depend on the fluid and temperature, independent of geometry.
      if (temperature !== null && config.fluid_concentration !== null) {
        this.pending.set(true);
        this.worker.postMessage({
          id, temperature, fluidType: config.fluid_type, concentration: config.fluid_concentration,
        });
      }
      return;
    }
    // Imports reach Python without an operating point, so a valid configuration is still accepted.
    if (!editor && (temperature === null || flow === null)) {
      this.pending.set(false);
      this.report.set(null);
      this.error.set('Enter both temperature and flow rate.');
      return;
    }
    this.pending.set(true);
    const source = editor ? this.json() : JSON.stringify(config);
    // Pyodide converts undefined, but not null, to None.
    this.worker.postMessage({
      id, source, temperature: temperature ?? undefined, flow: flow ?? undefined, volumetric: this.volumetric(),
    });
  }

  protected edit(dialog: HTMLDialogElement) {
    this.importError.set('');
    this.json.set(JSON.stringify(this.config(), null, 2));
    dialog.showModal();
  }

  protected cancelImport() {
    if (this.editor) this.calculate();
  }

  protected async readFile(input: HTMLInputElement) {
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

  protected download(name: string, content: string) {
    const a = document.createElement('a');
    a.download = name + '.json';
    a.href = URL.createObjectURL(new Blob([content + '\n'], { type: 'application/json' }));
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  protected exportReport() {
    this.download('bhresist-report', JSON.stringify(this.report(), null, 2));
  }

  protected details(r: Report) {
    return { ...r.network, ...r.per_leg, ...r.coaxial };
  }
}

bootstrapApplication(App, { providers: [provideBrowserGlobalErrorListeners()] }).catch(console.error);
