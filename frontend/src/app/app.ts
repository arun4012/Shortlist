import { Component, OnInit, inject } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatListModule } from '@angular/material/list';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatToolbarModule } from '@angular/material/toolbar';
import { Title } from '@angular/platform-browser';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

import { APP_SETTINGS } from './core/config/app-settings';

interface NavigationItem {
  label: string;
  route?: string;
  disabled: boolean;
  badge?: string;
}

@Component({
  selector: 'app-root',
  imports: [
    RouterOutlet,
    RouterLink,
    RouterLinkActive,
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

  protected readonly appDisplayName = APP_SETTINGS.displayName;
  protected readonly navigationItems: readonly NavigationItem[] = [
    { label: 'Dashboard', route: '/dashboard', disabled: false },
    { label: 'AI Career Analyzer', disabled: true, badge: 'Coming soon' },
    { label: 'Career AI Agent', disabled: true, badge: 'Coming soon' },
  ];

  ngOnInit(): void {
    this.titleService.setTitle(this.appDisplayName);
  }
}
