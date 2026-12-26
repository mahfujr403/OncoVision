import { Link } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { ROUTES } from '@/constants/routes';

// The backend cannot send emails or reset a password (app/api/v1/auth.py), so
// there is no form here. /reset-password shows this page too.
export default function ForgotPasswordPage() {
  return (
    <div className="space-y-5">
      <div className="space-y-2">
        <h1 className="text-2xl font-bold font-display">Password reset is not available</h1>
        <p className="text-sm text-muted-foreground">
          OncoVision is a research prototype and cannot send emails yet, so a forgotten password
          cannot be recovered. You can create a new account instead.
        </p>
      </div>

      <Button asChild className="w-full">
        <Link to={ROUTES.REGISTER}>Create account</Link>
      </Button>

      <Link
        to={ROUTES.LOGIN}
        className="flex items-center justify-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        Back to sign in
      </Link>
    </div>
  );
}
