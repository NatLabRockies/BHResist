import { Component, input } from '@angular/core';

@Component({
  selector: 'bhr-tooltip',
  template: `
    <span class="tooltip" (pointerleave)="$event.pointerType === 'mouse' && (tip.hidden = true)"
          (document:keydown.escape)="tip.hidden = true">
      <button type="button" [attr.aria-describedby]="tipId()"
              (pointerenter)="$event.pointerType === 'mouse' && show(tip)"
              (focus)="show(tip)" (blur)="tip.hidden = true"
              (click)="show(tip)">
        <ng-content/>
        <svg width="16" height="16" viewBox="0 0 20 20" fill="none" stroke="currentColor"
             stroke-width="1.6" aria-hidden="true">
          <circle cx="10" cy="10" r="8"/><path d="M10 9v5M10 5.5v1.8"/>
        </svg>
      </button>
      <span #tip [id]="tipId()" role="tooltip" hidden><ng-content select="[explanation]"/></span>
    </span>
  `,
})
export class Tooltip {
  tipId = input.required<string>();

  show(tip: HTMLElement) {
    tip.hidden = false;
    const trigger = tip.parentElement!.getBoundingClientRect();
    const spaceBelow = window.innerHeight - trigger.bottom;
    tip.classList.toggle('below', trigger.top < tip.offsetHeight && spaceBelow > trigger.top);
  }
}
