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

  it('should enable Dashboard and AI Career Analyzer and keep Agent disabled', () => {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const compiled = fixture.nativeElement as HTMLElement;

    const links = compiled.querySelectorAll('a.nav-link');
    expect(links.length).toBe(2);
    expect(links[0].textContent).toContain('Dashboard');
    expect(links[0].getAttribute('href')).toBe('/dashboard');
    expect(links[1].textContent).toContain('AI Career Analyzer');
    expect(links[1].getAttribute('href')).toBe('/analyzer');

    const disabledItems = compiled.querySelectorAll('.nav-link-disabled');
    expect(disabledItems.length).toBe(1);
    expect(disabledItems[0].textContent).toContain('Career AI Agent');
    expect(disabledItems[0].textContent).toContain('Coming soon');
  });
});
