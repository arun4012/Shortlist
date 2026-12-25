import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { Observable, catchError, map, of, tap } from 'rxjs';

import { APP_SETTINGS } from '../config/app-settings';

const TOKEN_STORAGE_KEY = 'careeros_auth_token';

export interface AuthStatusResponse {
  auth_enabled: boolean;
  authenticated: boolean;
  username: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  username: string;
}

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly apiBaseUrl = APP_SETTINGS.apiBaseUrl;

  readonly authEnabled = signal(false);
  readonly authenticated = signal(false);
  readonly username = signal<string | null>(null);
  readonly statusLoaded = signal(false);

  getToken(): string | null {
    try {
      return localStorage.getItem(TOKEN_STORAGE_KEY);
    } catch {
      return null;
    }
  }

  clearToken(): void {
    try {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    } catch {
      // Ignore storage access errors in restricted browser contexts.
    }
    this.authenticated.set(false);
    this.username.set(null);
  }

  ensureStatusLoaded(): Observable<AuthStatusResponse> {
    if (this.statusLoaded()) {
      return of({
        auth_enabled: this.authEnabled(),
        authenticated: this.authenticated(),
        username: this.username(),
      });
    }
    return this.refreshStatus();
  }

  refreshStatus(): Observable<AuthStatusResponse> {
    return this.http.get<AuthStatusResponse>(`${this.apiBaseUrl}/auth/me`).pipe(
      tap((status) => {
        this.authEnabled.set(status.auth_enabled);
        this.authenticated.set(status.authenticated);
        this.username.set(status.username);
        this.statusLoaded.set(true);
        if (status.auth_enabled && !status.authenticated) {
          this.clearToken();
        }
      }),
      catchError(() => {
        // Keep local UX unblocked if backend is temporarily unreachable so pages display retry UI.
        this.statusLoaded.set(true);
        return of({
          auth_enabled: false,
          authenticated: true,
          username: null,
        });
      }),
    );
  }

  login(username: string, password: string): Observable<LoginResponse> {
    return this.http
      .post<LoginResponse>(`${this.apiBaseUrl}/auth/login`, { username, password })
      .pipe(
        tap((response) => {
          try {
            localStorage.setItem(TOKEN_STORAGE_KEY, response.access_token);
          } catch {
            // Ignore storage write errors.
          }
          this.authEnabled.set(true);
          this.authenticated.set(true);
          this.username.set(response.username);
          this.statusLoaded.set(true);
        }),
      );
  }

  logout(): Observable<void> {
    this.clearToken();
    return of(void 0).pipe(map(() => undefined));
  }
}
