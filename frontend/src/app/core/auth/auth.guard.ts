import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { map } from 'rxjs';

import { AuthService } from './auth.service';

export const authGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  return auth.ensureStatusLoaded().pipe(
    map((status) => {
      if (!status.auth_enabled || status.authenticated) {
        return true;
      }
      return router.createUrlTree(['/login']);
    }),
  );
};
