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

  it('should render the three PRD navigation items with future modules disabled', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;

    const dashboardLink = compiled.querySelector('a.nav-item');
    expect(dashboardLink?.textContent).toContain('Dashboard');
    expect(dashboardLink?.getAttribute('href')).toBe('/dashboard');

    const disabledItems = compiled.querySelectorAll('button.nav-item-disabled');
    expect(disabledItems.length).toBe(2);
    expect(disabledItems[0].textContent).toContain('AI Career Analyzer');
    expect(disabledItems[0].textContent).toContain('Coming soon');
    expect(disabledItems[1].textContent).toContain('Career AI Agent');
    expect(disabledItems[1].textContent).toContain('Coming soon');
  });
});
