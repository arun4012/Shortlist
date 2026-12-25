import { Component, input, output } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';

export type FeedbackVariant = 'error' | 'success' | 'info' | 'warning';

@Component({
  selector: 'app-feedback-banner',
  imports: [MatButtonModule],
  template: `
    <div
      class="banner"
      [class]="'banner banner-' + variant()"
      [attr.role]="variant() === 'error' ? 'alert' : variant() === 'info' ? 'note' : 'status'"
      [attr.aria-live]="variant() === 'error' ? 'assertive' : variant() === 'info' ? null : 'polite'"
    >
      <div class="banner-body">
        <span class="banner-text">{{ message() }}</span>
        @if (showRetry() || dismissible()) {
          <div class="banner-actions">
            @if (showRetry()) {
              <button mat-stroked-button type="button" (click)="retry.emit()">
                {{ retryLabel() }}
              </button>
            }
            @if (dismissible()) {
              <button mat-button type="button" (click)="dismiss.emit()">
                Dismiss
              </button>
            }
          </div>
        }
      </div>
    </div>
  `,
  styles: `
    .banner {
      margin-bottom: 1rem;
      padding: 0.7rem 1rem;
      border-radius: 8px;
      border: 1px solid var(--app-border);
      font-size: 0.875rem;
      line-height: 1.45;
      overflow-wrap: anywhere;
    }

    .banner-body {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 0.75rem;
      flex-wrap: wrap;
    }

    .banner-text {
      flex: 1;
      min-width: 0;
    }

    .banner-actions {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      flex-shrink: 0;
    }

    .banner-error {
      border-color: var(--app-danger-border);
      background-color: var(--app-danger-soft);
      color: var(--app-danger);
    }

    .banner-success {
      border-color: var(--app-success-border);
      background-color: var(--app-success-bg);
      color: var(--app-success);
    }

    .banner-info {
      border-color: var(--app-info-border);
      background-color: var(--app-info-bg);
      color: var(--app-info);
    }

    .banner-warning {
      border-color: var(--app-warning-border);
      background-color: var(--app-warning-bg);
      color: var(--app-warning);
    }
  `,
})
export class FeedbackBanner {
  readonly variant = input<FeedbackVariant>('error');
  readonly message = input.required<string>();
  readonly showRetry = input(false);
  readonly retryLabel = input('Retry');
  readonly dismissible = input(false);

  readonly retry = output<void>();
  readonly dismiss = output<void>();
}
