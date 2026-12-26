import { useNavigate } from 'react-router-dom';
import { LogOut, Moon, Sun } from 'lucide-react';
import { toast } from 'sonner';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Button } from '@/components/ui/Button';
import { useTheme } from '@/hooks/useTheme';
import { useAuth } from '@/hooks/useAuth';
import { cn } from '@/lib/utils';
import { ROUTES } from '@/constants/routes';
import { formatDateTime } from '@/utils/formatters';

const THEMES = [
  { id: 'dark', label: 'Dark', icon: Moon },
  { id: 'light', label: 'Light', icon: Sun },
] as const;

export default function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const { user, logout, logoutAll } = useAuth();
  const navigate = useNavigate();

  const signOut = async () => {
    await logout();
    navigate(ROUTES.LOGIN, { replace: true });
  };

  const signOutEverywhere = async () => {
    try {
      // Everyone who tries the demo shares one account, so only this session ends.
      await (user?.is_demo ? logout() : logoutAll());
      navigate(ROUTES.LOGIN, { replace: true });
    } catch {
      toast.error('Your devices could not be signed out. Please try again.');
    }
  };

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-text-primary sm:text-2xl">Settings</h1>
        <p className="mt-1 text-sm text-text-muted">Choose the theme and manage your sign-in.</p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Theme</CardTitle>
          <CardDescription>This browser remembers your choice.</CardDescription>
        </CardHeader>
        <CardContent>
          <div role="group" aria-label="Theme" className="grid gap-3 sm:grid-cols-2">
            {THEMES.map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                aria-pressed={theme === id}
                onClick={() => setTheme(id)}
                className={cn(
                  'flex items-center gap-2 rounded-lg border p-4 text-sm font-medium transition-colors',
                  'focus-visible:outline-hidden focus-visible:ring-1 focus-visible:ring-primary',
                  theme === id
                    ? 'border-primary bg-primary-surface/40 text-text-primary'
                    : 'border-border bg-surface text-text-secondary hover:bg-surface-raised',
                )}
              >
                <Icon className="h-4 w-4 text-primary" aria-hidden="true" />
                {label}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sign-in</CardTitle>
          {user?.last_login && (
            <CardDescription>Last sign-in: {formatDateTime(user.last_login)}</CardDescription>
          )}
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <Button variant="outline" size="sm" onClick={signOut} className="gap-1.5">
              <LogOut className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
              Sign out
            </Button>
            <Button variant="destructive" size="sm" onClick={signOutEverywhere} className="gap-1.5">
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              Sign out of all devices
            </Button>
          </div>
          <p className="text-xs leading-relaxed text-text-muted">
            {user?.is_demo
              ? 'This is a shared demo account, so "Sign out of all devices" ends only your own session.'
              : '"Sign out of all devices" ends every open session of your account.'}
          </p>
        </CardContent>
      </Card>

      <p className="text-sm leading-relaxed text-text-muted">
        Changing your password, two-step sign-in and deleting your account are not available yet.
      </p>
    </div>
  );
}
