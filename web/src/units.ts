// All form state and reports stay in BHResist units. Only the view uses these scales.
export class Unit {
  constructor(readonly label: string, readonly scale = 1, readonly offset = 0) {}

  display(value: number | null) {
    return value === null ? null : Number((value * this.scale + this.offset).toPrecision(9));
  }

  toModel(value: number | null) {
    return value === null ? null : (value - this.offset) / this.scale;
  }
}

const metresPerFoot = 0.3048;
const kgPerPound = 0.45359237;
const joulesPerBtu = 1055.05585262; // International Table Btu
const conductivity = 3600 * metresPerFoot / (1.8 * joulesPerBtu);

export const massUnits = {
  'kg/s': new Unit('kg/s'),
  'lbm/s': new Unit('lbm/s', 1 / kgPerPound),
};
export const volumeUnits = {
  'L/min': new Unit('L/min', 60000),
  'L/s': new Unit('L/s', 1000),
  'm³/s': new Unit('m³/s'),
  'US gpm': new Unit('US gpm', 60 / 0.003785411784),
};
export const flowUnits = { ...massUnits, ...volumeUnits };
export type FlowUnit = keyof typeof flowUnits;

export const flowSteps: Record<FlowUnit, number> = {
  'kg/s': 0.05, 'lbm/s': 0.1, 'L/min': 1, 'L/s': 0.05, 'm³/s': 0.00005, 'US gpm': 0.5,
};

export const systems = {
  SI: {
    temperature: new Unit('°C'),
    diameter: new Unit('mm', 1000),
    length: new Unit('m'),
    conductivity: new Unit('W/(m·K)'),
    density: new Unit('kg/m³'),
    dynamicViscosity: new Unit('mPa·s', 1000),
    specificHeat: new Unit('J/(kg·K)'),
    resistance: new Unit('m·K/W'),
    pressure: new Unit('kPa'),
    mass: massUnits['kg/s'],
    volume: volumeUnits['L/min'],
    flowOptions: ['kg/s', ...Object.keys(volumeUnits)],
  },
  IP: {
    temperature: new Unit('°F', 1.8, 32),
    diameter: new Unit('in', 12 / metresPerFoot),
    length: new Unit('ft', 1 / metresPerFoot),
    conductivity: new Unit('Btu/(h·ft·°F)', conductivity),
    density: new Unit('lbm/ft³', metresPerFoot ** 3 / kgPerPound),
    dynamicViscosity: new Unit('lbm/(ft·h)', 3600 * metresPerFoot / kgPerPound),
    specificHeat: new Unit('Btu/(lbm·°F)', kgPerPound / (1.8 * joulesPerBtu)),
    resistance: new Unit('h·ft·°F/Btu', 1 / conductivity),
    // As in PipeDiagrams.ipynb, use a standard water column for every fluid.
    pressure: new Unit('ft H₂O', 1 / (9.80665 * metresPerFoot)),
    mass: massUnits['lbm/s'],
    volume: volumeUnits['US gpm'],
    flowOptions: ['lbm/s', 'US gpm'],
  },
};
