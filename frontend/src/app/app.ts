import { BreakpointObserver } from '@angular/cdk/layout';
import { Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatToolbarModule } from '@angular/material/toolbar';
import { Title } from '@angular/platform-browser';
import {
  ActivatedRoute,
  NavigationCancel,
  NavigationEnd,
  NavigationError,
  NavigationStart,
  Router,
  RouterLink,
  RouterOutlet,
} from '@angular/router';

import { AuthService } from './core/auth/auth.service';
import { APP_SETTINGS } from './core/config/app-settings';
import { BrandMark } from './shared/brand-mark/brand-mark';

interface NavigationItem {
  label: string;
  route: string;
  icon: 'dashboard' | 'analyzer' | 'agent';
}

@Component({
  selector: 'app-root',
  imports: [
    RouterOutlet,
    RouterLink,
    MatSidenavModule,
    MatToolbarModule,
    MatButtonModule,
    MatProgressBarModule,
    BrandMark,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
})
export class App implements OnInit {
  private readonly titleService = inject(Title);
  private readonly breakpointObserver = inject(BreakpointObserver);
  private readonly router = inject(Router);
  private readonly activatedRoute = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);
  protected readonly auth = inject(AuthService);

  protected readonly appDisplayName = APP_SETTINGS.displayName;
  protected readonly isMobile = signal(false);
  protected readonly sidenavOpened = signal(true);
  protected readonly currentUrl = signal('/dashboard');
  protected readonly navigating = signal(false);
  protected readonly isLoginRoute = computed(() => this.currentUrl().startsWith('/login'));
  protected readonly showSignOut = computed(
    () => this.auth.authEnabled() && this.auth.authenticated(),
  );

  protected readonly navigationItems: readonly NavigationItem[] = [
    { label: 'Dashboard', route: '/dashboard', icon: 'dashboard' },
    { label: 'AI Career Analyzer', route: '/analyzer', icon: 'analyzer' },
    { label: 'Career AI Agent', route: '/agent', icon: 'agent' },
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

    this.router.events.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((event) => {
      if (event instanceof NavigationStart) {
        this.navigating.set(true);
      } else if (event instanceof NavigationEnd) {
        this.navigating.set(false);
        this.currentUrl.set(event.urlAfterRedirects);
        this.updateRouteTitle();
        if (this.isMobile()) {
          this.sidenavOpened.set(false);
        }
      } else if (event instanceof NavigationCancel || event instanceof NavigationError) {
        this.navigating.set(false);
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
    const url = this.currentUrl().split('?')[0];
    if (item.route === '/dashboard') {
      return url === '/' || url.startsWith('/dashboard') || url.startsWith('/jobs');
    }
    return url.startsWith(item.route);
  }

  private updateRouteTitle(): void {
    let route = this.activatedRoute;
    while (route.firstChild) {
      route = route.firstChild;
    }
    const pageTitle = route.snapshot.data['pageTitle'] as string | undefined;
    this.titleService.setTitle(
      pageTitle ? `${pageTitle} — ${this.appDisplayName}` : this.appDisplayName,
    );
  }
}
