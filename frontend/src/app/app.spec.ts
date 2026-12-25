import { provideHttpClient } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { Title } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';

import { App } from './app';
import { routes } from './app.routes';
import { APP_SETTINGS } from './core/config/app-settings';

describe('App shell', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter(routes), provideHttpClient()],
    }).compileComponents();
  });

  it('should create the app and set document title from centralized settings', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();

    expect(fixture.componentInstance).toBeTruthy();
    expect(TestBed.inject(Title).getTitle()).toBe(APP_SETTINGS.displayName);
    const compiled = fixture.nativeElement as HTMLElement;
    expect(compiled.querySelector('.brand-name')?.textContent?.trim()).toBe(
      APP_SETTINGS.displayName,
    );
  });

  it('should enable all three primary PRD navigation links', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;

    const links = compiled.querySelectorAll('a.nav-link');
    expect(links.length).toBe(3);
    expect(links[0].getAttribute('href')).toBe('/dashboard');
    expect(links[1].getAttribute('href')).toBe('/analyzer');
    expect(links[2].getAttribute('href')).toBe('/agent');
    expect(compiled.querySelectorAll('.nav-link-disabled').length).toBe(0);
    expect(compiled.querySelector('[data-testid="signout-btn"]')).toBeNull();
  });

  it('shows Sign out button when auth is enabled and user is authenticated', () => {
    const fixture = TestBed.createComponent(App);
    const component = fixture.componentInstance as unknown as {
      auth: { authEnabled: { set: (v: boolean) => void }; authenticated: { set: (v: boolean) => void } };
    };
    component.auth.authEnabled.set(true);
    component.auth.authenticated.set(true);
    fixture.detectChanges();

    const compiled = fixture.nativeElement as HTMLElement;
    expect(compiled.querySelector('[data-testid="signout-btn"]')?.textContent?.trim()).toBe(
      'Sign out',
    );
    expect(compiled.querySelector('mat-sidenav.mat-sidenav-fixed')).not.toBeNull();
  });
});
