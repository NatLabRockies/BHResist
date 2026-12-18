import { Component, computed, input, model, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Icon } from './icons';
import { Unit } from './units';

export interface Limits {
  unavailable?: string;
  min?: number;
  max?: number;
  above?: number;
  below?: number;
}

// Match the relative tolerance on pipe clearances used by bhr.geometry.
function touches(a: number, b: number) {
  return Math.abs(a - b) <= 1e-12 * Math.max(Math.abs(a), Math.abs(b));
}

// Use a text editor so browsers cannot change a focused value on wheel or drag.
@Component({
  selector: 'bhr-number',
  imports: [FormsModule, Icon],
  host: { '[class.with-presets]': 'presets().length > 0' },
  template: `
    @if (presets().length) {
      <label>{{ presetLabel() }}
        <select [ngModel]="draft() === null ? selected() : ''" (ngModelChange)="choose($event, editor)"
                [disabled]="disabled()">
          <option value="">Custom</option>
          @for (option of presets(); track option.label) {
            <option [value]="option.label" [disabled]="!!validate(option.value)">
              {{ option.label }}
            </option>
          }
        </select>
      </label>
    }
    <div>
      <label [for]="id()">{{ label() }}</label>
      <div class="control" [class.invalid]="issue()">
        <input #editor type="text" inputmode="decimal" role="spinbutton" required autocomplete="off"
               [id]="id()" [disabled]="disabled()" [value]="draft() ?? displayed() ?? ''"
               [attr.aria-valuenow]="displayed()"
               [attr.aria-valuetext]="displayed() === null ? null : (displayed() + ' ' + unit().label).trim()"
               [attr.aria-valuemin]="unit().display(limits().min ?? null)"
               [attr.aria-valuemax]="unit().display(limits().max ?? null)"
               [attr.aria-invalid]="!!issue()" [attr.aria-describedby]="issue() ? id() + '-error' : null"
               (input)="edit(editor.value)" (blur)="draft.set(null)"
               (keydown.arrowup)="stepBy(1, $event)" (keydown.arrowdown)="stepBy(-1, $event)">
        <ng-content><span>{{ unit().label }}</span></ng-content>
        <div class="arrows">
          @for (direction of [1, -1]; track direction) {
            <button type="button" tabindex="-1" [disabled]="next(direction) === null"
                    [attr.aria-label]="(direction === 1 ? 'Increase ' : 'Decrease ') + label()"
                    [title]="(direction === 1 ? 'Increase by ' : 'Decrease by ') + step() + ' ' + unit().label"
                    (click)="stepBy(direction)">
              <bhr-icon name="down"/>
            </button>
          }
        </div>
      </div>
      @if (issue()) { <div class="field-error" [id]="id() + '-error'">{{ issue() }}</div> }
    </div>
  `,
})
export class NumberField {
  readonly label = input.required<string>();
  readonly value = model.required<number | null>();
  readonly unit = input(new Unit(''));
  readonly step = input(1);
  readonly limits = input<Limits>({ above: 0 });
  readonly disabled = input(false);
  readonly presets = input<{ label: string; value: number }[]>([]);
  readonly presetLabel = input('');
  protected readonly selected = computed(() => {
    const n = this.value();
    return n === null ? '' : this.presets().find(option => touches(n, option.value))?.label ?? '';
  });
  protected readonly id = computed(() => this.label().toLowerCase().replaceAll(' ', '-'));
  protected readonly displayed = computed(() => this.unit().display(this.value()));
  readonly issue = computed(() => this.disabled() ? '' : this.validate(this.value()));
  // Text being typed, kept as entered until the field loses focus.
  protected readonly draft = signal<string | null>(null);

  protected choose(label: string, editor: HTMLInputElement) {
    if (!label) {
      this.draft.set(editor.value);
      editor.focus();
      editor.select();
      return;
    }
    const option = this.presets().find(item => item.label === label);
    if (option && !this.validate(option.value)) this.value.set(option.value);
  }

  protected edit(text: string) {
    this.draft.set(text);
    const valid = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(text.trim());
    const typed = Number(text);
    // Messages show limits rounded for display, so typing one selects the exact limit.
    const { min, max } = this.limits();
    const limit = [min, max].find(bound => bound !== undefined && this.unit().display(bound) === typed);
    const n = valid ? limit ?? this.unit().toModel(typed) : null;
    this.value.set(n !== null && Number.isFinite(n) ? this.snap(n) : null);
  }

  // Values accepted as touching a limit become that limit, since Python checks fluid limits strictly.
  private snap(n: number) {
    const { min, max } = this.limits();
    return [min, max].find(bound => bound !== undefined && touches(n, bound)) ?? n;
  }

  protected validate(n: number | null): string {
    if (n === null || !Number.isFinite(n)) return 'Enter a finite number.';
    const { min, max, above, below, unavailable } = this.limits();
    if (unavailable) return unavailable;
    const format = (x: number) => (this.unit().display(x) + ' ' + this.unit().label).trim();
    if (above === 0 && n <= 0) return 'Enter a positive value.';
    if (above !== undefined && n <= above) return 'Enter more than ' + format(above) + '.';
    if (below !== undefined && (n >= below || touches(n, below))) return 'Enter less than ' + format(below) + '.';
    if (min !== undefined && n < min && !touches(n, min)) return 'Minimum ' + format(min) + '.';
    if (max !== undefined && n > max && !touches(n, max)) return 'Maximum ' + format(max) + '.';
    return '';
  }

  protected next(direction: number): number | null {
    const current = this.value();
    if (this.disabled() || current === null) return null;
    // Add the step to the actual value, without snapping typed values to a grid.
    const delta = direction * this.step() / this.unit().scale;
    const candidate = touches(current, -delta) ? 0 : this.snap(Number((current + delta).toPrecision(14)));
    return candidate === current || this.validate(candidate) ? null : candidate;
  }

  protected stepBy(direction: number, event?: Event) {
    event?.preventDefault();
    const next = this.next(direction);
    if (next === null) return;
    this.draft.set(null);
    this.value.set(next);
  }
}
