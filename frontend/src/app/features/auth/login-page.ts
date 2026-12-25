import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { Router } from '@angular/router';

import { AuthService } from '../../core/auth/auth.service';
import { APP_SETTINGS } from '../../core/config/app-settings';
import { extractApiErrorMessage } from '../../core/services/api-error.util';
import { BrandMark } from '../../shared/brand-mark/brand-mark';
import { FeedbackBanner } from '../../shared/feedback-banner/feedback-banner';
import { nonBlankValidator } from '../../shared/job-validators';

@Component({
  selector: 'app-login-page',
  imports: [
    ReactiveFormsModule,
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatInputModule,
    MatProgressBarModule,
    BrandMark,
    FeedbackBanner,
  ],
  templateUrl: './login-page.html',
  styleUrl: './login-page.scss',
})
export class LoginPage implements OnInit {
  private readonly fb = inject(FormBuilder);
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

  protected readonly appDisplayName = APP_SETTINGS.displayName;
  protected readonly checkingStatus = signal(true);
  protected readonly submitting = signal(false);
  protected readonly showPassword = signal(false);
  protected readonly errorMessage = signal<string | null>(null);

  protected readonly form = this.fb.nonNullable.group({
    username: ['', [nonBlankValidator()]],
    password: ['', [Validators.required]],
  });

  ngOnInit(): void {
    this.auth.ensureStatusLoaded().subscribe((status) => {
      if (!status.auth_enabled || status.authenticated) {
        void this.router.navigate(['/dashboard']);
        return;
      }
      this.checkingStatus.set(false);
    });
  }

  protected togglePasswordVisibility(): void {
    this.showPassword.update((visible) => !visible);
  }

  protected submit(): void {
    if (this.form.invalid || this.submitting()) {
      this.form.markAllAsTouched();
      return;
    }

    this.submitting.set(true);
    this.errorMessage.set(null);

    const { username, password } = this.form.getRawValue();
    this.auth.login(username.trim(), password).subscribe({
      next: () => {
        this.submitting.set(false);
        void this.router.navigate(['/dashboard']);
      },
      error: (err: unknown) => {
        this.submitting.set(false);
        if (err instanceof HttpErrorResponse && err.status === 401) {
          this.errorMessage.set('Invalid username or password.');
          return;
        }
        this.errorMessage.set(extractApiErrorMessage(err));
      },
    });
  }
}
