import { Component, input } from '@angular/core';

@Component({
  selector: 'app-brand-mark',
  template: `
    <svg
      class="brand-mark-svg"
      [attr.width]="size()"
      [attr.height]="size()"
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="8" fill="var(--app-primary)" />
      <path
        d="M10 6.5h12a2 2 0 0 1 2 2v16.4a.6.6 0 0 1-.94.5L16 20.6l-7.06 4.8a.6.6 0 0 1-.94-.5V8.5a2 2 0 0 1 2-2Z"
        fill="#ffffff"
      />
      <path
        d="M12.3 13.7l2.5 2.5 4.9-5"
        stroke="var(--app-primary)"
        stroke-width="2.4"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>
  `,
  styles: `
    :host {
      display: inline-flex;
      flex-shrink: 0;
    }

    .brand-mark-svg {
      display: block;
    }
  `,
})
export class BrandMark {
  readonly size = input(24);
}
