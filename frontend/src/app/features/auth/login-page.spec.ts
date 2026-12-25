import { HttpErrorResponse } from '@angular/common/http';
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router } from '@angular/router';
import { of, throwError } from 'rxjs';
import { vi } from 'vitest';

import { AuthService } from '../../core/auth/auth.service';
import { LoginPage } from './login-page';

describe('LoginPage', () => {
  function setup(loginResult: ReturnType<AuthService['login']>) {
    const authMock = {
      authEnabled: signal(true),
      authenticated: signal(false),
      username: signal<string | null>(null),
      ensureStatusLoaded: vi.fn(() =>
        of({ auth_enabled: true, authenticated: false, username: null }),
      ),
      login: vi.fn(() => loginResult),
    };

    TestBed.configureTestingModule({
      imports: [LoginPage],
      providers: [
        provideRouter([{ path: 'dashboard', children: [] }]),
        { provide: AuthService, useValue: authMock },
      ],
    });
    const fixture = TestBed.createComponent(LoginPage);
    fixture.detectChanges();
    const router = TestBed.inject(Router);
    return { fixture, authMock, router };
  }

  it('submits valid credentials and navigates to /dashboard', () => {
    const { fixture, authMock, router } = setup(
      of({ access_token: 'tok', token_type: 'bearer', expires_in: 3600, username: 'admin' }),
    );
    const navSpy = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    const el = fixture.nativeElement as HTMLElement;

    const userInput = el.querySelector('[data-testid="login-username"]') as HTMLInputElement;
    const passInput = el.querySelector('[data-testid="login-password"]') as HTMLInputElement;
    userInput.value = 'admin';
    userInput.dispatchEvent(new Event('input'));
    passInput.value = 'secret';
    passInput.dispatchEvent(new Event('input'));
    fixture.detectChanges();

    (el.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(authMock.login).toHaveBeenCalledWith('admin', 'secret');
    expect(navSpy).toHaveBeenCalledWith(['/dashboard']);
  });

  it('shows clear error banner on 401 invalid credentials', () => {
    const { fixture } = setup(
      throwError(() => new HttpErrorResponse({ status: 401, statusText: 'Unauthorized' })),
    );
    const el = fixture.nativeElement as HTMLElement;

    const userInput = el.querySelector('[data-testid="login-username"]') as HTMLInputElement;
    const passInput = el.querySelector('[data-testid="login-password"]') as HTMLInputElement;
    userInput.value = 'admin';
    userInput.dispatchEvent(new Event('input'));
    passInput.value = 'wrong';
    passInput.dispatchEvent(new Event('input'));
    fixture.detectChanges();

    (el.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(el.querySelector('[role="alert"]')?.textContent?.trim()).toBe(
      'Invalid username or password.',
    );
  });

  it('blocks whitespace-only username and toggles password visibility', () => {
    const { fixture, authMock } = setup(
      of({ access_token: 'tok', token_type: 'bearer', expires_in: 3600, username: 'admin' }),
    );
    const el = fixture.nativeElement as HTMLElement;
    const userInput = el.querySelector('[data-testid="login-username"]') as HTMLInputElement;
    const passInput = el.querySelector('[data-testid="login-password"]') as HTMLInputElement;
    const toggleBtn = el.querySelector('.pw-toggle') as HTMLButtonElement;

    expect(passInput.type).toBe('password');
    toggleBtn.click();
    fixture.detectChanges();
    expect(passInput.type).toBe('text');

    userInput.value = '   ';
    userInput.dispatchEvent(new Event('input'));
    passInput.value = '';
    passInput.dispatchEvent(new Event('input'));
    fixture.detectChanges();

    (el.querySelector('form') as HTMLFormElement).dispatchEvent(new Event('submit'));
    fixture.detectChanges();

    expect(authMock.login).not.toHaveBeenCalled();
    expect(el.textContent).toContain('Enter your username.');
    expect(el.textContent).toContain('Enter your password.');
  });
});
