import { Config, isSeries, Report } from './model';

// The breakdown and Model details share the same coaxial branch definitions.
const explanations: Record<string, string> = {
  annulus_outer_convection:
    'Convection between the annular fluid and the inner surface of the outer pipe. ' +
    'Here c means convection, a means annulus, and o means the outer boundary.',
  annulus_inner_convection:
    'Convection between the annular fluid and the outside of the inner pipe. ' +
    'Here c means convection, a means annulus, and i means the inner boundary.',
  inner_fluid_convection:
    'Convection between the fluid inside the inner pipe and its inner wall. Here c means convection and i means inner pipe.',
  inner_pipe_conduction:
    'Conduction through the inner pipe wall separating the two streams. Here p means pipe and i means inner.',
  outer_pipe_conduction:
    'Conduction through the outer pipe wall between the annulus and the grout. Here p means pipe and a identifies the pipe enclosing the annulus.',
  annulus_convection_sum:
    'The sum of convection resistances at the inner and outer boundaries of the annulus. Only the outer term contributes to local resistance.',
  outer_fluid_pipe:
    'Convection at the outer boundary of the annulus plus conduction through the outer pipe wall. Adding grout resistance gives the local resistance.',
  series:
    'The sum of the internal resistance between the two streams and the local resistance from the annulus to the borehole wall.',
  direct_coupling:
    'Equivalent thermal resistance directly coupling the two U-tube legs in the delta network. ' +
    'This mathematical representation can produce negative or infinite values while the total internal resistance (Rₐ) remains positive.',
  leg_to_wall:
    'Resistance from one U-tube leg to the borehole wall. The two identical branches act in parallel, so each has twice the local borehole resistance.',
  convection:
    'Convective resistance between the fluid and the inside wall of one U-tube leg.',
  pipe_conduction:
    'Resistance to heat conduction through the pipe wall of one U-tube leg.',
  fluid_pipe:
    'Resistance from the fluid to the outside of one pipe. It combines fluid convection and pipe wall conduction for a single leg.',
};

export function breakdownHelp(key: keyof Report['contributions'], report: Report): string {
  const legs = 'double_u_tube' in report.configuration ? 4 : 2;
  switch (key) {
    case 'convection':
    case 'pipe_conduction':
      if (report.coaxial) {
        return key === 'convection' ? explanations.annulus_outer_convection : explanations.outer_pipe_conduction;
      }
      if (isSeries(report.configuration)) {
        return explanations[key] + ' Each leg carries the full flow. Its resistance divided by four gives the equivalent contribution to local borehole resistance.';
      }
      return explanations[key] + ` The ${legs} legs act in parallel, so the borehole contribution is the per-leg value divided by ${legs}.`;
    case 'grout':
      return report.coaxial
        ? 'Resistance to heat conduction through the grout between the outer pipe and the borehole wall.'
        : 'The portion of local borehole resistance that remains after subtracting the fluid convection and pipe conduction contributions.';
    case 'axial_correction':
      if (report.coaxial) {
        return 'Accounts for changes in fluid temperature along the borehole and heat exchange between the inner pipe and the annulus.';
      }
      if (isSeries(report.configuration)) {
        return 'Accounts for temperature changes along the four legs and heat exchange between the two U-tubes connected in series. The calculation uses both internal resistances.';
      }
      return 'The difference between effective and local resistance accounts for changes in fluid temperature along the borehole and thermal short-circuiting between the downward and upward flows in the U-tube legs.';
  }
}

export function internalArrangement(key: string, config: Config) {
  if (!('double_u_tube' in config)) return null;
  const diagonal = config.double_u_tube.pipe_inlet_arrangement === 'DIAGONAL';
  if (key === 'internal') return diagonal ? 'diagonal' : 'adjacent';
  if (key === 'other_arrangement_internal') return diagonal ? 'adjacent' : 'diagonal';
  return null;
}

export function resistanceHelp(key: string, report: Report): string {
  const config = report.configuration;
  if (key === 'flow_parameter') {
    if (isSeries(config)) {
      return 'Borehole length divided by the product of total mass flow rate and fluid specific heat. Each U-tube carries the full flow.';
    }
    return 'Borehole length divided by the product of circuit mass flow rate and fluid specific heat.' +
      ('double_u_tube' in config ? ' Each parallel U-tube carries half the total flow.' : '');
  }
  const arrangement = internalArrangement(key, config);
  if (arrangement) {
    const symbol = `The superscript ${arrangement[0]} means ${arrangement} inlets.`;
    return key === 'other_arrangement_internal'
      ? `The series model also uses the internal resistance for the other inlet arrangement to account for heat exchange between U-tubes. ${symbol}`
      : `Resistance to heat exchange between downward and upward flows. ${symbol}`;
  }
  if (key === 'internal') {
    if (report.coaxial) {
      return 'Resistance between the inner pipe fluid and the annular fluid. The two streams are numbered 1 and 2, so their coupling resistance equals the internal resistance.';
    }
    return 'Total resistance to heat exchange between the downward and upward flows in the two U-tube legs.';
  }
  return explanations[key];
}
