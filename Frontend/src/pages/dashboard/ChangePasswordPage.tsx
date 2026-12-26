import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { ROUTES } from '@/constants/routes';

// The backend cannot change a password (app/api/v1/auth.py), so there is no form here.
export default function ChangePasswordPage() {
  return (
    <div className="space-y-4 max-w-lg">
      <h1 className="text-xl font-semibold tracking-tight text-text-primary sm:text-2xl">
        Changing your password is not available
      </h1>
      <p className="text-sm text-text-muted">
        OncoVision is a research prototype and does not support this yet. Use a password here that
        you do not use anywhere else.
      </p>
      <Button variant="outline" size="sm" asChild>
        <Link to={ROUTES.SETTINGS} className="gap-1.5">
          <ArrowLeft className="h-3.5 w-3.5" />
          Back to Settings
        </Link>
      </Button>
    </div>
  );
}
