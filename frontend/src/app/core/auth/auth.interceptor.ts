import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';

import { APP_SETTINGS } from '../config/app-settings';
import { AuthService } from './auth.service';

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const isApiRequest = req.url.startsWith(APP_SETTINGS.apiBaseUrl);
  const isLoginRequest = req.url.endsWith('/auth/login');
  const isStatusRequest = req.url.endsWith('/auth/me');

  const token = isApiRequest && !isLoginRequest ? auth.getToken() : null;
  const authReq = token
    ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } })
    : req;

  return next(authReq).pipe(
    catchError((error: unknown) => {
      if (
        isApiRequest &&
        !isLoginRequest &&
        !isStatusRequest &&
        error instanceof HttpErrorResponse &&
        error.status === 401
      ) {
        auth.authEnabled.set(true);
        auth.clearToken();
        void router.navigate(['/login']);
      }
      return throwError(() => error);
    }),
  );
};
