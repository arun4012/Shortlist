import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, Router, UrlTree } from '@angular/router';
import { firstValueFrom } from 'rxjs';
import { vi } from 'vitest';

import { APP_SETTINGS } from '../config/app-settings';
import { authGuard } from './auth.guard';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';

describe('AuthService, interceptor & guard', () => {
  let service: AuthService;
  let http: HttpClient;
  let httpMock: HttpTestingController;
  let router: Router;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        provideRouter([{ path: 'login', children: [] }]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    service = TestBed.inject(AuthService);
    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
  });

  afterEach(() => {
    httpMock.verify();
    localStorage.clear();
  });

  it('stores token on login and attaches Bearer header only to API requests', async () => {
    const loginPromise = firstValueFrom(service.login('owner', 'secret'));
    const loginReq = httpMock.expectOne(`${APP_SETTINGS.apiBaseUrl}/auth/login`);
    expect(loginReq.request.headers.has('Authorization')).toBe(false);
    loginReq.flush({
      access_token: 'tok-123',
      token_type: 'bearer',
      expires_in: 3600,
      username: 'owner',
    });
    await loginPromise;
    expect(service.authenticated()).toBe(true);
    expect(service.getToken()).toBe('tok-123');

    http.get(`${APP_SETTINGS.apiBaseUrl}/jobs`).subscribe();
    const apiReq = httpMock.expectOne(`${APP_SETTINGS.apiBaseUrl}/jobs`);
    expect(apiReq.request.headers.get('Authorization')).toBe('Bearer tok-123');
    apiReq.flush([]);

    http.get('https://example.com/public').subscribe();
    const extReq = httpMock.expectOne('https://example.com/public');
    expect(extReq.request.headers.has('Authorization')).toBe(false);
    extReq.flush({});
  });

  it('clears token and redirects to /login on 401 from protected API', () => {
    const navSpy = vi.spyOn(router, 'navigate').mockResolvedValue(true);
    localStorage.setItem('careeros_auth_token', 'expired-tok');

    http.get(`${APP_SETTINGS.apiBaseUrl}/jobs`).subscribe({ error: () => undefined });
    const req = httpMock.expectOne(`${APP_SETTINGS.apiBaseUrl}/jobs`);
    req.flush({ detail: 'Invalid token' }, { status: 401, statusText: 'Unauthorized' });

    expect(service.getToken()).toBeNull();
    expect(service.authenticated()).toBe(false);
    expect(navSpy).toHaveBeenCalledWith(['/login']);
  });

  it('authGuard redirects unauthenticated users when auth is enabled', async () => {
    const result$ = TestBed.runInInjectionContext(() =>
      authGuard({} as never, {} as never),
    );
    const guardPromise = firstValueFrom(result$ as ReturnType<AuthService['ensureStatusLoaded']> & never);
    const meReq = httpMock.expectOne(`${APP_SETTINGS.apiBaseUrl}/auth/me`);
    meReq.flush({ auth_enabled: true, authenticated: false, username: null });
    const outcome = await guardPromise;
    expect(outcome instanceof UrlTree).toBe(true);
    expect((outcome as UrlTree).toString()).toBe('/login');
  });
});
