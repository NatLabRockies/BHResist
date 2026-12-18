import { ChangeDetectionStrategy, Component, input } from '@angular/core';

const paths = {
  book: 'M12 6C9 4 6 4 2 5v14q5-2 10 1 5-3 10-1V5q-6-1-10 1v14',
  upload: 'M12 16V3m-5 5 5-5 5 5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
  download: 'M12 3v13m-5-5 5 5 5-5M4 14v5a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5',
  reset: 'M3 5v6h6M3 11a9 9 0 1 1 2 7',
  sliders: 'M3 7h3m6 0h9M3 17h9m6 0h3M6 7a3 3 0 1 0 6 0 3 3 0 1 0-6 0M12 17a3 3 0 1 0 6 0 3 3 0 1 0-6 0',
  expand: 'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',
  close: 'm5 5 14 14M19 5 5 19',
  chart: 'M4 20V9m8 11V4m8 16v-7',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 3l-4 18',
  layers: 'm2 7 10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  down: 'm6 9 6 6 6-6',
};

@Component({
  selector: 'bhr-icon',
  changeDetection: ChangeDetectionStrategy.Eager,
  template: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"
    stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path [attr.d]="paths[name()]"/>
  </svg>`,
})
export class Icon {
  name = input.required<keyof typeof paths>();
  paths = paths;
}
