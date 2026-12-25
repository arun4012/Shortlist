import { BreakpointObserver } from '@angular/cdk/layout';
import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatListModule } from '@angular/material/list';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatToolbarModule } from '@angular/material/toolbar';
import { Title } from '@angular/platform-browser';
import { NavigationEnd, Router, RouterLink, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';

import { AuthService } from './core/auth/auth.service';
import { APP_SETTINGS } from './core/config/app-settings';

interface NavigationItem {
  label: string;
  route?: string;
  disabled: boolean;
  badge?: string;
  icon: 'dashboard' | 'analyzer' | 'agent';
}

@Component({
  selector: 'app-root',
  imports: [
    RouterOutlet,
    RouterLink,
    MatSidenavModule,
    MatToolbarModule,
    MatListModule,
    MatButtonModule,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  private readonly titleService = inject(Title);
  private readonly breakpointObserver = inject(BreakpointObserver);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly auth = inject(AuthService);

  protected readonly appDisplayName = APP_SETTINGS.displayName;
  protected readonly isMobile = signal(false);
  protected readonly sidenavOpened = signal(true);
  protected readonly currentUrl = signal('/dashboard');
  protected readonly isLoginRoute = computed(() => this.currentUrl().startsWith('/login'));
  protected readonly showSignOut = computed(
    () => this.auth.authEnabled() && this.auth.authenticated(),
  );

  protected readonly navigationItems: readonly NavigationItem[] = [
    { label: 'Dashboard', route: '/dashboard', disabled: false, icon: 'dashboard' },
    { label: 'AI Career Analyzer', route: '/analyzer', disabled: false, icon: 'analyzer' },
    { label: 'Career AI Agent', route: '/agent', disabled: false, icon: 'agent' },
  ];

  ngOnInit(): void {
    this.titleService.setTitle(this.appDisplayName);
    this.currentUrl.set(this.router.url || '/dashboard');

    this.breakpointObserver
      .observe(['(max-width: 960px)'])
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe((state) => {
        this.isMobile.set(state.matches);
        this.sidenavOpened.set(!state.matches);
      });

    this.router.events
      .pipe(
        filter((event): event is NavigationEnd => event instanceof NavigationEnd),
        takeUntilDestroyed(this.destroyRef),
      )
      .subscribe((event) => {
        this.currentUrl.set(event.urlAfterRedirects);
        if (this.isMobile()) {
          this.sidenavOpened.set(false);
        }
      });
  }

  protected toggleSidenav(): void {
    this.sidenavOpened.update((open) => !open);
  }

  protected signOut(): void {
    this.auth.logout().subscribe(() => {
      void this.router.navigate(['/login']);
    });
  }

  protected isNavItemActive(item: NavigationItem): boolean {
    const url = this.currentUrl();
    if (item.route === '/dashboard') {
      return url === '/' || url.startsWith('/dashboard') || url.startsWith('/jobs');
    }
    if (item.route) {
      return url.startsWith(item.route);
    }
    return false;
  }
}
