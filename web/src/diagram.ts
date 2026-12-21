import { DecimalPipe } from '@angular/common';
import { Component, computed, input } from '@angular/core';
import { Config, isSeries } from './model';
import { Unit } from './units';

@Component({
  selector: 'bhr-diagram',
  imports: [DecimalPipe],
  template: `
    <svg viewBox="-154 -123 308 276" role="img" [attr.aria-label]="description()">
      <defs>
        <pattern [id]="prefix() + 'soil'" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(42)">
          <path d="M0 0V5" stroke="#8da1ae" stroke-width="1.6"/>
        </pattern>
        <pattern [id]="prefix() + 'grout'" width="13" height="11" patternUnits="userSpaceOnUse">
          <rect width="13" height="11" fill="#e0e8ea"/>
          <g fill="#afc0c5"><circle r="1" cx="3" cy="3"/><circle r=".85" cx="10" cy="9"/></g>
        </pattern>
      </defs>
      <circle r="112" [attr.fill]="'url(#' + prefix() + 'soil)'" stroke="#b5c4cc"/>
      <circle r="100" [attr.fill]="'url(#' + prefix() + 'grout)'" stroke="#4e6577" stroke-width="2"/>
      <path d="M-126 0H126M0-121V119" fill="none" stroke="#80959e" stroke-dasharray="8 3 2 3"/>
      @for (pipe of pipes(); track $index) {
        <g [attr.transform]="'translate(' + pipe.x + ' ' + pipe.y + ')'">
          <circle [attr.r]="pipe.r" fill="#273c4d"/>
          <circle [attr.r]="pipe.core" [attr.fill]="pipe.blue ? '#57b2f6' : '#ff9963'"/>
          <circle [attr.r]="pipe.core * .96" fill="none" stroke="#fff" stroke-opacity=".5"/>
          @if (series()) {
            <text text-anchor="middle" dominant-baseline="central" fill="#17283a" font-weight="700"
                  [attr.font-size]="pipe.core">{{ 'ABCD'[$index] }}</text>
          } @else if (pipe.symbol) {
            <g [attr.transform]="'scale(' + pipe.core / 20 + ')'" stroke="#fff" stroke-width="2.3">
              @if (pipe.blue) {
                <path d="M-5-5 5 5M-5 5 5-5" stroke-linecap="round"/>
              } @else { <circle r="3.5" fill="#fff"/> }
            </g>
          }
        </g>
      }
      <path d="M-100 63V139M100 63V139M-100 132H100" stroke="#738694" fill="none"/>
      <path d="M-100 132l8-3v6zM100 132l-8-3v6z" fill="#526879"/>
      <rect x="-45" y="120" width="90" height="24" rx="5" fill="white" stroke="#dce5e9"/>
      <text text-anchor="middle" y="137" font-size="14" font-weight="550" fill="#35485b">Ø {{ config().borehole_diameter * diameterUnit().scale | number:'1.0-3' }} {{ diameterUnit().label }}</text>
    </svg>
    @if (series()) {
      <div class="flow-path" aria-label="Series flow path">
        Inlet <b>A ↓</b> → <b>B ↑</b> → <b>C ↓</b> → <b>D ↑</b> Outlet
      </div>
    }
    <div class="legend">
      <span><i></i>{{ coaxial() ? 'Inner pipe' : series() ? 'Downflow' : 'Inlet' }}</span>
      <span><i></i>{{ coaxial() ? 'Annulus' : series() ? 'Upflow' : 'Outlet' }}</span>
      <span><i></i>Grout</span>
    </div>
  `,
})
export class Diagram {
  readonly config = input.required<Config>();
  readonly diameterUnit = input.required<Unit>();
  readonly prefix = input('inline');
  protected readonly coaxial = computed(() => 'coaxial' in this.config());
  protected readonly series = computed(() => isSeries(this.config()));
  protected readonly description = computed(() => {
    const c = this.config();
    if (!('double_u_tube' in c) || !this.series()) return 'Borehole cross section to scale';
    const layout = c.double_u_tube.pipe_inlet_arrangement === 'DIAGONAL' ? 'diagonal' : 'adjacent';
    return `Series double U-tube with ${layout} downward legs A and C. Flow goes down A, up B, across the top to C, down C and up D.`;
  });
  protected readonly pipes = computed(() => {
    const c = this.config();
    const scale = 200 / c.borehole_diameter;
    function pipe(od: number, ratio: number, x: number, y: number, blue: boolean) {
      const r = od * scale / 2;
      return { x, y, r, core: r * (1 - 2 / ratio), blue, symbol: !('coaxial' in c) };
    }
    if ('coaxial' in c) {
      const p = c.coaxial;
      return [
        pipe(p.outer_pipe_outer_diameter, p.outer_pipe_dimension_ratio, 0, 0, false),
        pipe(p.inner_pipe_outer_diameter, p.inner_pipe_dimension_ratio, 0, 0, true),
      ];
    }
    const double = 'double_u_tube' in c;
    const p = double ? c.double_u_tube : c.single_u_tube;
    const offset = p.shank_space * scale / (double && !this.series() ? Math.SQRT2 : 1);
    const leg = (x: number, y: number, inlet: boolean) =>
      pipe(p.pipe_outer_diameter, p.pipe_dimension_ratio, offset * x, offset * y, inlet);
    if (!double) return [leg(-1, 0, true), leg(1, 0, false)];
    const diagonal = c.double_u_tube.pipe_inlet_arrangement === 'DIAGONAL';
    if (this.series()) {
      // Follow the A → B → C → D flow path in docs/prog_usage.rst.
      return [
        leg(-1, 0, true),
        diagonal ? leg(0, 1, false) : leg(1, 0, false),
        diagonal ? leg(1, 0, true) : leg(0, 1, true),
        leg(0, -1, false),
      ];
    }
    return [leg(-1, -1, true), leg(1, -1, !diagonal), leg(1, 1, diagonal), leg(-1, 1, false)];
  });
}
