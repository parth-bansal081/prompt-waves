'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { LayoutDashboard, Building2, ShieldAlert, Briefcase, Terminal, BarChart2, FileText } from 'lucide-react';

const navItems = [
  { href: '/', label: 'Dashboard', icon: LayoutDashboard },
  { href: '/portfolio', label: 'Portfolio', icon: Briefcase },
  { href: '/blocked', label: 'Blocked', icon: ShieldAlert },
  { href: '/live', label: 'Live Console', icon: Terminal },
  { href: '/metrics', label: 'Metrics', icon: BarChart2 },
  { href: '/disclosures', label: 'Disclosures', icon: FileText },
];

export function Banner() {
  const pathname = usePathname();
  
  return (
    <header className="bg-white border-b border-gray-200 sticky top-0 z-40">
      <div className="container mx-auto px-4">
        <div className="flex items-center justify-between h-14">
          <Link href="/" className="flex items-center gap-2 font-bold text-xl text-primary-700">
            <span className="text-2xl">📈</span>
            PromptWaves
          </Link>
          
          <nav className="hidden md:flex items-center gap-1">
            {navItems.map((item) => {
              const isActive = pathname === item.href || (item.href !== '/' && pathname.startsWith(item.href));
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                    isActive
                      ? 'bg-primary-50 text-primary-700'
                      : 'text-gray-600 hover:bg-gray-100'
                  }`}
                >
                  <Icon className="h-4 w-4" />
                  {item.label}
                </Link>
              );
            })}
          </nav>
          
          <div className="flex items-center gap-2 md:hidden">
            <Link href="/disclosures" className="text-xs text-gray-500 hover:text-gray-700 underline">
              Disclosures
            </Link>
          </div>
        </div>
      </div>
      
      <div className="bg-warning-50 border-t border-warning-200 px-4 py-2 text-center">
        <p className="text-sm font-medium text-warning-800">
          ⚠️ Paper trading only · Education, not investment advice · No guaranteed returns
        </p>
      </div>
    </header>
  );
}